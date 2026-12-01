"""锁住整体得分历史：按天去重、统计口径、备份回填只补缺失且不覆盖实时记录。"""
import os
import sqlite3
from datetime import datetime, timedelta

import pytest

from app import config
from app.db.connection import get_conn, init_database, query
from app.repositories import point_repo
from app.services import backup as backup_service
from app.services import score_history


@pytest.fixture(autouse=True)
def fresh_history():
    init_database()
    conn = get_conn()
    conn.execute("DELETE FROM score_history")
    conn.execute("UPDATE point SET status = 0")
    conn.commit()
    yield


def test_record_creates_one_point_for_today():
    out = score_history.record()
    assert out is not None and out["total"] > 0
    rows = query("SELECT * FROM score_history")
    assert len(rows) == 1
    assert rows[0]["source"] == "live"
    assert rows[0]["done"] == 0


def test_record_is_idempotent_per_day():
    score_history.record()
    score_history.record()
    score_history.record()
    assert len(query("SELECT * FROM score_history")) == 1


def test_record_updates_when_progress_changes():
    first = score_history.record()
    for row in point_repo.list_all()[:3]:
        point_repo.set_status(row["id"], 2)
    second = score_history.record()
    assert second["done"] == first["done"] + 3
    assert second["overall"] > first["overall"]
    assert len(query("SELECT * FROM score_history")) == 1  # 同一天仍只有一个点


def test_series_stats_and_order():
    conn = get_conn()
    for i, (score, done) in enumerate([(10.0, 2), (14.0, 5), (20.0, 9)]):
        day = (datetime.now() - timedelta(days=2 - i)).strftime("%Y-%m-%d")
        conn.execute(
            "INSERT INTO score_history(day, overall, level_code, done, total, source, created_at)"
            " VALUES (?,?,?,?,?,'live',?)",
            (day, score, "L1", done, 100, day + "T12:00:00"))
    conn.commit()
    d = score_history.series(30)
    assert d["count"] == 3
    assert d["first"] == 10.0 and d["last"] == 20.0 and d["delta"] == 10.0
    assert d["best"] == 20.0 and d["avg"] == 14.7
    assert d["done_first"] == 2 and d["done_last"] == 9 and d["done_delta"] == 7
    days = [x["day"] for x in d["items"]]
    assert days == sorted(days)
    assert score_history.series(2)["count"] == 2


def test_series_empty_is_safe():
    d = score_history.series()
    assert d["count"] == 0 and d["items"] == []
    assert d["first"] is None and d["last"] is None and d["delta"] is None
    assert d["done_delta"] is None


def test_backfill_restores_real_history_without_overwriting(tmp_path, monkeypatch):
    """备份里全「已掌握」→ 回填出的是备份当时的分，不是当前分。"""
    folder = tmp_path / "backups"
    folder.mkdir()
    monkeypatch.setattr(config, "backup_dir", lambda: folder)

    bak = folder / "auto-20261120-010000.db"
    assert backup_service._snapshot(bak) is True
    conn = sqlite3.connect(str(bak))
    conn.execute("UPDATE point SET status = 2 WHERE archived = 0")
    conn.commit()
    conn.close()

    old_stamp = (datetime.now() - timedelta(days=3)).timestamp()
    os.utime(bak, (old_stamp, old_stamp))
    old_day = datetime.fromtimestamp(old_stamp).strftime("%Y-%m-%d")

    assert score_history.backfill_from_backups() == 1
    # 只读还原不能在备份目录里留下 -shm / -wal 之类的垃圾
    leftovers = [p.name for p in folder.iterdir() if not p.name.endswith(".db")]
    assert leftovers == [], leftovers
    rows = query("SELECT * FROM score_history WHERE source = 'backup'")
    assert len(rows) == 1
    assert rows[0]["day"] == old_day
    assert rows[0]["done"] > 0

    # 二次回填不重复
    assert score_history.backfill_from_backups() == 0
    assert len(query("SELECT * FROM score_history")) == 1

    # 今天的实时记录单独存在，且不被回填覆盖
    live = score_history.record()
    live_rows = query("SELECT * FROM score_history WHERE source = 'live'")
    assert len(live_rows) == 1
    assert live_rows[0]["overall"] == live["overall"]
    assert live_rows[0]["done"] == 0


def test_trend_endpoint(dummy=None):
    """路由层：新接口可用，旧的 AI 趋势接口已移除。"""
    from app.api import router

    code, payload = router.dispatch("GET", "/api/dashboard/trend", {"days": "30"}, {})
    assert code == 200 and payload["ok"] is True
    assert "items" in payload["data"] and "done_delta" in payload["data"]

    code, payload = router.dispatch("GET", "/api/ai/trend", {}, {})
    assert code == 404
