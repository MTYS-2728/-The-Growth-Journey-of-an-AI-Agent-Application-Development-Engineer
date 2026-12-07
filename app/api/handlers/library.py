"""资料库接口（知识点资料 / 笔记）。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.services import library


def _wrap(fn, *args):
    try:
        return fn(*args)
    except FileNotFoundError as exc:
        raise ApiError(str(exc) or "文件不存在", "NOT_FOUND", 404) from exc
    except ValueError as exc:
        raise ApiError(str(exc), "BAD_PATH", 400) from exc


def tree(ctx: Ctx) -> dict:
    return library.tree()


def read_file(ctx: Ctx) -> dict:
    return _wrap(library.read, ctx.q("path", "") or "")


def save_file(ctx: Ctx) -> dict:
    return _wrap(library.save, ctx.b("path") or "", ctx.b("content") or "")


def reveal(ctx: Ctx) -> dict:
    return _wrap(library.reveal, ctx.b("path") or "")


def upload(ctx: Ctx) -> dict:
    return _wrap(library.save_upload,
                 ctx.b("dir") or "", ctx.b("name") or "", ctx.b("data") or "")


def open_file(ctx: Ctx) -> dict:
    return _wrap(library.open_with_system, ctx.b("path") or "")


def remove_file(ctx: Ctx) -> dict:
    return _wrap(library.remove_attachment, ctx.b("path") or "")


def stats(ctx: Ctx) -> dict:
    return library.stats()


def xmind(ctx: Ctx) -> dict:
    return _wrap(library.xmind_outline, ctx.q("path", "") or "")


def tech_docs(ctx: Ctx) -> dict:
    info = library.tech_files(int(ctx.params[0]))
    if not info:
        raise ApiError("技术栈不存在", "NOT_FOUND", 404)
    return info


def rename(ctx: Ctx) -> dict:
    try:
        return library.rename_file(ctx.b("path") or "", ctx.b("name") or "")
    except FileNotFoundError as exc:
        raise ApiError("文件不存在", "NOT_FOUND", 404) from exc
    except FileExistsError as exc:
        raise ApiError(str(exc), "EXISTS", 409) from exc
    except ValueError as exc:
        raise ApiError(str(exc), "BAD_NAME", 400) from exc


def purge_templates(ctx: Ctx) -> dict:
    """清掉旧版遗留的空资料 / 笔记模板（只删模板原样，有内容的一律保留）。"""
    return {"removed": library.purge_empty_templates()}


def create_file(ctx: Ctx) -> dict:
    tech_id = int(ctx.params[0])
    try:
        return library.create_tech_file(tech_id, ctx.b("name") or "")
    except LookupError as exc:
        raise ApiError(str(exc), "NOT_FOUND", 404) from exc
    except FileExistsError as exc:
        raise ApiError(str(exc), "EXISTS", 409) from exc
    except ValueError as exc:
        raise ApiError(str(exc), "BAD_NAME", 400) from exc
