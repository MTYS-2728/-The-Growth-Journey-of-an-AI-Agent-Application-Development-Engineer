"""个人项目：每个项目一个资料目录，并提供给 AI 使用的项目文本。"""
from __future__ import annotations

import base64
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from app import config

TEXT_EXTS = {".md", ".txt", ".json", ".csv", ".log", ".py", ".js", ".ts",
             ".java", ".sql", ".yml", ".yaml", ".html", ".css"}
DOC_NAME = "项目说明.md"
MAX_FILE = 20 * 1024 * 1024


def folder(pid: int) -> Path:
    d = config.projects_dir() / f"p{pid}"
    d.mkdir(parents=True, exist_ok=True)
    return d


def rel_dir(pid: int) -> str:
    return f"projects/p{pid}"


def archive(pid: int) -> str | None:
    """删除项目时把资料目录挪到 projects/_已删除/p{pid}，不直接销毁。"""
    src = config.projects_dir() / f"p{pid}"
    if not src.is_dir():
        return None
    target_root = config.projects_dir() / "_已删除"
    target_root.mkdir(parents=True, exist_ok=True)
    target = target_root / f"p{pid}"
    index = 2
    while target.exists():
        target = target_root / f"p{pid}-{index}"
        index += 1
    src.rename(target)
    return str(target)


def ensure(pid: int, name: str) -> dict:
    """建项目目录，并写一份项目说明模板。"""
    d = folder(pid)
    doc = d / DOC_NAME
    if not doc.exists():
        doc.write_text(
            f"# {name}\n\n## 做了什么\n\n（一句话说清项目解决的问题）\n\n"
            f"## 技术栈与关键设计\n\n\n## 我负责的部分\n\n\n"
            f"## 难点与解决过程\n\n\n## 可量化结果\n\n（数据量、耗时、准确率、用户数…）\n",
            encoding="utf-8",
        )
    return {"dir": rel_dir(pid), "doc": f"{rel_dir(pid)}/{DOC_NAME}"}


DOC_SECTIONS = ["做了什么", "技术栈与关键设计", "我负责的部分", "难点与解决过程", "可量化结果"]


def doc_status(pid: int) -> dict:
    """检查项目说明里几个关键小节填了没有——填得越全，AI 评估越准。"""
    import re as _re

    try:
        text = read_text(pid, DOC_NAME)
    except (FileNotFoundError, OSError):
        return {"total": len(DOC_SECTIONS), "filled": 0, "empty": list(DOC_SECTIONS), "exists": False}

    filled, empty = [], []
    for name in DOC_SECTIONS:
        m = _re.search(rf"##\s*{_re.escape(name)}(.*?)(?=\n##\s|\Z)", text, _re.S)
        body = (m.group(1) if m else "")
        body = _re.sub(r"[（(][^）)]*[）)]", "", body).strip()
        (filled if len(body) >= 8 else empty).append(name)
    return {"total": len(DOC_SECTIONS), "filled": len(filled), "empty": empty, "exists": True}


def list_files(pid: int) -> list[dict]:
    d = config.projects_dir() / f"p{pid}"
    if not d.is_dir():
        return []
    items = []
    for p in sorted(d.iterdir(), key=lambda x: (not x.is_file(), x.name.lower())):
        if p.name.startswith("."):
            continue
        try:
            st = p.stat()
        except OSError:
            continue          # 用户同时在资源管理器里删/移文件，跳过这一项
        items.append({
            "name": p.name,
            "size": st.st_size,
            "dir": p.is_dir(),
            "mtime": datetime.fromtimestamp(st.st_mtime).strftime("%m-%d %H:%M"),
        })
    return items


_RESERVED_NAMES = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)),
                   *(f"lpt{i}" for i in range(1, 10))}
MAX_TEXT_BYTES = 2 * 1024 * 1024


def _safe_name(name: str) -> str:
    name = (name or "").strip()
    name = os.path.basename(name).replace("/", "-").replace("\\", "-")
    name = name.replace(":", "-").strip(" .")
    if not name or name in (".", ".."):
        name = "未命名"
    # Windows 保留名（CON / NUL…）不能当文件名
    if name.split(".")[0].lower() in _RESERVED_NAMES:
        name = f"_{name}"
    return name[:80] or "未命名"


