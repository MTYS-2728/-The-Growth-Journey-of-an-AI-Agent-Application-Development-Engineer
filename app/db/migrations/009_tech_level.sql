-- 009：两级架构（领域 → 技术栈）。知识点不再作为独立层级，学习状态/重要度/难度直接挂在技术栈上。
-- 旧知识点数据保留在 point 表里仅作历史存档，不再参与界面与算分。
ALTER TABLE tech ADD COLUMN status INTEGER NOT NULL DEFAULT 0;       -- 0 未开始 / 1 学习中 / 2 已掌握
ALTER TABLE tech ADD COLUMN importance INTEGER NOT NULL DEFAULT 2;   -- 1 了解 / 2 常用 / 3 核心
ALTER TABLE tech ADD COLUMN difficulty INTEGER NOT NULL DEFAULT 3;   -- 1-5
ALTER TABLE tech ADD COLUMN updated_at TEXT NOT NULL DEFAULT '';

-- 用旧知识点汇总出初始状态：全部掌握=2，有任何进展=1，否则 0
UPDATE tech SET status = COALESCE((
    SELECT CASE
             WHEN COUNT(*) > 0 AND SUM(p.status = 2) = COUNT(*) THEN 2
             WHEN SUM(p.status) > 0 THEN 1
             ELSE 0
           END
    FROM point p WHERE p.tech_id = tech.id AND p.archived = 0), 0);

-- 重要度 / 难度取组内平均值四舍五入，给没点过的技术栈保留默认 2 / 3
UPDATE tech SET importance = COALESCE((
    SELECT CAST(ROUND(AVG(p.importance)) AS INTEGER)
    FROM point p WHERE p.tech_id = tech.id AND p.archived = 0), 2);
UPDATE tech SET difficulty = COALESCE((
    SELECT CAST(ROUND(AVG(p.difficulty)) AS INTEGER)
    FROM point p WHERE p.tech_id = tech.id AND p.archived = 0), 3);
UPDATE tech SET updated_at = COALESCE((
    SELECT MAX(p.updated_at) FROM point p WHERE p.tech_id = tech.id), '');
