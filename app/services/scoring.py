"""评分：纯函数，无 IO。

知识点得分 = 完成情况折算（0 / partial_credit / 100），
按「重要度 × 难度」加权后聚合到技术栈 → 领域 → 总分。
"""
from __future__ import annotations

from app.config import LEVELS


def _get(row, key, default=0):
    try:
        value = row[key]
    except (IndexError, KeyError):
        return default
    return default if value is None else value


def point_score(status: int, settings: dict) -> float:
    if status >= 2:
        return 100.0
    if status == 1:
        return float(settings.get("partial_credit", 45.0))
    return 0.0


def point_weight(importance: int, difficulty: int, settings: dict) -> float:
    impf = float(settings.get("importance_factor", 1.0))
    difff = float(settings.get("difficulty_factor", 1.0))
    return max(0.2, 1 + 0.3 * (importance - 2) * impf + 0.15 * (difficulty - 3) * difff)


def _wavg(pairs) -> float:
    total_w = sum(w for _, w in pairs)
    if total_w <= 0:
        return 0.0
    return sum(s * w for s, w in pairs) / total_w


def level_of(overall: float) -> dict:
    for low, high, code, title in LEVELS:
        if low <= overall < high:
            span = max(1, high - low)
            return {
                "code": code,
                "title": title,
                "next": 100 if code == "L5" else high,
                "progress": round(min(1.0, (overall - low) / span), 3),
            }
    return {"code": "L1", "title": "刚起步", "next": 20, "progress": 0.0}


def compute(rows, techs, domains, settings: dict) -> dict:
    """rows: point_repo.all_for_score()；techs: tech_repo.list_all()；
    domains: domain_repo.list_all()（含自定义领域）"""
    point_scores: dict[int, dict] = {}
    tech_acc: dict[int, list] = {}
    domain_acc: dict[str, list] = {}
    global_acc: list = []

    for row in rows:
        status = int(_get(row, "status", 0))
        difficulty = int(_get(row, "difficulty", 3))
        importance = int(_get(row, "importance", 2))
        score = point_score(status, settings)
        weight = point_weight(importance, difficulty, settings)

        point_scores[int(_get(row, "id"))] = {
            "score": round(score, 1),
            "weight": round(weight, 2),
        }

        tech_id = int(_get(row, "tech_id", 0))
        tech_acc.setdefault(tech_id, []).append((score, weight))
        domain_acc.setdefault(str(_get(row, "domain", "")), []).append((score, weight))
        global_acc.append((score, weight))

    tech_scores = {}
    for tech in techs:
        tid = int(tech["id"])
        pairs = tech_acc.get(tid, [])
        tech_scores[tid] = {"score": round(_wavg(pairs), 1), "total": len(pairs)}

    domain_items = []
    for dom in domains:
        pairs = domain_acc.get(dom["code"], [])
        domain_items.append({
            "key": dom["code"],
            "label": dom["name"],
            "color": dom["color"],
            "source": dom["source"],
            "score": round(_wavg(pairs), 1),
            "total": len(pairs),
        })

    overall = round(_wavg(global_acc), 1)
    return {
        "overall": overall,
        "level": level_of(overall),
        "domains": domain_items,
        "tech_scores": tech_scores,
        "point_scores": point_scores,
    }


def progress_of(statuses) -> dict:
    """statuses: 状态整数列表。"""
    total = len(statuses)
    done = sum(1 for s in statuses if s >= 2)
    doing = sum(1 for s in statuses if s == 1)
    return {
        "total": total,
        "done": done,
        "doing": doing,
        "todo": total - done - doing,
        "progress": round(done / total, 3) if total else 0.0,
    }