def read_text(pid: int, name: str) -> str:
    p = _resolve_in(pid, name)
    if not p.is_file():
        raise FileNotFoundError("文件不存在")
    if p.stat().st_size > MAX_TEXT_BYTES:
        raise ValueError("文件太大（上限 2MB），请直接打开文件夹查看")
    return p.read_text(encoding="utf-8", errors="replace")


def save_text(pid: int, name: str, content: str) -> dict:
    folder(pid)
    if len(content.encode("utf-8")) > MAX_TEXT_BYTES:
        raise ValueError("内容太大（上限 2MB）")
    p = _resolve_in(pid, name)
    p.write_text(content, encoding="utf-8")
    return {"name": p.name, "size": p.stat().st_size}


def save_binary(pid: int, name: str, content_b64: str) -> dict:
    folder(pid)
    data = base64.b64decode(content_b64 or "")
    if len(data) > MAX_FILE:
        raise ValueError("文件超过 20MB")
    p = _resolve_in(pid, name)
    p.write_bytes(data)
    return {"name": p.name, "size": p.stat().st_size}


def delete_file(pid: int, name: str) -> None:
    p = _resolve_in(pid, name)
    if p.is_file():
        p.unlink()


def text_files(pid: int) -> list[str]:
    """项目目录里能读进 AI 上下文的文本文件。"""
    d = config.projects_dir() / f"p{pid}"
    if not d.is_dir():
        return []
    return [p.name for p in sorted(d.iterdir())
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in TEXT_EXTS]


def project_text(pid: int, limit: int = 12000) -> str:
    """项目目录下的文本资料拼成一段，供 AI 评估使用。"""
    d = config.projects_dir() / f"p{pid}"
    if not d.is_dir():
        return ""
    parts = []
    for p in sorted(d.iterdir()):
        if not p.is_file() or p.suffix.lower() not in TEXT_EXTS:
            continue
        try:
            parts.append(f"### {p.name}\n{p.read_text(encoding='utf-8', errors='replace')}")
        except OSError:
            continue
    return "\n\n".join(parts)[:limit]


# ---------------------------------------------------------------- 系统打开
def _root(pid: int) -> Path:
    """项目资料根目录的绝对路径：所有「打开」操作都锁死在它里面。"""
    return (config.projects_dir() / f"p{pid}").resolve()


def _resolve_in(pid: int, name: str) -> Path:
    """把文件名解析成项目目录内的路径；任何越界尝试都直接拒绝。"""
    raw = (name or "").strip()
    # 先按原始名字判越界意图，不然 _safe_name 会把「..」洗成「未命名」蒙混过关
    if not raw or raw in (".", "..") or ".." in raw.replace("\\", "/"):
        raise ValueError("路径不合法")
    root = _root(pid)
    target = (root / _safe_name(raw)).resolve()
    if target == root or root not in target.parents:
        raise ValueError("路径不合法")
    return target


def _launch(path: Path, *, directory: bool = False) -> None:
    """用系统默认程序打开目录或文件；只在本机生效，不阻塞 HTTP 请求。

    单独抽成一个函数，测试里替掉它即可，不必真的弹资源管理器。
    """
    if os.name == "nt":
        if directory:
            subprocess.Popen(["explorer", str(path)])
        else:
            os.startfile(str(path))  # noqa: S606
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        subprocess.Popen(["xdg-open", str(path)])


def reveal_folder(pid: int) -> dict:
    """在文件管理器里打开这个项目的资料文件夹（不存在就先建）。"""
    d = folder(pid)
    _launch(d, directory=True)
    return {"path": str(d)}


def open_file(pid: int, name: str) -> dict:
    """用系统默认程序打开项目资料文件（文件名只认本项目目录内）。"""
    p = _resolve_in(pid, name)
    if not p.is_file():
        raise FileNotFoundError("文件不存在")
    _launch(p)
    return {"path": str(p), "name": p.name}
