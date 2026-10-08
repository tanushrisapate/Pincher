import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

TEST_CASES = [
    ("tops", "Tops", "dataset/val/tops/df2_000239_item1.jpg"),
    ("bottoms", "Bottoms", "dataset/val/bottoms/df2_001165_item4.jpg"),
    ("dresses", "Dresses", "dataset/val/dresses/df2_001934_item2.jpg"),
    ("outerwear", "Outerwear", "dataset/val/outerwear/df2_002159_item1.jpg")
]

async def verify_ui_pills():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        for expected_id, expected_label, rel_path in TEST_CASES:
            abs_path = str(Path(rel_path).resolve())
            await page.set_input_files('input[type="file"]', abs_path)
            await page.wait_for_selector("text=AI Detected:")

            badge = await page.locator("text=AI Detected:").inner_text()
            title = await page.locator('input[placeholder*="Jet Black"]').input_value()

            # Find selected card in the category grid
            selected_label = await page.evaluate("""() => {
                const btns = Array.from(document.querySelectorAll('div.grid button'));
                for (const b of btns) {
                    if (b.className.includes('ring-2')) {
                        const titleEl = b.querySelector('div > div.font-bold');
                        if (titleEl) {
                            return titleEl.innerText.trim();
                        }
                    }
                }
                return 'none';
            }""")

            print(f"[{expected_id.upper()}] Badge: '{badge}' | Selected Card: '{selected_label}' | Title: '{title}'")
            assert selected_label == expected_label, f"Expected card '{expected_label}' to be selected, but got '{selected_label}'"

            await page.locator('button:has(svg.lucide-x)').first.click()
            await page.wait_for_timeout(500)

        await browser.close()
        print("\nAll 4 category pills verified to match model predictions!")

if __name__ == "__main__":
    asyncio.run(verify_ui_pills())
