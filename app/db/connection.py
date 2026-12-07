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


def migrate() -> list[str]:
    """按文件名顺序执行未执行的迁移脚本，返回本次执行的版本列表。"""
    conn = get_conn()
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
    )
    conn.commit()
    done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}

    applied: list[str] = []
    for path in sorted(_MIGRATION_DIR.glob("*.sql")):
        version = path.stem
        if version in done:
            continue
        sql = path.read_text(encoding="utf-8")
        conn.executescript(sql)
        from datetime import datetime

        conn.execute(
            "INSERT INTO schema_migrations(version, applied_at) VALUES (?, ?)",
            (version, datetime.now().strftime("%Y-%m-%dT%H:%M:%S")),
        )
        conn.commit()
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
