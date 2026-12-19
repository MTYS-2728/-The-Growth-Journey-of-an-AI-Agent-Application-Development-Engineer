"""领域接口：支持自定义领域。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.repositories import domain_repo, tech_repo


def list_items(ctx: Ctx) -> dict:
    stats = {t["domain"]: 0 for t in tech_repo.list_all()}
    for tech in tech_repo.list_all():
        stats[tech["domain"]] = stats.get(tech["domain"], 0) + 1
    items = []
    for dom in domain_repo.list_all():
        items.append({
            "code": dom["code"],
            "name": dom["name"],
            "color": dom["color"],
            "source": dom["source"],
            "intro": dict(dom).get("intro") or "",
            "tech_count": stats.get(dom["code"], 0),
        })
    return {"items": items}


def update_item(ctx: Ctx) -> dict:
    """改领域名 / 配色 / 简介；改名时同步移动资料目录。"""
    from app.services import library

    code = ctx.params[0]
    dom = domain_repo.get(code)
    if not dom:
        raise ApiError("领域不存在", "NOT_FOUND", 404)

    name = (ctx.b("name") or "").strip()
    intro = ctx.b("intro")
    color = (ctx.b("color") or "").strip()

    if name and name != dom["name"]:
        if len(name) > 12:
            raise ApiError("领域名称请控制在 12 字以内")
        if domain_repo.get_by_name(name):
            raise ApiError("这个领域已经存在了")
        try:
            library.rename_domain_dir(dom["name"], name)
        except (ValueError, OSError) as exc:
            raise ApiError(f"资料目录改名失败：{exc}")

    domain_repo.update(code, name=name or None, color=color or None, intro=intro)
    return {"code": code, "name": name or dom["name"]}


def reorder(ctx: Ctx) -> dict:
    """调整领域顺序：传领域 code 的新顺序。"""
    raw = ctx.b("codes")
    if not isinstance(raw, list) or not raw:
        raise ApiError("codes 必须是非空数组")
    codes = [str(x) for x in raw]
    if len(set(codes)) != len(codes):
        raise ApiError("codes 不能重复")
    known = {d["code"] for d in domain_repo.list_all()}
    if not set(codes).issubset(known):
        raise ApiError("包含不存在的领域")
    domain_repo.reorder(codes)
    return {"count": len(codes)}


def create_item(ctx: Ctx) -> dict:
    name = (ctx.b("name") or "").strip()
    if not name:
        raise ApiError("领域名称不能为空")
    if len(name) > 12:
        raise ApiError("领域名称请控制在 12 字以内")
    if domain_repo.get_by_name(name):
        raise ApiError("这个领域已经存在了")
    color = ctx.b("color") or "#5B7CFF"
    code = domain_repo.create(name, color)
    return {"code": code, "name": name, "color": color}


def delete_item(ctx: Ctx) -> dict:
    code = ctx.params[0]
    dom = domain_repo.get(code)
    if not dom:
        raise ApiError("领域不存在", "NOT_FOUND", 404)
    if dom["source"] != "custom":
        raise ApiError("内置领域不可删除", "FORBIDDEN", 403)
    used = domain_repo.tech_count(code)
    if used:
        raise ApiError(f"该领域下还有 {used} 个技术栈，请先移除或改到别的领域", "IN_USE", 400)
    domain_repo.delete(code)
    return {"code": code}
