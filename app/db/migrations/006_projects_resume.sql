-- 个人项目：项目档案 + 关联技术栈 + 资料目录
CREATE TABLE IF NOT EXISTS project (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    name         TEXT    NOT NULL,
    intro        TEXT    NOT NULL DEFAULT '',
    role         TEXT    NOT NULL DEFAULT '',
    tech_ids     TEXT    NOT NULL DEFAULT '',
    status       INTEGER NOT NULL DEFAULT 0,
    link         TEXT    NOT NULL DEFAULT '',
    highlights   TEXT    NOT NULL DEFAULT '',
    sort_order   INTEGER NOT NULL DEFAULT 0,
    dir          TEXT    NOT NULL DEFAULT '',
    created_at   TEXT    NOT NULL,
    updated_at   TEXT    NOT NULL
);

-- 个人简历：整份用 JSON 存，段落可自由增删
CREATE TABLE IF NOT EXISTS resume (
    id         INTEGER PRIMARY KEY CHECK (id = 1),
    data       TEXT    NOT NULL DEFAULT '{}',
    updated_at TEXT    NOT NULL
);

INSERT OR IGNORE INTO resume(id, data, updated_at) VALUES (1, '{}', '');
