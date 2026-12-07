"""鲁棒性修复的回归：迁移自愈、AI 降级、重置快照、HTTP 兜底、来源校验。"""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

from app import config
from app.api import router
from app.db import connection
from app.services import ai, backup, library

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    connection.close()
    monkeypatch.setattr(config, "_data_dir_cache", None)
    monkeypatch.setenv("AGENTPATH_DATA_DIR", str(tmp_path))
    library._resolved_root.cache_clear()
    from functools import lru_cache
    monkeypatch.setattr(library, "_resolved_root",
                        lru_cache(maxsize=8)(lambda p: Path(p).resolve()))
    connection.init_database()
    yield tmp_path
    connection.close()


# ---------------------------------------------------------------- 迁移自愈
def test_migration_survives_partial_apply(isolated, monkeypatch):
    """模拟「ALTER 已生效但版本没记」：下次启动补记版本，不再抛 duplicate column。"""
    conn = connection.get_conn()
    conn.execute("CREATE TABLE partial_t(a TEXT)")
    conn.execute("ALTER TABLE partial_t ADD COLUMN b TEXT")
    conn.commit()
    # 造一个会重跑同一句 ALTER 的迁移
    migration = connection._MIGRATION_DIR / "999_partial.sql"
    try:
        migration.write_text(
            "ALTER TABLE partial_t ADD COLUMN b TEXT;\n", encoding="utf-8")
        applied = connection.migrate()
        assert any("999_partial" in a for a in applied), applied
        done = {r["version"] for r in conn.execute("SELECT version FROM schema_migrations")}
        assert "999_partial" in done
    finally:
        migration.unlink(missing_ok=True)


def test_migration_takes_snapshot_before_running(isolated):
    """迁移前要留 pre-migrate 快照，坏了好回滚。"""
    conn = connection.get_conn()
    conn.execute("CREATE TABLE t2(a TEXT)")
    conn.commit()
    migration = connection._MIGRATION_DIR / "998_ok.sql"
    try:
        migration.write_text("ALTER TABLE t2 ADD COLUMN c TEXT;\n", encoding="utf-8")
        connection.migrate()
        snaps = list(config.backup_dir().glob("pre-migrate-*.db"))
        assert snaps, "迁移前应生成快照"
    finally:
        migration.unlink(missing_ok=True)


def test_pre_migrate_snapshot_not_counted_as_user_backup(isolated):
    """迁移快照不算用户备份份数，否则会把正常备份挤掉。"""
    before = backup.backup_info()["count"]
    fake = config.backup_dir() / "pre-migrate-20260101-000000.db"
    fake.write_bytes(b"x" * 10)
    assert backup.backup_info()["count"] == before
    fake.unlink(missing_ok=True)


# ---------------------------------------------------------------- AI 降级
def test_ai_html_200_degrades(monkeypatch):
    class Resp:
        def read(self):
            return b"<html>bad gateway</html>"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    monkeypatch.setattr(ai.urllib.request, "urlopen", lambda *a, **k: Resp())
    with pytest.raises(ai.AIError) as exc:
        ai._post({"model": "x", "messages": []})
    assert exc.value.code == "BAD_RESPONSE"
    assert exc.value.code in ai.DEGRADABLE


def test_ai_disconnect_degrades(monkeypatch):
    import http.client

    def boom(*a, **k):
        raise http.client.RemoteDisconnected("remote closed")

    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    monkeypatch.setattr(ai.urllib.request, "urlopen", boom)
    with pytest.raises(ai.AIError) as exc:
        ai._post({"model": "x", "messages": []})
    assert exc.value.code in ai.DEGRADABLE


# ---------------------------------------------------------------- 重置快照
def test_factory_reset_takes_snapshot(isolated):
    before = backup.backup_info()["count"]
    result = backup.reset("factory")
    assert result["snapshot"], "恢复出厂必须先留快照"
    assert backup.backup_info()["count"] == before + 1


