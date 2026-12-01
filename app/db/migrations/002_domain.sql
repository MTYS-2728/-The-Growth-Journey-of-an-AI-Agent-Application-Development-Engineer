-- 002：领域字典表，支持自定义领域
CREATE TABLE IF NOT EXISTS domain (
    code        TEXT PRIMARY KEY,
    name        TEXT NOT NULL UNIQUE,
    color       TEXT NOT NULL DEFAULT '#5B7CFF',
    source      TEXT NOT NULL DEFAULT 'builtin',
    sort_order  INTEGER NOT NULL DEFAULT 0
);

INSERT OR IGNORE INTO domain(code, name, color, source, sort_order) VALUES
    ('ai_app',      'AI 应用与智能体', '#5B7CFF', 'builtin', 1),
    ('backend',     '后端开发',        '#23A998', 'builtin', 2),
    ('data',        '数据与存储',      '#3E9BD6', 'builtin', 3),
    ('distributed', '分布式架构',      '#DE5F86', 'builtin', 4),
    ('model',       '模型与算法',      '#8367E8', 'builtin', 5),
    ('devops',      '工程效能',        '#6FA36B', 'builtin', 6);
