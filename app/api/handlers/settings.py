"""评分参数接口。"""
from __future__ import annotations

from app.api.context import Ctx
from app.config import DEFAULT_SETTINGS, SETTING_RANGES
from app.repositories import settings_repo
from app.services import dashboard as dashboard_service


def get(ctx: Ctx) -> dict:
    return {
        "values": settings_repo.get_all(),
        "defaults": DEFAULT_SETTINGS,
        "ranges": {k: {"min": v[0], "max": v[1]} for k, v in SETTING_RANGES.items()},
    }


def put(ctx: Ctx) -> dict:
    updated = settings_repo.update(ctx.body or {})
    data = dashboard_service.build(settings=updated)
    return {
        "values": updated,
        "overall": data["overall"],
        "level": data["level"],
        "domains": data["domains"],
    }


def reset(ctx: Ctx) -> dict:
    values = settings_repo.reset()
    data = dashboard_service.build(settings=values)
    return {"values": values, "overall": data["overall"], "level": data["level"]}


def _override(base: dict, query: dict) -> dict:
    mapping = {
        "p": "partial_credit",
        "d": "difficulty_factor",
        "i": "importance_factor",
    }
    values = dict(base)
    for short, key in mapping.items():
        if query.get(short) not in (None, ""):
            try:
                values[key] = float(query[short])
            except ValueError:
                continue
    return values


def preview(ctx: Ctx) -> dict:
    values = _override(settings_repo.get_all(), ctx.query)
    data = dashboard_service.build(settings=values)
    return {
        "overall": data["overall"],
        "level": data["level"],
        "domains": data["domains"],
        "counts": data["counts"],
    }
