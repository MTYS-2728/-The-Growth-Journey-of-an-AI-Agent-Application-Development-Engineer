"""项目资料：打开文件夹 / 打开文件的路径必须锁死在本项目目录内。

同时锁住「编辑项目说明时资料弹窗必须先关掉」这个交互回归。
"""
from pathlib import Path
from types import SimpleNamespace

import pytest

from app import config
from app.api import router
from app.db import connection
from app.repositories import project_repo
from app.services import project as project_service

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    """独立临时库 + 独立项目目录 + 拦住系统程序调用（不真的弹资源管理器）。"""
    connection.close()
    monkeypatch.setattr(config, "_data_dir_cache", None)
    monkeypatch.setenv("AGENTPATH_DATA_DIR", str(tmp_path))
    connection.init_database()
    calls = []
    monkeypatch.setattr(
        project_service, "_launch",
        lambda path, *, directory=False: calls.append((Path(path), directory)),
    )
    yield tmp_path, calls
    connection.close()


def _new_project() -> int:
    return project_repo.create(name="测试项目", intro="", role="", tech_ids="",
                               status=1, link="", highlights="")


# ---------------------------------------------------------------- 服务层
def test_reveal_folder_creates_dir_and_launches(isolated):
    tmp, calls = isolated
    pid = _new_project()
    res = project_service.reveal_folder(pid)
    folder = tmp / "projects" / f"p{pid}"
    assert folder.is_dir(), "打开文件夹时目录不存在，应自动建好"
    assert Path(res["path"]).resolve() == folder.resolve()
    assert len(calls) == 1
    assert calls[0][0].resolve() == folder.resolve()
    assert calls[0][1] is True, "目录要用文件管理器打开，而不是当文件打开"


def test_open_file_only_inside_project(isolated):
    tmp, calls = isolated
    pid = _new_project()
    project_service.ensure(pid, "测试项目")
    doc = tmp / "projects" / f"p{pid}" / "项目说明.md"
    assert doc.is_file()

    res = project_service.open_file(pid, "项目说明.md")
    assert res["name"] == "项目说明.md"
    assert Path(res["path"]).resolve() == doc.resolve()
    assert calls == [(doc.resolve(), False)]


def test_open_file_rejects_traversal(isolated):
    tmp, calls = isolated
    pid = _new_project()
    with pytest.raises(ValueError, match="路径不合法"):
        project_service.open_file(pid, "..")
    with pytest.raises(FileNotFoundError):
        project_service.open_file(pid, "不存在.md")
    (tmp / "projects" / f"p{pid}" / "子目录").mkdir(parents=True)
    with pytest.raises(FileNotFoundError, match="文件不存在"):
        project_service.open_file(pid, "子目录")
    assert calls == [], "非法路径绝不能触发系统打开"


def test_open_file_cannot_reach_other_project(isolated):
    tmp, calls = isolated
    p1, p2 = _new_project(), _new_project()
    other = tmp / "projects" / f"p{p2}"
    other.mkdir(parents=True, exist_ok=True)
    (other / "secret.md").write_text("机密", encoding="utf-8")
    # _safe_name 先取 basename，跨目录写法会被压成普通文件名，不会读到别的项目
    with pytest.raises(FileNotFoundError):
        project_service.open_file(p1, f"../p{p2}/secret.md")
    assert calls == []


def test_launch_dispatch_windows(monkeypatch):
    calls = []
    monkeypatch.setattr(project_service, "os", SimpleNamespace(
        name="nt", startfile=lambda p: calls.append(("startfile", p))))
    monkeypatch.setattr(project_service, "subprocess", SimpleNamespace(
        Popen=lambda argv: calls.append(("popen", argv[0], argv[1]))))
    folder, doc = Path("C:/data/projects/p1"), Path("C:/data/projects/p1/项目说明.md")
    project_service._launch(folder, directory=True)
    project_service._launch(doc)
    assert calls == [("popen", "explorer", str(folder)), ("startfile", str(doc))]


def test_launch_dispatch_linux(monkeypatch):
    calls = []
    monkeypatch.setattr(project_service, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(project_service, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(project_service, "subprocess", SimpleNamespace(
        Popen=lambda argv: calls.append(argv)))
    target = Path("/tmp/p1")
    project_service._launch(target, directory=True)
    assert calls == [["xdg-open", str(target)]]


# ---------------------------------------------------------------- 接口层
def test_routes_registered():
    patterns = {(method, pattern.pattern) for method, pattern, _ in router.ROUTES}
    assert ("POST", r"^/api/projects/(\d+)/reveal$") in patterns
    assert ("POST", r"^/api/projects/(\d+)/open$") in patterns


def test_dispatch_reveal_missing_project(isolated):
    status, resp = router.dispatch("POST", "/api/projects/99999/reveal", {}, {})
    assert status == 404 and resp["error"]["code"] == "NOT_FOUND"


def test_dispatch_open_success(isolated):
    _, calls = isolated
    pid = _new_project()
    project_service.ensure(pid, "测试项目")
    status, resp = router.dispatch("POST", f"/api/projects/{pid}/open", {},
                                   {"name": "项目说明.md"})
    assert status == 200 and resp["ok"] is True
    assert resp["data"]["name"] == "项目说明.md"
    assert len(calls) == 1


def test_dispatch_open_bad_path(isolated):
    pid = _new_project()
    status, resp = router.dispatch("POST", f"/api/projects/{pid}/open", {},
                                   {"name": ".."})
    assert status == 400 and resp["error"]["code"] == "BAD_PATH"


# ---------------------------------------------------------------- 前端回归
def test_docs_popup_closes_before_rich_editor():
    js = (ROOT / "app/web/js/views/projects.js").read_text(encoding="utf-8")
    handler = js.index("host.querySelector('[data-act=\"edit-doc\"]').onclick")
    close_at = js.index("close();", handler)
    editor_at = js.index("await openRichEditor(", handler)
    assert handler < close_at < editor_at, "点编辑必须先把资料弹窗关掉，再开富文本编辑器"
    assert 'data-act="reveal"' in js, "资料弹窗要有打开文件夹按钮"
    assert "data-open-file" in js, "每个资料文件要有打开按钮"
    assert "/api/projects/${p.id}/reveal" in js
    assert "/api/projects/${p.id}/open" in js
    saved_at = js.index("项目说明已保存")
    assert js.index("await load();", saved_at) > saved_at, "保存后要刷新卡片，说明栏数才会更新"
    assert "close();" not in js[saved_at:saved_at + 160], "保存后不应再关（或重开）资料弹窗"


def test_css_has_open_button_styles():
    css = (ROOT / "app/web/css/views.css").read_text(encoding="utf-8")
    assert ".pf-top" in css and ".pf-open" in css


def test_version_bumped():
    # 不写死具体版本：每次发版都要改断言太脆，只守住语义化格式与最低版本线
    parts = config.APP_VERSION.split(".")
    assert len(parts) == 3 and all(p.isdigit() for p in parts)
    assert tuple(map(int, parts)) >= (3, 4, 2)
