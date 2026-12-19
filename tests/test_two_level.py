"""v4.0 两级架构：知识点层级与页面彻底移除；技术栈排序 / 状态 / 删除。"""
from functools import lru_cache
from pathlib import Path

import pytest

from app import config
from app.api import router
from app.db import connection

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    connection.close()
    monkeypatch.setattr(config, "_data_dir_cache", None)
    monkeypatch.setenv("AGENTPATH_DATA_DIR", str(tmp_path))
    connection.init_database()
    yield tmp_path
    connection.close()


# ---------------------------------------------------------------- 已移除的旧层
def test_points_routes_are_gone():
    patterns = {(m, p.pattern) for m, p, _ in router.ROUTES}
    assert not any("/api/points" in p for _, p in patterns)


def test_points_view_and_nav_removed():
    assert not (ROOT / "app/web/js/views/points.js").exists()
    assert "data-view=\"points\"" not in _read("app/web/index.html")
    app = _read("app/web/js/app.js")
    assert "pointsView" not in app and "points:" not in app
    ai = _read("app/web/js/views/ai.js")
    assert "key: 'point'" not in ai
    assert "api/points" not in ai


def test_dashboard_has_no_point_logic():
    js = _read("app/web/js/views/dashboard.js")
    assert "next_point" not in js
    assert "next_tech" in js
    assert "知识点" not in js


def test_backend_point_modules_removed():
    assert not (ROOT / "app/api/handlers/point.py").exists()
    assert not (ROOT / "app/repositories/point_repo.py").exists()
    svc = _read("app/services/ai.py")
    assert "point_repo" not in svc
    assert '"point"' not in svc


# ---------------------------------------------------------------- 技术栈状态 / 排序
def test_new_columns_exist(isolated):
    cols = {r["name"] for r in connection.query("PRAGMA table_info(tech)")}
    for c in ("status", "importance", "difficulty", "updated_at"):
        assert c in cols, c


def test_tech_status_and_weights(isolated):
    tech = connection.query("SELECT id FROM tech ORDER BY sort_order LIMIT 1")[0]
    tid = tech["id"]
    st, _ = router.dispatch("POST", f"/api/techs/{tid}/status", {}, {"status": 2})
    assert st == 200
    st, _ = router.dispatch("PUT", f"/api/techs/{tid}", {}, {"importance": 3, "difficulty": 5})
    assert st == 200
    st, resp = router.dispatch("GET", "/api/dashboard", {}, {})
    item = next(t for t in resp["data"]["techs"] if t["id"] == tid)
    assert item["status"] == 2 and item["importance"] == 3 and item["difficulty"] == 5
    # 非法值被拒绝
    assert router.dispatch("POST", f"/api/techs/{tid}/status", {}, {"status": 7})[0] == 400
    assert router.dispatch("PUT", f"/api/techs/{tid}", {}, {"difficulty": 9})[0] == 400


def test_tech_importance_affects_score(isolated):
    rows = connection.query("SELECT id FROM tech ORDER BY sort_order LIMIT 2")
    a, b = rows[0]["id"], rows[1]["id"]
    connection.execute("UPDATE tech SET status = 0, importance = 2, difficulty = 3")
    connection.execute("UPDATE tech SET status = 2, importance = 3, difficulty = 5 WHERE id = ?", (a,))
    connection.execute("UPDATE tech SET status = 0, importance = 1, difficulty = 1 WHERE id = ?", (b,))
    st, resp = router.dispatch("GET", "/api/dashboard", {}, {})
    # 高分的那项权重更大 → 整体分高于简单平均
    assert resp["data"]["overall"] > 100 / len(connection.query("SELECT id FROM tech"))


def test_reorder_techs_within_domain(isolated):
    _, groups = router.dispatch("GET", "/api/techs", {}, {})
    group = next(g for g in groups["data"]["groups"] if len(g["items"]) >= 2)
    before = [t["id"] for t in group["items"]]
    swapped = before[:]
    swapped[0], swapped[1] = swapped[1], swapped[0]
    ordered = []
    for g in groups["data"]["groups"]:
        ordered.extend(swapped if g["key"] == group["key"] else [t["id"] for t in g["items"]])
    st, _ = router.dispatch("POST", "/api/techs/reorder", {}, {"ids": ordered})
    assert st == 200
    _, groups2 = router.dispatch("GET", "/api/techs", {}, {})
    g2 = next(g for g in groups2["data"]["groups"] if g["key"] == group["key"])
    assert [t["id"] for t in g2["items"]][:2] == swapped[:2]
    # 其他领域顺序不受影响
    other_before = [g["key"] for g in groups["data"]["groups"] if g["key"] != group["key"]]
    other_after = [g["key"] for g in groups2["data"]["groups"] if g["key"] != group["key"]]
    assert other_before == other_after


