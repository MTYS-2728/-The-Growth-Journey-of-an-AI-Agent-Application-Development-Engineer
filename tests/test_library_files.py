"""资料库文件按需创建：新建技术栈不再凭空多出资料.md / 笔记.md。"""
from functools import lru_cache
from pathlib import Path

import pytest

from app import config
from app.api import router
from app.db import connection
from app.services import library

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    connection.close()
    monkeypatch.setattr(config, "_data_dir_cache", None)
    monkeypatch.setenv("AGENTPATH_DATA_DIR", str(tmp_path))
    # _resolved_root 带 lru_cache，跨用例必须清掉，否则会指向上一个临时库
    library._resolved_root.cache_clear()
    monkeypatch.setattr(
        library, "_resolved_root",
        lru_cache(maxsize=8)(lambda p: Path(p).resolve()),
    )
    connection.init_database()
    yield tmp_path
    connection.close()
    library._resolved_root.cache_clear()


def _new_tech(name="测试技术栈ABC"):
    domain = connection.query("SELECT code FROM domain LIMIT 1")[0]["code"]
    status, resp = router.dispatch("POST", "/api/techs", {},
                                   {"name": name, "domain": domain})
    assert status == 200, resp
    return resp["data"]["id"]


def _lib_path(tmp, rel):
    return tmp / "library" / rel


# ---------------------------------------------------------------- 启动 / 新建
def test_startup_does_not_create_template_files(isolated):
    root = isolated / "library"
    assert not list(root.rglob("资料.md")), "启动时不该给内置技术栈批量补资料"
    assert not list(root.rglob("笔记.md"))


def test_new_tech_has_no_files_and_no_dir(isolated):
    tech_id = _new_tech()
    info = library.tech_files(tech_id)
    assert info["doc_exists"] is False
    assert info["note_exists"] is False
    assert not _lib_path(isolated, info["dir"]).exists(), "连目录都不该预建"


def test_tech_docs_is_read_only(isolated):
    tech_id = _new_tech()
    status, resp = router.dispatch("GET", f"/api/library/tech/{tech_id}", {}, {})
    assert status == 200
    assert resp["data"]["doc_exists"] is False
    assert resp["data"]["note_exists"] is False
    assert not _lib_path(isolated, resp["data"]["dir"]).exists(), "查询接口不能写文件"


# ---------------------------------------------------------------- 按需新建
def test_create_doc_uses_template(isolated):
    tech_id = _new_tech()
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                                   {"name": "资料.md"})
    assert status == 200, resp
    path = _lib_path(isolated, resp["data"]["path"])
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "测试技术栈ABC · 资料" in text
    assert "## 核心概念" in text


def test_create_note_uses_template(isolated):
    tech_id = _new_tech()
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                                   {"name": "笔记.md"})
    assert status == 200, resp
    text = _lib_path(isolated, resp["data"]["path"]).read_text(encoding="utf-8")
    assert "测试技术栈ABC · 笔记" in text and "## 我的理解" in text


def test_create_custom_md_file(isolated):
    tech_id = _new_tech()
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                                   {"name": "面试真题.md"})
    assert status == 200, resp
    text = _lib_path(isolated, resp["data"]["path"]).read_text(encoding="utf-8")
    assert text == "# 面试真题\n\n", "自定义文件只给标题，不套模板"


def test_create_rejects_bad_inputs(isolated):
    tech_id = _new_tech()
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {}, {"name": ""})
    assert status == 400
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {}, {"name": "x.txt"})
    assert status == 400 and "md" in resp["error"]["message"]
    status, resp = router.dispatch("POST", "/api/library/tech/99999/new", {}, {"name": "a.md"})
    assert status == 404

    router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {}, {"name": "a.md"})
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {}, {"name": "a.md"})
    assert status == 409, "重名不能覆盖"


def test_create_stays_inside_tech_dir(isolated):
    tech_id = _new_tech()
    _, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                              {"name": "../越界.md"})
    path = _lib_path(isolated, resp["data"]["path"])
    folder = _lib_path(isolated, resp["data"]["dir"])
    assert path.parent == folder, "名字里的斜杠要被压成普通字符，不能越界"


# ---------------------------------------------------------------- 删除自由
def test_can_delete_doc_and_note(isolated):
    tech_id = _new_tech()
    info = library.tech_files(tech_id)
    for name in ("资料.md", "笔记.md"):
        _, made = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {}, {"name": name})
        status, resp = router.dispatch("POST", "/api/library/remove", {},
                                       {"path": made["data"]["path"]})
        assert status == 200, resp
        assert not _lib_path(isolated, made["data"]["path"]).exists()
    assert _lib_path(isolated, info["dir"]).is_dir(), "删文件不删目录"


def test_cannot_delete_root_file(isolated):
    (isolated / "library" / "root.md").write_text("x", encoding="utf-8")
    status, resp = router.dispatch("POST", "/api/library/remove", {}, {"path": "root.md"})
    assert status == 400


# ---------------------------------------------------------------- 注册 / 前端
def test_route_registered():
    patterns = {(m, p.pattern) for m, p, _ in router.ROUTES}
    assert ("POST", r"^/api/library/tech/(\d+)/new$") in patterns


def test_frontend_has_no_auto_create():
    js = (ROOT / "app/web/js/views/library.js").read_text(encoding="utf-8")
    assert "doc_exists" in js
    assert "data-new-file" in js and "data-custom-file" in js
    assert "补建一次再重试" not in js, "404 自动补建已移除"
    assert "不会再自动生成空文件" in js


def test_version_bumped():
    parts = config.APP_VERSION.split(".")
    assert tuple(map(int, parts)) >= (3, 6, 0)
