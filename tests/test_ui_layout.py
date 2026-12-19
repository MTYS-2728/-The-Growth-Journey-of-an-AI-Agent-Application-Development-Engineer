"""界面结构回归：项目页左列表+右详情、多选按领域分组。"""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_project_page_is_split_layout():
    js = _read("app/web/js/views/projects.js")
    assert 'id="proj-side"' in js and 'id="proj-detail"' in js
    assert "proj-split" in js
    assert "projectCard" not in js, "旧的卡片堆叠已移除"
    assert "function projectRow" in js and "function projectDetail" in js
    # 亮点直接在详情里编辑（v4.0 起不再只读展示）
    assert 'id="pd-highlights"' in js
    assert "pd-editor" in js


def test_project_detail_shows_all_fields():
    js = _read("app/web/js/views/projects.js")
    for key in ("p.intro", "p.role", "p.doc", "p.updated_at", "p.link", "p.techs"):
        assert key in js, f"详情缺 {key}"
    assert "data-act=\"docs\"" in js and "data-act=\"ai\"" in js


def test_project_selection_kept():
    js = _read("app/web/js/views/projects.js")
    assert "let selectedPid" in js
    assert "selectedPid = pid" in js, "点左栏要切换选中"
    assert "if (!projects.some((p) => p.id === selectedPid)) selectedPid = projects[0].id" in js


def test_multi_field_grouped_and_searchable():
    js = _read("app/web/js/ui.js")
    assert "chk-group" in js and "chk-group-title" in js
    assert "data-search" in js and "data-picked" in js
    assert "data-count" in js
    assert "data-unpick" in js, "已选标签要能点掉"
    # 仍然能被 collect 读到
    assert 'el.dataset.multi' in js and "input:checked" in js


def test_multi_css_prevents_row_stretch():
    css = _read("app/web/css/views.css")
    assert ".chk-group-body" in css and "grid-template-columns: 1fr 1fr" in css
    assert "text-overflow: ellipsis" in css
    assert ".proj-split" in css and "260px" in css
    assert "@media (max-width: 1080px)" in css


def test_old_card_css_not_required():
    css = _read("app/web/css/views.css")
    assert ".pd-rich" in css and "white-space: pre-wrap" in css
