import asyncio
import os
import json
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

async def run_browser_verification():
    print("=" * 70)
    print(" PHASE 6 - STEP 3: REAL BROWSER INFERENCE VERIFICATION")
    print("=" * 70)

    results = []
    network_requests = []
    console_logs = []
    page_errors = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        context = await browser.new_context()
        page = await context.new_page()

        # Capture network requests
        def log_request(request):
            url = request.url
            if ".onnx" in url or "model" in url:
                network_requests.append({
                    "url": url,
                    "method": request.method,
                    "resource_type": request.resource_type
                })
        page.on("request", log_request)

        # Capture console messages
        def log_console(msg):
            console_logs.append({
                "type": msg.type,
                "text": msg.text
            })
            if msg.type in ["error", "warning"]:
                print(f"[Browser Console {msg.type.upper()}] {msg.text}")
        page.on("console", log_console)

        # Capture page errors
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        print("Navigating to http://localhost:3000/dashboard/upload...")
        await page.goto("http://localhost:3000/dashboard/upload", wait_until="networkidle")

        # 1. Verify Category Buttons Exist
        category_buttons = await page.locator("div.grid button").all()
        rendered_categories = []
        for btn in category_buttons:
            text = await btn.inner_text()
            lines = [line.strip() for line in text.split("\n") if line.strip()]
            if len(lines) >= 2:
                rendered_categories.append(lines[1].lower())
            elif len(lines) == 1:
                rendered_categories.append(lines[0].lower())

        print(f"Detected Manual Category Buttons: {rendered_categories}")

        # 2. Test each garment image
        for item in TEST_IMAGES:
            test_id = item["id"]
            expected = item["expected"]
            img_path = str(Path(item["path"]).resolve())
            print(f"\n--- Testing: {test_id} ({expected}) ---")
            print(f"File: {img_path}")

            # Locate file input
            file_input = page.locator('input[type="file"]')
            await file_input.set_input_files(img_path)

            # Wait for AI detection badge to appear
            # The badge has text "AI Detected: <CATEGORY> (<CONFIDENCE>%)"
            try:
                badge = page.locator("text=AI Detected:")
                await badge.wait_for(timeout=15000)
                badge_text = await badge.inner_text()
                print(f"Badge Text: {badge_text}")

                # Check form inputs
                # Form input name value
                name_input = page.locator('input[placeholder*="Jet Black"]')
                item_name = await name_input.input_value()
                print(f"Form Auto-filled Title: '{item_name}'")

                # Check which category card is selected
                # Selected card has 'ring-2' or 'border-[#B8860B]'
                selected_card = page.locator("div.grid button.ring-2")
                selected_text = await selected_card.inner_text()
                selected_category = selected_text.split("\n")[1].strip().lower() if "\n" in selected_text else selected_text.strip().lower()
                print(f"Selected Category Pill: {selected_category}")

                # Extract confidence from badge text
                # e.g., "AI Detected: TOPS (88%)"
                import re
                match = re.search(r"AI Detected:\s*([A-Z]+)\s*\((\d+)%\)", badge_text)
                if match:
                    pred_cat = match.group(1).lower()
                    pred_conf = int(match.group(2))
                else:
                    pred_cat = selected_category
                    pred_conf = -1

                results.append({
                    "test_id": test_id,
                    "expected": expected,
                    "predicted": pred_cat,
                    "confidence": pred_conf,
                    "badge_text": badge_text,
                    "auto_selected_category": selected_category,
                    "form_title": item_name,
                    "ui_selected_matches_prediction": (selected_category == pred_cat),
                    "success": (pred_cat == expected)
                })

            except Exception as e:
                print(f"Error waiting for AI detection badge: {e}")
                results.append({
                    "test_id": test_id,
                    "expected": expected,
                    "error": str(e),
                    "success": False
                })

            # Click remove button to clear for next test
            remove_btn = page.locator('button:has(svg.lucide-x)')
            if await remove_btn.count() > 0:
                await remove_btn.first.click()
                await page.wait_for_timeout(500)

        await browser.close()

    print("\n" + "=" * 70)
    print(" VERIFICATION RUN SUMMARY")
    print("=" * 70)

    # Check network requests
    print("\nModel Network Requests Captured:")
    onnx_loaded = False
    old_onnx_loaded = False
    for req in network_requests:
        print(f"  {req['method']} {req['url']}")
        if "pincher_4class_small_v1.onnx" in req["url"]:
            onnx_loaded = True
        if "pincher_clothing_model.onnx" in req["url"]:
            old_onnx_loaded = True

    print(f"\nNew 4-Class ONNX Requested: {onnx_loaded}")
    print(f"Old 6-Class ONNX Requested: {old_onnx_loaded}")

    output_data = {
        "results": results,
        "rendered_categories": rendered_categories,
        "model_requests": network_requests,
        "console_errors": [log for log in console_logs if log["type"] == "error"],
        "page_errors": page_errors,
        "new_onnx_loaded": onnx_loaded,
        "old_onnx_not_loaded": not old_onnx_loaded
    }

    with open("models/exports/browser_verification_results.json", "w", encoding="utf-8") as f:
        json.dump(output_data, f, indent=2)

    print("\nSaved full run results to: models/exports/browser_verification_results.json")

if __name__ == "__main__":
    asyncio.run(run_browser_verification())
