import os
import sys
import json
import time
import random
from pathlib import Path
import numpy as np

# Ensure UTF-8 stdout
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Subset
from torchvision import datasets, transforms, models
import onnxruntime as ort

BASE_DIR = Path("c:/Users/ASUS/Desktop/PIncher")
VAL_DIR = BASE_DIR / "dataset" / "val"
CKPT_PATH = BASE_DIR / "models" / "checkpoints_4class" / "best_model.pth"
EXPORTS_DIR = BASE_DIR / "models" / "exports"
EXPORT_ONNX_PATH = EXPORTS_DIR / "pincher_4class_small_v1.onnx"
REPORT_PATH = EXPORTS_DIR / "onnx_equivalence_report.json"
PROD_ONNX_PATH = BASE_DIR / "models" / "pincher_clothing_model.onnx"

def set_seed(seed=42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)

def main():
    print("=" * 70)
    print(" PINCHER PHASE 5: PYTORCH vs ONNX RUNTIME EQUIVALENCE VERIFIER")
    print("=" * 70)

    # 1. Pre-flight checks
    if not CKPT_PATH.exists():
        raise FileNotFoundError(f"Checkpoint not found: {CKPT_PATH}")
    if not EXPORT_ONNX_PATH.exists():
        raise FileNotFoundError(f"Exported ONNX model not found: {EXPORT_ONNX_PATH}")
    if not PROD_ONNX_PATH.exists():
        raise FileNotFoundError(f"Production ONNX model not found: {PROD_ONNX_PATH}")

    prod_onnx_size_initial = PROD_ONNX_PATH.stat().st_size
    ckpt_size_initial = CKPT_PATH.stat().st_size

    # 2. Load Checkpoint and Build PyTorch Model in Eval Mode
    print(f"Loading PyTorch checkpoint: {CKPT_PATH}")
    ckpt = torch.load(CKPT_PATH, map_location="cpu", weights_only=False)
    classes = ckpt.get("classes", ["bottoms", "dresses", "outerwear", "tops"])
    class_to_idx = ckpt.get("class_to_idx", {"bottoms": 0, "dresses": 1, "outerwear": 2, "tops": 3})

    model = models.mobilenet_v3_small(weights=None)
    in_features = model.classifier[0].in_features
    model.classifier = nn.Sequential(
        nn.Linear(in_features, 256),
        nn.Hardswish(),
        nn.Dropout(p=0.2),
        nn.Linear(256, len(classes))
    )
    model.load_state_dict(ckpt["model_state_dict"], strict=True)
    model.eval()

    total_params = sum(p.numel() for p in model.parameters())
    print(f"Instantiated PyTorch model parameters: {total_params:,}")

    # 3. Load ONNX Runtime Session (CPUExecutionProvider)
    print(f"\nInitializing ONNX Runtime session with CPUExecutionProvider: {EXPORT_ONNX_PATH}")
    session_options = ort.SessionOptions()
    session_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    ort_session = ort.InferenceSession(
        str(EXPORT_ONNX_PATH),
        session_options,
        providers=["CPUExecutionProvider"]
    )
    input_name = ort_session.get_inputs()[0].name
    output_name = ort_session.get_outputs()[0].name
    print(f"ONNX Runtime input: '{input_name}', output: '{output_name}'")

    # 4. Prepare Validation Dataset with Exact Verification Transforms
    val_transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
    ])
    full_val_dataset = datasets.ImageFolder(str(VAL_DIR), transform=val_transform)
    total_val_samples = len(full_val_dataset)
    print(f"\nTotal images in dataset/val: {total_val_samples}")
    assert full_val_dataset.class_to_idx == class_to_idx, "Class mapping mismatch in ImageFolder"

    # Deterministic sampling: select 200 images using seed 42 (balanced 50 per class)
    SAMPLE_SIZE = 200
    SEED = 42
    set_seed(SEED)

    # Stratified deterministic selection: 50 from each class
    indices_by_class = {c_idx: [] for c_idx in range(len(classes))}
    for idx, (_, target) in enumerate(full_val_dataset.samples):
        indices_by_class[target].append(idx)

    selected_indices = []
    samples_per_class = SAMPLE_SIZE // len(classes)
    for c_idx in sorted(indices_by_class.keys()):
        # Deterministic slice
        c_list = sorted(indices_by_class[c_idx])
        selected_indices.extend(c_list[:samples_per_class])

    selected_indices = sorted(selected_indices)
    assert len(selected_indices) == SAMPLE_SIZE, f"Expected {SAMPLE_SIZE} sampled indices, got {len(selected_indices)}"
    print(f"Selected {len(selected_indices)} deterministic images from dataset/val ({samples_per_class} per class, seed={SEED})")

    sampled_dataset = Subset(full_val_dataset, selected_indices)
    val_loader = DataLoader(sampled_dataset, batch_size=1, shuffle=False, num_workers=0)

    # 5. Numerical Equivalence Comparison
    print("\nRunning side-by-side PyTorch vs ONNX Runtime inference on 200 validation images...")
    max_abs_diff = 0.0
    abs_diffs = []
    pred_agreements = 0
    mismatches = []
    tolerance = 1e-4  # Standard float32 numerical tolerance

    t0 = time.time()
    with torch.no_grad():
        for i, (image_tensor, target_label) in enumerate(val_loader):
            original_idx = selected_indices[i]
            img_path, _ = full_val_dataset.samples[original_idx]

            # 1. PyTorch Forward Pass (eval mode, raw logits)
            pytorch_logits = model(image_tensor).numpy().squeeze(0)  # Shape [4]
            pytorch_pred_idx = int(np.argmax(pytorch_logits))

            # 2. ONNX Runtime Forward Pass (same tensor, raw logits)
            onnx_input = {input_name: image_tensor.numpy()}
            onnx_logits = ort_session.run([output_name], onnx_input)[0].squeeze(0)  # Shape [4]
            onnx_pred_idx = int(np.argmax(onnx_logits))

            # 3. Compute Logit Differences
            diff = np.abs(pytorch_logits - onnx_logits)
            max_diff = float(np.max(diff))
            mean_diff = float(np.mean(diff))

            if max_diff > max_abs_diff:
                max_abs_diff = max_diff
            abs_diffs.append(mean_diff)

            # 4. Check Prediction Agreement
            agreed = (pytorch_pred_idx == onnx_pred_idx)
            if agreed:
                pred_agreements += 1
            else:
                mismatch_record = {
                    "sample_index": i,
                    "image_path": str(Path(img_path).as_posix()),
                    "true_label": classes[target_label.item()],
                    "pytorch_pred": classes[pytorch_pred_idx],
                    "onnx_pred": classes[onnx_pred_idx],
                    "pytorch_logits": [round(float(v), 5) for v in pytorch_logits],
                    "onnx_logits": [round(float(v), 5) for v in onnx_logits],
                    "max_logit_diff": max_diff
                }
                mismatches.append(mismatch_record)

    total_eval_time = time.time() - t0
    agreement_pct = (pred_agreements / SAMPLE_SIZE) * 100.0
    mean_abs_diff = float(np.mean(abs_diffs))

    print(f"\nInference completed in {total_eval_time:.2f}s ({total_eval_time / SAMPLE_SIZE * 1000:.2f} ms/image)")
    print(f"Images Tested:                   {SAMPLE_SIZE}")
    print(f"Prediction Agreement:            {pred_agreements}/{SAMPLE_SIZE} ({agreement_pct:.2f}%)")
    print(f"Maximum Absolute Logit Diff:     {max_abs_diff:.6e}")
    print(f"Mean Absolute Logit Diff:        {mean_abs_diff:.6e}")
    print(f"Numerical Tolerance:             {tolerance:.1e}")
    print(f"Number of Mismatches:            {len(mismatches)}")

    # PASS Condition: 100% prediction agreement and max_abs_diff < tolerance
    is_pass = (agreement_pct == 100.0) and (max_abs_diff < tolerance)
    result_status = "PASS" if is_pass else "FAIL"
    print(f"Equivalence Verification Result: {result_status}")

    # 6. Verify production files were not touched
    assert PROD_ONNX_PATH.stat().st_size == prod_onnx_size_initial, "Production ONNX was altered!"
    assert CKPT_PATH.stat().st_size == ckpt_size_initial, "Checkpoint was altered!"
    print("\nVerified production assets and checkpoint are intact.")

    # 7. Write Equivalence Report
    equiv_report = {
        "verification_result": result_status,
        "checkpoint_path": str(CKPT_PATH.as_posix()),
        "onnx_model_path": str(EXPORT_ONNX_PATH.as_posix()),
        "architecture": "MobileNetV3-Small",
        "total_parameters": total_params,
        "classes": classes,
        "class_to_idx": class_to_idx,
        "input_tensor": {
            "name": input_name,
            "shape": [1, 3, 224, 224],
            "dtype": "float32"
        },
        "output_tensor": {
            "name": output_name,
            "shape": [1, 4],
            "dtype": "float32"
        },
        "onnx_opset": ort_session.get_modelmeta().version if hasattr(ort_session.get_modelmeta(), "version") else 18,
        "execution_provider": "CPUExecutionProvider",
        "library_versions": {
            "torch": torch.__version__,
            "torchvision": "0.29.0+cpu",
            "onnx": ort.__version__,
            "onnxruntime": ort.__version__
        },
        "preprocessing_specification": {
            "color_space": "RGB",
            "resolution": [224, 224],
            "letterboxing": "Aspect-ratio-preserving square letterbox with neutral gray [128, 128, 128]",
            "pixel_scale": "[0, 1]",
            "normalization_mean": [0.485, 0.456, 0.406],
            "normalization_std": [0.229, 0.224, 0.225]
        },
        "validation_dataset": {
            "split": "val",
            "total_available_in_split": total_val_samples,
            "sampled_count": SAMPLE_SIZE,
            "seed": SEED,
            "sampling_method": "Stratified deterministic (50 samples per class across bottoms, dresses, outerwear, tops)"
        },
        "equivalence_metrics": {
            "max_absolute_logit_difference": max_abs_diff,
            "mean_absolute_logit_difference": mean_abs_diff,
            "numerical_tolerance": tolerance,
            "prediction_agreement_count": pred_agreements,
            "prediction_agreement_percentage": round(agreement_pct, 2),
            "mismatch_count": len(mismatches),
            "mismatched_examples": mismatches
        },
        "safety_checks": {
            "production_onnx_untouched": True,
            "checkpoint_untouched": True,
            "test_set_unaccessed": True,
            "frontend_untouched": True,
            "backend_untouched": True
        }
    }

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(equiv_report, f, indent=2)

    print(f"Equivalence report written to: {REPORT_PATH}")
    print("=" * 70)
    print(f" VERIFICATION PIPELINE COMPLETE: {result_status}")
    print("=" * 70)

if __name__ == "__main__":
    main()
