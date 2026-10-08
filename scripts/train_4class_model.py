import os
import sys
import json
import time
import random
from pathlib import Path
import numpy as np

import torch
import torch.nn as nn
import torch.optim as optim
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
TRAIN_DIR = DATASET_DIR / "train"
VAL_DIR = DATASET_DIR / "val"
CHECKPOINTS_DIR = BASE_DIR / "models" / "checkpoints_4class"

def set_seed(seed=42):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False

def calculate_metrics(conf_matrix, classes):
    """
    Computes accuracy, per-class Precision, Recall, F1, and Macro-F1 from a confusion matrix.
    conf_matrix shape: [num_classes, num_classes] where rows are true, columns are predicted.
    """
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

def evaluate(model, loader, criterion, device, classes):
    model.eval()
    running_loss = 0.0
    num_samples = 0
    num_classes = len(classes)
    conf_matrix = np.zeros((num_classes, num_classes), dtype=np.int64)

    with torch.no_grad():
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            outputs = model(images)
            loss = criterion(outputs, labels)

            running_loss += loss.item() * images.size(0)
            num_samples += labels.size(0)

            _, preds = outputs.max(1)
            for t, p in zip(labels.cpu().numpy(), preds.cpu().numpy()):
                conf_matrix[t, p] += 1

    avg_loss = (running_loss / num_samples) if num_samples > 0 else 0.0
    metrics = calculate_metrics(conf_matrix, classes)
    metrics["loss"] = round(avg_loss, 4)
    return metrics

