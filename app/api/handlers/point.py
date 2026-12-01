"""知识点接口。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.config import IMPORTANCE_LABELS, SOURCE_LABELS, STATUS_LABELS
from app.repositories import point_repo, tech_repo
from app.services import dashboard as dashboard_service


def _serialize(row, score_info: dict | None) -> dict:
    return {
        "id": row["id"],
        "code": row["code"],
        "tech_id": row["tech_id"],
        "tech_name": row["tech_name"],
        "domain": row["domain"],
        "color": row["color"],
        "title": row["title"],
        "detail": row["detail"],
        "status": row["status"],
        "status_label": STATUS_LABELS.get(row["status"], ""),
        "importance": row["importance"],
        "importance_label": IMPORTANCE_LABELS.get(row["importance"], ""),
        "difficulty": row["difficulty"],
        "source": row["source"],
        "doc_path": row["doc_path"] or "",
        "doc_dir": row["doc_dir"] or "",
        "source_label": SOURCE_LABELS.get(row["source"], row["source"]),
        "score": (score_info or {}).get("score", 0.0),
    }


def list_items(ctx: Ctx) -> dict:
    rows = point_repo.list_all(
        domain=ctx.q("domain", "") or "",
        tech_id=ctx.qi("tech"),
        status=ctx.qi("status"),
        keyword=ctx.q("q", "") or "",
    )
    scores = dashboard_service.snapshot()["result"]["point_scores"]
    items = [_serialize(r, scores.get(r["id"])) for r in rows]
    return {"items": items, "total": len(items)}


def create_item(ctx: Ctx) -> dict:
    title = (ctx.b("title") or "").strip()
    if not title:
        raise ApiError("知识点名称不能为空")
    tech_id = ctx.bi("tech_id")
    if not tech_id or not tech_repo.get(tech_id):
        raise ApiError("请先选择所属技术栈")
    point_id = point_repo.create(
        tech_id=tech_id,
        title=title[:120],
        detail=(ctx.b("detail") or "").strip()[:200],
        importance=min(3, max(1, ctx.bi("importance", 2))),
        difficulty=min(5, max(1, ctx.bi("difficulty", 3))),
    )
    return {"id": point_id}


def set_status(ctx: Ctx) -> dict:
    point_id = int(ctx.params[0])
    if not point_repo.get(point_id):
        raise ApiError("知识点不存在", "NOT_FOUND", 404)
    status = ctx.bi("status")
    if status not in (0, 1, 2):
        raise ApiError("完成情况缺失或取值非法，只能是 0 / 1 / 2")
    point_repo.set_status(point_id, status)
    return {"id": point_id, "status": status, "label": STATUS_LABELS[status]}


def patch_item(ctx: Ctx) -> dict:
    point_id = int(ctx.params[0])
    if not point_repo.get(point_id):
        raise ApiError("知识点不存在", "NOT_FOUND", 404)
    fields = {}
    if "title" in ctx.body:
        title = str(ctx.body["title"]).strip()
        if not title:
            raise ApiError("名称不能为空")
        fields["title"] = title[:120]
    if "detail" in ctx.body:
        fields["detail"] = str(ctx.body["detail"]).strip()[:200]
    if "importance" in ctx.body:
        fields["importance"] = min(3, max(1, ctx.bi("importance", 2)))
    if "difficulty" in ctx.body:
        fields["difficulty"] = min(5, max(1, ctx.bi("difficulty", 3)))
    if "tech_id" in ctx.body:
        tech_id = ctx.bi("tech_id")
        if not tech_id or not tech_repo.get(tech_id):
            raise ApiError("技术栈不存在", "NOT_FOUND", 404)
        fields["tech_id"] = tech_id
    if "status" in ctx.body:
        status = ctx.bi("status")
        if status not in (0, 1, 2):
            raise ApiError("完成情况缺失或取值非法，只能是 0 / 1 / 2")
        fields["status"] = status
    point_repo.update_fields(point_id, fields)

    return {"id": point_id, "updated": list(fields)}


def delete_item(ctx: Ctx) -> dict:
    point_id = int(ctx.params[0])
    row = point_repo.get(point_id)
    if not row:
        raise ApiError("知识点不存在", "NOT_FOUND", 404)
    if row["source"] != "custom":
        raise ApiError("内置知识点不可删除", "FORBIDDEN", 403)
    point_repo.delete(point_id)
    return {"id": point_id}
