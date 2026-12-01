"""其他技能 / 爱好接口。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.repositories import hobby_repo
from app.services import ai as ai_service

CATEGORIES = ("技能", "爱好")


def list_items(ctx: Ctx) -> dict:
    items = hobby_repo.list_all()
    return {"items": items, "total": len(items)}


def create_item(ctx: Ctx) -> dict:
    name = (ctx.b("name") or "").strip()
    if not name:
        raise ApiError("名称不能为空")
    category = ctx.b("category") or "技能"
    if category not in CATEGORIES:
        raise ApiError("类别只能是 技能 / 爱好")
    hobby_id = hobby_repo.create(
        name=name[:40],
        category=category,
        level=min(5, max(1, ctx.bi("level", 3))),
        years=max(0.0, min(50.0, float(ctx.b("years") or 0))),
        note=(ctx.b("note") or "").strip()[:300],
    )
    return {"id": hobby_id}


def patch_item(ctx: Ctx) -> dict:
    hobby_id = int(ctx.params[0])
    if not hobby_repo.get(hobby_id):
        raise ApiError("记录不存在", "NOT_FOUND", 404)
    fields = {}
    if "name" in ctx.body:
        name = str(ctx.body["name"]).strip()
        if not name:
            raise ApiError("名称不能为空")
        fields["name"] = name[:40]
    if "category" in ctx.body:
        category = str(ctx.body["category"])
        if category not in CATEGORIES:
            raise ApiError("类别只能是 技能 / 爱好")
        fields["category"] = category
    if "level" in ctx.body:
        fields["level"] = min(5, max(1, ctx.bi("level", 3)))
    if "years" in ctx.body:
        fields["years"] = max(0.0, min(50.0, float(ctx.b("years") or 0)))
    if "note" in ctx.body:
        fields["note"] = str(ctx.body["note"]).strip()[:300]
    hobby_repo.update(hobby_id, fields)
    return {"id": hobby_id, "updated": list(fields)}


def delete_item(ctx: Ctx) -> dict:
    hobby_id = int(ctx.params[0])
    if not hobby_repo.get(hobby_id):
        raise ApiError("记录不存在", "NOT_FOUND", 404)
    hobby_repo.delete(hobby_id)
    return {"id": hobby_id}


def review_item(ctx: Ctx) -> dict:
    hobby_id = int(ctx.params[0])
    item = hobby_repo.get(hobby_id)
    if not item:
        raise ApiError("记录不存在", "NOT_FOUND", 404)
    try:
        data = ai_service.review_hobby(item)
    except ai_service.AIError as exc:
        raise ApiError(exc.message, exc.code, 400) from exc
    score = data.get("score")
    try:
        score = None if score is None else max(0, min(100, int(score)))
    except (TypeError, ValueError):
        score = None
    hobby_repo.set_ai(hobby_id, score, data)
    return {"id": hobby_id, "score": score, "result": data}