def test_reorder_domains(isolated):
    _, groups = router.dispatch("GET", "/api/techs", {}, {})
    codes = [g["key"] for g in groups["data"]["groups"]]
    rev = list(reversed(codes))
    st, _ = router.dispatch("POST", "/api/domains/reorder", {}, {"codes": rev})
    assert st == 200
    _, groups2 = router.dispatch("GET", "/api/techs", {}, {})
    assert [g["key"] for g in groups2["data"]["groups"]] == rev


def test_reorder_validation(isolated):
    assert router.dispatch("POST", "/api/techs/reorder", {}, {"ids": []})[0] == 400
    assert router.dispatch("POST", "/api/techs/reorder", {}, {"ids": [999999]})[0] == 400
    assert router.dispatch("POST", "/api/domains/reorder", {}, {"codes": ["nope"]})[0] == 400


def test_delete_builtin_tech_allowed(isolated):
    builtin = connection.query("SELECT id, source FROM tech WHERE source != 'custom' LIMIT 1")[0]
    st, _ = router.dispatch("DELETE", f"/api/techs/{builtin['id']}", {}, {})
    assert st == 200
    assert connection.query("SELECT id FROM tech WHERE id = ?", (builtin["id"],)) == []


def test_deleting_all_techs_does_not_reseed(isolated):
    connection.execute("DELETE FROM tech")
    connection.close()
    connection.init_database()
    assert connection.query("SELECT COUNT(*) AS c FROM tech")[0]["c"] == 0


# ---------------------------------------------------------------- 前端结构
def test_techs_page_has_status_and_order_controls():
    js = _read("app/web/js/views/techs.js")
    assert "data-status" in js and "data-move-tech" in js and "data-move-domain" in js
    assert "全掌握" not in js
    assert "看知识点" not in js
    assert "data-open" in js


def test_ai_page_has_no_point_and_calibrate_is_tech_only():
    js = _read("app/web/js/views/ai.js")
    assert "ai-kind" not in js
    assert "ai-kpoint" not in js
    assert "ai-point" not in js
    assert "知识点" not in js


def test_kb_tree_has_hierarchy():
    js = _read("app/web/js/views/ai.js")
    assert "KB_LEVELS" in js and "kb-group" in js and "kb-group-head" in js
    css = _read("app/web/css/views.css")
    assert ".kb-group" in css and ".kb-group-head" in css
    assert ".lib-node.point + .lib-children" in css, "资料库树要有从属缩进 / 引导线"


def test_projects_highlights_edit_outside_dialog():
    js = _read("app/web/js/views/projects.js")
    assert 'id="pd-highlights"' in js
    edit_block = js[js.index("async function editProject"):js.index("async function openDocs")]
    assert "highlights" not in edit_block, "亮点必须在右侧直接编辑，不再塞进弹窗"
    assert "type: 'textarea'" in edit_block


# ---------------------------------------------------------------- 打开提示兜底
def test_open_busy_overlay_never_sticks_forever():
    js = _read("app/web/js/views/library.js")
    assert "busyWatchdog" in js
    assert "30000" in js, "30 秒看门狗强制清掉转圈提示"
    assert "mountEditor(root, host);" in js
    assert "data-retry-open" in js, "排版失败要给可见错误与重试按钮"
    assert "} catch (err) {" in js[js.index("async function openFile"):js.index("async function refreshAttachments")]
    css = _read("app/web/css/views.css")
    assert ".lib-open-error" in css


# ---------------------------------------------------------------- 打开提示兜底
def test_open_busy_overlay_never_sticks_forever():
    js = _read("app/web/js/views/library.js")
    assert "busyWatchdog" in js
    assert "30000" in js, "30 秒看门狗强制清掉转圈提示"
    assert "mountEditor(root, host);" in js
    assert "data-retry-open" in js, "排版失败要给可见错误与重试按钮"
    assert "} catch (err) {" in js[js.index("async function openFile"):js.index("async function refreshAttachments")]
    css = _read("app/web/css/views.css")
    assert ".lib-open-error" in css


def test_editor_sanitizes_crashing_html():
    js = _read("app/web/js/views/library.js")
    assert "sanitizeEditorMarkdown" in js
    assert "style\\s*=" in js or "style" in js[js.index("function sanitizeEditorMarkdown"):js.index("function mountEditor")]
    assert "valueOverride" in js
    assert "host.dataset.retried" in js, "排版失败要自动降级重试一次"
    assert "showOpenError" in js
