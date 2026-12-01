"""进程入口：初始化数据库 → 启动本地服务 → 打开桌面窗口。"""
from __future__ import annotations

import os
import subprocess
import sys
import time
import traceback
from pathlib import Path

from app import config
from app.db.connection import init_database
from app.server import Server

def log(message: str) -> None:
    """打包为窗口程序后 stdout 可能为 None，避免 print 抛错。"""
    try:
        print(message, flush=True)
    except Exception:
        pass


EDGE_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def _fallback_edge(url: str) -> None:
    """WebView2 不可用时，用 Edge 应用窗口模式兜底，并阻塞到窗口关闭。"""
    for candidate in EDGE_CANDIDATES:
        if Path(candidate).exists():
            proc = subprocess.Popen([candidate, f"--app={url}", "--window-size=1400,900"])
            proc.wait()
            return
    import webbrowser

    webbrowser.open(url)
    time.sleep(1)


def _start_window(url: str) -> None:
    import webview

    bg = "#F4F6FB"
    webview.create_window(
        config.APP_TITLE,
        url,
        width=1400,
        height=900,
        min_size=(1100, 720),
        background_color=bg,
        text_select=True,
    )
    debug = os.environ.get("AGENTPATH_DEV") == "1"
    try:
        webview.start(gui="edgechromium", debug=debug)
    except Exception:
        if debug:
            raise
        webview.start(debug=False)


def main() -> int:
    try:
        info = init_database()
        log(f"[AgentPath] db={info['db']} seeded={info['seeded']}")
    except Exception:
        traceback.print_exc()
        return 1

    server = Server()
    server.start()
    log(f"[AgentPath] listening {server.url}")

    try:
        _start_window(server.url)
    except Exception:
        traceback.print_exc()
        log("[AgentPath] 回退到 Edge 应用窗口模式")
        _fallback_edge(server.url)
    finally:
        try:
            server.stop()
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
