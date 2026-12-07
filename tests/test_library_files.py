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
    assert info["files"] == []
    assert info["exists"] is False
    assert not _lib_path(isolated, info["dir"]).exists(), "连目录都不该预建"


def test_tech_docs_is_read_only(isolated):
    tech_id = _new_tech()
    status, resp = router.dispatch("GET", f"/api/library/tech/{tech_id}", {}, {})
    assert status == 200
    assert resp["data"]["files"] == []
    assert resp["data"]["exists"] is False
    assert not _lib_path(isolated, resp["data"]["dir"]).exists(), "查询接口不能写文件"


# ---------------------------------------------------------------- 按需新建
def test_create_doc_has_no_special_template(isolated):
    """即使文件名叫「资料.md」也只是普通文件，不再套固定模板。"""
    tech_id = _new_tech()
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                                   {"name": "资料.md"})
    assert status == 200, resp
    path = _lib_path(isolated, resp["data"]["path"])
    assert path.is_file()
    assert path.read_text(encoding="utf-8") == "# 资料\n\n"


def test_create_note_has_no_special_template(isolated):
    tech_id = _new_tech()
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                                   {"name": "笔记.md"})
    assert status == 200, resp
    text = _lib_path(isolated, resp["data"]["path"]).read_text(encoding="utf-8")
    assert text == "# 笔记\n\n"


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


def test_frontend_has_no_doc_note_dichotomy():
    js = (ROOT / "app/web/js/views/library.js").read_text(encoding="utf-8")
    assert "data-custom-file" in js
    assert "data-new-file=\"资料.md\"" not in js, "不该再有「新建资料」快捷入口"
    assert "data-new-file=\"笔记.md\"" not in js
    assert "info.data.files" in js, "以实际文件列表为准"
    assert "补建一次再重试" not in js, "404 自动补建已移除"
    assert "这个技术栈还没有资料" in js


def test_frontend_tab_focus_fix():
    js = (ROOT / "app/web/js/views/library.js").read_text(encoding="utf-8")
    assert "e.key === 'Tab'" in js
    assert "editable.focus()" in js, "Tab 要把焦点拉回编辑区"
    assert "btn.tabIndex = -1" in js, "工具栏按钮不进 Tab 序列"


def test_prompts_merged_and_private():
    # 这两条在任何环境都必须成立
    gi = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "docs/prompts/" in gi, "提示词目录必须排除在 Git 之外"

    root = ROOT / "docs/prompts"
    merged = root / "提示词合辑.md"
    if not merged.is_file():
        pytest.skip("提示词不进 Git，CI / 全新克隆里没有这个文件属正常")
    assert len(list(root.glob("*.md"))) == 1, "提示词只留一个合辑文件"
    text = merged.read_text(encoding="utf-8")
    for secret in ("2535187322@qq.com", "胡宇阳", "mo_hyy", "120.26.183.6"):
        assert secret not in text, f"合辑里仍有 {secret}"


def test_sync_copies_merged_prompts_only():
    """启动同步要把合辑带进软件说明，且不能复活旧的分散文件。"""
    conn = (ROOT / "app/db/connection.py").read_text(encoding="utf-8")
    assert 'merged = src / "prompts" / "提示词合辑.md"' in conn
    assert "shutil.copy2(merged" in conn
    spec = (ROOT / "build/agentpath.spec").read_text(encoding="utf-8")
    assert '"docs/prompts"' in spec, "合辑要打进 exe 才能同步"


def test_purge_removes_only_untouched_templates(isolated):
    root = isolated / "library"
    d = root / "领域A" / "栈A"
    d.mkdir(parents=True)
    template = "# 栈A · 资料\n\n> 领域A\n\n## 核心概念\n\n- \n"
    (d / "资料.md").write_text(template, encoding="utf-8")
    (d / "笔记.md").write_text("# 栈A · 笔记\n\n## 我的理解\n\n", encoding="utf-8")
    (d / "VUE3实战手册.md").write_text("# 手册\n\n", encoding="utf-8")
    real = d / "面试真题.md"
    real.write_text("# 面试真题\n\n这题我答错了，要复习。\n", encoding="utf-8")
    # 有内容的「资料.md」也要保留
    filled = root / "领域A" / "栈B"
    filled.mkdir(parents=True)
    (filled / "资料.md").write_text("# 栈B · 资料\n\n## 核心概念\n\nLSTM 门控结构。\n",
                                    encoding="utf-8")

    removed = library.purge_empty_templates()
    assert removed == 2, removed
    assert not (d / "资料.md").exists()
    assert not (d / "笔记.md").exists()
    assert (d / "VUE3实战手册.md").exists()
    assert real.exists()
    assert (filled / "资料.md").exists()


