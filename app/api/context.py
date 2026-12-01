"""请求上下文与业务异常，供 router 与 handlers 共同依赖（避免循环导入）。"""
from __future__ import annotations


class ApiError(Exception):
    def __init__(self, message: str, code: str = "BAD_REQUEST", status: int = 400):
        super().__init__(message)
        self.message = message
        self.code = code
        self.status = status


class Ctx:
    """一次请求的入参视图。"""

    def __init__(self, params: tuple, query: dict, body: dict):
        self.params = params
        self.query = query
        self.body = body

    # 查询参数
    def q(self, key: str, default=None):
        value = self.query.get(key)
        return default if value in (None, "") else value

    def qi(self, key: str, default=None):
        try:
            return int(self.q(key))
        except (TypeError, ValueError):
            return default

    # 请求体
    def b(self, key: str, default=None):
        return self.body.get(key, default)

    def bi(self, key: str, default=None):
        try:
            return int(self.body.get(key))
        except (TypeError, ValueError):
            return default
