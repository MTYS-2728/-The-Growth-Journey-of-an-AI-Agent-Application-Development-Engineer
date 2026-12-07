"""本地 HTTP 服务：静态资源 + JSON API。"""
from __future__ import annotations

import json
import mimetypes
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from app import config
from app.api import router
from app.db import connection

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")

# 上传 20MB 文件经 base64 编码后约 27MB，留出余量
MAX_BODY_BYTES = 48 * 1024 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "AgentPath/1.0"
    protocol_version = "HTTP/1.1"

    def finish(self) -> None:
        try:
            super().finish()
        finally:
            connection.close()

    # ---- 工具 ----
    def _send(self, status: int, body: bytes, content_type: str) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            # 客户端提前断开（刷新、关标签页）：安静收尾，不刷 traceback
            self.close_connection = True

    def _send_json(self, status: int, payload: dict) -> None:
        self._send(status, router.dumps(payload), "application/json; charset=utf-8")

    def _allowed_origins(self) -> set[str]:
        port = self.server.server_address[1]
        return {f"http://127.0.0.1:{port}", f"http://localhost:{port}"}

    def _check_host(self) -> bool:
        """Host 必须是本机回环地址，挡住 DNS rebinding。"""
        host = (self.headers.get("Host") or "").strip().lower()
        if not host:
            return True
        port = self.server.server_address[1]
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"}
        if host not in allowed:
            self._send_json(403, {"ok": False, "error": {
                "code": "FORBIDDEN_HOST", "message": "Host 不被允许"}})
            return False
        return True

    def _check_origin(self) -> bool:
        """只接受本机页面发来的写请求，挡掉跨站表单提交。"""
        origin = (self.headers.get("Origin") or "").strip().rstrip("/")
        if origin and origin not in self._allowed_origins():
            self._send_json(403, {"ok": False, "error": {
                "code": "FORBIDDEN_ORIGIN", "message": "来源不被允许"}})
            return False
        return True

    def log_message(self, fmt, *args):  # noqa: A003
        pass

    # ---- 静态 ----
    def _serve_static(self, raw_path: str) -> None:
        rel = unquote(raw_path).lstrip("/") or "index.html"
        root = config.web_dir().resolve()
        target = (root / rel).resolve()
        try:
            target.relative_to(root)
        except ValueError:
            self._send(403, b"forbidden", "text/plain; charset=utf-8")
            return
        if target.is_dir():
            target = target / "index.html"
        if not target.exists():
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    # ---- 请求 ----
    def _handle(self, method: str) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if not path.startswith("/api/"):
            if method in ("GET", "HEAD"):
                self._serve_static(path)
            else:
                self._send(405, b"method not allowed", "text/plain; charset=utf-8")
            return

        # 路径里的中文（如知识库文件名）要解码，否则按编码后的字面量找文件必然 404/400
        path = unquote(path)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if path == "/api/library/raw" and method in ("GET", "HEAD"):
            self._serve_library_raw(query)
            return
        if path == "/api/resume/photo" and method in ("GET", "HEAD"):
            self._serve_resume_photo()
            return
        body: dict = {}
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except (TypeError, ValueError):
            length = -1
        if length < 0:
            self.close_connection = True
            self._send_json(400, {"ok": False, "error": {
                "code": "BAD_LENGTH", "message": "Content-Length 不合法"}})
            return

        write = method in ("POST", "PUT", "PATCH", "DELETE")
        if not self._check_host():
            return
        if write and not self._check_origin():
            return
        if write:
            ctype = (self.headers.get("Content-Type") or "").lower()
            if "application/json" not in ctype:
                self.close_connection = True
                self._send_json(415, {"ok": False, "error": {
                    "code": "BAD_CONTENT_TYPE",
                    "message": "写请求必须使用 application/json"}})
                return

        if length > MAX_BODY_BYTES:
            # 不读这块巨大的 body，同时强制关闭连接，避免残留字节被当成下一条请求
            self.close_connection = True
            try:
                self.send_response(413)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
            except OSError:
                pass
            return
        if length:
            raw = self.rfile.read(length)
            try:
                parsed_body = json.loads(raw.decode("utf-8"))
                body = parsed_body if isinstance(parsed_body, dict) else {}
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._send_json(400, {"ok": False, "error": {
                    "code": "BAD_JSON", "message": "请求体不是合法 JSON"}})
                return

        try:
            status, payload = router.dispatch(method, path, query, body)
        except Exception:  # noqa: BLE001  任何漏网异常都转成 JSON，不让连接直接断
            import traceback
            traceback.print_exc()
            status, payload = 500, {"ok": False, "error": {
                "code": "INTERNAL", "message": "服务器内部错误，请重试"}}
        self._send_json(status, payload)

    def _serve_library_raw(self, query: dict) -> None:
        """图片 / PDF 的原始字节流：前端直接用 <img> / <iframe> 渲染。"""
        from app.services import library as library_service

        try:
            data, ctype = library_service.read_binary(query.get("path", ""))
        except FileNotFoundError as exc:
            self._send_json(404, {"ok": False, "error": {
                "code": "NOT_FOUND", "message": str(exc)}})
            return
        except ValueError as exc:
            self._send_json(400, {"ok": False, "error": {
                "code": "BAD_PATH", "message": str(exc)}})
            return
        self._send(200, data, ctype)

    def _serve_resume_photo(self) -> None:
        """简历照片的原始字节，前端直接用 <img> 显示。"""
        from app import config

        for ext in ("png", "jpg", "jpeg", "webp"):
            path = config.resume_dir() / f"photo.{ext}"
            if path.is_file():
                ctype = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
                self._send(200, path.read_bytes(), ctype)
                return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_GET(self):  # noqa: N802
        self._handle("GET")

    def do_HEAD(self):  # noqa: N802
        self._handle("HEAD")

    def do_POST(self):  # noqa: N802
        self._handle("POST")

    def do_PATCH(self):  # noqa: N802
        self._handle("PATCH")

    def do_PUT(self):  # noqa: N802
        self._handle("PUT")

    def do_DELETE(self):  # noqa: N802
        self._handle("DELETE")


class Server:
    def __init__(self, host: str = "127.0.0.1", port: int = 0):
        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.thread: threading.Thread | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/"

    def start(self) -> None:
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
