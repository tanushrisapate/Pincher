import json

with open("scripts/stress_test_results_100.json", "r", encoding="utf-8") as f:
    data = json.load(f)

failures = [r for r in data["results"] if r["predicted"] != r["expected"]]
print(f"Total AI Classification Errors: {len(failures)}")
for r in failures:
    print(f"- {r['test_number']}: {r['image_path']} | Expected: {r['expected']} | Predicted: {r['predicted']} ({r['confidence']}%)")
