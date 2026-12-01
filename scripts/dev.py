"""开发启动脚本：python scripts/dev.py"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db.connection import init_database  # noqa: E402
from app.server import Server  # noqa: E402


def main() -> int:
    info = init_database()
    print(f"数据库: {info['db']}")
    print(f"本次迁移: {info['migrations']}  种子: {info['seeded']}")
    server = Server(port=8848)
    server.start()
    print(f"开发服务已启动: {server.url}")
    print("Ctrl+C 退出")
    try:
        while True:
            line = sys.stdin.readline()
            if not line:
                break
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
