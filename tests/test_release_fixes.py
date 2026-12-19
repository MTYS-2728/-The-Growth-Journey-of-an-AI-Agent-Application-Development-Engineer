"""验证数据库轮转、覆盖导入、稳定性统计与学习推荐（v4.0 技术栈口径）。"""
from contextlib import closing
import json
import sqlite3

import pytest

from app import config
from app.api.router import dispatch
from app.db import connection
from app.repositories import project_repo, resume_repo, tech_repo
from app.services import ai, backup, dashboard


@pytest.fixture
def db(tmp_path, monkeypatch):
    connection.close()
    monkeypatch.setattr(config, "_data_dir_cache", None)
    monkeypatch.setenv("AGENTPATH_DATA_DIR", str(tmp_path))
    connection.init_database()
    yield connection.get_conn()
    connection.close()


def test_oversize_backup_remains_readable(db):
    db.execute("CREATE TABLE large_data(payload BLOB)")
    db.execute("INSERT INTO large_data VALUES (zeroblob(?))", (backup.BACKUP_MAX_BYTES,))
    db.commit()
    result = backup.backup()
    assert result["count"] == 1 and result["size"] > result["max_bytes"]
    with closing(sqlite3.connect(result["path"])) as snapshot:
        assert snapshot.execute("SELECT length(payload) FROM large_data").fetchone()[0] == backup.BACKUP_MAX_BYTES


@pytest.mark.parametrize("error", [OSError, ValueError])
def test_replace_stops_if_backup_fails(db, monkeypatch, error):
    def fail():
        raise error("备份失败")
    monkeypatch.setattr(backup, "backup", fail)
    count = len(tech_repo.list_all())
    status, response = dispatch("POST", "/api/data/import_file", {},
                                {"mode": "replace", "content": '{"techs":[]}'})
    assert status == 500 and response["error"]["code"] == "BACKUP_FAILED"
    assert len(tech_repo.list_all()) == count > 0


def test_export_round_trip_with_tech_status(db):
    tid = tech_repo.create("自建栈", "ai_app", "#abcdef")
    db.execute("UPDATE tech SET intro='技术栈简介', status=2, importance=3, difficulty=4 WHERE id=?",
               (tid,))
    db.execute("UPDATE domain SET intro='领域简介' WHERE code='ai_app'")
    project = project_repo.create("示例项目", tech_ids=str(tid))
    payload = backup.export_payload()
    extra = tech_repo.create("导出后新增", "ai_app", "#123456")
    project_repo.update(project, tech_ids=f"{tid},{extra}")
    db.execute("UPDATE tech SET intro='', status=0, importance=2, difficulty=3 WHERE id=?", (tid,))
    db.execute("UPDATE domain SET intro='' WHERE code='ai_app'")
    db.commit()
    status, response = dispatch("POST", "/api/data/import_file", {},
                                {"mode": "replace", "content": json.dumps(payload)})
    assert status == 200 and response["data"]["snapshot"]
    row = tech_repo.get(tid)
    assert row["status"] == 2 and row["importance"] == 3 and row["difficulty"] == 4
    assert row["intro"] == "技术栈简介"
    assert db.execute("SELECT intro FROM domain WHERE code='ai_app'").fetchone()[0] == "领域简介"
    assert project_repo.get(project)["tech_ids"] == str(tid)
    assert tech_repo.get(extra) is None


def test_legacy_points_export_still_imports(db):
    """旧版只有知识点的导出文件仍可导入，并按知识点汇总出技术栈状态。"""
    tech = tech_repo.get_by_name("RAG")
    payload = {
        "app": "AgentPath", "version": 2,
        "domains": [{"code": "ai_app", "name": "AI 应用与智能体", "color": "#5B7CFF",
                     "source": "builtin", "sort_order": 1}],
        "techs": [{"id": 1, "name": "RAG", "domain": "ai_app", "color": "#5B7CFF",
                   "source": "builtin", "sort_order": 1}],
        "points": [
            {"code": "OLD-1", "tech_id": 1, "title": "RAG 原理", "status": 2,
             "importance": 3, "difficulty": 4, "archived": 0},
            {"code": "OLD-2", "tech_id": 1, "title": "切分策略", "status": 2,
             "importance": 3, "difficulty": 4, "archived": 0},
        ],
        "settings": {},
    }
    status, _ = dispatch("POST", "/api/data/import_file", {},
                         {"mode": "merge", "content": json.dumps(payload)})
    assert status == 200
    row = tech_repo.get_by_name("RAG")
    assert row["status"] == 2
    assert row["importance"] == 3 and row["difficulty"] == 4
    assert tech["id"] == row["id"]


@pytest.mark.parametrize("model_scores,expected", [([], None), ([66], None), ([66, 72], True)])
def test_stability_counts_only_model(model_scores, expected, monkeypatch):
    batch = iter([{"score": s, "degraded": False} for s in model_scores] +
                 [{"score": 100, "degraded": True}] * (3 - len(model_scores)))
    monkeypatch.setattr(ai, "review", lambda *args: next(batch))
    s = ai.stability("tech", {}, 3)
    assert (s["times"], s["scores"], s["degraded"]) == (3, model_scores, 3 - len(model_scores))
    assert s["stable"] is expected
    assert s["std"] == (3 if len(model_scores) == 2 else None)


def test_resume_evidence_uses_real_records_and_saves_verified_codes(db, monkeypatch):
    tech = tech_repo.get_by_name("RAG")
    tech_repo.set_status(tech["id"], 1)
    project_repo.create("知识检索助手", tech_ids=str(tech["id"]))
    resume_repo.save({"skills": ["熟悉RAG", "JavaScript"]})
    evidence_code = f"T{tech['id']}"

    def model(messages):
        assert evidence_code in messages[-1]["content"]
        assert "学习中" in messages[-1]["content"] and "知识检索助手" in messages[-1]["content"]
        return {"score": 60, "gaps": [{"point_code": evidence_code}, {"point_code": "unknown"}]}, ""

    monkeypatch.setattr(ai, "chat", model)
    review = ai.review("resume", {})
    result = review["result"]
    assert {item["tech"] for item in result["learning_evidence"]} >= {"RAG"}
    assert [gap["point_code"] for gap in result["gaps"]] == [evidence_code, None]
    assert ai.history_detail(review["id"])["payload"]["learning_evidence"] == result["learning_evidence"]
    resume_repo.save({"skills": ["某个未收录技能"]})
    tech_repo.set_status(tech["id"], 0)   # 清掉学习记录，只剩简历里的未收录技能
    ctx = ai._resume_ctx("")
    assert not ctx["evidence"] and "缺少记录" in ctx["learning"]


def test_recommendation_priority_and_completion(db):
    techs = tech_repo.list_all()
    a, b = techs[0], techs[1]
    db.execute("UPDATE tech SET status = 2")
    db.execute("UPDATE tech SET status = 0, importance = 3, difficulty = 3 WHERE id = ?", (a["id"],))
    db.execute("UPDATE tech SET status = 1, importance = 1, difficulty = 3 WHERE id = ?", (b["id"],))
    db.commit()
    assert dashboard.build()["next_tech"]["id"] == b["id"]
    tech_repo.set_status(b["id"], 2)
    assert dashboard.build()["next_tech"]["id"] == a["id"]
    tech_repo.set_status(a["id"], 2)
    assert dashboard.build()["next_tech"] is None
