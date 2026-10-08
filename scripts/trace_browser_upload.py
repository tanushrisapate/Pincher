import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

async def inspect():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        page.on("console", lambda m: print(f"CONSOLE [{m.type}]: {m.text}"))
        page.on("request", lambda r: print(f"REQUEST: {r.method} {r.url}") if ("onnx" in r.url or "model" in r.url) else None)

        print("Navigating to /dashboard/upload...")
        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        img_path = str(Path("dataset/val/tops/df2_000239_item1.jpg").resolve())
        print(f"Uploading {img_path}...")
        await page.set_input_files('input[type="file"]', img_path)

        for s in range(1, 20):
            await page.wait_for_timeout(1000)
            badge_cnt = await page.locator("text=AI Detected:").count()
            analyzing_cnt = await page.locator("text=DeepFashion2 AI Analyzing Garment").count()
            print(f"Second {s}: analyzing={analyzing_cnt}, badge={badge_cnt}")
            if badge_cnt > 0:
                print("Badge text:", await page.locator("text=AI Detected:").inner_text())
                cat = await page.evaluate("""() => {
                    for (const b of document.querySelectorAll('div.grid button')) {
                        if (b.className.includes('ring-2')) {
                            const l = b.querySelector('.font-bold');
                            return l ? l.innerText.trim() : 'found';
                        }
                    }
                    return 'none';
                }""")
                print("Selected Category Pill:", cat)
                break

        await browser.close()

if __name__ == "__main__":
    asyncio.run(inspect())
