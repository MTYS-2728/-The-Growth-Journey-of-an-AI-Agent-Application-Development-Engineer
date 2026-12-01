-- 003：知识点文档链接 + AI 评估历史
ALTER TABLE point ADD COLUMN doc_path TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS ai_review (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    mode        TEXT NOT NULL,           -- point / domain / overall / calibrate
    target_type TEXT NOT NULL DEFAULT '',-- point / tech / domain / all
    target_id   INTEGER,
    title       TEXT NOT NULL DEFAULT '',
    score       INTEGER,
    verdict     TEXT NOT NULL DEFAULT '',
    payload     TEXT NOT NULL DEFAULT '{}',
    model       TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ai_mode ON ai_review(mode);
CREATE INDEX IF NOT EXISTS idx_ai_created ON ai_review(created_at);
