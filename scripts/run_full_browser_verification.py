import asyncio
import json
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

async def run_full_browser_verification():
    print("=" * 70)
    print(" PHASE 6 - TASK 5: REAL BROWSER INFERENCE VERIFICATION")
    print("=" * 70)

    results = []
    network_requests = []
    console_logs = []
    page_errors = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        # Track network requests
        def log_request(request):
            url = request.url
            if ".onnx" in url or "model" in url:
                network_requests.append({
                    "url": url,
                    "method": request.method,
                    "resource_type": request.resource_type
                })
        page.on("request", log_request)

        # Track console messages
        def log_console(msg):
            console_logs.append({
                "type": msg.type,
                "text": msg.text
            })
            if msg.type in ["error", "warning"]:
                print(f"[Console {msg.type.upper()}] {msg.text}")
        page.on("console", log_console)

        # Track uncaught page errors
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        print("Navigating to http://localhost:3000/dashboard/upload...")
        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        # 1. Verify Category Buttons Exist
        rendered_categories = await page.evaluate("""() => {
            return Array.from(document.querySelectorAll('div.grid button .font-bold')).map(el => el.innerText.trim().toLowerCase());
        }""")
        print(f"Manual Category Buttons Rendered ({len(rendered_categories)}): {rendered_categories}")

        # 2. Test each garment image
        for item in TEST_IMAGES:
            test_id = item["id"]
            expected = item["expected"]
            img_path = str(Path(item["path"]).resolve())
            print(f"\n--- Testing: {test_id} (Expected: {expected}) ---")
            print(f"Image File: {img_path}")

            # Upload image
            await page.set_input_files('input[type="file"]', img_path)

            # Wait for AI Detected badge to appear
            badge = page.locator("text=AI Detected:")
            await badge.wait_for(state="visible", timeout=15000)
            badge_text = await badge.inner_text()
            print(f"Badge Rendered: '{badge_text}'")

            # Extract predicted category & confidence percentage from badge
            # Example: "AI Detected: TOPS (82%)"
            match = re.search(r"AI Detected:\s*([A-Z]+)\s*\((\d+)%\)", badge_text)
            assert match, f"Could not parse badge text: {badge_text}"
            pred_cat = match.group(1).lower()
            confidence = int(match.group(2))

            # Verify auto-filled title
            name_input = page.locator('input[placeholder*="Jet Black"]')
            item_name = await name_input.input_value()
            print(f"Auto-filled Form Title: '{item_name}'")

            # Check selected category pill
            selected_cat = await page.evaluate("""() => {
                for (const b of document.querySelectorAll('div.grid button')) {
                    if (b.className.includes('ring-2')) {
                        const l = b.querySelector('.font-bold');
                        if (l) return l.innerText.trim().toLowerCase();
                    }
                }
                return 'none';
            }""")
            print(f"Selected Category Pill: '{selected_cat}'")

            ui_matches = (selected_cat == pred_cat)
            prediction_correct = (pred_cat == expected)
            is_non_zero = (confidence > 0)

            print(f"Prediction: {pred_cat} (Confidence: {confidence}%) | Correct: {prediction_correct} | UI Selected: {ui_matches}")

            results.append({
                "test_id": test_id,
                "expected": expected,
                "predicted": pred_cat,
                "confidence_percent": confidence,
                "is_confidence_greater_than_zero": is_non_zero,
                "badge_text": badge_text,
                "selected_category_pill": selected_cat,
                "ui_matches_prediction": ui_matches,
                "form_title": item_name,
                "prediction_correct": prediction_correct
            })

            # Clear image for next test
            remove_btn = page.locator('button:has(svg.lucide-x)')
            if await remove_btn.count() > 0:
                await remove_btn.first.click()
                # Wait until image preview resets
                await page.locator('input[type="file"]').wait_for(state="attached")
                await page.wait_for_timeout(500)

        await browser.close()

    print("\n" + "=" * 70)
    print(" VERIFICATION RUN SUMMARY")
    print("=" * 70)

    # Check network calls
    print("\nModel Network Requests Logged:")
    new_onnx_loaded = False
    old_onnx_loaded = False
    for req in network_requests:
        print(f"  {req['method']} {req['url']}")
        if "pincher_4class_small_v1_web.onnx" in req["url"]:
            new_onnx_loaded = True
        if "pincher_clothing_model.onnx" in req["url"]:
            old_onnx_loaded = True

    print(f"\nSelf-Contained 4-Class ONNX Requested: {new_onnx_loaded}")
    print(f"Old 6-Class ONNX Requested: {old_onnx_loaded}")
    print(f"Console Errors: {len([c for c in console_logs if c['type'] == 'error'])}")
    print(f"Page Errors: {len(page_errors)}")

    final_payload = {
        "results": results,
        "rendered_categories": rendered_categories,
        "network_requests": network_requests,
        "new_onnx_loaded": new_onnx_loaded,
        "old_onnx_loaded": old_onnx_loaded,
        "console_errors": [c for c in console_logs if c["type"] == "error"],
        "page_errors": page_errors
    }

    with open("models/exports/browser_verification_final.json", "w", encoding="utf-8") as f:
        json.dump(final_payload, f, indent=2)

    print("Saved final browser verification results to: models/exports/browser_verification_final.json")

if __name__ == "__main__":
    asyncio.run(run_full_browser_verification())
