import os
import sys
import json
import time
from pathlib import Path
import numpy as np

import torch
import torch.nn as nn
from torchvision import datasets, transforms, models
import onnx
import onnxruntime as ort

# Ensure UTF-8 stdout
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

BASE_DIR = Path("c:/Users/ASUS/Desktop/PIncher")
DATASET_DIR = BASE_DIR / "dataset"
VAL_DIR = DATASET_DIR / "val"
CKPT_PATH = BASE_DIR / "models" / "checkpoints_4class" / "best_model.pth"
EXPORTS_DIR = BASE_DIR / "models" / "exports"
EXPORT_ONNX_PATH = EXPORTS_DIR / "pincher_4class_small_v1.onnx"
PROD_ONNX_PATH = BASE_DIR / "models" / "pincher_clothing_model.onnx"

def calculate_metrics(conf_matrix, classes):
    num_classes = len(classes)
    total_samples = conf_matrix.sum()
    correct_samples = np.trace(conf_matrix)
    overall_accuracy = (correct_samples / total_samples * 100.0) if total_samples > 0 else 0.0

    per_class = {}
    f1_list = []

    for c_idx, c_name in enumerate(classes):
        tp = conf_matrix[c_idx, c_idx]
        fp = conf_matrix[:, c_idx].sum() - tp
        fn = conf_matrix[c_idx, :].sum() - tp

        prec = (tp / (tp + fp) * 100.0) if (tp + fp) > 0 else 0.0
        rec = (tp / (tp + fn) * 100.0) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

        per_class[c_name] = {
            "true_positive": int(tp),
            "false_positive": int(fp),
            "false_negative": int(fn),
            "precision": round(prec, 2),
            "recall": round(rec, 2),
            "f1_score": round(f1, 2)
        }
        f1_list.append(f1)

    macro_f1 = float(np.mean(f1_list)) if len(f1_list) > 0 else 0.0

    return {
        "accuracy": round(overall_accuracy, 2),
        "macro_f1": round(macro_f1, 2),
        "per_class": per_class,
        "confusion_matrix": conf_matrix.tolist()
    }

