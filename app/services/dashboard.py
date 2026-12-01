"""看板聚合：评分快照 + 技术栈 / 领域进度。"""
from __future__ import annotations

from app.repositories import domain_repo, point_repo, settings_repo, tech_repo
from app.services import scoring


def snapshot(settings: dict | None = None) -> dict:
    settings = settings or settings_repo.get_all()
    rows = point_repo.all_for_score()
    techs = tech_repo.list_all()
    domains = domain_repo.list_all()
    result = scoring.compute(rows, techs, domains, settings)
    return {"settings": settings, "rows": rows, "techs": techs,
            "domains": domains, "result": result}


def build(settings: dict | None = None) -> dict:
    snap = snapshot(settings)
    result = snap["result"]
    rows = snap["rows"]
    techs = snap["techs"]
    settings = snap["settings"]

    domain_label = {d["code"]: d["name"] for d in snap["domains"]}

    by_tech: dict[int, list[int]] = {}
    for row in rows:
        by_tech.setdefault(int(row["tech_id"]), []).append(int(row["status"]))

    tech_items = []
    for tech in techs:
        tid = int(tech["id"])
        prog = scoring.progress_of(by_tech.get(tid, []))
        tech_items.append({
            "id": tid,
            "name": tech["name"],
            "domain": tech["domain"],
            "domain_label": domain_label.get(tech["domain"], tech["domain"]),
            "color": tech["color"],
            "source": tech["source"],
            "score": result["tech_scores"].get(tid, {}).get("score", 0.0),
            **prog,
        })

    domains = []
    for dom in result["domains"]:
        prog = scoring.progress_of([int(r["status"]) for r in rows
                                    if r["domain"] == dom["key"]])
        domains.append({**dom, **prog})

    counts = scoring.progress_of([int(r["status"]) for r in rows])

    # 建议优先补：分数最低且有内容的四个技术栈
    focus = sorted([t for t in tech_items if t["total"] > 0],
                   key=lambda t: (t["score"], -t["total"]))[:4]

    recent = []
    points = point_repo.list_all()
    candidates = [p for p in points if p["status"] in (0, 1)]
    # 相同优先级沿用清单顺序，在尚未开始时优先给出容易入手的核心点。
    pick = min(candidates, key=lambda p: (-p["status"], -p["importance"], p["difficulty"]),
               default=None)
    next_point = ({k: pick[k] for k in ("id", "code", "title", "tech_id", "tech_name",
                                         "importance", "status")} if pick else None)
    for row in points:
        if int(row["status"]) > 0:
            recent.append({
                "id": row["id"],
                "title": row["title"],
                "status": row["status"],
                "tech_name": row["tech_name"],
                "color": row["color"],
                "updated_at": row["updated_at"],
            })
    recent.sort(key=lambda r: r["updated_at"], reverse=True)

    return {
        "overall": result["overall"],
        "level": result["level"],
        "counts": counts,
        "domains": domains,
        "techs": tech_items,
        "focus": focus,
        "next_point": next_point,
        "recent": recent[:6],
        "settings": settings,
        "tech_count": len(techs),
        "domain_count": len(snap["domains"]),
    }
