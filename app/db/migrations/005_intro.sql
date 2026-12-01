-- 领域与技术栈的简介（可编辑，展示在卡片与提示里）
ALTER TABLE domain ADD COLUMN intro TEXT NOT NULL DEFAULT '';
ALTER TABLE tech ADD COLUMN intro TEXT NOT NULL DEFAULT '';
