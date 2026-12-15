"""技术栈接口。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.repositories import domain_repo, point_repo, tech_repo
from app.services import dashboard as dashboard_service
from app.services import library


def list_items(ctx: Ctx) -> dict:
    data = dashboard_service.build()
    groups = []
    for dom in data["domains"]:
        members = [t for t in data["techs"] if t["domain"] == dom["key"]]
        total = sum(t["total"] for t in members)
        done = sum(t["done"] for t in members)
        groups.append({
            "key": dom["key"],
            "label": dom["label"],
            "color": dom["color"],
            "source": dom.get("source", "builtin"),
            "tech_count": len(members),
            "total": total,
            "done": done,
            "progress": round(done / total, 3) if total else 0.0,
            "items": members,
        })
    # 补上简介（dashboard 里没有这个字段）
    intros = {t["id"]: (dict(t).get("intro") or "") for t in tech_repo.list_all()}
    for item in data["techs"]:
        item["intro"] = intros.get(item["id"], "")
    return {"groups": groups, "techs": data["techs"], "domains": data["domains"]}


def update_item(ctx: Ctx) -> dict:
    """改技术栈名 / 配色 / 简介；改名时同步移动资料目录。"""
    tech_id = int(ctx.params[0])
    tech = tech_repo.get(tech_id)
    if not tech:
        raise ApiError("技术栈不存在", "NOT_FOUND", 404)

    name = (ctx.b("name") or "").strip()
    intro = ctx.b("intro")
    color = (ctx.b("color") or "").strip()

    if name and name != tech["name"]:
        if len(name) > 20:
            raise ApiError("名称请控制在 20 字以内")
        existing = tech_repo.get_by_name(name)
        if existing and existing["id"] != tech_id:
            raise ApiError("这个技术栈已经存在了")
        dom = domain_repo.get(tech["domain"])
        try:
            library.rename_tech_dir(dom["name"] if dom else tech["domain"], tech["name"], name)
        except (ValueError, OSError) as exc:
            raise ApiError(f"资料目录改名失败：{exc}")

    tech_repo.update(tech_id, name=name or None, color=color or None, intro=intro)
    return {"id": tech_id, "name": name or tech["name"]}


def create_item(ctx: Ctx) -> dict:
    name = (ctx.b("name") or "").strip()
    if not name:
        raise ApiError("技术栈名称不能为空")
    if len(name) > 20:
        raise ApiError("名称请控制在 20 字以内")
    if tech_repo.get_by_name(name):
        raise ApiError("这个技术栈已经存在了")
    domain = ctx.b("domain", "")
    dom = domain_repo.get(domain) if domain else None
    if not dom:
        raise ApiError("请选择一个有效的领域")
    tech_id = tech_repo.create(name, dom["code"], dom["color"])
    docs = library.ensure_for_tech(tech_id)
    return {"id": tech_id, "name": name, "domain": dom["code"],
            "domain_label": dom["name"], "docs": docs}


def delete_item(ctx: Ctx) -> dict:
    tech_id = int(ctx.params[0])
    tech = tech_repo.get(tech_id)
    if not tech:
        raise ApiError("技术栈不存在", "NOT_FOUND", 404)
    if tech["source"] != "custom":
        raise ApiError("内置技术栈不可删除", "FORBIDDEN", 403)
    library.archive_tech_dir(tech_id)
    tech_repo.delete(tech_id)
    return {"id": tech_id}


def bulk_status(ctx: Ctx) -> dict:
    tech_id = int(ctx.params[0])
    if not tech_repo.get(tech_id):
        raise ApiError("技术栈不存在", "NOT_FOUND", 404)
    status = ctx.bi("status")
    if status not in (0, 1, 2):
        raise ApiError("完成情况缺失或取值非法，只能是 0 / 1 / 2")
    changed = point_repo.bulk_status(tech_id, status)
    return {"tech_id": tech_id, "status": status, "changed": changed}