def main():
    print("=" * 70)
    print(" PINCHER PHASE 5: ONNX EXPORT & EQUIVALENCE PIPELINE")
    print("=" * 70)

    # ---------------------------------------------------------
    # PART 1: ONNX EXPORT
    # ---------------------------------------------------------
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Loading verified PyTorch checkpoint: {CKPT_PATH}")
    ckpt = torch.load(CKPT_PATH, map_location="cpu", weights_only=False)
    classes = ckpt["classes"]
    class_to_idx = ckpt["class_to_idx"]
    print(f"Classes ({len(classes)}): {classes}")
    print(f"Class to idx: {class_to_idx}")

    # Build model in eval mode
    model = models.mobilenet_v3_small(weights=None)
    model.classifier = nn.Sequential(
        nn.Linear(576, 256),
        nn.Hardswish(),
        nn.Dropout(p=0.2),
        nn.Linear(256, len(classes))
    )
    model.load_state_dict(ckpt["model_state_dict"])
    model.eval()

    dummy_input = torch.randn(1, 3, 224, 224, dtype=torch.float32)

    opset_version = 17
    print(f"\nExporting ONNX model to: {EXPORT_ONNX_PATH}")
    print(f"Input shape: [1, 3, 224, 224], dtype: float32, opset: {opset_version}")

    torch.onnx.export(
        model,
        dummy_input,
        str(EXPORT_ONNX_PATH),
        export_params=True,
        opset_version=opset_version,
        do_constant_folding=True,
        input_names=["input"],
        output_names=["output"],
        dynamic_axes=None  # Fixed batch size 1 for standard edge deployment, or we can check
    )

    print("ONNX export completed.")

    # ---------------------------------------------------------
    # PART 2: EXPORT VALIDATION
    # ---------------------------------------------------------
    print("\n" + "=" * 70)
    print(" PART 2: ONNX STRUCTURAL VALIDATION")
    print("=" * 70)

    if not EXPORT_ONNX_PATH.exists():
        raise FileNotFoundError(f"Exported ONNX file missing: {EXPORT_ONNX_PATH}")

    file_size_bytes = EXPORT_ONNX_PATH.stat().st_size
    print(f"Exported file exists: True")
    print(f"File size: {file_size_bytes:,} bytes ({file_size_bytes / (1024*1024):.2f} MB)")

    onnx_model = onnx.load(str(EXPORT_ONNX_PATH))
    onnx.checker.check_model(onnx_model)
    print("ONNX checker: STRUCTURALLY VALID (check_model passed with 0 errors)")

    actual_opset = onnx_model.opset_import[0].version
    print(f"Model opset: {actual_opset}")

    # Inspect inputs/outputs via onnxruntime
    session_options = ort.SessionOptions()
    session_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    ort_session = ort.InferenceSession(str(EXPORT_ONNX_PATH), session_options, providers=["CPUExecutionProvider"])

    input_info = ort_session.get_inputs()[0]
    output_info = ort_session.get_outputs()[0]
    print(f"Input name: '{input_info.name}', shape: {input_info.shape}, type: {input_info.type}")
    print(f"Output name: '{output_info.name}', shape: {output_info.shape}, type: {output_info.type}")

    assert input_info.name == "input", f"Unexpected input name: {input_info.name}"
    assert input_info.shape == [1, 3, 224, 224], f"Unexpected input shape: {input_info.shape}"
    assert output_info.shape == [1, 4], f"Unexpected output shape: {output_info.shape}"

    # ---------------------------------------------------------
    # PART 3 & 4: PYTORCH vs ONNX EQUIVALENCE TESTING
    # ---------------------------------------------------------
    print("\n" + "=" * 70)
    print(" PART 3 & 4: FULL VALIDATION SET EQUIVALENCE TESTING (1,000 images)")
    print("=" * 70)

    val_transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
    ])

    val_dataset = datasets.ImageFolder(str(VAL_DIR), transform=val_transform)
    assert val_dataset.class_to_idx == class_to_idx, f"ImageFolder class index mismatch: {val_dataset.class_to_idx} != {class_to_idx}"
    print(f"Loaded validation samples: {len(val_dataset)} (Expected: 1,000)")

    softmax = nn.Softmax(dim=1)

    max_abs_logit_diff = 0.0
    sum_abs_logit_diff = 0.0
    total_logit_elements = 0

    max_abs_prob_diff = 0.0
    sum_abs_prob_diff = 0.0
    total_prob_elements = 0

    disagreements = 0
    disagreement_details = []

    conf_matrix_torch = np.zeros((len(classes), len(classes)), dtype=np.int64)
    conf_matrix_onnx = np.zeros((len(classes), len(classes)), dtype=np.int64)

    start_eval_time = time.time()

    with torch.no_grad():
        for i in range(len(val_dataset)):
            img_tensor, label = val_dataset[i]
            img_batch = img_tensor.unsqueeze(0)  # [1, 3, 224, 224]

            # 1. PyTorch inference
            torch_logits = model(img_batch).numpy()  # [1, 4]
            torch_probs = softmax(torch.from_numpy(torch_logits)).numpy()
            torch_pred = int(np.argmax(torch_logits, axis=1)[0])

            # 2. ONNX Runtime inference
            ort_inputs = {input_info.name: img_batch.numpy()}
            onnx_logits = ort_session.run(None, ort_inputs)[0]  # [1, 4]
            onnx_probs = softmax(torch.from_numpy(onnx_logits)).numpy()
            onnx_pred = int(np.argmax(onnx_logits, axis=1)[0])

            # Accumulate confusion matrices
            conf_matrix_torch[label, torch_pred] += 1
            conf_matrix_onnx[label, onnx_pred] += 1

            # Logit diffs
            logit_diff = np.abs(torch_logits - onnx_logits)
            max_abs_logit_diff = max(max_abs_logit_diff, float(np.max(logit_diff)))
            sum_abs_logit_diff += float(np.sum(logit_diff))
            total_logit_elements += logit_diff.size

            # Prob diffs
            prob_diff = np.abs(torch_probs - onnx_probs)
            max_abs_prob_diff = max(max_abs_prob_diff, float(np.max(prob_diff)))
            sum_abs_prob_diff += float(np.sum(prob_diff))
            total_prob_elements += prob_diff.size

            # Prediction check
            if torch_pred != onnx_pred:
                disagreements += 1
                img_path, _ = val_dataset.samples[i]
                disagreement_details.append({
                    "sample_index": i,
                    "image_path": img_path,
                    "true_label": classes[label],
                    "torch_pred": classes[torch_pred],
                    "onnx_pred": classes[onnx_pred],
                    "torch_logits": torch_logits.tolist(),
                    "onnx_logits": onnx_logits.tolist()
                })

    eval_duration = time.time() - start_eval_time
    mean_abs_logit_diff = sum_abs_logit_diff / total_logit_elements
    mean_abs_prob_diff = sum_abs_prob_diff / total_prob_elements
    total_images = len(val_dataset)
    agreement_pct = ((total_images - disagreements) / total_images) * 100.0

    torch_metrics = calculate_metrics(conf_matrix_torch, classes)
    onnx_metrics = calculate_metrics(conf_matrix_onnx, classes)

    # ---------------------------------------------------------
    # PART 5: CLASS MAPPING ARTIFACT
    # ---------------------------------------------------------
    export_metadata = {
        "model_path": str(EXPORT_ONNX_PATH),
        "source_checkpoint": str(CKPT_PATH),
        "classes": classes,
        "class_to_idx": class_to_idx,
        "input_name": input_info.name,
        "input_shape": input_info.shape,
        "output_name": output_info.name,
        "output_shape": output_info.shape,
        "opset": actual_opset,
        "total_val_samples": total_images,
        "agreement_pct": agreement_pct,
        "num_disagreements": disagreements,
        "max_abs_logit_diff": float(max_abs_logit_diff),
        "mean_abs_logit_diff": float(mean_abs_logit_diff),
        "max_abs_prob_diff": float(max_abs_prob_diff),
        "mean_abs_prob_diff": float(mean_abs_prob_diff),
        "torch_val_accuracy": torch_metrics["accuracy"],
        "onnx_val_accuracy": onnx_metrics["accuracy"],
        "torch_val_macro_f1": torch_metrics["macro_f1"],
        "onnx_val_macro_f1": onnx_metrics["macro_f1"],
        "torch_per_class": torch_metrics["per_class"],
        "onnx_per_class": onnx_metrics["per_class"],
        "eval_duration_sec": round(eval_duration, 2)
    }

    metadata_path = EXPORTS_DIR / "export_metadata.json"
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(export_metadata, f, indent=2)

    # ---------------------------------------------------------
    # PRINT RESULTS
    # ---------------------------------------------------------
    print(f"\nCompleted evaluation of {total_images} validation images in {eval_duration:.2f}s.")
    print("-" * 70)
    print(f"Prediction Agreement:          {agreement_pct:.2f}% ({total_images - disagreements}/{total_images})")
    print(f"Number of Disagreements:       {disagreements}")
    print(f"Max Absolute Logit Diff:       {max_abs_logit_diff:.6e}")
    print(f"Mean Absolute Logit Diff:      {mean_abs_logit_diff:.6e}")
    print(f"Max Absolute Prob Diff:        {max_abs_prob_diff:.6e}")
    print(f"Mean Absolute Prob Diff:       {mean_abs_prob_diff:.6e}")
    print("-" * 70)
    print(f"PyTorch Val Accuracy:          {torch_metrics['accuracy']:.2f}%")
    print(f"ONNX Val Accuracy:             {onnx_metrics['accuracy']:.2f}%")
    print(f"PyTorch Val Macro-F1:          {torch_metrics['macro_f1']:.2f}%")
    print(f"ONNX Val Macro-F1:             {onnx_metrics['macro_f1']:.2f}%")
    print("-" * 70)
    print("Per-Class Validation F1 Comparison:")
    for c_name in classes:
        print(f"  {c_name:<12}: PyTorch F1 = {torch_metrics['per_class'][c_name]['f1_score']:.2f}% | "
              f"ONNX F1 = {onnx_metrics['per_class'][c_name]['f1_score']:.2f}%")
    print("=" * 70)

if __name__ == "__main__":
    main()
