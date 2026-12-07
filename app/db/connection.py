"""SQLite 连接管理与迁移执行。"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from threading import local
from typing import Iterator

from app import config

_MIGRATION_DIR = Path(__file__).resolve().parent / "migrations"
_thread = local()


def _configure(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA synchronous = NORMAL")
    # ThreadingHTTPServer 下多个请求可能同时写：给足等待，别直接抛 database is locked
    conn.execute("PRAGMA busy_timeout = 10000")


def get_conn() -> sqlite3.Connection:
    conn = getattr(_thread, "conn", None)
    if conn is None:
        conn = sqlite3.connect(str(config.db_path()), timeout=10)
        _configure(conn)
        _thread.conn = conn
    return conn


def close() -> None:
    conn = getattr(_thread, "conn", None)
    if conn is not None:
        conn.close()
        del _thread.conn


@contextmanager
def tx() -> Iterator[sqlite3.Connection]:
    """写事务；异常回滚。"""
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def query(sql: str, params: tuple | list = ()) -> list[sqlite3.Row]:
    return list(get_conn().execute(sql, params))


def query_one(sql: str, params: tuple | list = ()) -> sqlite3.Row | None:
    cur = get_conn().execute(sql, params)
    return cur.fetchone()


def execute(sql: str, params: tuple | list = ()) -> int:
    with tx() as conn:
        cur = conn.execute(sql, params)
        return cur.lastrowid or cur.rowcount


def _stamp() -> str:
    from datetime import datetime
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _mark_applied(conn: sqlite3.Connection, version: str) -> None:
    conn.execute(
        "INSERT OR IGNORE INTO schema_migrations(version, applied_at) VALUES (?, ?)",
        (version, _stamp()),
    )
    conn.commit()


def _pre_migration_snapshot(conn: sqlite3.Connection) -> Path | None:
    """迁移前整库快照，失败可回滚（WAL 模式下直接拷文件会丢数据）。"""
    try:
        folder = config.data_dir() / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        from datetime import datetime
        target = folder / f"pre-migrate-{datetime.now().strftime('%Y%m%d-%H%M%S')}.db"
        dest = sqlite3.connect(str(target))
        try:
            conn.backup(dest)
            dest.execute("PRAGMA quick_check").fetchone()
        finally:
            dest.close()
        return target
    except (sqlite3.Error, OSError):
        return None


def _restore_snapshot(snapshot: Path | None) -> None:
    if not snapshot or not snapshot.is_file():
        return
    import shutil
    close()
    db = config.db_path()
    for suffix in ("-wal", "-shm"):
        side = db.with_name(db.name + suffix)
        if side.exists():
            try:
                side.unlink()
            except OSError:
                pass
    try:
        shutil.copy2(snapshot, db)
    except OSError:
        pass


def migrate() -> list[str]:
    """按文件名顺序执行迁移；失败要么自愈（半完成），要么回滚到迁移前快照。

    旧实现直接 executescript：ALTER TABLE 已生效、版本没记，崩溃后每次启动
    都报 duplicate column name，应用永久打不开。现在两种异常分别处理。
    """
    conn = get_conn()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    conn.commit()
    done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
    pending = [p for p in sorted(_MIGRATION_DIR.glob("*.sql")) if p.stem not in done]
    if not pending:
        return []

    snapshot = _pre_migration_snapshot(conn)
    applied: list[str] = []
    for path in pending:
        version = path.stem
        sql = path.read_text(encoding="utf-8")
        try:
            conn.executescript(sql)
        except sqlite3.OperationalError as exc:
            msg = str(exc).lower()
            # 上次跑到一半断了：列 / 表已经在，补记版本即可自愈
            if "duplicate column name" in msg or "already exists" in msg:
                _mark_applied(conn, version)
                applied.append(f"{version}(repair)")
                continue
            _restore_snapshot(snapshot)
            hint = f"，已回滚到 {snapshot.name}" if snapshot else "，建议从备份恢复"
            raise RuntimeError(f"数据库升级失败（{version}）：{exc}{hint}") from exc
        _mark_applied(conn, version)
        applied.append(version)
    return applied


_LEGACY_TABLES = ("learning_log", "review_state", "knowledge_tag",
                  "knowledge_point", "tag", "stage")


def _drop_legacy(conn: sqlite3.Connection) -> bool:
    """v1（阶段/笔记/复习）数据结构与 v2 不兼容：检测到旧表就整库重建。"""
    names = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table'")}
    if "point" in names:
        return False
    if not any(t in names for t in _LEGACY_TABLES):
        return False
    for table in _LEGACY_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table}")
    conn.execute("DELETE FROM schema_migrations")
    conn.commit()
    return True


def _sync_docs() -> None:
    """把随包发布的**技术文档**复制到 data/docs，升级时覆盖为新版。

    对话归档（docs/prompts）和需求记录（07）含个人原话，既不随源码公开，
    也不打进 exe；这里同样跳过，保证开发模式与打包版行为一致。
    """
    import shutil

    src = config.resource_dir().parent / "docs"
    if not src.is_dir():
        return
    dst = config.docs_dir()
    # 同一个版本只同步一次：用户改过的说明文档重启不该被还原；升级才覆盖为新版
    stamp = dst / ".synced-version"
    try:
        if stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == config.APP_VERSION:
            return
    except OSError:
        pass
    skip = {"07-需求与变更记录.md"}
    for item in src.glob("*.md"):
        if item.name in skip:
            continue
        try:
            shutil.copy2(item, dst / item.name)
        except OSError:
            continue

    # 提示词只同步脱敏后的单一合辑；旧版遗留的 24 篇分散文件一律不恢复
    merged = src / "prompts" / "提示词合辑.md"
    if merged.is_file():
        try:
            folder = dst / "prompts"
            folder.mkdir(parents=True, exist_ok=True)
            shutil.copy2(merged, folder / merged.name)
        except OSError:
            pass

    try:
        stamp.write_text(config.APP_VERSION, encoding="utf-8")
    except OSError:
        pass


def init_database() -> dict:
    """迁移 + 首次灌种子。返回初始化摘要。"""
    rebuilt = _drop_legacy(get_conn())
    applied = migrate()
    from app.db import seed

    seeded = seed.ensure_seed()

    # 文件侧的初始化：示例资料 + 市场要求知识库
    from app.services import ai as ai_service
    from app.services import library as library_service

    library_service.ensure_all()
    ai_service.ensure_kb_seed()

    _sync_docs()

    # 每天一份自动快照，升级/误操作都能回退
    from app.services import backup as backup_service

    auto = backup_service.auto_backup()

    # 整体得分历史：先从自动备份还原旧日子，再记下今天的实时分
    from app.services import score_history

    backfilled = score_history.backfill_from_backups()
    score_history.record()

    return {"migrations": applied, "seeded": seeded, "rebuilt": rebuilt,
            "auto_backup": auto, "score_history": backfilled,
            "db": str(config.db_path())}
