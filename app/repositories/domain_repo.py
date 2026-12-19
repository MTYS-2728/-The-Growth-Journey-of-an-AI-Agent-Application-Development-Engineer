"""领域数据访问。"""
from __future__ import annotations

from app.db.connection import execute, query, query_one


def list_all() -> list:
    return query("SELECT * FROM domain ORDER BY sort_order ASC, code ASC")


def get(code: str):
    rows = query("SELECT * FROM domain WHERE code = ?", (code,))
    return rows[0] if rows else None


def get_by_name(name: str):
    rows = query("SELECT * FROM domain WHERE name = ?", (name,))
    return rows[0] if rows else None


def create(name: str, color: str) -> str:
    """自定义领域的 code 用 custom1/custom2… 递增，稳定且不与内置冲突。"""
    seq = len(query("SELECT code FROM domain WHERE source = 'custom'")) + 1
    code = f"custom{seq}"
    while get(code):
        seq += 1
        code = f"custom{seq}"
    max_order = query("SELECT COALESCE(MAX(sort_order), 0) AS m FROM domain")[0]["m"]
    execute(
        "INSERT INTO domain(code, name, color, source, sort_order) VALUES (?,?,?,'custom',?)",
        (code, name, color, max_order + 1),
    )
    return code


def delete(code: str) -> None:
    execute("DELETE FROM domain WHERE code = ? AND source = 'custom'", (code,))


def tech_count(code: str) -> int:
    return int(query_one("SELECT COUNT(*) AS c FROM tech WHERE domain = ?", (code,))["c"])


def rename(code: str, name: str, color: str) -> None:
    execute("UPDATE domain SET name = ?, color = ? WHERE code = ?", (name, color, code))


def update(code: str, name: str | None = None, color: str | None = None,
           intro: str | None = None) -> None:
    sets, params = [], []
    if name is not None:
        sets.append("name=?"); params.append(name)
    if color is not None:
        sets.append("color=?"); params.append(color)
    if intro is not None:
        sets.append("intro=?"); params.append(intro)
    if not sets:
        return
    params.append(code)
    execute(f"UPDATE domain SET {', '.join(sets)} WHERE code=?", tuple(params))


def reorder(codes: list[str]) -> None:
    """按给定 code 顺序重写领域的 sort_order（首页/技术栈页的领域卡片顺序）。"""
    from app.db.connection import tx

    with tx() as conn:
        for order, code in enumerate(codes, start=1):
            conn.execute("UPDATE domain SET sort_order = ? WHERE code = ?", (order, code))
