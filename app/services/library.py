"""资料库：领域 / 技术栈 / 资料·笔记。

学习资料和笔记挂在**技术栈**上（一个技术栈一套），知识点只作为清单条目，
不再为每个知识点单独建目录。
"""
from __future__ import annotations

import os
import re
import subprocess
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from app import config
from app.db.connection import query

DOC_NAME = "资料.md"
NOTE_NAME = "笔记.md"
UNCATEGORIZED = "_未分类"

UPLOAD_EXTS = {".md", ".txt", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp",
               ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".zip", ".rar",
               ".xmind", ".json", ".csv", ".log", ".py", ".js", ".css", ".html", ".sql"}
MAX_UPLOAD = 20 * 1024 * 1024
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}

_BAD_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')


@lru_cache(maxsize=8)
def _resolved_root(path_str: str) -> Path:
    return Path(path_str).resolve()


def _root() -> Path:
    """根目录按路径缓存 resolve 结果：Windows 上每次约 2ms，
    而资料树里每个文件节点都会调用一次。"""
    return _resolved_root(str(config.library_dir()))


_WIN_RESERVED = {"con", "prn", "aux", "nul",
                 *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def _safe(name: str, limit: int = 48) -> str:
    cleaned = _BAD_CHARS.sub("-", str(name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    if not cleaned:
        cleaned = "未命名"
    # CON / NUL 这类 Windows 保留名在系统里是设备：exists() 会误报「已存在」，加下划线避开
    if cleaned.split(".")[0].lower() in _WIN_RESERVED:
        cleaned = f"_{cleaned}"
    return cleaned[:limit]


def _safe_file_name(name: str, limit: int = 48) -> str:
    """清洗文件名但保住后缀：不能把长名字截断成没有 .md 的样子。"""
    raw = str(name or "").strip()
    if not raw:
        raise ValueError("文件名不能为空")
    stem, ext = os.path.splitext(raw)
    if not ext:
        return _safe(raw, limit)
    return f"{_safe(stem, max(1, limit - len(ext)))[:limit - len(ext)]}{ext.lower()[:16]}"


def _resolve(rel: str) -> Path:
    rel = (rel or "").replace("\\", "/").strip("/")
    root = _root()
    target = (root / rel).resolve() if rel else root
    if target != root and not target.is_relative_to(root):
        raise ValueError("路径不合法")
    return target


def _rel(path: Path) -> str:
    return path.relative_to(_root()).as_posix()


# ---------------------------------------------------------------- 目录维护
def _tech_rows() -> list[dict]:
    return [dict(r) for r in query(
        "SELECT t.id, t.name, d.name AS domain_name"
        " FROM tech t LEFT JOIN domain d ON d.code = t.domain"
        " ORDER BY d.sort_order, t.sort_order, t.id"
    )]


def tech_dir_of(row: dict) -> str:
    domain = _safe(row.get("domain_name") or "未分类领域", 24)
    tech = _safe(row["name"], 32)
    return f"{domain}/{tech}"


def rename_domain_dir(old_name: str, new_name: str) -> bool:
    """领域改名时同步移动资料目录；目录不存在则跳过。"""
    root = _root()
    src = root / _safe(old_name, 24)
    dst = root / _safe(new_name, 24)
    if src == dst or not src.is_dir():
        return False
    if dst.exists():
        raise ValueError(f"资料库里已经有同名目录「{new_name}」，请换一个名字")
    src.rename(dst)
    return True


def rename_tech_dir(domain_name: str, old_name: str, new_name: str) -> bool:
    """技术栈改名时同步移动它的资料目录。"""
    base = _root() / _safe(domain_name, 24)
    src = base / _safe(old_name, 32)
    dst = base / _safe(new_name, 32)
    if src == dst or not src.is_dir():
        return False
    if dst.exists():
        raise ValueError(f"这个领域下已经有同名资料目录「{new_name}」")
    src.rename(dst)
    return True


def _tech_files_of(folder: Path) -> list[dict]:
    """列出目录里真实存在的文件；不再区分「资料 / 笔记」，一视同仁。"""
    if not folder.is_dir():
        return []
    out = []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return []
    for path in entries:
        if path.name.startswith(".") or path.name.startswith("~$"):
            continue
        try:
            if not path.is_file():
                continue
            node = _file_node(path)
        except OSError:
            continue          # 用户在资源管理器里同时删/移，跳过这一项而不是整个 500
        out.append(node)
    return out


def _tech_dir_info(row: dict) -> dict:
    """只读：返回目录与实际文件列表，绝不建目录、绝不写模板。"""
    rel_dir = tech_dir_of(row)
    folder = _root() / rel_dir
    return {
        "dir": rel_dir,
        "exists": folder.is_dir(),
        "files": _tech_files_of(folder),
    }


def _is_untouched_template(text: str) -> bool:
    """判断文件是否还是模板原样：只有标题 / 空章节 / 空列表项，没有任何正文。"""
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith("# ") or s.startswith("## ") or s.startswith("> "):
            continue
        if s in ("-", "```"):
            continue
        return False
    return True


def purge_empty_templates() -> int:
    """清理旧版遗留的空「资料.md / 笔记.md」，保留一切用户写过内容的文件。

    只认这两个固定名字、只认模板原样：自定义文件（如「VUE3实战手册.md」）
    和任何有正文的文件都不碰。
    """
    removed = 0
    for path in list(_root().rglob("*")):
        if path.name not in (DOC_NAME, NOTE_NAME) or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        if _is_untouched_template(text):
            try:
                path.unlink()
                removed += 1
            except OSError:
                continue
    return removed


def ensure_all() -> dict:
    """启动时归档旧目录 + 清掉旧版重建的空模板；绝不新建任何资料文件。"""
    _archive_legacy()
    removed = purge_empty_templates()
    return {"created": 0, "removed": removed, "techs": len(_tech_rows())}


def ensure_for_tech(tech_id: int) -> dict:
    for row in _tech_rows():
        if row["id"] == tech_id:
            return _tech_dir_info(row)
    return {}


def tech_files(tech_id: int) -> dict:
    return ensure_for_tech(tech_id)


def create_tech_file(tech_id: int, name: str) -> dict:
    """按需新建 .md 文件，名字完全由用户决定，不再套「资料 / 笔记」模板。"""
    row = next((r for r in _tech_rows() if r["id"] == tech_id), None)
    if not row:
        raise LookupError("技术栈不存在")
    name = _safe_file_name(name, 48)
    if not name.lower().endswith(".md"):
        raise ValueError("只能新建 .md 文件，其他类型请用上传")
    folder = _root() / tech_dir_of(row)
    target = folder / name
    if target.exists():
        raise FileExistsError(f"「{name}」已经存在")
    folder.mkdir(parents=True, exist_ok=True)
    target.write_text(f"# {target.stem}\n\n", encoding="utf-8", newline="\n")
    return {"path": _rel(target), "name": name, "dir": _rel(folder)}


def _archive_legacy() -> None:
    root = _root()
    target = root / UNCATEGORIZED
    for name in ("study", "notes"):
        src = root / name
        if not src.is_dir():
            continue
        try:
            target.mkdir(parents=True, exist_ok=True)
            dest = target / name
            if dest.exists():
                for item in list(src.rglob("*")):
                    if item.is_file():
                        out = dest / item.relative_to(src)
                        out.parent.mkdir(parents=True, exist_ok=True)
                        if not out.exists():
                            out.write_bytes(item.read_bytes())
                _rmdir_quiet(src)
            else:
                src.rename(dest)
        except OSError:
            continue


def _rmdir_quiet(path: Path) -> None:
    for item in sorted(path.rglob("*"), reverse=True):
        try:
            item.rmdir() if item.is_dir() else item.unlink()
        except OSError:
            pass
    try:
        path.rmdir()
    except OSError:
        pass


# ---------------------------------------------------------------- 树
def _file_node(path: Path) -> dict:
    st = path.stat()
    return {"name": path.name, "path": _rel(path), "type": "file",
            "size": st.st_size,
            "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%m-%d %H:%M")}


def tree() -> dict:
    root = _root()
    groups: dict[str, dict] = {}

    for row in _tech_rows():
        domain = row.get("domain_name") or "未分类领域"
        rel_dir = tech_dir_of(row)
        group = groups.setdefault(domain, {"key": domain, "label": domain,
                                           "path": _safe(domain, 24), "type": "dir",
                                           "children": []})
        files = _tech_files_of(root / rel_dir)

        group["children"].append({
            "name": row["name"], "path": rel_dir, "type": "dir",
            "children": files, "tech_id": row["id"],
        })

    result = list(groups.values())

    docs = config.docs_dir()
    if docs.is_dir():
        kids = _walk_tree(docs)
        if kids:
            result.insert(0, {"key": "_docs", "label": "软件说明", "path": "_说明",
                              "type": "dir", "children": kids})

    legacy = root / UNCATEGORIZED
    if legacy.is_dir():
        kids = _walk_tree(legacy)
        if kids:
            result.append({"key": UNCATEGORIZED, "label": "未分类（旧版资料）",
                           "path": UNCATEGORIZED, "type": "dir", "children": kids})
    return {"groups": result}


def _walk_tree(path: Path, depth: int = 0) -> list[dict]:
    if depth > 6:
        return []
    items = []
    try:
        entries = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    except OSError:
        return []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            if entry.is_dir():
                items.append({"name": entry.name, "path": _rel(entry), "type": "dir",
                              "children": _walk_tree(entry, depth + 1)})
            elif entry.is_file() and not entry.name.startswith("~$"):
                # 除 .md 外的附件（图片 / PDF / XMind / 压缩包…）也要出现在目录里，
                # 否则用户把文件放进资料库却看不到。
                items.append(_file_node(entry))
        except OSError:
            continue          # 遍历期间文件被外部删掉
    return items


# ---------------------------------------------------------------- 读写
_TEXT_SUFFIXES = {
    ".md", ".txt", ".json", ".csv", ".log", ".py", ".js", ".css", ".html", ".sql",
    ".xml", ".yml", ".yaml", ".ini", ".bat", ".sh", ".java", ".c", ".cpp", ".h",
    ".ts", ".vue", ".go", ".rs", ".toml",
}
_TEXT_MAX = 2 * 1024 * 1024


def _decode_text(path: Path) -> str:
    """兼容 WPS/记事本另存的 UTF-8 BOM 与 GBK 中文 md，避免整篇乱码。"""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "gb18030"):
        try:
            # 统一换行：Windows 记事本写出的 CRLF 进来就归一，避免保存一次多一层 \r
            return raw.decode(enc).replace("\r\n", "\n").replace("\r", "\n")
        except UnicodeDecodeError:
            continue
    raise ValueError("文件不是 UTF-8 / GBK 文本编码，无法预览")


def read(rel: str) -> dict:
    path = _resolve(rel)
    if not path.is_file():
        raise FileNotFoundError("文件不存在")
    if path.suffix.lower() not in _TEXT_SUFFIXES:
        raise ValueError("这个类型不是文本文件，无法按文本预览")
    if path.stat().st_size > _TEXT_MAX:
        raise ValueError("文件超过 2MB，请用系统程序打开")
    return {
        "path": _rel(path),
        "name": path.name,
        "content": _decode_text(path),
        "mtime": datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
    }


# 可在软件内直接渲染的二进制类型
_PREVIEW_BINARY = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg", ".pdf"}


def read_binary(rel: str) -> tuple[bytes, str]:
    """给 <img> / <iframe> 用的原始字节流，只允许图片与 PDF。"""
    import mimetypes

    path = _resolve(rel)
    if not path.is_file():
        raise FileNotFoundError("文件不存在")
    if path.suffix.lower() not in _PREVIEW_BINARY:
        raise ValueError("这个类型不支持直接预览")
    if path.stat().st_size > 80 * 1024 * 1024:
        raise ValueError("文件太大，请用系统程序打开")
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if ctype.startswith("text/"):
        ctype += "; charset=utf-8"
    return path.read_bytes(), ctype


def _walk_topic(topic: dict, level: int, out: list) -> None:
    if len(out) > 4000:
        return
    title = str(topic.get("title") or "").strip()
    if title:
        out.append({"level": level, "title": title})
    for child in ((topic.get("children") or {}).get("attached") or []):
        _walk_topic(child, level + 1, out)


def _walk_xml_topic(node, level: int, out: list) -> None:
    if len(out) > 4000:
        return
    title_el = node.find("title")
    title = (title_el.text or "").strip() if title_el is not None else ""
    if title:
        out.append({"level": level, "title": title})
    for topic in node.findall("children/topics/topic"):
        _walk_xml_topic(topic, level + 1, out)


def xmind_outline(rel: str) -> dict:
    """把 .xmind（本质是 zip）里的脑图标题读出来，软件内给一份只读大纲。"""
    import json as _json
    import zipfile
    from xml.etree import ElementTree

    path = _resolve(rel)
    if not path.is_file():
        raise FileNotFoundError("文件不存在")
    if path.suffix.lower() != ".xmind":
        raise ValueError("不是 XMind 文件")

    items: list[dict] = []
    try:
        with zipfile.ZipFile(path) as zf:
            names = set(zf.namelist())
            if "content.json" in names:
                sheets = _json.loads(zf.read("content.json").decode("utf-8"))
                for sheet in (sheets if isinstance(sheets, list) else [sheets]):
                    items.append({"level": 0, "title": str(sheet.get("title") or "画布")})
                    _walk_topic(sheet.get("rootTopic") or {}, 1, items)
            elif "content.xml" in names:
                root = ElementTree.fromstring(zf.read("content.xml"))
                for sheet in root.iter("sheet"):
                    name_el = sheet.find("title")
                    items.append({"level": 0,
                                  "title": (name_el.text if name_el is not None else None) or "画布"})
                    for topic in sheet.findall("topic"):
                        _walk_xml_topic(topic, 1, items)
            else:
                raise ValueError("这个 XMind 文件里没有可读内容")
    except zipfile.BadZipFile:
        raise ValueError("不是有效的 XMind 文件") from None

    if not items:
        raise ValueError("这个 XMind 文件里没有可读内容")
    return {"items": items, "total": len(items)}


def save(rel: str, content: str) -> dict:
    if not (rel or "").strip():
        raise ValueError("请指定要保存的文件路径")
    # 与读取上限保持一致：长文档（例如整本 408 资料）也能保存，不然只能看不能改
    if len(content.encode("utf-8")) > _TEXT_MAX:
        raise ValueError("文件太大（上限 2MB）")
    path = _resolve(rel)
    if path.exists() and path.is_dir():
        raise ValueError("目标是文件夹")
    if path.suffix.lower() != ".md":
        raise ValueError("只支持 .md 文件")
    path.parent.mkdir(parents=True, exist_ok=True)
    # 原子写：先写临时文件再替换，写到一半崩溃也不会把原文档截断
    content = content.replace("\r\n", "\n").replace("\r", "\n")
    tmp = path.with_name(f".{path.name}.tmp")
    try:
        # 显式 newline="\n"：Windows 默认会把 \n 翻成 \r\n，读回来就与编辑器内容不一致
        tmp.write_text(content, encoding="utf-8", newline="\n")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass
    return {"path": _rel(path), "size": path.stat().st_size}


def reveal(rel: str) -> dict:
    target = _resolve(rel)
    folder = target if target.is_dir() else target.parent
    if not folder.exists():
        raise FileNotFoundError("目录不存在")
    if os.name == "nt":
        subprocess.Popen(["explorer", str(folder)])
    return {"path": _rel(folder)}


def open_with_system(rel: str) -> dict:
    path = _resolve(rel)
    if not path.is_file():
        raise FileNotFoundError("文件不存在")
    if os.name == "nt":
        os.startfile(str(path))  # noqa: S606
    else:
        subprocess.Popen(["xdg-open", str(path)])
    return {"path": _rel(path)}


def save_upload(rel_dir: str, filename: str, data_b64: str) -> dict:
    import base64
    import binascii

    if not rel_dir:
        raise ValueError("请先选一个技术栈")
    folder = _resolve(rel_dir)
    if not folder.is_dir():
        # 新建技术栈时目录还没建：只要它确实是某个技术栈的目录，就现场建出来
        norm = (rel_dir or "").replace("\\", "/").strip("/")
        known = {tech_dir_of(r) for r in _tech_rows()}
        if norm not in known:
            raise ValueError("技术栈目录不存在")
        folder.mkdir(parents=True, exist_ok=True)
    filename = str(filename or "").strip()
    if not filename:
        raise ValueError("文件名不能为空")
    safe = _safe(Path(filename).stem, 60) + Path(filename).suffix.lower()
    suffix = Path(safe).suffix.lower()
    if suffix not in UPLOAD_EXTS:
        raise ValueError(f"不支持的文件类型：{suffix or '无扩展名'}")
    try:
        raw = base64.b64decode(data_b64 or "", validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("文件内容解析失败") from exc
    if not raw:
        raise ValueError("文件是空的")
    if len(raw) > MAX_UPLOAD:
        raise ValueError("文件超过 20MB")

    target = folder / safe
    if target.exists():
        stem, ext = target.stem, target.suffix
        found = None
        for index in range(2, 200):
            candidate = folder / f"{stem}-{index}{ext}"
            if not candidate.exists():
                found = candidate
                break
        if found is None:
            raise ValueError("同名文件太多了，请先整理一下再上传")
        target = found
    target.write_bytes(raw)
    return {"path": _rel(target), "name": target.name, "size": len(raw)}


def remove_attachment(rel: str) -> dict:
    """删除资料库里的任意文件；资料 / 笔记也允许删，想建再建。"""
    path = _resolve(rel)
    if not path.is_file():
        raise FileNotFoundError("文件不存在")
    if path.parent == _root():
        raise ValueError("不能删除资料库根目录的文件")
    rel_dir = _rel(path.parent)
    path.unlink()
    return {"path": rel, "dir": rel_dir}


def rename_file(rel: str, new_name: str) -> dict:
    """原地重命名（只改文件名，不换目录）。扩展名没写就沿用原来的。"""
    path = _resolve(rel)
    if not path.is_file():
        raise FileNotFoundError("文件不存在")
    if path.parent == _root():
        raise ValueError("不能重命名资料库根目录的文件")
    cleaned = _safe_file_name(new_name, 48)
    if not cleaned:
        raise ValueError("文件名不能为空")
    if "." not in cleaned:
        cleaned = f"{cleaned}{path.suffix}"
    if not cleaned.lower().endswith(".md") and path.suffix.lower() == ".md":
        raise ValueError("md 文件请保留 .md 后缀")
    target = path.parent / cleaned
    if target == path:
        return {"path": rel, "name": cleaned, "dir": _rel(path.parent)}
    if target.exists():
        raise FileExistsError(f"「{cleaned}」已经存在")
    path.rename(target)
    return {"path": _rel(target), "name": cleaned, "dir": _rel(target.parent)}


def archive_tech_dir(tech_id: int) -> None:
    """删除技术栈时把它的资料挪到 _未分类/已删除技术栈，不直接销毁。"""
    row = next((r for r in _tech_rows() if r["id"] == tech_id), None)
    if not row:
        return
    src = _root() / tech_dir_of(row)
    if not src.is_dir():
        return
    target = _root() / UNCATEGORIZED / "已删除技术栈" / _safe(row["name"], 40)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            target = target.with_name(f"{target.name}-{datetime.now():%H%M%S}")
        src.rename(target)
    except OSError:
        pass


def stats() -> dict:
    rows = _tech_rows()
    root = _root()
    with_doc = sum(1 for r in rows if _tech_files_of(root / tech_dir_of(r)))
    return {"techs": len(rows), "with_doc": with_doc, "root": str(root)}
