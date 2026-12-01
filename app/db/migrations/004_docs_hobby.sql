-- 004：知识点资料目录 + 其他技能/爱好
ALTER TABLE point ADD COLUMN doc_dir TEXT NOT NULL DEFAULT '';

CREATE TABLE IF NOT EXISTS hobby (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL DEFAULT '技能',   -- 技能 / 爱好
    level       INTEGER NOT NULL DEFAULT 3,     -- 1-5 自评熟练度
    years       REAL NOT NULL DEFAULT 0,        -- 持续年限
    note        TEXT NOT NULL DEFAULT '',
    ai_score    INTEGER,                        -- 与岗位的关联度 0-100
    ai_payload  TEXT NOT NULL DEFAULT '{}',
    ai_updated  TEXT NOT NULL DEFAULT '',
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