def test_factory_reset_fails_if_snapshot_fails(isolated, monkeypatch):
    def fail():
        raise OSError("磁盘满")

    monkeypatch.setattr(backup, "backup", fail)
    with pytest.raises(OSError):
        backup.reset("factory")
    # 失败即取消，数据还在
    assert connection.query("SELECT COUNT(*) AS c FROM point")[0]["c"] > 0


# ---------------------------------------------------------------- 输入校验 / 越界
def test_kb_rejects_traversal(isolated):
    for bad in ("..", "../x.md", "a/b.md", "CON.md"):
        with pytest.raises(ai.AIError):
            ai.kb_read(bad)


def test_project_path_helpers_reject_traversal(isolated):
    from app.services import project as project_service
    for bad in ("..", "../x.md", ".", ""):
        with pytest.raises(ValueError):
            project_service._resolve_in(1, bad)


def test_router_maps_type_errors_to_400(isolated):
    """类型不对属于请求问题，返回 400 且不回传 Python 异常文本。"""
    status, resp = router.dispatch("POST", "/api/hobbies", {},
                                   {"name": "x", "years": "abc"})
    assert status == 400
    assert resp["error"]["code"] == "BAD_INPUT"
    assert "ValueError" not in resp["error"]["message"]


# ---------------------------------------------------------------- 简历照片
def test_replace_photo_removes_old_format(isolated):
    folder = config.resume_dir()
    (folder / "photo.png").write_bytes(b"\x89PNG")
    import base64
    from app.api.handlers import resume as resume_handler
    from app.api.context import Ctx
    ctx = Ctx((), {}, {"content": base64.b64encode(b"\xff\xd8\xff").decode(), "ext": "jpg"})
    resume_handler.upload_photo(ctx)
    assert not (folder / "photo.png").exists(), "旧格式照片必须清掉"
    assert (folder / "photo.jpg").is_file()


# ---------------------------------------------------------------- 项目归档
def test_delete_project_archives_dir(isolated):
    from app.services import project as project_service
    pid = 9001
    project_service.folder(pid)
    (project_service.folder(pid) / "说明.md").write_text("x", encoding="utf-8")
    target = project_service.archive(pid)
    assert target and Path(target).is_dir()
    assert not (config.projects_dir() / f"p{pid}").exists()


# ---------------------------------------------------------------- 说明文档不被还原
def test_sync_docs_skips_same_version(isolated):
    dst = config.docs_dir()
    doc = dst / "01-需求说明.md"
    doc.write_text("# 我改过的内容\n", encoding="utf-8")
    connection._sync_docs()          # 同版本再跑一次
    assert doc.read_text(encoding="utf-8") == "# 我改过的内容\n"


# ---------------------------------------------------------------- 前端 / CI
def test_frontend_sends_json_for_writes():
    js = (ROOT / "app/web/js/api.js").read_text(encoding="utf-8")
    assert "method !== 'GET'" in js or 'method !== "GET"' in js
    assert "application/json" in js


def test_markdown_link_whitelist():
    js = (ROOT / "app/web/js/md.js").read_text(encoding="utf-8")
    assert "javascript:" not in js or "safe" in js
    assert "/^(https?:|mailto:|#|\\/|\\.{0,2}\\/)/" in js


def test_ci_runs_pytest_before_packaging():
    wf = (ROOT / ".github/workflows/build-exe.yml").read_text(encoding="utf-8")
    assert "pytest" in wf
    idx_test = wf.index("python -m pytest")
    idx_build = wf.index("python scripts/build_exe.py")
    assert idx_test < idx_build, "测试必须在打包之前"


def test_version_at_least_366():
    assert tuple(map(int, config.APP_VERSION.split("."))) >= (3, 6, 6)


def test_version_at_least_366():
    assert tuple(map(int, config.APP_VERSION.split("."))) >= (3, 6, 6)
