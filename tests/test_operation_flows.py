"""新建技术栈 / 建文档 / 上传 / 重命名 / 删除 的交叉操作回归。

这些都模拟正常用户会做的操作，不覆盖「用户手改文件系统」的场景。
"""
import base64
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
    library._resolved_root.cache_clear()
    monkeypatch.setattr(library, "_resolved_root",
                        lru_cache(maxsize=8)(lambda p: Path(p).resolve()))
    connection.init_database()
    yield tmp_path
    connection.close()
    library._resolved_root.cache_clear()


def _dom():
    return connection.query("SELECT code FROM domain LIMIT 1")[0]["code"]


def _new_tech(name="操作测试栈", domain=None):
    return router.dispatch("POST", "/api/techs", {},
                           {"name": name, "domain": domain or _dom()})


def _b64(text):
    return base64.b64encode(text.encode("utf-8")).decode()


# ---------------------------------------------------------------- 新建技术栈
def test_create_tech_empty_name_rejected(isolated):
    st, resp = _new_tech("")
    assert st == 400
    assert "不能为空" in resp["error"]["message"]


def test_create_tech_non_string_name_is_400_not_500(isolated):
    st, resp = _new_tech(123)
    assert st == 400, resp
    assert resp["error"]["code"] == "BAD_INPUT"


def test_create_tech_duplicate_across_domains_rejected(isolated):
    st, _ = _new_tech("同名栈A")
    assert st == 200
    other = connection.query("SELECT code FROM domain LIMIT 1 OFFSET 1")[0]["code"]
    st, resp = _new_tech("同名栈A", other)
    assert st == 400 and "已经存在" in resp["error"]["message"]


def test_tech_name_duplicate_ignores_case(isolated):
    st, _ = _new_tech("Kubernetes")
    assert st == 200
    st, resp = _new_tech("kubernetes")
    assert st == 400 and "已经存在" in resp["error"]["message"]
    # 自己改名只改大小写要放行
    _, t = _new_tech("自定义栈Abc")
    st, _ = router.dispatch("PUT", f"/api/techs/{t['data']['id']}", {}, {"name": "自定义栈abc"})
    assert st == 200


def test_tech_name_duplicate_ignores_case(isolated):
    st, _ = _new_tech("Kubernetes")
    assert st == 200
    st, resp = _new_tech("kubernetes")
    assert st == 400 and "已经存在" in resp["error"]["message"]
    # 自己改名只改大小写要放行
    _, t = _new_tech("自定义栈Abc")
    st, _ = router.dispatch("PUT", f"/api/techs/{t['data']['id']}", {}, {"name": "自定义栈abc"})
    assert st == 200


def test_create_tech_with_slash_is_sanitized_not_nested(isolated):
    st, resp = _new_tech("a/b")
    assert st == 200
    tid = resp["data"]["id"]
    info = library.tech_files(tid)
    assert "/" in info["dir"]
    # 目录层级只能有两级：领域 / 技术栈
    parts = info["dir"].split("/")
    assert len(parts) == 2, info["dir"]


def test_create_tech_then_create_doc_works(isolated):
    st, t = _new_tech("建栈再建文档")
    tid = t["data"]["id"]
    st, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {},
                            {"name": "第一份.md"})
    assert st == 200 and f["data"]["name"] == "第一份.md"
    st, info = router.dispatch("GET", f"/api/library/tech/{tid}", {}, {})
    assert [x["name"] for x in info["data"]["files"]] == ["第一份.md"]
    st, tree = router.dispatch("GET", "/api/library/tree", {}, {})
    blob = str(tree)
    assert "第一份.md" in blob


# ---------------------------------------------------------------- 新建文档
def test_new_doc_duplicate_is_409(isolated):
    _, t = _new_tech("重复文档栈")
    tid = t["data"]["id"]
    router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "a.md"})
    st, resp = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "a.md"})
    assert st == 409 and "已经存在" in resp["error"]["message"]


def test_new_doc_empty_name_is_clean_error(isolated):
    _, t = _new_tech("空名栈")
    tid = t["data"]["id"]
    st, resp = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": ""})
    assert st == 400 and "文件名不能为空" in resp["error"]["message"]


def test_new_doc_windows_reserved_name_gets_prefix(isolated):
    _, t = _new_tech("保留名栈")
    tid = t["data"]["id"]
    st, resp = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "CON.md"})
    assert st == 200, resp
    assert resp["data"]["name"] == "_CON.md"
    assert library._root().joinpath(resp["data"]["path"]).is_file()


