"""首页「个人待办」：增删改查、字数与条数边界、前端卡片位置。

这张卡片是用户要的「几十个字的小标签」，所以边界比功能更重要：
不能空、不能超长、不能无限堆。
"""
from pathlib import Path

import pytest

from app import config
from app.api import router
from app.db import connection
from app.repositories import todo_repo

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    connection.close()
    monkeypatch.setattr(config, "_data_dir_cache", None)
    monkeypatch.setenv("AGENTPATH_DATA_DIR", str(tmp_path))
    connection.init_database()
    yield tmp_path
    connection.close()


def _create(text: str) -> int:
    status, resp = router.dispatch("POST", "/api/todos", {}, {"text": text})
    assert status == 200, resp
    return resp["data"]["id"]


# ---------------------------------------------------------------- 数据层
def test_migration_applied(isolated):
    assert todo_repo.list_all() == []
    assert todo_repo.count() == 0


def test_create_and_list_order(isolated):
    a = _create("背 20 个单词")
    b = _create("复习 TCP 三次握手")
    status, resp = router.dispatch("GET", "/api/todos", {}, {})
    assert status == 200
    items = resp["data"]["items"]
    assert [i["id"] for i in items] == [a, b]
    assert all(i["done"] is False for i in items)
    assert resp["data"]["max_len"] == 60
    assert resp["data"]["max_items"] == 30


def test_create_trims_and_rejects_empty(isolated):
    todo_id = _create("  写周报  ")
    assert todo_repo.get(todo_id)["text"] == "写周报"
    status, resp = router.dispatch("POST", "/api/todos", {}, {"text": "   "})
    assert status == 400 and resp["error"]["code"] == "BAD_REQUEST"


def test_text_too_long_rejected(isolated):
    status, resp = router.dispatch("POST", "/api/todos", {}, {"text": "字" * 61})
    assert status == 400 and "60" in resp["error"]["message"]
    # 正好 60 字要能存
    assert _create("字" * 60)


def test_max_items_rejected(isolated):
    for i in range(todo_repo.MAX_ITEMS):
        _create(f"待办 {i}")
    status, resp = router.dispatch("POST", "/api/todos", {}, {"text": "第 31 条"})
    assert status == 400 and "30" in resp["error"]["message"]
    assert todo_repo.count() == todo_repo.MAX_ITEMS


def test_patch_done_moves_to_bottom(isolated):
    a = _create("先做这个")
    b = _create("后做这个")
    status, resp = router.dispatch("PATCH", f"/api/todos/{a}", {}, {"done": True})
    assert status == 200 and resp["data"]["item"]["done"] is True
    _, listed = router.dispatch("GET", "/api/todos", {}, {})
    assert [i["id"] for i in listed["data"]["items"]] == [b, a], "已完成要沉到底部"
    assert listed["data"]["done"] == 1


def test_patch_text(isolated):
    todo_id = _create("旧文案")
    status, resp = router.dispatch("PATCH", f"/api/todos/{todo_id}", {}, {"text": "新文案"})
    assert status == 200 and resp["data"]["item"]["text"] == "新文案"


def test_patch_rejects_empty_text(isolated):
    todo_id = _create("有效内容")
    status, resp = router.dispatch("PATCH", f"/api/todos/{todo_id}", {}, {"text": " "})
    assert status == 400
    assert todo_repo.get(todo_id)["text"] == "有效内容"


def test_done_accepts_json_variants(isolated):
    todo_id = _create("勾选测试")
    for raw, expect in ((1, True), ("1", True), ("true", True), (0, False), (False, False)):
        _, resp = router.dispatch("PATCH", f"/api/todos/{todo_id}", {}, {"done": raw})
        assert resp["data"]["item"]["done"] is expect
    # 列表 / 对象这类脏值一律当没勾，不抛 500
    _, resp = router.dispatch("PATCH", f"/api/todos/{todo_id}", {}, {"done": []})
    assert resp["data"]["item"]["done"] is False


def test_delete(isolated):
    todo_id = _create("删掉我")
    status, resp = router.dispatch("DELETE", f"/api/todos/{todo_id}", {}, {})
    assert status == 200 and resp["data"]["id"] == todo_id
    assert todo_repo.count() == 0


def test_missing_todo_404(isolated):
    for method in ("PATCH", "DELETE"):
        status, resp = router.dispatch(method, "/api/todos/999999", {}, {"done": True})
        assert status == 404 and resp["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------- 接口注册
def test_routes_registered():
    patterns = {(m, p.pattern) for m, p, _ in router.ROUTES}
    assert ("GET", r"^/api/todos$") in patterns
    assert ("POST", r"^/api/todos$") in patterns
    assert ("PATCH", r"^/api/todos/(\d+)$") in patterns
    assert ("DELETE", r"^/api/todos/(\d+)$") in patterns


def test_todo_does_not_touch_score_history(isolated):
    """待办不参与算分，写操作不该顺手动整体分快照。"""
    before = connection.query("SELECT COUNT(*) AS n FROM score_history")[0]["n"]
    _create("不参与算分的待办")
    after = connection.query("SELECT COUNT(*) AS n FROM score_history")[0]["n"]
    assert after == before


# ---------------------------------------------------------------- 前端回归
def test_todo_card_sits_below_focus_card():
    js = (ROOT / "app/web/js/views/dashboard.js").read_text(encoding="utf-8")
    assert js.index("${focusCard(d)}") < js.index("${todoCard()}"), \
        "个人待办必须在「下一步学什么」下方"
    assert "bindTodo(root)" in js
    assert "data-todo-add" in js
    assert "/api/todos" in js
    assert "toast" in js.split("from '../utils.js'")[0], "要带上 toast 才能提示错误"


def test_todo_card_limits_match_backend():
    js = (ROOT / "app/web/js/views/dashboard.js").read_text(encoding="utf-8")
    assert "const TODO_MAX = 60" in js, "前端 maxlength 要和后端 MAX_LEN 对齐"
    assert todo_repo.MAX_LEN == 60


def test_css_has_todo_styles():
    css = (ROOT / "app/web/css/views.css").read_text(encoding="utf-8")
    for rule in (".todo-input", ".todo-check", ".todo-text",
                 ".todo-item.done", ".todo-del", ".todo-empty"):
        assert rule in css, f"缺少样式 {rule}"


def test_version_bumped():
    parts = config.APP_VERSION.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)
    assert tuple(map(int, parts)) >= (3, 5, 0)