def test_startup_purges_templates(isolated):
    root = isolated / "library"
    d = root / "领域A" / "栈A"
    d.mkdir(parents=True)
    (d / "笔记.md").write_text("# 栈A · 笔记\n\n## 待解决\n\n", encoding="utf-8")
    connection.close()
    # 再次 init 会跑 ensure_all，应自动清掉
    connection.init_database()
    assert not (d / "笔记.md").exists()


def test_purge_route_registered():
    patterns = {(m, p.pattern) for m, p, _ in router.ROUTES}
    assert ("POST", r"^/api/library/purge-templates$") in patterns


def test_rename_file(isolated):
    tech_id = _new_tech()
    _, made = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                              {"name": "旧名.md"})
    old = made["data"]["path"]
    status, resp = router.dispatch("POST", "/api/library/rename", {},
                                   {"path": old, "name": "VUE3实战手册"})
    assert status == 200, resp
    assert resp["data"]["name"] == "VUE3实战手册.md", "没写后缀要沿用原 .md"
    assert resp["data"]["path"].endswith("VUE3实战手册.md")
    assert _lib_path(isolated, resp["data"]["path"]).is_file()
    assert not _lib_path(isolated, old).exists()


def test_rename_rejects_conflict_and_missing(isolated):
    tech_id = _new_tech()
    router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {}, {"name": "a.md"})
    _, b = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {}, {"name": "b.md"})
    status, resp = router.dispatch("POST", "/api/library/rename", {},
                                   {"path": b["data"]["path"], "name": "a.md"})
    assert status == 409
    status, _ = router.dispatch("POST", "/api/library/rename", {},
                                {"path": "不存在/x.md", "name": "y.md"})
    assert status == 404


def test_rename_route_registered():
    patterns = {(m, p.pattern) for m, p, _ in router.ROUTES}
    assert ("POST", r"^/api/library/rename$") in patterns


def test_main_buttons_bound_outside_tree():
    """空态按钮在 #lib-main，事件不能只绑在 #lib-tree 上。"""
    js = (ROOT / "app/web/js/views/library.js").read_text(encoding="utf-8")
    assert "bindMainActions(root, main)" in js
    assert "main.onclick" in js
    assert "data-upload-here" in js and "data-custom-file" in js
    assert "data-rename" in js and "data-del-file" in js and "data-new-md" in js


def test_long_name_keeps_md_suffix(isolated):
    """名字超过 48 字时不能把 .md 截掉，否则会误报「只能新建 .md 文件」。"""
    tech_id = _new_tech()
    long_name = "很长的技术栈手册名称" * 8 + ".md"
    status, resp = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                                   {"name": long_name})
    assert status == 200, resp
    assert resp["data"]["name"].endswith(".md")
    assert len(resp["data"]["name"]) <= 48


def test_delete_current_file_keeps_empty_state(isolated):
    """删掉当前打开的文件后，空态要能继续新建/上传（前端保持 emptyTechId）。"""
    js = (ROOT / "app/web/js/views/library.js").read_text(encoding="utf-8")
    assert "const techId = current.emptyTechId || current.techId" in js
    assert "emptyTechId: techId" in js


def test_save_is_atomic(isolated):
    tech_id = _new_tech()
    _, made = router.dispatch("POST", f"/api/library/tech/{tech_id}/new", {},
                              {"name": "原子写.md"})
    path = _lib_path(isolated, made["data"]["path"])
    router.dispatch("PUT", "/api/library/file", {},
                    {"path": made["data"]["path"], "content": "# 新内容\n\n正文"})
    assert path.read_text(encoding="utf-8") == "# 新内容\n\n正文"
    leftover = list(path.parent.glob(".*.tmp"))
    assert not leftover, f"临时文件没清干净: {leftover}"


def test_version_bumped():
    parts = config.APP_VERSION.split(".")
    assert tuple(map(int, parts)) >= (3, 6, 5)