def test_new_doc_traversal_cannot_escape(isolated):
    _, t = _new_tech("穿越栈")
    tid = t["data"]["id"]
    st, resp = router.dispatch("POST", f"/api/library/tech/{tid}/new", {},
                               {"name": "../../evil.md"})
    assert st == 200
    target = (library._root() / resp["data"]["path"]).resolve()
    assert target.is_relative_to(library._root())
    assert "evil" in target.name


def test_new_doc_too_long_name_keeps_md(isolated):
    _, t = _new_tech("长名栈")
    tid = t["data"]["id"]
    st, resp = router.dispatch("POST", f"/api/library/tech/{tid}/new", {},
                               {"name": "超" * 90 + ".md"})
    assert st == 200 and resp["data"]["name"].endswith(".md") and len(resp["data"]["name"]) <= 48


# ---------------------------------------------------------------- 保存 / 读取
def test_save_and_read_roundtrip_unicode(isolated):
    _, t = _new_tech("读写栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "往返.md"})
    content = "# 标题\n\n`code` 与 😀 与结尾无换行"
    st, _ = router.dispatch("PUT", "/api/library/file", {}, {"path": f["data"]["path"],
                                                           "content": content})
    assert st == 200
    st, r = router.dispatch("GET", "/api/library/file", {"path": f["data"]["path"]}, {})
    assert st == 200 and r["data"]["content"] == content


def test_save_oversize_is_400(isolated):
    _, t = _new_tech("超大栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "大.md"})
    st, resp = router.dispatch("PUT", "/api/library/file", {},
                               {"path": f["data"]["path"], "content": "x" * (2 * 1024 * 1024 + 10)})
    assert st == 400 and "太大" in resp["error"]["message"]


def test_save_survives_when_file_deleted_externally(isolated):
    """编辑器打开时文件被外部删掉，再保存应重建，不丢内容。"""
    _, t = _new_tech("外部删栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "外删.md"})
    path = library._root() / f["data"]["path"]
    path.unlink()
    st, _ = router.dispatch("PUT", "/api/library/file", {},
                            {"path": f["data"]["path"], "content": "# 找回\n"})
    assert st == 200 and path.read_text(encoding="utf-8") == "# 找回\n"


# ---------------------------------------------------------------- 上传
def test_upload_creates_file_and_visible_in_tree(isolated):
    _, t = _new_tech("上传栈")
    tid = t["data"]["id"]
    info = library.tech_files(tid)
    st, r = router.dispatch("POST", "/api/library/upload", {},
                            {"dir": info["dir"], "name": "笔记.txt", "data": _b64("hello")})
    assert st == 200 and r["data"]["name"] == "笔记.txt"
    st, listing = router.dispatch("GET", f"/api/library/tech/{tid}", {}, {})
    assert [x["name"] for x in listing["data"]["files"]] == ["笔记.txt"]


def test_upload_same_name_does_not_overwrite(isolated):
    _, t = _new_tech("重名上传栈")
    tid = t["data"]["id"]
    dir_ = library.tech_files(tid)["dir"]
    r1 = router.dispatch("POST", "/api/library/upload", {},
                         {"dir": dir_, "name": "同名.txt", "data": _b64("one")})[1]["data"]
    r2 = router.dispatch("POST", "/api/library/upload", {},
                         {"dir": dir_, "name": "同名.txt", "data": _b64("two")})[1]["data"]
    assert r1["name"] == "同名.txt" and r2["name"] == "同名-2.txt"
    assert (library._root() / r1["path"]).read_text(encoding="utf-8") == "one"
    assert (library._root() / r2["path"]).read_text(encoding="utf-8") == "two"


def test_upload_then_new_md_same_name_conflicts(isolated):
    _, t = _new_tech("抢先上传栈")
    tid = t["data"]["id"]
    dir_ = library.tech_files(tid)["dir"]
    router.dispatch("POST", "/api/library/upload", {},
                    {"dir": dir_, "name": "冲突.md", "data": _b64("# x")})
    st, resp = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "冲突.md"})
    assert st == 409


def test_upload_bad_cases(isolated):
    _, t = _new_tech("坏上传栈")
    tid = t["data"]["id"]
    dir_ = library.tech_files(tid)["dir"]
    assert router.dispatch("POST", "/api/library/upload", {},
                           {"dir": dir_, "name": "x.exe", "data": _b64("x")})[0] == 400
    assert router.dispatch("POST", "/api/library/upload", {},
                           {"dir": dir_, "name": "空.txt", "data": ""})[0] == 400
    assert router.dispatch("POST", "/api/library/upload", {},
                           {"dir": dir_, "name": "坏.txt", "data": "!!!bad"})[0] == 400
    assert router.dispatch("POST", "/api/library/upload", {},
                           {"dir": "不存在/栈", "name": "a.txt", "data": _b64("x")})[0] == 400
    assert router.dispatch("POST", "/api/library/upload", {},
                           {"dir": dir_, "name": 123, "data": _b64("x")})[0] == 400


# ---------------------------------------------------------------- 重命名
def test_rename_keeps_directory_and_extension(isolated):
    _, t = _new_tech("重命名栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "旧.md"})
    st, r = router.dispatch("POST", "/api/library/rename", {},
                            {"path": f["data"]["path"], "name": "新名字"})
    assert st == 200 and r["data"]["name"] == "新名字.md"
    assert r["data"]["dir"] == f["data"]["dir"]
    st2, _ = router.dispatch("GET", "/api/library/file", {"path": f["data"]["path"]}, {})
    assert st2 == 404


def test_rename_empty_name_rejected(isolated):
    _, t = _new_tech("空重命名栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "a.md"})
    st, resp = router.dispatch("POST", "/api/library/rename", {},
                               {"path": f["data"]["path"], "name": "   "})
    assert st == 400 and "不能为空" in resp["error"]["message"]


def test_rename_to_existing_is_409(isolated):
    _, t = _new_tech("冲突重命名栈")
    tid = t["data"]["id"]
    router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "a.md"})
    _, b = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "b.md"})
    st, _ = router.dispatch("POST", "/api/library/rename", {},
                            {"path": b["data"]["path"], "name": "a.md"})
    assert st == 409


