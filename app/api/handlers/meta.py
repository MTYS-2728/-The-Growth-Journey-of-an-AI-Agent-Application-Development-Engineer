"""元信息接口。"""
from __future__ import annotations

from app import config
from app.api.context import Ctx
from app.repositories import domain_repo
from app.services import backup


def info(ctx: Ctx) -> dict:
    return {
        "app": config.APP_NAME,
        "title": config.APP_TITLE,
        "version": config.APP_VERSION,
        "db_path": str(config.db_path()),
        "data_dir": str(config.data_dir()),
        "counts": backup.stats(),
        "enums": {
            "status": [{"value": k, "label": v} for k, v in config.STATUS_LABELS.items()],
            "domain": [{"value": d["code"], "label": d["name"], "color": d["color"],
                        "source": d["source"]} for d in domain_repo.list_all()],
            "importance": [{"value": k, "label": v}
                           for k, v in config.IMPORTANCE_LABELS.items()],
        },
    }
