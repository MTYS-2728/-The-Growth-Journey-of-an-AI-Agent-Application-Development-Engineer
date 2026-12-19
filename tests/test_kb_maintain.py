"""知识库维护：列表 / 读取 / 新建 / 重写 / 删除 与按模式取用。"""
import pytest

from app import config
from app.api import router
from app.db import connection
from app.services import ai


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    connection.close()
    monkeypatch.setattr(config, "_data_dir_cache", None)
    monkeypatch.setenv("AGENTPATH_DATA_DIR", str(tmp_path))
    connection.init_database()
    yield tmp_path
    connection.close()


def test_kb_seed_files_listed():
    st, resp = router.dispatch("GET", "/api/ai/kb", {}, {})
    assert st == 200
    names = [x["name"] for x in resp["data"]["items"]]
    assert len(names) >= 5
    assert any(n.startswith("01") for n in names)


def test_kb_create_edit_delete_cycle():
    name = "99-临时测试.md"
    st, resp = router.dispatch("PUT", "/api/ai/kb", {}, {"name": name, "content": "# 测试\n\n内容"})
    assert st == 200 and resp["data"]["name"] == name
    st, got = router.dispatch("GET", "/api/ai/kb/99-临时测试.md", {}, {})
    assert st == 200 and "内容" in got["data"]["content"]
    st, _ = router.dispatch("DELETE", "/api/ai/kb/99-临时测试.md", {}, {})
    assert st == 200
    st, _ = router.dispatch("GET", "/api/ai/kb/99-临时测试.md", {}, {})
    assert st == 400  # AIError NOT_FOUND 经 handler 包装为 400
    names = [x["name"] for x in router.dispatch("GET", "/api/ai/kb", {}, {})[1]["data"]["items"]]
    assert name not in names


def test_kb_text_by_mode_picks_relevant_files():
    tech = ai.kb_text("tech")
    assert "评分" in tech or "锚点" in tech or "岗位" in tech
    overall = ai.kb_text("overall")
    assert overall


def test_kb_rejects_bad_names():
    for bad in ("..", "../x.md", "a/b.md", "x.txt"):
        st, _ = router.dispatch("GET", f"/api/ai/kb/{bad}", {}, {})
        assert st in (400, 404), bad