def train_pipeline():
    set_seed(42)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    print("=" * 70)
    print(" PINCHER PHASE 2: 4-CLASS TRAINING PIPELINE")
    print("=" * 70)
    print(f"Device: {device}")
    print(f"Seed: 42")
    print(f"Train Directory: {TRAIN_DIR}")
    print(f"Val Directory:   {VAL_DIR}")
    print(f"Checkpoints Dir: {CHECKPOINTS_DIR}")
    print("=" * 70)

    # 1. Load canonical class mapping
    classes_path = DATASET_DIR / "classes.json"
    if not classes_path.exists():
        raise FileNotFoundError(f"Canonical classes.json missing: {classes_path}")
    with open(classes_path, "r", encoding="utf-8") as f:
        meta = json.load(f)
    classes = meta["classes"]
    class_to_idx = meta["class_to_idx"]
    num_classes = len(classes)
    print(f"Loaded Classes ({num_classes}): {classes}")
    print(f"Class to Index: {class_to_idx}")

    # 2. Data Transforms
    # Semantics-preserving training transforms (no vertical flip, no severe crop)
    train_transform = transforms.Compose([
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.RandomRotation(degrees=10),
        transforms.ColorJitter(brightness=0.15, contrast=0.15, saturation=0.15),
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
    ])

    # Deterministic validation transforms (no random augmentation)
    val_transform = transforms.Compose([
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
    ])

    # 3. Load Datasets
    train_dataset = datasets.ImageFolder(str(TRAIN_DIR), transform=train_transform)
    val_dataset = datasets.ImageFolder(str(VAL_DIR), transform=val_transform)

    # Strict class parity check
    assert train_dataset.class_to_idx == class_to_idx, f"Train ImageFolder index mismatch: {train_dataset.class_to_idx} != {class_to_idx}"
    assert val_dataset.class_to_idx == class_to_idx, f"Val ImageFolder index mismatch: {val_dataset.class_to_idx} != {class_to_idx}"

    train_loader = DataLoader(train_dataset, batch_size=32, shuffle=True, num_workers=0)
    val_loader = DataLoader(val_dataset, batch_size=32, shuffle=False, num_workers=0)

    print(f"\nLoaded Datasets: {len(train_dataset)} Train samples | {len(val_dataset)} Validation samples")

    # 4. Model Architecture: MobileNetV3-Small
    print("\nInstantiating MobileNetV3-Small with ImageNet pretrained weights...")
    model = models.mobilenet_v3_small(weights=models.MobileNet_V3_Small_Weights.DEFAULT)
    in_features = model.classifier[0].in_features

    model.classifier = nn.Sequential(
        nn.Linear(in_features, 256),
        nn.Hardswish(),
        nn.Dropout(p=0.2),
        nn.Linear(256, num_classes)
    )
    model = model.to(device)

    total_params = sum(p.numel() for p in model.parameters())
    backbone_params = sum(p.numel() for p in model.features.parameters())
    head_params = sum(p.numel() for p in model.classifier.parameters())
    print(f"Total Parameters:    {total_params:,}")
    print(f"Backbone Parameters: {backbone_params:,}")
    print(f"Head Parameters:     {head_params:,}")

    # Loss function with mild label smoothing (0.05)
    criterion = nn.CrossEntropyLoss(label_smoothing=0.05)

    CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
    best_model_path = CHECKPOINTS_DIR / "best_model.pth"

    # Save class mapping immediately
    with open(CHECKPOINTS_DIR / "class_mapping.json", "w", encoding="utf-8") as f:
        json.dump({"classes": classes, "class_to_idx": class_to_idx}, f, indent=2)

    # Tracking structures across the entire run
    training_history = []
    epoch_val_metrics = []

    # GLOBAL best tracker across BOTH Stage 1 and Stage 2
    global_best_val_macro_f1 = -1.0
    global_best_epoch = -1
    global_best_stage = ""
    global_best_metrics = None

    start_training_time = time.time()
    current_global_epoch = 0

    # =========================================================================
    # STAGE 1: CLASSIFIER HEAD WARMUP (5 Epochs)
    # =========================================================================
    stage1_epochs = 5
    print("\n" + "=" * 70)
    print(f" STAGE 1: CLASSIFIER WARMUP ({stage1_epochs} Epochs, Backbone Frozen)")
    print("=" * 70)

    # Freeze backbone
    for p in model.features.parameters():
        p.requires_grad = False
    for p in model.classifier.parameters():
        p.requires_grad = True

    stage1_trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    assert stage1_trainable == head_params, f"Stage 1 parameter mismatch: {stage1_trainable} != {head_params}"
    print(f"Verified Stage 1 Trainable Parameters: {stage1_trainable:,} (Head Only)")

    optimizer_s1 = optim.AdamW(model.classifier.parameters(), lr=1e-3, weight_decay=1e-4)

    for epoch in range(1, stage1_epochs + 1):
        current_global_epoch += 1
        model.train()
        running_loss = 0.0
        correct = 0
        total = 0
        ep_start = time.time()

        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer_s1.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer_s1.step()

            running_loss += loss.item() * images.size(0)
            _, predicted = outputs.max(1)
            total += labels.size(0)
            correct += predicted.eq(labels).sum().item()

        ep_duration = time.time() - ep_start
        train_loss = running_loss / total
        train_acc = (correct / total) * 100.0

        val_res = evaluate(model, val_loader, criterion, device, classes)
        val_macro_f1 = val_res["macro_f1"]
        val_acc = val_res["accuracy"]
        val_loss = val_res["loss"]

        is_new_best = val_macro_f1 > global_best_val_macro_f1
        if is_new_best:
            global_best_val_macro_f1 = val_macro_f1
            global_best_epoch = current_global_epoch
            global_best_stage = "Stage 1 (Warmup)"
            global_best_metrics = val_res
            torch.save({
                "epoch": current_global_epoch,
                "stage": global_best_stage,
                "model_state_dict": model.state_dict(),
                "val_macro_f1": val_macro_f1,
                "val_accuracy": val_acc,
                "val_loss": val_loss,
                "val_metrics": val_res,
                "classes": classes,
                "class_to_idx": class_to_idx,
                "arch": "mobilenet_v3_small",
                "total_params": total_params
            }, best_model_path)

        flag = " [NEW GLOBAL BEST]" if is_new_best else ""
        print(f"Epoch [{current_global_epoch:02d}/20] (Stage 1 - Ep {epoch}/{stage1_epochs}) | "
              f"Train Loss: {train_loss:.4f}, Train Acc: {train_acc:.1f}% | "
              f"Val Loss: {val_loss:.4f}, Val Acc: {val_acc:.1f}%, Val Macro-F1: {val_macro_f1:.2f}% | "
              f"Time: {ep_duration:.1f}s{flag}")

        training_history.append({
            "global_epoch": current_global_epoch,
            "stage": "Stage 1",
            "train_loss": round(train_loss, 4),
            "train_acc": round(train_acc, 2),
            "val_loss": val_loss,
            "val_acc": val_acc,
            "val_macro_f1": val_macro_f1,
            "duration_sec": round(ep_duration, 1)
        })
        epoch_val_metrics.append({
            "global_epoch": current_global_epoch,
            "stage": "Stage 1",
            "metrics": val_res
        })

    # =========================================================================
    # STAGE 2: END-TO-END FINE-TUNING (Up to 15 Epochs)
    # =========================================================================
    stage2_max_epochs = 15
    print("\n" + "=" * 70)
    print(f" STAGE 2: END-TO-END FINE-TUNING (Up to {stage2_max_epochs} Epochs, Backbone Unfrozen)")
    print(f" Global Best Macro-F1 from Stage 1: {global_best_val_macro_f1:.2f}% (Epoch {global_best_epoch})")
    print("=" * 70)

    # Unfreeze backbone
    for p in model.features.parameters():
        p.requires_grad = True
    for p in model.classifier.parameters():
        p.requires_grad = True

    stage2_trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    assert stage2_trainable == total_params, f"Stage 2 parameter mismatch: {stage2_trainable} != {total_params}"
    print(f"Verified Stage 2 Trainable Parameters: {stage2_trainable:,} (All Layers Active)")

    # Differential learning rates: 3e-5 backbone, 3e-4 head
    optimizer_s2 = optim.AdamW([
        {"params": model.features.parameters(), "lr": 3e-5},
        {"params": model.classifier.parameters(), "lr": 3e-4}
    ], weight_decay=1e-4)

    scheduler_s2 = optim.lr_scheduler.CosineAnnealingLR(optimizer_s2, T_max=stage2_max_epochs, eta_min=1e-6)

    early_stopping_patience = 5
    patience_counter = 0

    for epoch in range(1, stage2_max_epochs + 1):
        current_global_epoch += 1
        model.train()
        running_loss = 0.0
        correct = 0
        total = 0
        ep_start = time.time()

        for images, labels in train_loader:
            images, labels = images.to(device), labels.to(device)
            optimizer_s2.zero_grad()
            outputs = model(images)
            loss = criterion(outputs, labels)
            loss.backward()
            optimizer_s2.step()

            running_loss += loss.item() * images.size(0)
            _, predicted = outputs.max(1)
            total += labels.size(0)
            correct += predicted.eq(labels).sum().item()

        scheduler_s2.step()
        ep_duration = time.time() - ep_start
        train_loss = running_loss / total
        train_acc = (correct / total) * 100.0

        val_res = evaluate(model, val_loader, criterion, device, classes)
        val_macro_f1 = val_res["macro_f1"]
        val_acc = val_res["accuracy"]
        val_loss = val_res["loss"]

        # Evaluate against the single GLOBAL best Macro-F1
        is_new_global_best = val_macro_f1 > global_best_val_macro_f1
        if is_new_global_best:
            global_best_val_macro_f1 = val_macro_f1
            global_best_epoch = current_global_epoch
            global_best_stage = "Stage 2 (Fine-Tuning)"
            global_best_metrics = val_res
            patience_counter = 0
            torch.save({
                "epoch": current_global_epoch,
                "stage": global_best_stage,
                "model_state_dict": model.state_dict(),
                "val_macro_f1": val_macro_f1,
                "val_accuracy": val_acc,
                "val_loss": val_loss,
                "val_metrics": val_res,
                "classes": classes,
                "class_to_idx": class_to_idx,
                "arch": "mobilenet_v3_small",
                "total_params": total_params
            }, best_model_path)
        else:
            patience_counter += 1

        flag = " [NEW GLOBAL BEST]" if is_new_global_best else f" (Patience: {patience_counter}/{early_stopping_patience})"
        print(f"Epoch [{current_global_epoch:02d}/20] (Stage 2 - Ep {epoch:02d}/{stage2_max_epochs:02d}) | "
              f"Train Loss: {train_loss:.4f}, Train Acc: {train_acc:.1f}% | "
              f"Val Loss: {val_loss:.4f}, Val Acc: {val_acc:.1f}%, Val Macro-F1: {val_macro_f1:.2f}% | "
              f"Time: {ep_duration:.1f}s{flag}")

        training_history.append({
            "global_epoch": current_global_epoch,
            "stage": "Stage 2",
            "train_loss": round(train_loss, 4),
            "train_acc": round(train_acc, 2),
            "val_loss": val_loss,
            "val_acc": val_acc,
            "val_macro_f1": val_macro_f1,
            "duration_sec": round(ep_duration, 1)
        })
        epoch_val_metrics.append({
            "global_epoch": current_global_epoch,
            "stage": "Stage 2",
            "metrics": val_res
        })

        if patience_counter >= early_stopping_patience:
            print(f"\n[Early Stopping Triggered] No improvement in Validation Macro-F1 for {early_stopping_patience} consecutive epochs.")
            break

    total_duration = time.time() - start_training_time

    # =========================================================================
    # SAVE FULL ARTIFACTS AND METADATA
    # =========================================================================
    with open(CHECKPOINTS_DIR / "training_history.json", "w", encoding="utf-8") as f:
        json.dump(training_history, f, indent=2)

    with open(CHECKPOINTS_DIR / "val_metrics.json", "w", encoding="utf-8") as f:
        json.dump(epoch_val_metrics, f, indent=2)

    train_config = {
        "experiment_name": "Pincher 4-Class Baseline Transfer Learning",
        "random_seed": 42,
        "model_architecture": "MobileNetV3-Small",
        "total_parameters": total_params,
        "backbone_parameters": backbone_params,
        "head_parameters": head_params,
        "classes": classes,
        "class_to_idx": class_to_idx,
        "batch_size": 32,
        "stage1_epochs": stage1_epochs,
        "stage1_lr_head": 1e-3,
        "stage2_max_epochs": stage2_max_epochs,
        "stage2_lr_backbone": 3e-5,
        "stage2_lr_head": 3e-4,
        "optimizer": "AdamW",
        "weight_decay": 1e-4,
        "scheduler": "CosineAnnealingLR",
        "loss_function": "CrossEntropyLoss(label_smoothing=0.05)",
        "augmentation": {
            "RandomHorizontalFlip": 0.5,
            "RandomRotation": 10,
            "ColorJitter": {"brightness": 0.15, "contrast": 0.15, "saturation": 0.15},
            "Normalize": {"mean": [0.485, 0.456, 0.406], "std": [0.229, 0.224, 0.225]}
        },
        "total_global_epochs_run": current_global_epoch,
        "best_epoch": global_best_epoch,
        "best_stage": global_best_stage,
        "best_val_macro_f1": global_best_val_macro_f1,
        "device": str(device),
        "total_training_duration_seconds": round(total_duration, 1)
    }
    with open(CHECKPOINTS_DIR / "train_config.json", "w", encoding="utf-8") as f:
        json.dump(train_config, f, indent=2)

    print("\n" + "=" * 70)
    print(" TRAINING SUMMARY")
    print("=" * 70)
    print(f"Total Epochs Run:             {current_global_epoch}")
    print(f"Global Best Epoch:            {global_best_epoch} ({global_best_stage})")
    print(f"Global Best Validation Macro-F1: {global_best_val_macro_f1:.2f}%")
    print(f"Total Training Duration:      {total_duration:.1f}s")
    print(f"Saved Checkpoint:             {best_model_path}")
    print(f"Training History:             {CHECKPOINTS_DIR / 'training_history.json'}")
    print(f"Validation Metrics Log:       {CHECKPOINTS_DIR / 'val_metrics.json'}")
    print(f"Configuration Record:         {CHECKPOINTS_DIR / 'train_config.json'}")
    print("=" * 70)

if __name__ == "__main__":
    train_pipeline()
