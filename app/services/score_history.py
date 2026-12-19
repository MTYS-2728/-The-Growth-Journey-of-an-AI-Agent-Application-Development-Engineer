"""整体得分的每日快照：首页「学习进步」折线图的数据源。

只记系统自己按完成度算出的规则分，不掺 AI 评估分——不同模式的 AI 分
语义不同，混在一条线上什么都反映不了。
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

from app import config
from app.db.connection import execute, get_conn, query, query_one
from app.services import scoring


def _read_settings(conn) -> dict:
    values = {k: float(v) for k, v in config.DEFAULT_SETTINGS.items()}
    try:
        for key, value in conn.execute("SELECT key, value FROM settings"):
            if key in values:
                try:
                    values[key] = float(value)
                except (TypeError, ValueError):
                    pass
    except sqlite3.Error:
        pass
    return values


def _compute(conn, settings: dict) -> dict:
    """从任意一份 SQLite 库（当前库或历史备份）算出当时的整体分。

    v4.0 起技术栈就是最细粒度；更早的备份没有 tech.status，按旧的知识点口径还原。
    """
    techs = [dict(r) for r in conn.execute("SELECT * FROM tech")]
    domains = [dict(r) for r in conn.execute(
        "SELECT code, name, color, source, sort_order FROM domain")]
    cols = {r[1] for r in conn.execute("PRAGMA table_info(tech)")}
    if "status" in cols:
        result = scoring.compute(techs, domains, settings)
        counts = scoring.progress_of([int(t.get("status") or 0) for t in techs])
    else:
        rows = [dict(r) for r in conn.execute(
            "SELECT p.id, p.tech_id, p.status, p.difficulty, p.importance,"
            " t.name AS tech_name, t.domain AS domain"
            " FROM point p JOIN tech t ON t.id = p.tech_id"
            " WHERE p.archived = 0")]
        result = scoring.compute_from_points(rows, techs, domains, settings)
        counts = scoring.progress_of([int(r["status"]) for r in rows])
    return {
        "overall": result["overall"],
        "level_code": result["level"]["code"],
        "done": counts["done"],
        "total": counts["total"],
    }


def record() -> dict | None:
    """把「此刻」的整体分记到今天；同一天重复调用只更新，不新增点。"""
    conn = get_conn()
    try:
        data = _compute(conn, _read_settings(conn))
    except (sqlite3.Error, KeyError, ValueError):
        return None
    day = datetime.now().strftime("%Y-%m-%d")
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    try:
        execute(
            "INSERT INTO score_history(day, overall, level_code, done, total, source, created_at)"
            " VALUES (?,?,?,?,?,'live',?)"
            " ON CONFLICT(day) DO UPDATE SET overall=excluded.overall,"
            " level_code=excluded.level_code, done=excluded.done, total=excluded.total,"
            " source='live', created_at=excluded.created_at",
            (day, data["overall"], data["level_code"], data["done"], data["total"], now))
    except sqlite3.Error:
        return None
    return {"day": day, **data}


def backfill_from_backups(max_days: int = 60) -> int:
    """从每天自动备份里还原历史整体分。

    只补「那天还没有记录」的日子，绝不覆盖已有的实时记录；
    备份损坏 / 旧 schema 直接跳过。返回实际补进来的点数。
    """
    folder = config.backup_dir()
    cutoff = datetime.now() - timedelta(days=max_days)
    added = 0
    for path in sorted(folder.glob("*.db"), key=lambda p: p.stat().st_mtime):
        try:
            mtime = datetime.fromtimestamp(path.stat().st_mtime)
        except OSError:
            continue
        if mtime < cutoff:
            continue
        day = mtime.strftime("%Y-%m-%d")
        if query_one("SELECT 1 AS x FROM score_history WHERE day = ?", (day,)):
            continue
        try:
            # immutable=1：纯读且不创建 -shm / -wal，避免在备份目录里留垃圾文件
            src = sqlite3.connect(f"file:{path.as_posix()}?mode=ro&immutable=1", uri=True)
            src.row_factory = sqlite3.Row
            data = _compute(src, _read_settings(src))
            src.close()
        except (sqlite3.Error, KeyError, ValueError):
            continue
        execute(
            "INSERT INTO score_history(day, overall, level_code, done, total, source, created_at)"
            " VALUES (?,?,?,?,?,'backup',?)",
            (day, data["overall"], data["level_code"], data["done"], data["total"],
             mtime.strftime("%Y-%m-%dT%H:%M:%S")))
        added += 1
    return added


def series(limit_days: int = 30) -> dict:
    """按日期正序的最近 N 个快照 + 进步统计。"""
    limit_days = max(2, min(120, int(limit_days or 30)))
    rows = query(
        "SELECT day, overall, level_code, done, total, source FROM score_history"
        " ORDER BY day DESC LIMIT ?", (limit_days,))
    items = [dict(r) for r in reversed(rows)]
    scores = [float(x["overall"]) for x in items]
    dones = [int(x["done"]) for x in items]
    return {
        "items": items,
        "count": len(items),
        "first": round(scores[0], 1) if scores else None,
        "last": round(scores[-1], 1) if scores else None,
        "delta": round(scores[-1] - scores[0], 1) if len(scores) >= 2 else None,
        "best": round(max(scores), 1) if scores else None,
        "avg": round(sum(scores) / len(scores), 1) if scores else None,
        "done_first": dones[0] if dones else None,
        "done_last": dones[-1] if dones else None,
        "done_delta": dones[-1] - dones[0] if len(dones) >= 2 else None,
    }
