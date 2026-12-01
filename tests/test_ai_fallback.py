"""锁住 AI 失败降级：网络/超时/坏 JSON 必须给规则分，不能整个页面报错。"""
import pytest

from app.services import ai
from app.services.ai import AIError


def test_degradable_codes():
    for code in ("TIMEOUT", "NETWORK", "RATE_LIMIT", "UPSTREAM",
                 "BAD_JSON", "BAD_RESPONSE"):
        assert code in ai.DEGRADABLE
    # 认证 / 余额 / 没 key 属于「用户要处理」，不该静默降级
    assert "NO_KEY" not in ai.DEGRADABLE
    assert "AUTH" not in ai.DEGRADABLE
    assert "NO_BALANCE" not in ai.DEGRADABLE


@pytest.mark.parametrize("code", list(ai.DEGRADABLE))
def test_fallback_result_is_always_usable(code):
    out = ai._fallback_result("point", {"status": 2}, AIError("boom", code))
    assert out["degraded"] is True
    assert out["degraded_reason"]
    assert out["score"] == 100.0
    assert "AI 评估未完成" in out["verdict"]
    assert out["dimensions"] == []
    assert len(out["suggestions"]) >= 2
    assert out["gaps"][0]["priority"] == "中"


@pytest.mark.parametrize("score,level", [
    (80, "优秀"), (65, "胜任"), (50, "接近"), (20, "不达标"), (None, "未评级"),
])
def test_fallback_levels(monkeypatch, score, level):
    monkeypatch.setattr(ai, "_rule_score", lambda mode, ctx: score)
    out = ai._fallback_result("tech", {}, AIError("x", "TIMEOUT"))
    assert out["level"] == level
    assert out["score"] == score


def test_rule_score_point_uses_scoring():
    assert ai._rule_score("point", {"status": 1}) == 45.0
    assert ai._rule_score("point", {"status": 0}) == 0.0
    assert ai._rule_score("point", {"status": 2}) == 100.0
    # 不支持的模式返回 None，前端会显示「未评级」而不是乱编一个分
    assert ai._rule_score("project", {}) is None


def test_parse_json_handles_fences_and_prose():
    assert ai._parse_json('```json\n{"score": 70}\n```') == {"score": 70}
    assert ai._parse_json('说明文字 {"score": 61} 后面的话') == {"score": 61}
    with pytest.raises(AIError) as exc:
        ai._parse_json("完全没有 JSON")
    assert exc.value.code == "BAD_JSON"


def test_stability_uses_real_review(monkeypatch):
    """连跑 N 次必须不落库，且统计口径来自真实分数序列。"""
    seq = iter([60, 62, 64])
    calls = []

    def fake_review(mode, params):
        calls.append(params)
        return {"score": next(seq), "result": {"verdict": "ok"}, "degraded": False}

    monkeypatch.setattr(ai, "review", fake_review)
    out = ai.stability("point", {"point_id": 1}, times=3)
    assert len(calls) == 3
    assert all(p.get("_no_persist") for p in calls), "稳定性测试不能污染历史"
    assert out["scores"] == [60.0, 62.0, 64.0]
    assert out["mean"] == 62.0
    assert out["std"] == 1.6
    assert out["spread"] == 4.0
    assert out["stable"] is True
