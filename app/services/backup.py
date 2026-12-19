"""备份 / 导出 / 导入 / 重置。"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from tempfile import NamedTemporaryFile
from threading import RLock
from datetime import datetime
from pathlib import Path

from app import config
from app.db.connection import get_conn, tx


def _iso() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def export_payload() -> dict:
    conn = get_conn()
    domains = [dict(r) for r in conn.execute("SELECT * FROM domain ORDER BY sort_order")]
    techs = [dict(r) for r in conn.execute("SELECT * FROM tech ORDER BY sort_order")]
    settings = {r["key"]: r["value"] for r in conn.execute("SELECT * FROM settings")
                if r["key"] != "seeded"}
    return {
        "app": config.APP_NAME,
        "version": config.DATA_VERSION,
        "exported_at": _iso(),
        "domains": domains,
        "techs": techs,
        "settings": settings,
    }


BACKUP_MAX_COUNT = 7                      # 最多留 7 份
BACKUP_MAX_BYTES = 20 * 1024 * 1024       # 总占用不超过 20MB


_backup_lock = RLock()


def _prune_backups(max_count: int = BACKUP_MAX_COUNT,
                   max_bytes: int = BACKUP_MAX_BYTES, protected: Path | None = None) -> dict:
    """从最旧的开始轮转，至少保留本次已校验的快照。"""
    files = sorted((p for p in config.backup_dir().glob("*.db")
                    if not p.name.startswith("pre-migrate-")),
                   key=lambda p: (p.stat().st_mtime_ns, p.name))
    total = sum(p.stat().st_size for p in files)
    count = len(files)
    removed = []
    protected = protected or (files[-1] if files else None)
    for path in files:
        if count <= max_count and total <= max_bytes:
            break
        if path == protected:
            continue
        try:
            size = path.stat().st_size
            path.unlink()
        except OSError:
            continue
        total -= size
        count -= 1
        removed.append(path.name)
    return {"removed": removed, "count": count, "total": total}


def _db_has_content() -> bool:
    """判断库里是否已有真实数据。

    不能看主库文件大小：WAL 模式下数据都在 -wal 里，主库可能只有 4KB，
    旧逻辑会让「每天自动备份」静默跳过，等于没有自动备份。
    """
    if not config.db_path().exists():
        return False
    try:
        row = get_conn().execute("SELECT COUNT(*) AS c FROM tech").fetchone()
        return bool(row and row["c"] > 0)
    except Exception:  # noqa: BLE001
        return False


def _unique_backup_path(prefix: str) -> Path:
    """同秒内连续备份也不覆盖，自动加 -1 / -2 后缀。"""
    folder = config.backup_dir()
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    target = folder / f"{prefix}{stamp}.db"
    n = 1
    while target.exists():
        target = folder / f"{prefix}{stamp}-{n}.db"
        n += 1
    return target


def _snapshot(target) -> bool:
    """用 SQLite 自己的 backup，保证 WAL 下也是一致快照；失败不留半截文件。"""
    temp = None
    try:
        with NamedTemporaryFile(dir=target.parent, suffix=".tmp", delete=False) as f:
            temp = Path(f.name)
        with closing(sqlite3.connect(str(config.db_path()))) as src:
            with closing(sqlite3.connect(str(temp))) as dst:
                src.backup(dst)
                if dst.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                    return False
                dst.execute("SELECT id FROM point LIMIT 1").fetchone()
        temp.replace(target)
        return True
    except (OSError, sqlite3.Error):
        return False
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def backup() -> dict:
    with _backup_lock:
        target = _unique_backup_path("agentpath-")
        if not _snapshot(target):
            raise ValueError("无法创建并校验数据库快照")
        pruned = _prune_backups(protected=target)
        return {"path": str(target), "name": target.name,
                "size": target.stat().st_size, **backup_info(), "pruned": pruned["removed"]}


def backup_info() -> dict:
    folder = config.backup_dir()
    # 迁移前的 pre-migrate 快照不算"用户备份"，单独保留、不计入份数上限
    files = sorted((p for p in folder.glob("*.db")
                    if p.is_file() and not p.name.startswith("pre-migrate-")),
                   key=lambda p: p.stat().st_mtime, reverse=True)
    latest = files[0] if files else None
    return {
        "count": len(files),
        "total": sum(p.stat().st_size for p in files),
        "max_count": BACKUP_MAX_COUNT,
        "max_bytes": BACKUP_MAX_BYTES,
        "latest": latest.name if latest else "",
        "latest_at": (datetime.fromtimestamp(latest.stat().st_mtime).strftime("%m-%d %H:%M")
                      if latest else ""),
        "items": [{"name": p.name, "size": p.stat().st_size,
                   "at": datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")}
                  for p in files[:8]],
    }


def export_file() -> dict:
    folder = config.data_dir() / "exports"
    folder.mkdir(parents=True, exist_ok=True)
    name = f"agentpath-{datetime.now():%Y%m%d-%H%M%S}.json"
    target = folder / name
    index = 2
    while target.exists():            # 同一秒连点两次也不覆盖
        target = folder / f"agentpath-{datetime.now():%Y%m%d-%H%M%S}-{index}.json"
        index += 1
    target.write_text(json.dumps(export_payload(), ensure_ascii=False, indent=2),
                      encoding="utf-8")
    name = target.name
    return {"name": name, "path": str(target), "size": target.stat().st_size}


def import_payload(payload: dict, mode: str = "merge") -> dict:
    """导入导出文件。新版按技术栈（含 status/importance/difficulty）导入；
    旧版只有知识点的文件仍可导入：知识点照常落库，并按旧知识点汇总出技术栈状态。
    """
    if not isinstance(payload, dict) or ("techs" not in payload and "points" not in payload):
        raise ValueError("文件里没有技术栈数据，可能不是本程序的导出文件")

    stats = {"domains": 0, "techs": 0, "points": 0, "updated": 0}
    legacy_techs: list[int] = []
    with tx() as conn:
        imported_points = {p["code"] for p in payload.get("points", [])}
        imported_techs = {t["name"] for t in payload.get("techs", [])}

        # 先补领域，再挂技术栈，避免出现孤儿 domain code
        known_domains: dict[str, str] = {}
        for dom in payload.get("domains", []):
            row = conn.execute("SELECT code FROM domain WHERE code = ?",
                               (dom["code"],)).fetchone()
            if row:
                conn.execute("UPDATE domain SET name = ?, color = ? WHERE code = ?",
                             (dom["name"], dom.get("color", "#5B7CFF"), dom["code"]))
            else:
                conn.execute(
                    "INSERT INTO domain(code, name, color, source, sort_order)"
                    " VALUES (?,?,?,?,?)",
                    (dom["code"], dom["name"], dom.get("color", "#5B7CFF"),
                     dom.get("source", "custom"), dom.get("sort_order", 90)))
                stats["domains"] += 1
            if "intro" in dom:
                conn.execute("UPDATE domain SET intro = ? WHERE code = ?", (dom["intro"], dom["code"]))
            known_domains[dom["code"]] = dom["name"]

        for tech in payload.get("techs", []):
            code = tech.get("domain") or "ai_app"
            if code not in known_domains:
                # 老导出文件没有 domains 字段时，用 code 兜底建一个领域
                row = conn.execute("SELECT name FROM domain WHERE code = ?",
                                   (code,)).fetchone()
                if not row:
                    conn.execute(
                        "INSERT INTO domain(code, name, color, source, sort_order)"
                        " VALUES (?,?,?,'custom',95)", (code, code, "#8B96AB"))
                    stats["domains"] += 1
                known_domains[code] = row["name"] if row else code

        tech_ids: dict[str, int] = {}
        for tech in payload.get("techs", []):
            row = conn.execute("SELECT id FROM tech WHERE name = ?", (tech["name"],)).fetchone()
            if row:
                tech_ids[tech["name"]] = row["id"]
            else:
                cur = conn.execute(
                    "INSERT INTO tech(name, domain, color, source, sort_order,"
                    " status, importance, difficulty, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    (tech["name"], tech.get("domain", "ai_app"),
                     tech.get("color", "#6C8CFF"), tech.get("source", "custom"),
                     tech.get("sort_order", 90),
                     int(tech.get("status") or 0), int(tech.get("importance") or 2),
                     int(tech.get("difficulty") or 3), tech.get("updated_at") or _iso()))
                tech_ids[tech["name"]] = cur.lastrowid
                stats["techs"] += 1

            tid = tech_ids[tech["name"]]
            if "intro" in tech:
                conn.execute("UPDATE tech SET intro = ? WHERE id = ?", (tech["intro"], tid))
            if row and mode == "replace":
                conn.execute("UPDATE tech SET domain = ?, color = ?, sort_order = ? WHERE id = ?",
                             (tech.get("domain", "ai_app"), tech.get("color", "#6C8CFF"),
                              tech.get("sort_order", 90), row["id"]))
            if "status" in tech:
                # 新版导出：状态 / 重要度 / 难度直接落在技术栈上
                conn.execute(
                    "UPDATE tech SET status = ?, importance = ?, difficulty = ?,"
                    " updated_at = CASE WHEN ? <> '' THEN ? ELSE updated_at END WHERE id = ?",
                    (max(0, min(2, int(tech.get("status") or 0))),
                     max(1, min(3, int(tech.get("importance") or 2))),
                     max(1, min(5, int(tech.get("difficulty") or 3))),
                     tech.get("updated_at") or "", tech.get("updated_at") or "", tid))
                stats["updated"] += 1
            else:
                legacy_techs.append(tid)

        # 旧版导出仍带知识点：仅落库作为存档，并据此汇总技术栈状态
        old_tech_name = {t["id"]: t["name"] for t in payload.get("techs", [])}
        for point in payload.get("points", []):
            tech_id = tech_ids.get(old_tech_name.get(point.get("tech_id")))
            if not tech_id:
                raise ValueError("知识点关联的技术栈缺失，导入已取消")
            row = conn.execute("SELECT id FROM point WHERE code = ?",
                               (point["code"],)).fetchone()
            if row:
                conn.execute(
                    "UPDATE point SET title = ?, detail = ?, status = ?, importance = ?,"
                    " difficulty = ?, archived = ?, updated_at = ?, tech_id = ? WHERE id = ?",
                    (point["title"], point.get("detail", ""), point.get("status", 0),
                     point.get("importance", 2), point.get("difficulty", 3),
                     point.get("archived", 0), point.get("updated_at") or _iso(), tech_id, row["id"]))
            else:
                conn.execute(
                    "INSERT INTO point(code, tech_id, title, detail, status, importance,"
                    " difficulty, source, archived, created_at, updated_at)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (point["code"], tech_id, point["title"], point.get("detail", ""),
                     point.get("status", 0), point.get("importance", 2),
                     point.get("difficulty", 3), point.get("source", "custom"),
                     point.get("archived", 0), point.get("created_at", _iso()), point.get("updated_at") or _iso()))
                stats["points"] += 1

        for tid in legacy_techs:
            conn.execute(
                "UPDATE tech SET status = COALESCE((SELECT CASE WHEN COUNT(*) > 0 AND"
                " SUM(p.status = 2) = COUNT(*) THEN 2 WHEN SUM(p.status) > 0 THEN 1 ELSE 0 END"
                " FROM point p WHERE p.tech_id = ? AND p.archived = 0), 0),"
                " importance = COALESCE((SELECT CAST(ROUND(AVG(p.importance)) AS INTEGER)"
                " FROM point p WHERE p.tech_id = ? AND p.archived = 0), 2),"
                " difficulty = COALESCE((SELECT CAST(ROUND(AVG(p.difficulty)) AS INTEGER)"
                " FROM point p WHERE p.tech_id = ? AND p.archived = 0), 3)"
                " WHERE id = ?", (tid, tid, tid, tid))

        if mode == "replace":
            # 原位保留同名技术栈与同 code 知识点，项目和历史引用仍有效。
            obsolete_points = [(r["id"],) for r in conn.execute("SELECT id, code FROM point")
                               if r["code"] not in imported_points]
            conn.executemany("DELETE FROM point WHERE id = ?", obsolete_points)
            removed = {str(r["id"]) for r in conn.execute("SELECT id, name FROM tech WHERE source = 'custom'")
                       if r["name"] not in imported_techs}
            if removed:
                conn.executemany("DELETE FROM tech WHERE id = ?", [(i,) for i in removed])
                for project in conn.execute("SELECT id, tech_ids FROM project").fetchall():
                    ids = project["tech_ids"].split(",")
                    kept = [i for i in ids if i.strip() not in removed]
                    if kept != ids:
                        conn.execute("UPDATE project SET tech_ids = ? WHERE id = ?", (",".join(kept), project["id"]))

        for key, value in (payload.get("settings") or {}).items():
            if key == "seeded":
                continue
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)))
    return stats


def reset(mode: str = "progress") -> dict:
    """progress: 完成情况归零；factory: 清空数据并重建内置清单（含 AI 历史）。

    factory 不可逆，清空前强制留一份快照，失败就取消。
    """
    snapshot = None
    if mode == "factory":
        snapshot = backup()["name"]
        with tx() as conn:
            conn.execute("DELETE FROM point")
            conn.execute("DELETE FROM tech")
            conn.execute("DELETE FROM domain WHERE source = 'custom'")
            conn.execute("DELETE FROM ai_review")
            conn.execute("DELETE FROM settings")
        from app.db.seed import ensure_seed
        ensure_seed()
    else:
        with tx() as conn:
            conn.execute("UPDATE tech SET status = 0")
    return {"mode": mode, "snapshot": snapshot}


def stats() -> dict:
    conn = get_conn()
    tech = conn.execute("SELECT COUNT(*) AS c FROM tech").fetchone()["c"]
    done = conn.execute("SELECT COUNT(*) AS c FROM tech WHERE status = 2").fetchone()["c"]
    doing = conn.execute("SELECT COUNT(*) AS c FROM tech WHERE status = 1").fetchone()["c"]
    path = config.db_path()
    return {
        "techs": tech,
        "doing": doing,
        "done": done,
        "db_path": str(path),
        "db_size": path.stat().st_size if path.exists() else 0,
    }


def auto_backup(keep: int = BACKUP_MAX_COUNT) -> dict | None:
    """每天启动时留一份快照；份数与总大小都受上限约束，超了删最旧的。"""
    if not _db_has_content():
        return None

    with _backup_lock:
        return _daily_snapshot(keep)


def _daily_snapshot(keep: int) -> dict | None:
    folder = config.backup_dir()
    today = datetime.now().strftime("%Y%m%d")
    if any(folder.glob(f"auto-{today}-*.db")):
        # 今天已备过，但仍清理一次历史遗留（比如外部塞进来的大文件）
        _prune_backups(max_count=keep)
        return None

    target = _unique_backup_path("auto-")
    if not _snapshot(target):
        return None
    pruned = _prune_backups(max_count=keep, protected=target)
    return {"name": target.name, "path": str(target), "pruned": pruned["removed"]}
