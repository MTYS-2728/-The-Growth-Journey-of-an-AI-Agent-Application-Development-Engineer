"""看板聚合：评分快照 + 领域 / 技术栈进度（两级架构）。"""
from __future__ import annotations

from app.repositories import domain_repo, settings_repo, tech_repo
from app.services import scoring


def snapshot(settings: dict | None = None) -> dict:
    settings = settings or settings_repo.get_all()
    techs = tech_repo.list_all()
    domains = domain_repo.list_all()
    result = scoring.compute(techs, domains, settings)
    return {"settings": settings, "techs": techs, "domains": domains, "result": result}


def build(settings: dict | None = None) -> dict:
    snap = snapshot(settings)
    result = snap["result"]
    techs = snap["techs"]
    domains = snap["domains"]
    settings = snap["settings"]

    domain_label = {d["code"]: d["name"] for d in domains}

    tech_items = []
    for tech in techs:
        tid = int(tech["id"])
        status = int(tech["status"] if tech["status"] is not None else 0)
        tech_items.append({
            "id": tid,
            "name": tech["name"],
            "domain": tech["domain"],
            "domain_label": domain_label.get(tech["domain"], tech["domain"]),
            "color": tech["color"],
            "source": tech["source"],
            "status": status,
            "importance": int(tech["importance"] if tech["importance"] is not None else 2),
            "difficulty": int(tech["difficulty"] if tech["difficulty"] is not None else 3),
            "intro": dict(tech).get("intro") or "",
            "updated_at": dict(tech).get("updated_at") or "",
            "score": result["tech_scores"].get(tid, {}).get("score", 0.0),
        })

    domain_items = []
    for dom in result["domains"]:
        statuses = [t["status"] for t in tech_items if t["domain"] == dom["key"]]
        prog = scoring.progress_of(statuses)
        domain_items.append({**dom, **prog})

    counts = scoring.progress_of([t["status"] for t in tech_items])

    # 建议优先补：还没掌握、分数最低、重要度高的技术栈
    focus = sorted(
        [t for t in tech_items if t["status"] < 2],
        key=lambda t: (t["score"], -t["importance"], -t["difficulty"]),
    )[:4]

    candidates = [t for t in tech_items if t["status"] in (0, 1)]
    pick = min(candidates,
               key=lambda t: (-t["status"], -t["importance"], t["difficulty"]),
               default=None)
    next_tech = ({k: pick[k] for k in ("id", "name", "domain", "domain_label",
                                        "status", "importance", "difficulty", "score")}
                 if pick else None)

    recent = sorted(
        [t for t in tech_items if t["status"] > 0 and t["updated_at"]],
        key=lambda t: t["updated_at"], reverse=True,
    )[:6]

    return {
        "overall": result["overall"],
        "level": result["level"],
        "counts": counts,
        "domains": domain_items,
        "techs": tech_items,
        "focus": focus,
        "next_tech": next_tech,
        "recent": recent,
        "settings": settings,
        "tech_count": len(techs),
        "domain_count": len(domains),
    }
