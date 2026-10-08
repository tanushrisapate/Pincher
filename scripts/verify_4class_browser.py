import asyncio
import json
import re
from pathlib import Path
from playwright.async_api import async_playwright

TEST_CASES = [
    {"id": "Test 1 - Top", "expected_id": "tops", "expected_label": "Tops", "path": "dataset/val/tops/df2_000239_item1.jpg"},
    {"id": "Test 2 - Bottom", "expected_id": "bottoms", "expected_label": "Bottoms", "path": "dataset/val/bottoms/df2_001165_item4.jpg"},
    {"id": "Test 3 - Dress", "expected_id": "dresses", "expected_label": "Dresses", "path": "dataset/val/dresses/df2_001934_item2.jpg"},
    {"id": "Test 4 - Outerwear", "expected_id": "outerwear", "expected_label": "Outerwear", "path": "dataset/val/outerwear/df2_002159_item1.jpg"}
]

async def verify_4class_ui():
    console_errors = []
    page_errors = []
    results = {}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        # -------------------------------------------------------------
        # STEP 1: Verify Upload Page
        # -------------------------------------------------------------
        print("\n=== STEP 1: Upload Page Verification ===")
        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        # Check Category Pills
        upload_pills = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('div.grid button div > div.font-bold'))
                .map(el => el.innerText.trim());
        }""")
        print(f"Upload Page Category Pills ({len(upload_pills)}): {upload_pills}")
        assert upload_pills == ["Tops", "Bottoms", "Outerwear", "Dresses"], f"Unexpected upload pills: {upload_pills}"
        assert "Shoes" not in upload_pills, "Shoes found in upload page!"
        assert "Accessories" not in upload_pills, "Accessories found in upload page!"

        # Test each of the 4 validation images
        for item in TEST_CASES:
            t_id = item["id"]
            exp_id = item["expected_id"]
            exp_label = item["expected_label"]
            abs_path = str(Path(item["path"]).resolve())
            print(f"\n--- Testing {t_id} ({exp_label}) ---")

            await page.set_input_files('input[type="file"]', abs_path)
            badge = page.locator("text=AI Detected:")
            await badge.wait_for(state="visible", timeout=15000)
            badge_text = await badge.inner_text()
            print(f"Badge: '{badge_text}'")

            # Match confidence
            match = re.search(r"AI Detected:\s*([A-Z]+)\s*\((\d+)%\)", badge_text)
            assert match, f"Could not parse badge: {badge_text}"
            pred_cat = match.group(1).lower()
            confidence = int(match.group(2))

            # Selected Category Pill
            selected_pill = await page.evaluate("""() => {
                for (const b of document.querySelectorAll('div.grid button')) {
                    if (b.className.includes('ring-2')) {
                        const titleEl = b.querySelector('div > div.font-bold');
                        if (titleEl) return titleEl.innerText.trim();
                    }
                }
                return 'none';
            }""")
            print(f"Selected Pill: '{selected_pill}' | Confidence: {confidence}%")

            # Has AI Pick badge on pill
            has_ai_pick = await page.evaluate("""() => {
                for (const b of document.querySelectorAll('div.grid button')) {
                    if (b.className.includes('ring-2')) {
                        return b.innerText.includes('AI Pick');
                    }
                }
                return false;
            }""")

            assert pred_cat == exp_id, f"Expected {exp_id}, got {pred_cat}"
            assert selected_pill == exp_label, f"Expected {exp_label} pill selected, got {selected_pill}"
            assert has_ai_pick, "AI Pick badge not shown on active pill"
            assert confidence > 0, f"Expected confidence > 0, got {confidence}"

            results[exp_id] = {
                "badge": badge_text,
                "confidence": confidence,
                "selected_pill": selected_pill,
                "has_ai_pick": has_ai_pick
            }

            # Reset preview
            await page.locator('button:has(svg.lucide-x)').first.click()
            await page.locator('input[type="file"]').wait_for(state="attached")
            await page.wait_for_timeout(300)

        # -------------------------------------------------------------
        # STEP 2: Verify Wardrobe Page
        # -------------------------------------------------------------
        print("\n=== STEP 2: Wardrobe Page Verification ===")
        await page.goto("http://localhost:3000/dashboard/wardrobe", wait_until="networkidle")

        wardrobe_filters = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('div.flex button'))
                .map(el => el.innerText.trim())
                .filter(txt => ['All Items', 'Tops', 'Bottoms', 'Outerwear', 'Dresses', 'Shoes', 'Accessories'].includes(txt));
        }""")
        print(f"Wardrobe Filter Tabs: {wardrobe_filters}")
        assert wardrobe_filters == ["All Items", "Tops", "Bottoms", "Outerwear", "Dresses"], f"Unexpected wardrobe filters: {wardrobe_filters}"
        assert "Shoes" not in wardrobe_filters, "Shoes found in wardrobe filters!"
        assert "Accessories" not in wardrobe_filters, "Accessories found in wardrobe filters!"

        await browser.close()

    print("\n" + "=" * 70)
    print(" BROWSER 4-CLASS VERIFICATION COMPLETE: ALL CHECKS PASSED")
    print("=" * 70)
    print(f"Console errors: {len(console_errors)}")
    print(f"Page errors: {len(page_errors)}")

if __name__ == "__main__":
    asyncio.run(verify_4class_ui())
