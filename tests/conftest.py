"""测试隔离：所有测试跑在临时数据目录，绝不碰用户真实的 %LOCALAPPDATA%\\AgentPath。"""
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# 必须在任何 app 模块被导入前设置：config.data_dir() 有进程级缓存
_TMP = Path(tempfile.mkdtemp(prefix="agentpath_pytest_"))
os.environ["AGENTPATH_DATA_DIR"] = str(_TMP)

def _cleanup() -> None:
    # 先关 SQLite 连接：Windows 上句柄未释放时临时目录删不掉，会在 Temp 留垃圾
    try:
        from app.db import connection
        connection.close()
    except Exception:
        pass
    shutil.rmtree(_TMP, ignore_errors=True)


atexit.register(_cleanup)
