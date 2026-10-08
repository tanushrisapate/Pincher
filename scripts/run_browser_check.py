import asyncio
import json
from pathlib import Path
from playwright.async_api import async_playwright

TEST_IMAGES = [
    {"id": "Test 1 - Top/Shirt", "expected": "tops", "path": "dataset/val/tops/df2_000239_item1.jpg"},
    {"id": "Test 2 - Bottom/Trouser", "expected": "bottoms", "path": "dataset/val/bottoms/df2_001165_item4.jpg"},
    {"id": "Test 3 - Dress", "expected": "dresses", "path": "dataset/val/dresses/df2_001934_item2.jpg"},
    {"id": "Test 4 - Outerwear/Jacket", "expected": "outerwear", "path": "dataset/val/outerwear/df2_002159_item1.jpg"}
]

async def check():
    network_requests = []
    console_logs = []
    results = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        page.on("request", lambda r: network_requests.append(r.url) if ("onnx" in r.url or "model" in r.url) else None)
        page.on("console", lambda m: console_logs.append({"type": m.type, "text": m.text}))

        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        cats = await page.eval_on_selector_all("div.grid button div.font-bold", "els => els.map(e => e.innerText.trim().toLowerCase())")

        for item in TEST_IMAGES:
            img_path = str(Path(item["path"]).resolve())
            await page.set_input_files('input[type="file"]', img_path)
            await page.wait_for_timeout(3000)

            badge = page.locator("text=AI Detected:")
            has_badge = await badge.count() > 0
            badge_text = await badge.inner_text() if has_badge else "None"

            selected_cat = await page.evaluate("""() => {
                const btns = Array.from(document.querySelectorAll('div.grid button'));
                for (const b of btns) {
                    if (b.className.includes('ring-2')) {
                        const label = b.querySelector('.font-bold');
                        if (label) return label.innerText.trim().toLowerCase();
                    }
                }
                return 'none';
            }""")

            name_input = page.locator('input[placeholder*="Jet Black"]')
            form_title = await name_input.input_value() if await name_input.count() > 0 else ""

            results.append({
                "id": item["id"],
                "expected": item["expected"],
                "has_badge": has_badge,
                "badge_text": badge_text,
                "selected_category": selected_cat,
                "form_title": form_title
            })

            remove_btn = page.locator('button:has(svg.lucide-x)')
            if await remove_btn.count() > 0:
                await remove_btn.first.click()
                await page.wait_for_timeout(500)

        await browser.close()

    print("MANUAL CATEGORIES:")
    print(json.dumps(cats, indent=2))
    print("\nNETWORK REQUESTS:")
    print(json.dumps(network_requests, indent=2))
    print("\nRESULTS:")
    print(json.dumps(results, indent=2))
    print("\nWARNINGS/ERRORS:")
    print(json.dumps([c for c in console_logs if c["type"] in ("error", "warning")], indent=2))

if __name__ == "__main__":
    asyncio.run(check())
