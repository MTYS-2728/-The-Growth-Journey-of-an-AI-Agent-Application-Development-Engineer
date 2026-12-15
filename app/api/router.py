"""极简路由：正则匹配 + 统一响应信封。"""
from __future__ import annotations

import json
import re
import traceback
from typing import Callable

from app.api.context import ApiError, Ctx
from app.api.handlers import (ai, dashboard, data, domain, hobby, library, meta,
                              point, project, resume, settings, tech, todo)

Route = tuple[str, re.Pattern, Callable[[Ctx], object]]

ROUTES: list[Route] = [
    ("GET", re.compile(r"^/api/meta$"), meta.info),
    ("GET", re.compile(r"^/api/dashboard$"), dashboard.get),
    ("GET", re.compile(r"^/api/dashboard/trend$"), dashboard.trend),

    ("GET", re.compile(r"^/api/todos$"), todo.list_items),
    ("POST", re.compile(r"^/api/todos$"), todo.create_item),
    ("PATCH", re.compile(r"^/api/todos/(\d+)$"), todo.patch_item),
    ("DELETE", re.compile(r"^/api/todos/(\d+)$"), todo.delete_item),

    ("GET", re.compile(r"^/api/points$"), point.list_items),
    ("POST", re.compile(r"^/api/points$"), point.create_item),
    ("PATCH", re.compile(r"^/api/points/(\d+)$"), point.patch_item),
    ("DELETE", re.compile(r"^/api/points/(\d+)$"), point.delete_item),
    ("POST", re.compile(r"^/api/points/(\d+)/status$"), point.set_status),

    ("GET", re.compile(r"^/api/domains$"), domain.list_items),
    ("POST", re.compile(r"^/api/domains$"), domain.create_item),
    ("PUT", re.compile(r"^/api/domains/([A-Za-z0-9_]+)$"), domain.update_item),
    ("DELETE", re.compile(r"^/api/domains/([A-Za-z0-9_]+)$"), domain.delete_item),

    ("GET", re.compile(r"^/api/techs$"), tech.list_items),
    ("POST", re.compile(r"^/api/techs$"), tech.create_item),
    ("PUT", re.compile(r"^/api/techs/(\d+)$"), tech.update_item),
    ("DELETE", re.compile(r"^/api/techs/(\d+)$"), tech.delete_item),
    ("POST", re.compile(r"^/api/techs/(\d+)/status$"), tech.bulk_status),

    ("GET", re.compile(r"^/api/settings$"), settings.get),
    ("PUT", re.compile(r"^/api/settings$"), settings.put),
    ("POST", re.compile(r"^/api/settings/reset$"), settings.reset),
    ("GET", re.compile(r"^/api/score/preview$"), settings.preview),

    ("POST", re.compile(r"^/api/data/backup$"), data.backup_data),
    ("GET", re.compile(r"^/api/data/backups$"), data.backup_list),
    ("POST", re.compile(r"^/api/data/export_file$"), data.export_file),
    ("GET", re.compile(r"^/api/data/files$"), data.list_files),
    ("POST", re.compile(r"^/api/data/import_file$"), data.import_file),
    ("GET", re.compile(r"^/api/library/tree$"), library.tree),
    ("GET", re.compile(r"^/api/library/file$"), library.read_file),
    ("PUT", re.compile(r"^/api/library/file$"), library.save_file),
    ("POST", re.compile(r"^/api/library/upload$"), library.upload),
    ("POST", re.compile(r"^/api/library/open$"), library.open_file),
    ("POST", re.compile(r"^/api/library/remove$"), library.remove_file),
    ("GET", re.compile(r"^/api/library/stats$"), library.stats),
    ("POST", re.compile(r"^/api/library/reveal$"), library.reveal),
    ("GET", re.compile(r"^/api/library/tech/(\d+)$"), library.tech_docs),
    ("POST", re.compile(r"^/api/library/tech/(\d+)/new$"), library.create_file),
    ("POST", re.compile(r"^/api/library/purge-templates$"), library.purge_templates),
    ("POST", re.compile(r"^/api/library/rename$"), library.rename),
    ("GET", re.compile(r"^/api/library/xmind$"), library.xmind),

    ("GET", re.compile(r"^/api/projects$"), project.list_items),
    ("POST", re.compile(r"^/api/projects$"), project.create_item),
    ("POST", re.compile(r"^/api/projects/reorder$"), project.reorder),
    ("PUT", re.compile(r"^/api/projects/(\d+)$"), project.update_item),
    ("DELETE", re.compile(r"^/api/projects/(\d+)$"), project.delete_item),
    ("GET", re.compile(r"^/api/projects/(\d+)/files$"), project.files),
    ("GET", re.compile(r"^/api/projects/(\d+)/file$"), project.read_file),
    ("PUT", re.compile(r"^/api/projects/(\d+)/file$"), project.save_file),
    ("POST", re.compile(r"^/api/projects/(\d+)/upload$"), project.upload),
    ("POST", re.compile(r"^/api/projects/(\d+)/remove$"), project.remove_file),
    ("POST", re.compile(r"^/api/projects/(\d+)/reveal$"), project.reveal_folder),
    ("POST", re.compile(r"^/api/projects/(\d+)/open$"), project.open_file),

    ("GET", re.compile(r"^/api/resume$"), resume.get_resume),
    ("PUT", re.compile(r"^/api/resume$"), resume.save_resume),
    ("POST", re.compile(r"^/api/resume/photo$"), resume.upload_photo),
    ("GET", re.compile(r"^/api/resume/export$"), resume.export_html),

    ("GET", re.compile(r"^/api/hobbies$"), hobby.list_items),
    ("POST", re.compile(r"^/api/hobbies$"), hobby.create_item),
    ("PATCH", re.compile(r"^/api/hobbies/(\d+)$"), hobby.patch_item),
    ("DELETE", re.compile(r"^/api/hobbies/(\d+)$"), hobby.delete_item),
    ("POST", re.compile(r"^/api/hobbies/(\d+)/review$"), hobby.review_item),

    ("GET", re.compile(r"^/api/ai/status$"), ai.status),
    ("POST", re.compile(r"^/api/ai/review$"), ai.review),
    ("POST", re.compile(r"^/api/ai/stability$"), ai.stability),
    ("POST", re.compile(r"^/api/ai/calibrate$"), ai.calibrate),
    ("GET", re.compile(r"^/api/ai/history$"), ai.history),
    ("GET", re.compile(r"^/api/ai/history/(\d+)$"), ai.history_detail),
    ("GET", re.compile(r"^/api/ai/kb$"), ai.kb_list),
    ("GET", re.compile(r"^/api/ai/kb/([^/]+)$"), ai.kb_read),
    ("PUT", re.compile(r"^/api/ai/kb$"), ai.kb_save),
    ("DELETE", re.compile(r"^/api/ai/kb/([^/]+)$"), ai.kb_delete),

    ("POST", re.compile(r"^/api/data/reset$"), data.reset_data),
    ("GET", re.compile(r"^/api/data/stats$"), data.data_stats),
]


