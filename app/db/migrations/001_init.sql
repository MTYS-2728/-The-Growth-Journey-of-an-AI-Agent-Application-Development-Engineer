-- AgentPath 数据结构 v2：领域 → 技术栈 → 知识点（3 态完成情况）
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS schema_migrations (
    version     TEXT PRIMARY KEY,
    applied_at  TEXT NOT NULL
);

-- 技术栈：清单的一级分类，自带所属能力领域
CREATE TABLE IF NOT EXISTS tech (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL UNIQUE,
    domain      TEXT NOT NULL,
    color       TEXT NOT NULL DEFAULT '#6C8CFF',
    source      TEXT NOT NULL DEFAULT 'builtin',
    sort_order  INTEGER NOT NULL DEFAULT 0
);

-- 知识点：只记标题、要点、完成状态
CREATE TABLE IF NOT EXISTS point (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    code        TEXT NOT NULL UNIQUE,
    tech_id     INTEGER NOT NULL REFERENCES tech(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    detail      TEXT NOT NULL DEFAULT '',
    status      INTEGER NOT NULL DEFAULT 0,   -- 0 未开始 / 1 学习中 / 2 已掌握
    importance  INTEGER NOT NULL DEFAULT 2,   -- 1 了解 / 2 常用 / 3 核心
    difficulty  INTEGER NOT NULL DEFAULT 3,   -- 1-5
    source      TEXT NOT NULL DEFAULT 'outline',
    archived    INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_point_tech   ON point(tech_id);
CREATE INDEX IF NOT EXISTS idx_point_status ON point(status);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
