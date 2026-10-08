import asyncio
import re
from pathlib import Path
from playwright.async_api import async_playwright

TEST_IMAGES = [
    {
        "id": "Test 1 - Top/Shirt",
        "expected": "tops",
        "path": "dataset/val/tops/df2_000239_item1.jpg"
    },
    {
        "id": "Test 2 - Bottom/Trouser",
        "expected": "bottoms",
        "path": "dataset/val/bottoms/df2_001165_item4.jpg"
    },
    {
        "id": "Test 3 - Dress",
        "expected": "dresses",
        "path": "dataset/val/dresses/df2_001934_item2.jpg"
    },
    {
        "id": "Test 4 - Outerwear/Jacket",
        "expected": "outerwear",
        "path": "dataset/val/outerwear/df2_002159_item1.jpg"
    }
]

async def verify_app():
    print("=" * 70)
    print("PINCHER VERIFICATION: 4-CATEGORY SYSTEM & CLEAN DASHBOARD")
    print("=" * 70)

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        # ---------------------------------------------------------
        # 1. VERIFY /dashboard
        # ---------------------------------------------------------
        print("\n--- 1. Checking /dashboard ---")
        await page.goto("http://localhost:3000/dashboard", wait_until="networkidle")

        # Check navigation links
        nav_links = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('header nav a, nav a')).map(el => el.innerText.trim());
        }""")
        print(f"Header Nav Links: {nav_links}")

        for forbidden in ["Studio", "Color Theory", "Stats", "Analytics", "Insights"]:
            assert not any(forbidden.lower() in link.lower() for link in nav_links), f"Forbidden nav item found: {forbidden}"
        print("PASS: No Studio, Color Theory, or Stats in navigation!")

        # Check for fake data strings on /dashboard
        body_text = await page.evaluate("() => document.body.innerText")
        for fake_str in ["+37", "45 items", "Outfits generated: 12", "Outfits generated", "White Leather Sneakers", "Classic Sunglasses", "Minimal Watch"]:
            assert fake_str not in body_text, f"Found fake string in dashboard body: '{fake_str}'"
        print("PASS: No fake counters (+37, 45 items, 12 generated) or mock accessories in Overview!")

        # Check Quick Actions
        quick_action_labels = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('a span')).map(el => el.innerText.trim());
        }""")
        for forbidden in ["Color Match", "Studio", "Stats"]:
            assert forbidden not in quick_action_labels, f"Forbidden quick action found: {forbidden}"
        print("PASS: Quick Actions clean and point only to real routes!")

        # ---------------------------------------------------------
        # 2. VERIFY /dashboard/wardrobe
        # ---------------------------------------------------------
        print("\n--- 2. Checking /dashboard/wardrobe ---")
        await page.goto("http://localhost:3000/dashboard/wardrobe", wait_until="networkidle")
        wardrobe_tabs = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('button')).map(el => el.innerText.trim()).filter(t => ['All Items', 'Tops', 'Bottoms', 'Outerwear', 'Dresses', 'Shoes', 'Accessories'].includes(t));
        }""")
        print(f"Wardrobe category tabs: {wardrobe_tabs}")
        expected_tabs = ['All Items', 'Tops', 'Bottoms', 'Outerwear', 'Dresses']
        assert wardrobe_tabs == expected_tabs, f"Expected {expected_tabs}, but got {wardrobe_tabs}"
        print("PASS: Wardrobe filter tabs strictly Tops, Bottoms, Outerwear, Dresses!")

        # ---------------------------------------------------------
        # 3. VERIFY /dashboard/upload
        # ---------------------------------------------------------
        print("\n--- 3. Checking /dashboard/upload ---")
        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        category_buttons = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('div.grid button .font-bold')).map(el => el.innerText.trim().toLowerCase());
        }""")
        print(f"Upload Category Buttons: {category_buttons}")
        expected_categories = ['tops', 'bottoms', 'outerwear', 'dresses']
        assert category_buttons == expected_categories, f"Expected {expected_categories}, but got {category_buttons}"
        print("PASS: Upload category selection strictly Tops, Bottoms, Outerwear, Dresses!")

        # Test AI classification with the 4 test images
        print("\n--- 4. Testing 4-Class AI Inference in Browser ---")
        for item in TEST_IMAGES:
            test_id = item["id"]
            expected = item["expected"]
            img_path = str(Path(item["path"]).resolve())
            print(f"\nTesting: {test_id} (Expected: {expected})")

            await page.set_input_files('input[type="file"]', img_path)

            badge = page.locator("text=AI Detected:")
            await badge.wait_for(state="visible", timeout=15000)
            badge_text = await badge.inner_text()
            print(f"AI Detected badge: '{badge_text}'")

            match = re.search(r"AI Detected:\s*([A-Z]+)\s*\((\d+)%\)", badge_text)
            assert match, f"Could not parse badge: {badge_text}"
            pred_cat = match.group(1).lower()
            confidence = int(match.group(2))

            # Check selected category pill (active button has ring-2 class)
            selected_cat = await page.evaluate("""() => {
                for (const b of document.querySelectorAll('div.grid button')) {
                    if (b.className.includes('ring-2')) {
                        const l = b.querySelector('.font-bold.text-sm');
                        if (l) return l.innerText.trim().toLowerCase();
                    }
                }
                return 'none';
            }""")
            print(f"Auto-selected button: {selected_cat}")

            assert pred_cat == expected, f"Expected {expected}, got {pred_cat}"
            assert selected_cat == expected, f"Expected button {expected} to be selected, got {selected_cat}"
            print(f"RESULT: SUCCESS ({pred_cat}, confidence {confidence}%)")

            # Remove uploaded image for next test
            remove_btn = page.locator('button:has(svg.lucide-x)')
            if await remove_btn.count() > 0:
                await remove_btn.click()
                await page.wait_for_timeout(400)

        print("\n" + "=" * 70)
        print("ALL VERIFICATION CHECKS PASSED PERFECTLY!")
        print("=" * 70)
        await browser.close()

if __name__ == "__main__":
    asyncio.run(verify_app())