_TRACK_PREFIXES = ("/api/points", "/api/techs", "/api/domains",
                   "/api/settings", "/api/data")


def _record_snapshot(method: str, path: str) -> None:
    """完成度 / 评分参数变化后记一条整体分快照；失败不影响主请求。"""
    if method not in ("POST", "PUT", "PATCH", "DELETE"):
        return
    if not any(path.startswith(p) for p in _TRACK_PREFIXES):
        return
    try:
        from app.services import score_history

        score_history.record()
    except Exception:  # noqa: BLE001
        pass


def dispatch(method: str, path: str, query: dict, body: dict) -> tuple[int, dict]:
    for verb, pattern, handler in ROUTES:
        if verb != method:
            continue
        match = pattern.match(path)
        if not match:
            continue
        try:
            data = handler(Ctx(match.groups(), query, body))
        except ApiError as exc:
            return exc.status, {"ok": False,
                                "error": {"code": exc.code, "message": exc.message}}
        except (TypeError, ValueError, KeyError, AttributeError) as exc:
            # 用户输入类型/结构不对：属于请求问题，不该 500，也别把 Python 异常抛给前端
            traceback.print_exc()
            return 400, {"ok": False,
                         "error": {"code": "BAD_INPUT",
                                   "message": "请求参数格式不对，请检查输入"}}
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            return 500, {"ok": False,
                         "error": {"code": "INTERNAL",
                                   "message": "服务器内部错误，请重试"}}
        _record_snapshot(method, path)
        return 200, {"ok": True, "data": data}
    return 404, {"ok": False, "error": {"code": "NOT_FOUND",
                                        "message": f"未找到接口 {path}"}}


def dumps(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")
