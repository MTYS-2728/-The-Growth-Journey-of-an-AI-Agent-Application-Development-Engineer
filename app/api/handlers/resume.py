"""个人简历接口：整份 JSON 读写 + 照片 + 打印导出。"""
from __future__ import annotations

import base64

from app import config
from app.api.context import ApiError, Ctx
from app.repositories import resume_repo
from app.services import resume_export

MAX_PHOTO = 5 * 1024 * 1024
ALLOWED_EXT = ("png", "jpg", "jpeg", "webp")


def get_resume(ctx: Ctx) -> dict:
    return resume_repo.get()


def save_resume(ctx: Ctx) -> dict:
    data = ctx.b("data")
    if not isinstance(data, dict):
        raise ApiError("简历数据格式不对")
    return resume_repo.save(data)


def upload_photo(ctx: Ctx) -> dict:
    raw = ctx.b("content") or ""
    ext = (ctx.b("ext") or "png").lower().lstrip(".")
    if ext not in ALLOWED_EXT:
        raise ApiError("只支持 png / jpg / webp")
    try:
        data = base64.b64decode(raw)
    except (ValueError, TypeError):
        raise ApiError("照片数据解析失败")
    if len(data) > MAX_PHOTO:
        raise ApiError("照片不能超过 5MB")
    path = config.resume_dir() / f"photo.{ext}"
    path.write_bytes(data)
    return {"path": f"resume/photo.{ext}", "size": len(data)}


def export_html(ctx: Ctx) -> dict:
    data = resume_repo.get()["data"]
    return {"html": resume_export.build_html(data)}
