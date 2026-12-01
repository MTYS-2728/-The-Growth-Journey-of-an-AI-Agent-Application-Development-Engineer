"""评分参数数据访问（全部为数值）。"""
from __future__ import annotations

from app.config import DEFAULT_SETTINGS, SETTING_RANGES
from app.db.connection import query, tx


def get_all() -> dict:
    values = {k: float(v) for k, v in DEFAULT_SETTINGS.items()}
    for row in query("SELECT key, value FROM settings"):
        if row["key"] in values:
            try:
                values[row["key"]] = float(row["value"])
            except (TypeError, ValueError):
                pass
    return values


def update(fields: dict) -> dict:
    with tx() as conn:
        for key, value in fields.items():
            if key not in DEFAULT_SETTINGS:
                continue
            low, high = SETTING_RANGES.get(key, (0, 1e9))
            try:
                value = min(high, max(low, float(value)))
            except (TypeError, ValueError):
                continue
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(round(value, 3))),
            )
    return get_all()


def reset() -> dict:
    with tx() as conn:
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT INTO settings(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, str(value)),
            )
    return get_all()
