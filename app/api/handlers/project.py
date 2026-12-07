"""个人项目接口。"""
from __future__ import annotations

from app.api.context import ApiError, Ctx
from app.repositories import project_repo, tech_repo
from app.services import project as project_service

STATUS_LABELS = ["构思中", "开发中", "已完成"]


def _status(value) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return 0
    return n if 0 <= n <= 2 else 0


def _tech_ids(value) -> list[int]:
    if isinstance(value, str):
        value = [x for x in value.split(",") if x.strip()]
    out = []
    for x in (value or []):
        try:
            out.append(int(x))
        except (TypeError, ValueError):
            continue
    return out


def _shape(row) -> dict:
    ids = _tech_ids(row["tech_ids"])
    techs = []
    for tid in ids:
        tech = tech_repo.get(tid)
        if tech:
            techs.append({"id": tech["id"], "name": tech["name"]})
    status = row["status"] if 0 <= row["status"] <= 2 else 0
    return {
        "id": row["id"],
        "name": row["name"],
        "intro": row["intro"] or "",
        "role": row["role"] or "",
        "status": status,
        "status_label": STATUS_LABELS[status],
        "link": row["link"] or "",
        "highlights": row["highlights"] or "",
        "techs": techs,
        "tech_ids": ids,
        "sort_order": row["sort_order"],
        "dir": row["dir"] or project_service.rel_dir(row["id"]),
        "created_at": (row["created_at"] or "")[:10],
        "updated_at": (row["updated_at"] or "")[:16].replace("T", " "),
        "files": project_service.list_files(row["id"]),
        "doc": project_service.doc_status(row["id"]),
    }


def list_items(ctx: Ctx) -> dict:
    return {"items": [_shape(row) for row in project_repo.list_all()]}


def create_item(ctx: Ctx) -> dict:
    name = (ctx.b("name") or "").strip()
    if not name:
        raise ApiError("项目名称不能为空")
    if len(name) > 40:
        raise ApiError("项目名称请控制在 40 字以内")
    ids = _tech_ids(ctx.b("tech_ids"))
    pid = project_repo.create(
        name=name,
        intro=ctx.b("intro") or "",
        role=ctx.b("role") or "",
        tech_ids=",".join(str(x) for x in ids),
        status=_status(ctx.b("status")),
        link=ctx.b("link") or "",
        highlights=ctx.b("highlights") or "",
    )
    docs = project_service.ensure(pid, name)
    project_repo.update(pid, dir=docs["dir"])
    return {"id": pid, "dir": docs["dir"], "doc": docs["doc"]}


def update_item(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    row = project_repo.get(pid)
    if not row:
        raise ApiError("项目不存在", "NOT_FOUND", 404)
    fields = {}
    for key in ("intro", "role", "link", "highlights"):
        value = ctx.b(key)
        if value is not None:
            fields[key] = str(value)
    name = ctx.b("name")
    if name is not None:
        name = name.strip()
        if not name:
            raise ApiError("项目名称不能为空")
        if len(name) > 40:
            raise ApiError("项目名称请控制在 40 字以内")
        fields["name"] = name
    tech_ids = ctx.b("tech_ids")
    if tech_ids is not None:
        fields["tech_ids"] = ",".join(str(x) for x in _tech_ids(tech_ids))
    status = ctx.b("status")
    if status is not None:
        fields["status"] = _status(status)
    project_repo.update(pid, **fields)
    return {"id": pid}


def delete_item(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    if not project_repo.get(pid):
        raise ApiError("项目不存在", "NOT_FOUND", 404)
    # 资料目录不直接销毁：挪到 _已删除 归档，误删还能找回来
    try:
        project_service.archive(pid)
    except OSError:
        pass
    project_repo.delete(pid)
    return {"id": pid}


def reorder(ctx: Ctx) -> dict:
    ids = _tech_ids(ctx.b("ids"))
    if not ids:
        raise ApiError("请提供排序后的项目 id 列表")
    project_repo.reorder(ids)
    return {"count": len(ids)}


def files(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    if not project_repo.get(pid):
        raise ApiError("项目不存在", "NOT_FOUND", 404)
    return {"items": project_service.list_files(pid)}


def read_file(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    name = ctx.q("name", "") or project_service.DOC_NAME
    try:
        return {"name": name, "content": project_service.read_text(pid, name)}
    except FileNotFoundError:
        raise ApiError("文件不存在", "NOT_FOUND", 404)


def save_file(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    if not project_repo.get(pid):
        raise ApiError("项目不存在", "NOT_FOUND", 404)
    name = ctx.b("name") or project_service.DOC_NAME
    content = ctx.b("content") or ""
    return project_service.save_text(pid, name, content)


def upload(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    if not project_repo.get(pid):
        raise ApiError("项目不存在", "NOT_FOUND", 404)
    name = ctx.b("name") or ""
    b64 = ctx.b("content") or ""
    if not name or not b64:
        raise ApiError("缺少文件名或内容")
    try:
        return project_service.save_binary(pid, name, b64)
    except ValueError as exc:
        raise ApiError(str(exc))


def remove_file(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    name = ctx.b("name") or ""
    if not name:
        raise ApiError("缺少文件名")
    project_service.delete_file(pid, name)
    return {"name": name}


def _wrap_open(fn, *args) -> dict:
    try:
        return fn(*args)
    except FileNotFoundError as exc:
        raise ApiError(str(exc) or "文件不存在", "NOT_FOUND", 404) from exc
    except ValueError as exc:
        raise ApiError(str(exc), "BAD_PATH", 400) from exc
    except OSError as exc:
        raise ApiError(f"无法调用系统程序打开：{exc}", "OPEN_FAILED", 500) from exc


def reveal_folder(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    if not project_repo.get(pid):
        raise ApiError("项目不存在", "NOT_FOUND", 404)
    return _wrap_open(project_service.reveal_folder, pid)


def open_file(ctx: Ctx) -> dict:
    pid = int(ctx.params[0])
    if not project_repo.get(pid):
        raise ApiError("项目不存在", "NOT_FOUND", 404)
    name = ctx.b("name") or ""
    if not name:
        raise ApiError("缺少文件名")
    return _wrap_open(project_service.open_file, pid, name)
