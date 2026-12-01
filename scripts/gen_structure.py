"""生成文件清单 docs/09-文件清单.md（每次发版前跑一次）。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INCLUDE = ["app", "docs", "scripts", "build", "run.py", "README.md", "requirements.txt"]
SKIP_DIRS = {"__pycache__", "work", ".tmp", "node_modules", "prompts"}
SKIP_FILES = {"07-需求与变更记录.md"}
SKIP_SUFFIX = {".pyc", ".pyo"}


def walk(path: Path, prefix: str = "", depth: int = 0) -> list[str]:
    lines: list[str] = []
    if depth > 5:
        return lines
    try:
        entries = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    except OSError:
        return lines
    entries = [e for e in entries
               if e.name not in SKIP_DIRS and e.name not in SKIP_FILES
               and e.suffix not in SKIP_SUFFIX]
    for idx, entry in enumerate(entries):
        last = idx == len(entries) - 1
        branch = "└─ " if last else "├─ "
        if entry.is_dir():
            lines.append(f"{prefix}{branch}{entry.name}/")
            lines.extend(walk(entry, prefix + ("   " if last else "│  "), depth + 1))
        else:
            size = entry.stat().st_size
            unit = f"{size}B" if size < 1024 else f"{size / 1024:.1f}KB"
            lines.append(f"{prefix}{branch}{entry.name}  ({unit})")
    return lines


def count_files(path: Path, suffixes: set[str]) -> int:
    total = 0
    for entry in path.rglob("*"):
        if entry.is_file() and entry.suffix in suffixes and "__pycache__" not in str(entry):
            total += 1
    return total


def main() -> int:
    app = ROOT / "app"
    py = count_files(app, {".py"})
    web = count_files(app / "web", {".js", ".css", ".html"})
    sql = count_files(app / "db" / "migrations", {".sql"})
    docs = count_files(ROOT / "docs", {".md"})

    lines = [
        "# 09 · 文件清单（自动生成）",
        "",
        f"> 生成时间：{datetime.now():%Y-%m-%d %H:%M}　由 `scripts/gen_structure.py` 输出，请勿手改。",
        "",
        "## 统计",
        "",
        f"- 后端 Python：{py} 个文件",
        f"- 前端：{web} 个文件（js/css/html）",
        f"- 数据库迁移：{sql} 个",
        f"- 文档：{docs} 篇",
        "",
        "## 目录树",
        "",
        "```",
        "AgentPath/",
    ]
    for name in INCLUDE:
        target = ROOT / name
        if target.is_dir():
            lines.append(f"├─ {name}/")
            lines.extend(walk(target, "│  "))
        elif target.exists():
            size = target.stat().st_size
            lines.append(f"├─ {name}  ({size / 1024:.1f}KB)")
    lines += ["```", ""]

    out = ROOT / "docs" / "09-文件清单.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"已生成 {out}（py={py} web={web} sql={sql} docs={docs}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
