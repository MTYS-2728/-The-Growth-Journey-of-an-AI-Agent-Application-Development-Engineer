"""锁住 v4.0 两级算分公式：技术栈状态 → 领域 → 总分。"""
import pytest

from app.config import DEFAULT_SETTINGS
from app.services import scoring


def test_item_score_three_states():
    s = DEFAULT_SETTINGS
    assert scoring.item_score(0, s) == 0.0
    assert scoring.item_score(1, s) == 45.0
    assert scoring.item_score(2, s) == 100.0
    assert scoring.item_score(3, s) == 100.0  # >=2 一律满分


def test_item_score_custom_partial_credit():
    assert scoring.item_score(1, {"partial_credit": 70}) == 70.0
    assert scoring.item_score(1, {}) == 45.0  # 缺省值


def test_item_weight_baseline_and_floor():
    s = {"importance_factor": 1.0, "difficulty_factor": 1.0}
    assert scoring.item_weight(2, 3, s) == pytest.approx(1.0)
    assert scoring.item_weight(3, 5, s) == pytest.approx(1.6)
    # 权重有 0.2 下限，极端参数也不能出负值 / 0
    assert scoring.item_weight(1, 1, {"importance_factor": 1.5,
                                      "difficulty_factor": 1.5}) >= 0.2


def test_wavg_empty_and_weighted():
    assert scoring._wavg([]) == 0.0
    assert scoring._wavg([(100, 1), (0, 3)]) == pytest.approx(25.0)
    assert scoring._wavg([(50, 2), (50, 2)]) == pytest.approx(50.0)


def test_level_of_boundaries():
    assert scoring.level_of(0)["code"] == "L1"
    assert scoring.level_of(20)["code"] == "L2"
    assert scoring.level_of(40)["code"] == "L3"
    assert scoring.level_of(60)["code"] == "L4"
    assert scoring.level_of(80)["code"] == "L5"
    assert scoring.level_of(100)["code"] == "L5"
    assert scoring.level_of(60)["next"] == 80
    assert scoring.level_of(100)["next"] == 100


def test_compute_overall_and_aggregation():
    techs = [
        {"id": 1, "domain": "d1", "status": 2, "importance": 2, "difficulty": 3},
        {"id": 2, "domain": "d1", "status": 0, "importance": 2, "difficulty": 3},
        {"id": 3, "domain": "d2", "status": 1, "importance": 2, "difficulty": 3},
    ]
    domains = [
        {"code": "d1", "name": "领域一", "color": "#fff", "source": "outline"},
        {"code": "d2", "name": "领域二", "color": "#000", "source": "outline"},
    ]
    out = scoring.compute(techs, domains, DEFAULT_SETTINGS)

    assert out["tech_scores"][1]["score"] == 100.0
    assert out["tech_scores"][2]["score"] == 0.0
    assert out["tech_scores"][3]["score"] == 45.0
    assert out["domains"][0]["score"] == 50.0
    assert out["domains"][1]["score"] == 45.0
    assert out["overall"] == round((100 + 0 + 45) / 3, 1)
    assert out["level"]["code"] == "L3"


def test_compute_weights_by_importance_and_difficulty():
    techs = [
        {"id": 1, "domain": "d1", "status": 2, "importance": 3, "difficulty": 5},  # 权重高
        {"id": 2, "domain": "d1", "status": 0, "importance": 1, "difficulty": 1},  # 权重低
    ]
    domains = [{"code": "d1", "name": "D", "color": "#fff", "source": "outline"}]
    out = scoring.compute(techs, domains, {"importance_factor": 1.0, "difficulty_factor": 1.0,
                                           "partial_credit": 45.0})
    # 权重 1.6 与 0.2 → 加权后高分占比更大
    assert out["overall"] > 50.0


def test_compute_from_points_legacy():
    rows = [
        {"id": 1, "tech_id": 10, "domain": "d1", "status": 2, "importance": 2, "difficulty": 3},
        {"id": 2, "tech_id": 10, "domain": "d1", "status": 0, "importance": 2, "difficulty": 3},
    ]
    techs = [{"id": 10}]
    domains = [{"code": "d1", "name": "领域一", "color": "#fff", "source": "outline"}]
    out = scoring.compute_from_points(rows, techs, domains, DEFAULT_SETTINGS)
    assert out["tech_scores"][10]["score"] == 50.0
    assert out["overall"] == 50.0


def test_progress_of():
    assert scoring.progress_of([0, 1, 2, 2, 1]) == {
        "total": 5, "done": 2, "doing": 2, "todo": 1, "progress": 0.4,
    }
    assert scoring.progress_of([])["progress"] == 0.0
