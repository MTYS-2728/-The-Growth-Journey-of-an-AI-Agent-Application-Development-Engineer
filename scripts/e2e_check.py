"""用 Playwright 驱动真实界面做端到端检查（开发期使用）。"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8848"
OUT = Path(__file__).resolve().parent.parent / ".tmp"
OUT.mkdir(exist_ok=True)

errors: list[str] = []


def shot(page, name):
    page.screenshot(path=str(OUT / f"e2e-{name}.png"))
    print(f"   截图 → e2e-{name}.png")


def main() -> int:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="msedge", headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 900})
        page.on("pageerror", lambda e: errors.append(f"pageerror: {e}"))
        page.on("console", lambda m: errors.append(f"console.{m.type}: {m.text}")
                if m.type == "error" and "favicon" not in m.text else None)

        print("1) 总览")
        page.goto(f"{BASE}/#dashboard")
        page.wait_for_selector(".hero-score .num")
        page.wait_for_timeout(500)
        print("   总分：", page.inner_text(".hero-score .num").replace("\n", " "))
        print("   领域卡：", page.locator(".dom-card").count())
        shot(page, "01-dashboard")

        print("2) 知识点页")
        page.click('.nav-item[data-view="points"]')
        page.wait_for_selector(".point-row")
        print(f"   分组 {page.locator('.tech-group').count()} 个 / 知识点 {page.locator('.point-row').count()} 条")

        print("3) 把第一条标记为「已掌握」")
        before = page.inner_text(".tech-head .cnt")
        page.click('.point-row >> nth=0 >> .tri button[data-status="2"]')
        page.wait_for_timeout(900)
        print(f"   分组计数 {before} → {page.inner_text('.tech-head .cnt')}")
        shot(page, "02-points")

        print("4) 按领域筛选")
        page.select_option("#f-domain", "model")
        page.wait_for_timeout(800)
        print("   只剩分组：", page.locator(".tech-group h3").all_inner_texts()[:6])

        print("5) 搜索")
        page.select_option("#f-domain", "")
        page.fill("#f-q", "checkpointer")
        page.wait_for_timeout(900)
        print("   命中：", page.locator(".point-row .title").all_inner_texts())

        print("6) 新增自定义知识点")
        page.fill("#f-q", "")
        page.wait_for_timeout(700)
        page.click("#btn-add")
        page.wait_for_selector('[data-key="title"]')
        page.fill('[data-key="title"]', "自己加的一条：Agent 成本核算")
        page.fill('[data-key="detail"]', "按 token 单价 × 调用量估月度成本")
        page.click('[data-act="ok"]')
        page.wait_for_timeout(1000)
        print("   命中：", page.locator('.point-row .title:has-text("成本核算")').count())
        shot(page, "03-add-point")

        print("7) 技术栈页 + 一键全掌握")
        page.click('.nav-item[data-view="techs"]')
        page.wait_for_selector(".tech-card")
        print("   技术栈卡片：", page.locator(".tech-card").count())
        page.click('.tech-card >> nth=0 >> [data-all]')
        page.wait_for_timeout(1200)
        print("   首个卡片得分：", page.inner_text('.tech-card >> nth=0 >> .nums b'))
        shot(page, "04-techs")

        print("8) 评分设置：拖滑块看试算")
        page.click('.nav-item[data-view="settings"]')
        page.wait_for_selector("#pv-score")
        page.eval_on_selector('input[data-key="partial_credit"]',
                              "el => { el.value = 0; el.dispatchEvent(new Event('input')); }")
        page.wait_for_timeout(900)
        print("   试算：", page.inner_text("#pv-score"), page.inner_text("#pv-delta"))
        shot(page, "05-settings")

        print("9) 备份")
        page.click("#btn-backup")
        page.wait_for_timeout(800)
        print("   提示：", page.inner_text(".toast") if page.locator(".toast").count() else "无")

        browser.close()

    print("\n控制台问题：")
    for line in errors[:20]:
        print(" -", line)
    if not errors:
        print(" 无")
    return 0


if __name__ == "__main__":
    sys.exit(main())
