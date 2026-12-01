"""首页「个人待办」接口。

轻量到一句话：列表、加一条、改文本 / 勾选、删一条。
"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.repositories import todo_repo

_DONE_TRUE = {True, 1, "1", "true", "True", "yes"}


def _as_done(raw) -> int:
    # JSON 里 done 可能是 true / 1 / "1"；列表或对象一律当没勾
    if isinstance(raw, (list, dict, tuple, set)):
        return 0
    return 1 if raw in _DONE_TRUE else 0


def _clean_text(raw) -> str:
    text = str(raw or "").strip()
    if not text:
        raise ApiError("待办内容不能为空")
    if len(text) > todo_repo.MAX_LEN:
        raise ApiError(f"一条待办最多 {todo_repo.MAX_LEN} 个字")
    return text


def _serialize(row) -> dict:
    return {
        "id": row["id"],
        "text": row["text"],
        "done": bool(row["done"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_items(ctx: Ctx) -> dict:
    items = [_serialize(r) for r in todo_repo.list_all()]
    return {
        "items": items,
        "total": len(items),
        "done": sum(1 for i in items if i["done"]),
        "max_items": todo_repo.MAX_ITEMS,
        "max_len": todo_repo.MAX_LEN,
    }


def create_item(ctx: Ctx) -> dict:
    text = _clean_text(ctx.b("text"))
    if todo_repo.count() >= todo_repo.MAX_ITEMS:
        raise ApiError(f"最多 {todo_repo.MAX_ITEMS} 条，先删掉几条再加")
    new_id = todo_repo.create(text)
    return {"id": new_id, "item": _serialize(todo_repo.get(new_id))}


def patch_item(ctx: Ctx) -> dict:
    todo_id = int(ctx.params[0])
    if not todo_repo.get(todo_id):
        raise ApiError("待办不存在", "NOT_FOUND", 404)
    fields: dict = {}
    if "text" in ctx.body:
        fields["text"] = _clean_text(ctx.body["text"])
    if "done" in ctx.body:
        fields["done"] = _as_done(ctx.b("done"))
    todo_repo.update_fields(todo_id, fields)
    return {"id": todo_id, "updated": list(fields),
            "item": _serialize(todo_repo.get(todo_id))}


def delete_item(ctx: Ctx) -> dict:
    todo_id = int(ctx.params[0])
    if not todo_repo.get(todo_id):
        raise ApiError("待办不存在", "NOT_FOUND", 404)
    todo_repo.delete(todo_id)
    return {"id": todo_id}
