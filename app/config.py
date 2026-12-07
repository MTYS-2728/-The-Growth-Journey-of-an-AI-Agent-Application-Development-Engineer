"""全局配置：路径解析、枚举、评分默认参数。"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

APP_NAME = "AgentPath"
APP_TITLE = "AgentPath · AI Agent 工程师技能清单"
APP_VERSION = "3.6.2"
DATA_VERSION = 2


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def install_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """只读资源根目录：源码下是 app/，打包后是解包目录下的 app/。"""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS", str(install_dir()))) / "app"
    return Path(__file__).resolve().parent


def web_dir() -> Path:
    return resource_dir() / "web"


def _writable(path: Path) -> bool:
    """仅检查权限，不落任何临时文件。"""
    try:
        path.mkdir(parents=True, exist_ok=True)
    except Exception:
        return False
    return os.access(str(path), os.W_OK | os.X_OK)


_data_dir_cache: Path | None = None


def data_dir() -> Path:
    """数据目录固定到 %LOCALAPPDATA%\\AgentPath\\data，不再随 exe 位置变化。

    升级只替换 exe，数据永远不动；若检测到 exe 同级旧 data/ 有库，自动搬过来。
    可用环境变量 AGENTPATH_DATA_DIR 覆盖（便携/多实例场景）。
    """
    global _data_dir_cache
    if _data_dir_cache is not None:
        return _data_dir_cache

    override = os.environ.get("AGENTPATH_DATA_DIR")
    if override:
        target = Path(override)
    else:
        target = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / APP_NAME / "data"

    target.mkdir(parents=True, exist_ok=True)
    _migrate_legacy_data(target)
    _data_dir_cache = target
    return target


def _migrate_legacy_data(target: Path) -> None:
    """把旧版「exe 同级 data」里的库搬到固定目录，只搬一次，不删原件。"""
    legacy = install_dir() / "data"
    try:
        if legacy.resolve() == target.resolve():
            return
    except OSError:
        return
    legacy_db = legacy / "agentpath.db"
    if not legacy_db.exists() or (target / "agentpath.db").exists():
        return
    import shutil

    for name in ("agentpath.db", "agentpath.db-wal", "agentpath.db-shm"):
        src = legacy / name
        if src.exists():
            try:
                shutil.copy2(src, target / name)
            except OSError:
                pass
    for folder in ("library", "kb", "backups", "exports"):
        src = legacy / folder
        if src.is_dir():
            try:
                shutil.copytree(src, target / folder, dirs_exist_ok=True)
            except OSError:
                pass


def db_path() -> Path:
    return data_dir() / "agentpath.db"


@lru_cache(maxsize=32)
def _ensure_dir(path_str: str) -> Path:
    """目录只真正创建一次；之后退化为字符串查表（Windows 上 mkdir 约 1ms/次）。"""
    path = Path(path_str)
    path.mkdir(parents=True, exist_ok=True)
    return path


def library_dir() -> Path:
    """资料库根目录：study（学习资料）/ notes（我的笔记）。"""
    root = data_dir() / "library"
    _ensure_dir(str(root / "study"))
    _ensure_dir(str(root / "notes"))
    return root


def docs_dir() -> Path:
    """软件说明：放在资料库下的 _说明 目录，资料库里可直接读到。"""
    d = library_dir() / "_说明"
    _ensure_dir(str(d))
    return d


def kb_dir() -> Path:
    """AI 评估用的市场要求知识库。"""
    d = data_dir() / "kb"
    _ensure_dir(str(d))
    return d


def backup_dir() -> Path:
    d = data_dir() / "backups"
    _ensure_dir(str(d))
    return d


def projects_dir() -> Path:
    """个人项目的资料目录（每个项目一个子目录，与资料库分开）。"""
    d = data_dir() / "projects"
    _ensure_dir(str(d))
    return d


def resume_dir() -> Path:
    """简历相关附件（照片等）。"""
    d = data_dir() / "resume"
    _ensure_dir(str(d))
    return d


# ---------------- 枚举 ----------------

# 六大能力领域：总览按领域给进度
DOMAINS = [
    ("ai_app", "AI 应用与智能体", "#5B7CFF"),
    ("backend", "后端开发", "#23A998"),
    ("data", "数据与存储", "#3E9BD6"),
    ("distributed", "分布式架构", "#DE5F86"),
    ("model", "模型与算法", "#8367E8"),
    ("devops", "工程效能", "#6FA36B"),
]

DOMAIN_LABEL = {key: label for key, label, _ in DOMAINS}
DOMAIN_COLOR = {key: color for key, _, color in DOMAINS}

# 完成情况：只有三态，点一下就切
STATUS_LABELS = {0: "未开始", 1: "学习中", 2: "已掌握"}
IMPORTANCE_LABELS = {1: "了解", 2: "常用", 3: "核心"}
SOURCE_LABELS = {"outline": "大纲", "extra": "补充", "custom": "自定义"}

LEVELS = [
    (0, 20, "L1", "刚起步"),
    (20, 40, "L2", "入门"),
    (40, 60, "L3", "能上手"),
    (60, 80, "L4", "能干活"),
    (80, 101, "L5", "可交付"),
]

DEFAULT_SETTINGS = {
    "partial_credit": 45.0,   # 「学习中」折算多少分
    "importance_factor": 1.0,
    "difficulty_factor": 1.0,
}

SETTING_RANGES = {
    "partial_credit": (0.0, 90.0),
    "importance_factor": (0.5, 1.5),
    "difficulty_factor": (0.5, 1.5),
}
