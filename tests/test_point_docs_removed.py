"""v3.4.4：资料与笔记只挂技术栈，知识点行不再提供重复的资料入口。

这个需求之前踩过一次：按钮虽然从知识点上撤掉了，但路由 / handler /
service / CSS / 跳转参数都还留着，属于典型孤链。这里把整条链路锁死，
防止以后被不小心加回来。
"""
from pathlib import Path

from app import config
from app.api import router

ROOT = Path(__file__).resolve().parent.parent


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


# ---------------------------------------------------------------- 前端
def test_point_row_has_no_doc_entry():
    js = _read("app/web/js/views/points.js")
    assert "doc-chip" not in js, "知识点行不应再出现资料按钮样式"
    assert "[data-doc]" not in js, "知识点资料点击处理已删除"
    assert 'data-doc=' not in js
    assert "/api/library/point/" not in js
    # 难度、编辑、状态控件都要还在
    assert 'data-diff="${point.id}"' in js
    assert 'data-edit="${point.id}"' in js


def test_tech_header_still_has_doc_entry():
    js = _read("app/web/js/views/points.js")
    assert 'data-tech-doc="${group.id}"' in js, "资料入口必须保留在技术栈头部"
    assert "◧ 资料" in js
    assert "go('library', { techId: Number(techDocBtn.dataset.techDoc) });" in js


def test_delete_point_hint_not_misleading():
    js = _read("app/web/js/views/points.js")
    assert "已删除知识点" not in js, "知识点已无独立资料，不能再提示资料会被归档"
    assert "资料与笔记挂在技术栈上，不会受影响" in js


def test_delete_tech_hint_matches_real_archive_dir():
    js = _read("app/web/js/views/techs.js")
    assert "已删除技术栈" in js
    assert "已删除知识点" not in js


def test_library_view_has_no_point_id_branch():
    js = _read("app/web/js/views/library.js")
    assert "params.pointId" not in js
    assert "/api/library/point/" not in js
    assert "params.techId" in js, "技术栈直达入口要保留"
    assert "/api/library/tech/${params.techId}" in js


def test_css_has_no_dead_doc_chip_styles():
    css = _read("app/web/css/views.css")
    assert "doc-chip" not in css
    assert ".diff-chip:hover" in css


def test_readme_data_tree_not_misleading():
    readme = _read("README.md")
    assert "已删除知识点的归档" not in readme
    assert "已删除技术栈的资料归档" in readme


# ---------------------------------------------------------------- 后端
def test_old_point_route_is_gone():
    patterns = {(method, pattern.pattern) for method, pattern, _ in router.ROUTES}
    assert not any("/api/library/point/" in p for _, p in patterns)
    assert ("GET", r"^/api/library/tech/(\d+)$") in patterns, "技术栈资料接口必须还在"


def test_dispatch_old_point_route_404():
    status, resp = router.dispatch("GET", "/api/library/point/1", {}, {})
    assert status == 404 and resp["error"]["code"] == "NOT_FOUND"


def test_handler_and_service_no_orphans():
    assert "point_docs" not in _read("app/api/handlers/library.py")
    assert "def tech_docs(" in _read("app/api/handlers/library.py")
    svc = _read("app/services/library.py")
    assert "point_files" not in svc
    assert "def tech_files(" in svc


def test_interface_doc_no_point_docs_route():
    doc = _read("docs/05-接口约定.md")
    assert "/api/library/point/" not in doc
    assert "已建资料的技术栈数" in doc


# ---------------------------------------------------------------- 版本
def test_version_bumped_to_344():
    parts = config.APP_VERSION.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)
    assert tuple(map(int, parts)) >= (3, 4, 4)
