"""锁住备份轮转：份数与总字节双上限，永远删最旧、留最新。"""
import os
import sqlite3
import time

import pytest

from app.services import backup


@pytest.fixture
def bk_dir(tmp_path, monkeypatch):
    d = tmp_path / "backups"
    d.mkdir()
    monkeypatch.setattr(backup.config, "backup_dir", lambda: d)
    return d


def seed(d, sizes):
    for i, size in enumerate(sizes):
        p = d / f"seed-{i:02d}.db"
        p.write_bytes(b"x" * size)
        stamp = time.time() + i
        os.utime(p, (stamp, stamp))  # mtime 递增，保证「最旧」可预期
    return d


def test_prune_by_count(bk_dir):
    seed(bk_dir, [100 * 1024] * 10)
    res = backup._prune_backups()
    left = sorted(p.name for p in bk_dir.glob("*.db"))
    assert res["count"] == 7
    assert len(left) == 7
    assert "seed-00.db" in res["removed"] and "seed-01.db" in res["removed"]
    assert "seed-09.db" in left and "seed-03.db" in left


def test_prune_by_total_bytes(bk_dir):
    seed(bk_dir, [3 * 1024 * 1024] * 10)  # 30MB > 20MB 上限
    res = backup._prune_backups()
    total = sum(p.stat().st_size for p in bk_dir.glob("*.db"))
    assert total <= backup.BACKUP_MAX_BYTES
    assert res["total"] <= backup.BACKUP_MAX_BYTES
    assert len(list(bk_dir.glob("*.db"))) <= backup.BACKUP_MAX_COUNT
    assert "seed-09.db" in [p.name for p in bk_dir.glob("*.db")]


def test_prune_custom_limits(bk_dir):
    seed(bk_dir, [10] * 5)
    res = backup._prune_backups(max_count=2, max_bytes=10 ** 9)
    assert res["count"] == 2
    assert len(res["removed"]) == 3


def test_backup_info(bk_dir):
    seed(bk_dir, [1024, 2048, 4096])
    info = backup.backup_info()
    assert info["count"] == 3
    assert info["total"] == 7168
    assert info["max_count"] == 7
    assert info["max_bytes"] == 20 * 1024 * 1024
    assert info["latest"] == "seed-02.db"
    assert len(info["items"]) == 3


def test_unique_backup_path_never_overwrites(bk_dir):
    p1 = backup._unique_backup_path("agentpath-")
    p1.write_bytes(b"original")
    p2 = backup._unique_backup_path("agentpath-")
    assert p2 != p1
    assert not p2.exists()
    assert p1.read_bytes() == b"original"


def test_snapshot_contains_wal_data(tmp_path):
    """WAL 模式下主库可能只有 4KB，快照仍必须含全部数据。"""
    from app.db.connection import init_database

    init_database()
    target = tmp_path / "snapshot.db"
    assert backup._snapshot(target) is True
    conn = sqlite3.connect(str(target))
    count = conn.execute("SELECT COUNT(*) FROM point").fetchone()[0]
    conn.close()
    assert count > 0
    assert backup._db_has_content() is True
