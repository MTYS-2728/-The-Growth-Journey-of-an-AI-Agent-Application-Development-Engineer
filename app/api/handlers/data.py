"""数据管理接口。"""
from __future__ import annotations

import json
from pathlib import Path

from app import config
from app.api.context import ApiError, Ctx
from app.services import backup


def backup_data(ctx: Ctx) -> dict:
    try:
        return backup.backup()
    except (OSError, ValueError) as exc:
        raise ApiError("数据库备份失败，请检查磁盘空间和目录权限", "BACKUP_FAILED", 500) from exc


def backup_list(ctx: Ctx) -> dict:
    return backup.backup_info()


def export_file(ctx: Ctx) -> dict:
    return backup.export_file()


def list_files(ctx: Ctx) -> dict:
    folder = config.data_dir() / "exports"
    items = []
    if folder.exists():
        for path in sorted(folder.glob("*.json"), reverse=True)[:20]:
            stat = path.stat()
            items.append({
                "name": path.name,
                "size": stat.st_size,
                "mtime": __import__("datetime").datetime.fromtimestamp(
                    stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
            })
    return {"items": items}


def import_file(ctx: Ctx) -> dict:
    """两种来源：exports 里的文件名，或前端直接传上来的 JSON 文本。"""
    mode = ctx.b("mode") or "merge"
    if mode not in ("merge", "replace"):
        raise ApiError("mode 只能为 merge 或 replace")

    raw = ctx.b("content")
    if raw:
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            raise ApiError("文件不是合法的 JSON") from None
    else:
        name = Path(str(ctx.b("name") or "")).name
        if not name:
            raise ApiError("缺少文件名")
        path = config.data_dir() / "exports" / name
        if not path.exists():
            raise ApiError("导出文件不存在", "NOT_FOUND", 404)
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            raise ApiError("文件不是合法的 JSON") from None

    snapshot = None
    if mode == "replace":
        # 覆盖导入会先清空，执行前强制留一份快照
        try:
            snapshot = backup.backup()["name"]
        except (OSError, ValueError) as exc:
            raise ApiError("未能保存导入前快照，覆盖导入已取消", "BACKUP_FAILED", 500) from exc

    try:
        stats = backup.import_payload(payload, mode)
    except ValueError as exc:
        raise ApiError(str(exc)) from exc
    return {"stats": stats, "mode": mode, "snapshot": snapshot}


def reset_data(ctx: Ctx) -> dict:
    mode = ctx.b("mode") or "progress"
    if mode not in ("progress", "factory"):
        raise ApiError("mode 只能为 progress 或 factory")
    return backup.reset(mode)


def data_stats(ctx: Ctx) -> dict:
    return backup.stats()