# ---------------------------------------------------------------- 技术栈改名 / 删除
def test_rename_tech_moves_dir_and_file_readable(isolated):
    _, t = _new_tech("改名前栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "文件.md"})
    router.dispatch("PUT", f"/api/techs/{tid}", {}, {"name": "改名后栈"})
    st, info = router.dispatch("GET", f"/api/library/tech/{tid}", {}, {})
    assert st == 200 and "改名后栈" in info["data"]["dir"]
    assert [x["name"] for x in info["data"]["files"]] == ["文件.md"]
    assert (library._root() / info["data"]["dir"] / "文件.md").is_file()


def test_delete_tech_archives_files_not_destroys(isolated):
    _, t = _new_tech("待删栈")
    tid = t["data"]["id"]
    router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "保留.md"})
    st, _ = router.dispatch("DELETE", f"/api/techs/{tid}", {}, {})
    assert st == 200
    archived = list(library._root().rglob("保留.md"))
    assert archived, "删除技术栈后文件应归档到 _未分类，而不是直接销毁"


def test_delete_file_then_recreate_same_name(isolated):
    _, t = _new_tech("删后重建栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "重来.md"})
    assert router.dispatch("POST", "/api/library/remove", {},
                           {"path": f["data"]["path"]})[0] == 200
    st, r = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "重来.md"})
    assert st == 200 and r["data"]["name"] == "重来.md"


def test_delete_current_dir_then_tree_ok(isolated):
    _, t = _new_tech("删目录栈")
    tid = t["data"]["id"]
    _, f = router.dispatch("POST", f"/api/library/tech/{tid}/new", {}, {"name": "x.md"})
    router.dispatch("POST", "/api/library/remove", {}, {"path": f["data"]["path"]})
    st, info = router.dispatch("GET", f"/api/library/tech/{tid}", {}, {})
    assert st == 200 and info["data"]["files"] == []
    st, tree = router.dispatch("GET", "/api/library/tree", {}, {})
    assert st == 200


# ---------------------------------------------------------------- 前端静态检查
def test_frontend_editor_extras_present():
    js = (ROOT / "app/web/js/views/library.js").read_text(encoding="utf-8")
    assert "setupEditorExtras" in js
    assert "toggleInlineCodeFix" in js and "exitCodeBlockFix" in js
    assert "addRowToUp" in js and "removeTable" in js and "alignColumn" in js
    assert "ed-ctx" in js
    assert "addCommand('wysiwyg', 'unblockCode'" in js
    assert "deferEditorExec" in js
    assert "addCommand('wysiwyg', 'unblockCode'" in js
    assert "deferEditorExec" in js


def test_frontend_drag_drop_upload_wired():
    js = (ROOT / "app/web/js/views/library.js").read_text(encoding="utf-8")
    assert "bindDrop" in js and "hasDroppedFiles" in js
    assert "dataTransfer" in js
    assert "insertIntoEditor" in js
    css = (ROOT / "app/web/css/views.css").read_text(encoding="utf-8")
    assert ".lib-main.lib-drop" in css and ".ed-ctx" in css and ".tbl-wide" in css
