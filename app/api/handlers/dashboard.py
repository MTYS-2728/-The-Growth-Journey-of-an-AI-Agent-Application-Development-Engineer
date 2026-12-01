"""看板接口。"""
from __future__ import annotations

from app.api.context import Ctx
from app.services import dashboard as dashboard_service
from app.services import score_history


def get(ctx: Ctx) -> dict:
    return dashboard_service.build()


def trend(ctx: Ctx) -> dict:
    return score_history.series(ctx.qi("days", 30))
