"""技术栈接口（v4.0 两级架构：状态 / 重要度 / 难度都在技术栈上）。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.repositories import domain_repo, tech_repo
from app.services import dashboard as dashboard_service
from app.services import library, scoring


def list_items(ctx: Ctx) -> dict:
    data = dashboard_service.build()
    groups = []
    for dom in data["domains"]:
        members = [t for t in data["techs"] if t["domain"] == dom["key"]]
        prog = scoring.progress_of([t["status"] for t in members])
        groups.append({
            "key": dom["key"],
            "label": dom["label"],
            "color": dom["color"],
            "source": dom.get("source", "builtin"),
            "intro": dom.get("intro", ""),
            "tech_count": len(members),
            "score": dom.get("score", 0.0),
            **prog,
            "items": members,
        })
    return {"groups": groups, "techs": data["techs"], "domains": data["domains"]}


def _status_of(ctx: Ctx, key: str = "status"):
    value = ctx.b(key)
    if value is None or value == "":
        return None
    try:
        num = int(value)
    except (TypeError, ValueError):
        raise ApiError("完成情况取值非法，只能是 0 / 1 / 2")
    if num not in (0, 1, 2):
        raise ApiError("完成情况取值非法，只能是 0 / 1 / 2")
    return num


def _bounded(ctx: Ctx, key: str, lo: int, hi: int, label: str):
    value = ctx.b(key)
    if value is None or value == "":
        return None
    try:
        num = int(value)
    except (TypeError, ValueError):
        raise ApiError(f"{label}取值非法")
    if not (lo <= num <= hi):
        raise ApiError(f"{label}应在 {lo}-{hi} 之间")
    return num


def update_item(ctx: Ctx) -> dict:
    """改技术栈名 / 配色 / 简介 / 状态 / 重要度 / 难度；改名时同步移动资料目录。"""
    tech_id = int(ctx.params[0])
    tech = tech_repo.get(tech_id)
    if not tech:
        raise ApiError("技术栈不存在", "NOT_FOUND", 404)

    name = (ctx.b("name") or "").strip()
    intro = ctx.b("intro")
    color = (ctx.b("color") or "").strip()
    status = _status_of(ctx)
    importance = _bounded(ctx, "importance", 1, 3, "重要度")
    difficulty = _bounded(ctx, "difficulty", 1, 5, "难度")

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

    tech_repo.update(tech_id, name=name or None, color=color or None, intro=intro,
                     status=status, importance=importance, difficulty=difficulty)
    return {"id": tech_id, "name": name or tech["name"]}


def set_status(ctx: Ctx) -> dict:
    """单独改学习状态（技术栈页三态点选走这里）。"""
    tech_id = int(ctx.params[0])
    if not tech_repo.get(tech_id):
        raise ApiError("技术栈不存在", "NOT_FOUND", 404)
    status = _status_of(ctx)
    if status is None:
        raise ApiError("完成情况缺失或取值非法，只能是 0 / 1 / 2")
    tech_repo.set_status(tech_id, status)
    return {"tech_id": tech_id, "status": status, "changed": 1}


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
    importance = _bounded(ctx, "importance", 1, 3, "重要度")
    difficulty = _bounded(ctx, "difficulty", 1, 5, "难度")
    intro = ctx.b("intro")
    tech_id = tech_repo.create(name, dom["code"], dom["color"])
    if importance is not None or difficulty is not None or intro is not None:
        tech_repo.update(tech_id, intro=intro, importance=importance, difficulty=difficulty)
    docs = library.ensure_for_tech(tech_id)
    return {"id": tech_id, "name": name, "domain": dom["code"],
            "domain_label": dom["name"], "docs": docs}


def delete_item(ctx: Ctx) -> dict:
    tech_id = int(ctx.params[0])
    tech = tech_repo.get(tech_id)
    if not tech:
        raise ApiError("技术栈不存在", "NOT_FOUND", 404)
    library.archive_tech_dir(tech_id)
    tech_repo.delete(tech_id)
    return {"id": tech_id}


def reorder(ctx: Ctx) -> dict:
    """调整领域内的技术栈顺序：传全部技术栈 id 新顺序（前端会按领域拆分后整体提交）。"""
    raw = ctx.b("ids")
    if not isinstance(raw, list):
        raise ApiError("ids 必须是数组")
    ids = []
    for x in raw:
        try:
            ids.append(int(x))
        except (TypeError, ValueError):
            raise ApiError("ids 里只能是技术栈编号")
    if not ids or len(set(ids)) != len(ids):
        raise ApiError("ids 不能为空且不能重复")
    known = {int(t["id"]) for t in tech_repo.list_all()}
    if not set(ids).issubset(known):
        raise ApiError("包含不存在的技术栈编号")
    tech_repo.reorder(ids)
    return {"count": len(ids)}
