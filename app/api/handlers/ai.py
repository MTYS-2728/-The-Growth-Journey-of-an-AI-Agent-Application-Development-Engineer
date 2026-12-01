"""AI 评估接口。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.services import ai


def _wrap(fn, *args):
    try:
        return fn(*args)
    except ai.AIError as exc:
        raise ApiError(exc.message, exc.code, 400) from exc


def status(ctx: Ctx) -> dict:
    return ai.status()


def review(ctx: Ctx) -> dict:
    mode = ctx.b("mode") or "point"
    params = {
        "point_id": ctx.b("point_id"),
        "tech_id": ctx.b("tech_id"),
        "domain": ctx.b("domain"),
        "project_id": ctx.b("project_id"),
        "note": ctx.b("note"),
    }
    return _wrap(ai.review, mode, params)


def stability(ctx: Ctx) -> dict:
    mode = ctx.b("mode") or "point"
    params = {
        "point_id": ctx.b("point_id"),
        "tech_id": ctx.b("tech_id"),
        "project_id": ctx.b("project_id"),
        "domain": ctx.b("domain"),
        "note": ctx.b("note"),
    }
    return _wrap(ai.stability, mode, params, ctx.b("times") or 3)


def calibrate(ctx: Ctx) -> dict:
    params = {
        "kind": ctx.b("kind") or "tech",
        "name": ctx.b("name"),
        "domain_label": ctx.b("domain_label"),
        "note": ctx.b("note"),
        "tech_id": ctx.b("tech_id"),
        "point_id": ctx.b("point_id"),
    }
    return _wrap(ai.calibrate, params)


def history(ctx: Ctx) -> dict:
    return {"items": ai.history(min(50, ctx.qi("limit", 20)))}


def history_detail(ctx: Ctx) -> dict:
    return _wrap(ai.history_detail, int(ctx.params[0]))


def kb_list(ctx: Ctx) -> dict:
    return {"items": ai.kb_files()}


def kb_read(ctx: Ctx) -> dict:
    return _wrap(ai.kb_read, ctx.params[0])


def kb_save(ctx: Ctx) -> dict:
    name = ctx.b("name") or (ctx.params[0] if ctx.params else "")
    return _wrap(ai.kb_save, name, ctx.b("content") or "")


def kb_delete(ctx: Ctx) -> dict:
    return _wrap(ai.kb_delete, ctx.params[0])
