import os
import sys
import json
from pathlib import Path
import numpy as np

import torch
import torch.nn as nn
from torch.utils.data import DataLoader
from torchvision import datasets, transforms, models

# Ensure UTF-8 stdout
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

BASE_DIR = Path("c:/Users/ASUS/Desktop/PIncher")
DATASET_DIR = BASE_DIR / "dataset"
TEST_DIR = DATASET_DIR / "test"
CHECKPOINTS_DIR = BASE_DIR / "models" / "checkpoints_4class"
BEST_MODEL_PATH = CHECKPOINTS_DIR / "best_model.pth"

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

def evaluate_test_set():
    print("=" * 70)
    print(" PINCHER PHASE 3: HELD-OUT TEST SET EVALUATION")
    print("=" * 70)
    print(f"Model Checkpoint: {BEST_MODEL_PATH}")
    print(f"Test Directory:   {TEST_DIR}")
    print("=" * 70)

    if not BEST_MODEL_PATH.exists():
        raise FileNotFoundError(f"Checkpoint not found: {BEST_MODEL_PATH}. Training must be run first.")
    if not TEST_DIR.exists():
        raise FileNotFoundError(f"Test directory not found: {TEST_DIR}.")

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print(f"Evaluation Device: {device}")

    # 1. Load canonical class mapping
    classes_path = DATASET_DIR / "classes.json"
    with open(classes_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    classes = meta["classes"]
    class_to_idx = meta["class_to_idx"]
    num_classes = len(classes)

    # 2. Deterministic preprocessing (identical to validation)
    test_transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
    ])

    test_dataset = datasets.ImageFolder(str(TEST_DIR), transform=test_transform)
    assert test_dataset.class_to_idx == class_to_idx, f"Test class mapping mismatch: {test_dataset.class_to_idx} != {class_to_idx}"
    test_loader = DataLoader(test_dataset, batch_size=32, shuffle=False, num_workers=0)
    print(f"Test Set Loaded: {len(test_dataset)} samples across {num_classes} classes.")

    # 3. Load Model
    print("Loading best model weights...")
    checkpoint = torch.load(BEST_MODEL_PATH, map_location=device, weights_only=False)
    model = models.mobilenet_v3_small(weights=None)
    in_features = model.classifier[0].in_features
    model.classifier = nn.Sequential(
        nn.Linear(in_features, 256),
        nn.Hardswish(),
        nn.Dropout(p=0.2),
        nn.Linear(256, num_classes)
    )
    model.load_state_dict(checkpoint["model_state_dict"])
    model = model.to(device)
    model.eval()

    print(f"Checkpoint Origin: Epoch {checkpoint.get('epoch')} ({checkpoint.get('stage')}) | "
          f"Validation Macro-F1 at checkpoint: {checkpoint.get('val_macro_f1')}%")

    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)

    # 4. Evaluation Loop
    running_loss = 0.0
    num_samples = 0
    conf_matrix = np.zeros((num_classes, num_classes), dtype=np.int64)

    with torch.no_grad():
        for images, labels in test_loader:
            images, labels = images.to(device), labels.to(device)
            outputs = model(images)
            loss = criterion(outputs, labels)

            running_loss += loss.item() * images.size(0)
            num_samples += labels.size(0)

            _, preds = outputs.max(1)
            for t, p in zip(labels.cpu().numpy(), preds.cpu().numpy()):
                conf_matrix[t, p] += 1

    avg_loss = (running_loss / num_samples) if num_samples > 0 else 0.0
    test_results = calculate_metrics(conf_matrix, classes)
    test_results["loss"] = round(avg_loss, 4)
    test_results["checkpoint_epoch"] = checkpoint.get("epoch")
    test_results["checkpoint_stage"] = checkpoint.get("stage")
    test_results["validation_macro_f1_at_checkpoint"] = checkpoint.get("val_macro_f1")

    # 5. Output Results Table
    print("\n" + "=" * 70)
    print(" HELD-OUT TEST BENCHMARK RESULTS")
    print("=" * 70)
    print(f"Overall Test Accuracy: {test_results['accuracy']:.2f}%")
    print(f"Macro-Averaged F1:     {test_results['macro_f1']:.2f}%")
    print(f"Test Loss:             {test_results['loss']:.4f}")
    print("-" * 70)
    print(f"{'Class':<12} | {'Precision':<10} | {'Recall':<10} | {'F1-Score':<10} | {'Samples (TP/Total)'}")
    print("-" * 70)
    for c_idx, c_name in enumerate(classes):
        p_data = test_results["per_class"][c_name]
        total_class_samples = int(conf_matrix[c_idx, :].sum())
        print(f"{c_name:<12} | {p_data['precision']:>8.2f}% | {p_data['recall']:>8.2f}% | {p_data['f1_score']:>8.2f}% | "
              f"{p_data['true_positive']:>3d} / {total_class_samples:>3d}")
    print("-" * 70)

    # Print Confusion Matrix
    print("\nConfusion Matrix (Rows: True Class | Columns: Predicted Class):")
    header = "True \\ Pred   |" + "".join([f"{c[:10]:>12}" for c in classes])
    print(header)
    print("-" * len(header))
    for r_idx, r_name in enumerate(classes):
        row_str = f"{r_name:<14}|" + "".join([f"{conf_matrix[r_idx, c_idx]:>12d}" for c_idx in range(num_classes)])
        print(row_str)

    # 6. Save Benchmark Results
    output_path = CHECKPOINTS_DIR / "test_benchmark_results.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(test_results, f, indent=2)

    print("\n" + "=" * 70)
    print(f"Test Benchmark Results saved to: {output_path}")
    print("=" * 70)

if __name__ == "__main__":
    evaluate_test_set()
