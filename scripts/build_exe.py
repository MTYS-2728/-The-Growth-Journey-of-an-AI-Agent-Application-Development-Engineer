"""一键打包：python scripts/build_exe.py"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# windows-latest 的 CI 控制台默认 cp1252，中文 print 会 UnicodeEncodeError
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")


def main() -> int:
    spec = ROOT / "build" / "agentpath.spec"
    icon = ROOT / "build" / "icon.ico"
    if not icon.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "make_icon.py")], check=True)

    cmd = [
        sys.executable, "-m", "PyInstaller",
        str(spec),
        "--noconfirm", "--clean",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build" / "work"),
    ]
    print("打包中：", " ".join(cmd))
    result = subprocess.run(cmd, cwd=str(ROOT))
    if result.returncode != 0:
        print("打包失败")
        return result.returncode

    exe = ROOT / "dist" / "AgentPath.exe"
    print(f"\n完成：{exe}  ({exe.stat().st_size / 1024 / 1024:.1f} MB)")

    # 分发目录：exe + 说明
    release = ROOT / "release" / "AgentPath"
    if release.exists():
        try:
            shutil.rmtree(release)
        except OSError:
            # 软件正在运行时，该目录会被占用，删不掉就保留，直接覆盖里面的文件
            pass
    release.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exe, release / "AgentPath.exe")
    readme = ROOT / "README.md"
    if readme.exists():
        shutil.copy2(readme, release / "使用说明.md")
    print(f"分发目录：{release}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
