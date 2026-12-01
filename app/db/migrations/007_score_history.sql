-- 整体得分的每日快照：首页「学习进步」折线图的数据源。
-- 一天一个点（day 唯一），同一天多次标记只保留最后一次状态。
CREATE TABLE IF NOT EXISTS score_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        TEXT    NOT NULL UNIQUE,
    overall    REAL    NOT NULL,
    level_code TEXT    NOT NULL DEFAULT '',
    done       INTEGER NOT NULL DEFAULT 0,
    total      INTEGER NOT NULL DEFAULT 0,
    source     TEXT    NOT NULL DEFAULT 'live',
    created_at TEXT    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_score_history_day ON score_history(day);
