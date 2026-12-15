"""技术栈数据访问。"""
from __future__ import annotations

from app.db.connection import execute, query


def list_all() -> list:
    return query("SELECT * FROM tech ORDER BY sort_order ASC, id ASC")


def get(tech_id: int):
    rows = query("SELECT * FROM tech WHERE id = ?", (tech_id,))
    return rows[0] if rows else None


def get_by_name(name: str):
    # Windows 目录不区分大小写：Vue3 与 vue3 会落到同一个文件夹，重名检测必须也不区分
    rows = query("SELECT * FROM tech WHERE name = ? COLLATE NOCASE", (name,))
    return rows[0] if rows else None


def create(name: str, domain: str, color: str) -> int:
    max_order = query("SELECT COALESCE(MAX(sort_order), 0) AS m FROM tech")[0]["m"]
    return execute(
        "INSERT INTO tech(name, domain, color, source, sort_order) VALUES (?,?,?,'custom',?)",
        (name, domain, color, max_order + 1),
    )


def delete(tech_id: int) -> None:
    execute("DELETE FROM tech WHERE id = ? AND source = 'custom'", (tech_id,))


def rename(tech_id: int, name: str, domain: str) -> None:
    execute("UPDATE tech SET name = ?, domain = ? WHERE id = ?", (name, domain, tech_id))


def stats() -> list[dict]:
    """每个技术栈的知识点总数 / 已掌握数。"""
    rows = query(
        "SELECT t.id, COUNT(p.id) AS total,"
        " SUM(CASE WHEN p.status = 2 THEN 1 ELSE 0 END) AS done,"
        " SUM(CASE WHEN p.status = 1 THEN 1 ELSE 0 END) AS doing"
        " FROM tech t"
        " LEFT JOIN point p ON p.tech_id = t.id AND p.archived = 0"
        " GROUP BY t.id"
    )
    return [dict(r) for r in rows]


def update(tech_id: int, name: str | None = None, color: str | None = None,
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
    params.append(tech_id)
    execute(f"UPDATE tech SET {', '.join(sets)} WHERE id=?", tuple(params))
