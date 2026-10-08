import asyncio
import json
import os
import re
import time
from pathlib import Path
from playwright.async_api import async_playwright

MANIFEST_PATH = Path("scripts/stress_test_manifest_100.json")
RESULTS_PATH = Path("scripts/stress_test_results_100.json")

async def run_stress_test():
    print("=" * 80)
    print("PINCHER 100-IMAGE STRESS TEST: REAL BROWSER UPLOAD & WARDROBE PIPELINE")
    print("=" * 80)

    with open(MANIFEST_PATH, "r", encoding="utf-8") as f:
        manifest = json.load(f)

    assert len(manifest) == 100, f"Expected 100 images in manifest, found {len(manifest)}"

    browser_errors = []
    onnx_errors = []
    network_errors = []
    results = []

    start_total_time = time.time()

    async with async_playwright() as p:
        # Launch browser
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        # Listen to console & network
        def handle_console(msg):
            text = msg.text
            if msg.type == "error":
                browser_errors.append(f"Console Error: {text}")
                if "onnx" in text.lower():
                    onnx_errors.append(text)
            elif "onnx" in text.lower() and "fail" in text.lower():
                onnx_errors.append(text)

        def handle_page_error(err):
            browser_errors.append(f"Page Error: {err}")

        def handle_request_failed(req):
            if not req.url.endswith(".map"):
                network_errors.append(f"Failed Req: {req.method} {req.url}")

        page.on("console", handle_console)
        page.on("pageerror", handle_page_error)
        page.on("requestfailed", handle_request_failed)

        print("\nInitial navigation to /dashboard/upload to pre-warm ONNX session...")
        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        for idx, item in enumerate(manifest, 1):
            t_start = time.time()
            test_id = item["test_number"]
            expected = item["expected_category"]
            img_rel_path = item["image_path"]
            img_path = str(Path(img_rel_path).resolve())

            record = {
                "test_number": test_id,
                "index": idx,
                "image_path": img_rel_path,
                "expected": expected,
                "predicted": None,
                "confidence": None,
                "ui_selected_category": None,
                "ui_matches_prediction": False,
                "saved_successfully": False,
                "wardrobe_visible": False,
                "error_classification": None,
                "error_message": None,
                "elapsed_seconds": 0.0
            }

            try:
                # 1. Ensure on upload page
                if not page.url.endswith("/dashboard/upload"):
                    await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

                # 2. Upload the file
                file_input = page.locator('input[type="file"]')
                await file_input.set_input_files(img_path)

                # 3. Wait for AI inference badge
                badge = page.locator("text=AI Detected:")
                await badge.wait_for(state="visible", timeout=20000)
                badge_text = await badge.inner_text()

                # Parse prediction & confidence: e.g. "AI Detected: TOPS (82%)"
                match = re.search(r"AI Detected:\s*([A-Z]+)\s*\((\d+)%\)", badge_text)
                if match:
                    pred_cat = match.group(1).lower()
                    conf = int(match.group(2))
                    record["predicted"] = pred_cat
                    record["confidence"] = conf
                else:
                    record["error_classification"] = "E"
                    record["error_message"] = f"Failed to parse badge: {badge_text}"

                # 4. Check UI selected category card
                selected_cat = await page.evaluate("""() => {
                    for (const b of document.querySelectorAll('div.grid button')) {
                        if (b.className.includes('ring-2')) {
                            const l = b.querySelector('.font-bold.text-sm');
                            if (l) return l.innerText.trim().toLowerCase();
                        }
                    }
                    return 'none';
                }""")
                record["ui_selected_category"] = selected_cat
                record["ui_matches_prediction"] = (selected_cat == record["predicted"])

                # 5. Overwrite item name input with unique test name so user items are unaffected
                test_item_name = f"{test_id} {record['predicted'] or expected}".strip()
                name_input = page.locator('input[placeholder*="Jet Black"]')
                await name_input.fill(test_item_name)

                # 6. Click Save to Wardrobe
                save_btn = page.locator('button[type="submit"]:has-text("Save to Wardrobe")')
                await save_btn.wait_for(state="visible", timeout=5000)
                await save_btn.click()

                # 7. Wait for Success indication or redirection to wardrobe
                # Upload page shows "Saved to Wardrobe!" and redirects to /dashboard/wardrobe after 1200ms
                await page.wait_for_url("**/dashboard/wardrobe", timeout=12000)
                record["saved_successfully"] = True

                # 8. Verify the item appears in the Wardrobe UI (wait up to 5s for the fetch to resolve)
                item_card = page.locator(f"text={test_id}")
                try:
                    await item_card.wait_for(state="visible", timeout=5000)
                    record["wardrobe_visible"] = True
                except Exception:
                    # Check if present in DOM even if not in first viewport
                    record["wardrobe_visible"] = (await item_card.count() > 0)

                # Check if AI classification matched expected
                if record["predicted"] != expected:
                    record["error_classification"] = "A" # AI classification error
                    record["error_message"] = f"AI predicted {record['predicted']}, expected {expected}"

            except Exception as ex:
                record["error_message"] = str(ex)
                if record["saved_successfully"] is False:
                    record["error_classification"] = "C" # Save error
                elif record["predicted"] is None:
                    record["error_classification"] = "E" # ONNX/Browser error
                else:
                    record["error_classification"] = "B" # UI error
                print(f"[{test_id}] ERROR: {ex}")

            record["elapsed_seconds"] = round(time.time() - t_start, 2)
            results.append(record)

            is_match = (record["predicted"] == expected)
            match_symbol = "[OK]" if is_match else "[MISMATCH]"
            print(f"[{idx:03d}/100] {test_id} | Exp: {expected:9s} | Pred: {str(record['predicted']):9s} ({str(record['confidence'])}%) | Saved: {record['saved_successfully']} | Visible: {record['wardrobe_visible']} | {match_symbol} ({record['elapsed_seconds']}s)", flush=True)

        total_duration = round(time.time() - start_total_time, 2)
        print("\n" + "=" * 80)
        print("ALL 100 UPLOADS FINISHED! PROCEEDING TO WARDROBE VERIFICATION & PERSISTENCE CHECK")
        print("=" * 80)

        # -------------------------------------------------------------
        # WARDROBE VERIFICATION PHASE
        # -------------------------------------------------------------
        print("\n--- Testing Wardrobe Page, Filters & Refresh Persistence ---")
        await page.goto("http://localhost:3000/dashboard/wardrobe", wait_until="networkidle")

        # 1. Total items count in DOM
        rendered_names = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('h3, .font-serif')).map(el => el.innerText.trim());
        }""")
        test_items_on_page = [name for name in rendered_names if "TEST_" in name]
        print(f"Unique TEST_ items immediately visible in Wardrobe: {len(test_items_on_page)} / 100")

        # 2. Test each category filter tab
        categories_to_test = ["tops", "bottoms", "outerwear", "dresses"]
        filter_results = {}
        for cat in categories_to_test:
            # Click tab
            cat_tab = page.locator(f"button:has-text('{cat.capitalize()}')")
            await cat_tab.click()
            await page.wait_for_timeout(600)
            cat_names = await page.evaluate("""() => {
                return Array.from(document.querySelectorAll('h3, .font-serif')).map(el => el.innerText.trim());
            }""")
            cat_test_items = [name for name in cat_names if "TEST_" in name]
            filter_results[cat] = len(cat_test_items)
            print(f"Filter [{cat.capitalize()}]: Found {len(cat_test_items)} test items")

        # Click back to All Items
        all_tab = page.locator("button:has-text('All Items')")
        await all_tab.click()
        await page.wait_for_timeout(600)

        # 3. Refresh the browser and verify persistence
        print("\nRefreshing browser to test persistence...")
        await page.reload(wait_until="networkidle")
        await page.wait_for_timeout(1000)

        refreshed_names = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('h3, .font-serif')).map(el => el.innerText.trim());
        }""")
        refreshed_test_items = [name for name in refreshed_names if "TEST_" in name]
        print(f"TEST_ items visible AFTER page reload: {len(refreshed_test_items)} / 100")

        # 4. Check for broken images
        broken_images = await page.evaluate("""() => {
            const imgs = Array.from(document.querySelectorAll('img'));
            return imgs.filter(img => !img.complete || img.naturalWidth === 0).map(img => img.src);
        }""")
        print(f"Broken images detected on Wardrobe page: {len(broken_images)}")

        await browser.close()

    # Save detailed JSON report
    summary_report = {
        "total_test_duration_seconds": total_duration,
        "average_upload_time_seconds": round(total_duration / 100, 2),
        "total_attempted": 100,
        "total_saved": sum(1 for r in results if r["saved_successfully"]),
        "total_wardrobe_visible": sum(1 for r in results if r["wardrobe_visible"]),
        "filter_results": filter_results,
        "persisted_after_refresh_count": len(refreshed_test_items),
        "broken_images_count": len(broken_images),
        "browser_errors": browser_errors,
        "onnx_errors": onnx_errors,
        "network_errors": network_errors,
        "results": results
    }

    with open(RESULTS_PATH, "w", encoding="utf-8") as f:
        json.dump(summary_report, f, indent=2)

    print(f"\nSaved stress test results to {RESULTS_PATH}")

if __name__ == "__main__":
    asyncio.run(run_stress_test())
