# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包配置：单文件 exe，无控制台窗口。"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

# 随包文档只放公开的技术文档；07（需求记录）含个人原话，不进版本库也不打进 exe。
# docs/prompts/提示词合辑.md 已脱敏，打进 exe 供软件内「软件说明」显示；不进 Git。
_DOCS = Path(SPECPATH).resolve().parent / "docs"
_DOCS_SKIP = {"07-需求与变更记录.md"}
doc_files = [(str(p), "docs") for p in sorted(_DOCS.glob("*.md"))
             if p.name not in _DOCS_SKIP]
_MERGED = _DOCS / "prompts" / "提示词合辑.md"
if _MERGED.is_file():
    doc_files.append((str(_MERGED), "docs/prompts"))

datas = [
    ("../app/web", "app/web"),
    ("../app/db/migrations", "app/db/migrations"),
] + doc_files
binaries = []
hiddenimports = [
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "clr_loader",
    "pythonnet",
]

for pkg in ("webview", "clr_loader"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["../run.py"],
    pathex=[".."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "pytest", "pydoc_data", "unittest", "pdb", "doctest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="AgentPath",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon="icon.ico",
)
