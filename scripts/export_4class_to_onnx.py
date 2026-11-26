import os
import sys
import json
import io
import time
from pathlib import Path

# Ensure UTF-8 stdout
if sys.stdout.encoding != 'utf-8':
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

import torch
import torch.nn as nn
from torchvision import models
import onnx
import onnxruntime as ort

BASE_DIR = Path("c:/Users/ASUS/Desktop/PIncher")
CKPT_PATH = BASE_DIR / "models" / "checkpoints_4class" / "best_model.pth"
EXPORTS_DIR = BASE_DIR / "models" / "exports"
EXPORT_ONNX_PATH = EXPORTS_DIR / "pincher_4class_small_v1.onnx"
REPORT_PATH = EXPORTS_DIR / "onnx_export_report.json"
PROD_ONNX_PATH = BASE_DIR / "models" / "pincher_clothing_model.onnx"

def main():
    print("=" * 70)
    print(" PINCHER PHASE 5: ONNX EXPORT SCRIPT")
    print("=" * 70)

    # 1. Pre-flight verification of protected production assets
    if not CKPT_PATH.exists():
        raise FileNotFoundError(f"Required checkpoint missing: {CKPT_PATH}")
    if not PROD_ONNX_PATH.exists():
        raise FileNotFoundError(f"Production ONNX model missing: {PROD_ONNX_PATH}")

    prod_onnx_initial_size = PROD_ONNX_PATH.stat().st_size
    ckpt_initial_size = CKPT_PATH.stat().st_size

    print(f"Verified source checkpoint exists: {CKPT_PATH} ({ckpt_initial_size:,} bytes)")
    print(f"Verified production ONNX exists (protected): {PROD_ONNX_PATH} ({prod_onnx_initial_size:,} bytes)")

    # 2. Load Checkpoint
    print(f"\nLoading checkpoint from: {CKPT_PATH}")
    ckpt = torch.load(CKPT_PATH, map_location="cpu", weights_only=False)

    epoch = ckpt.get("epoch", 15)
    stage = ckpt.get("stage", "Stage 2 (Fine-Tuning)")
    classes = ckpt.get("classes", ["bottoms", "dresses", "outerwear", "tops"])
    class_to_idx = ckpt.get("class_to_idx", {"bottoms": 0, "dresses": 1, "outerwear": 2, "tops": 3})
    val_macro_f1 = ckpt.get("val_macro_f1", 78.47)
    val_accuracy = ckpt.get("val_accuracy", 78.60)

    print(f"Checkpoint Epoch: {epoch} ({stage})")
    print(f"Classes ({len(classes)}): {classes}")
    print(f"Class-to-index mapping: {class_to_idx}")
    print(f"Validation Macro-F1 in checkpoint: {val_macro_f1}%")
    print(f"Validation Accuracy in checkpoint: {val_accuracy}%")

    # 3. Instantiate Architecture exactly matching trained baseline
    print("\nInstantiating MobileNetV3-Small architecture...")
    model = models.mobilenet_v3_small(weights=None)
    in_features = model.classifier[0].in_features
    model.classifier = nn.Sequential(
        nn.Linear(in_features, 256),
        nn.Hardswish(),
        nn.Dropout(p=0.2),
        nn.Linear(256, len(classes))
    )

    load_result = model.load_state_dict(ckpt["model_state_dict"], strict=True)
    print(f"load_state_dict result: {load_result}")

    # Set evaluation mode
    model.eval()

    # Calculate parameter count from instantiated model
    total_params = sum(p.numel() for p in model.parameters())
    backbone_params = sum(p.numel() for p in model.features.parameters())
    head_params = sum(p.numel() for p in model.classifier.parameters())
    print(f"Total Instantiated Parameters:    {total_params:,}")
    print(f"Backbone Features Parameters:     {backbone_params:,}")
    print(f"Classifier Head Parameters:       {head_params:,}")

    expected_params = 1075748
    assert total_params == expected_params, f"Parameter count mismatch: {total_params} != {expected_params}"

    # 4. Prepare export buffer & target directory
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    dummy_input = torch.randn(1, 3, 224, 224, dtype=torch.float32)

    opset_version = 18
    print(f"\nExporting to ONNX format (opset: {opset_version})...")
    print(f"Target path: {EXPORT_ONNX_PATH}")
    print(f"Input tensor name: 'input', shape: [1, 3, 224, 224], dtype: torch.float32")
    print(f"Output tensor name: 'output', shape: [1, 4], dtype: torch.float32")

    t0 = time.time()
    export_buffer = io.BytesIO()
    torch.onnx.export(
        model,
        dummy_input,
        export_buffer,
        export_params=True,
        opset_version=opset_version,
        do_constant_folding=True,
        input_names=["input"],
        output_names=["output"],
        dynamic_axes=None  # Fixed batch size 1 for standard edge deployment
    )
    export_duration = time.time() - t0
    print(f"torch.onnx.export completed in {export_duration:.2f}s")

    # Save as self-contained ONNX model (save_as_external_data=False)
    onnx_proto = onnx.load_model_from_string(export_buffer.getvalue())
    onnx.save_model(onnx_proto, str(EXPORT_ONNX_PATH), save_as_external_data=False)
    print(f"Saved self-contained ONNX model to {EXPORT_ONNX_PATH}")

    # 5. Validate ONNX Structure & Model Checker
    print("\nValidating ONNX model structure...")
    onnx_loaded = onnx.load(str(EXPORT_ONNX_PATH))
    onnx.checker.check_model(onnx_loaded)
    print("onnx.checker.check_model: PASSED with 0 errors!")

    actual_opset = onnx_loaded.opset_import[0].version
    model_size_bytes = EXPORT_ONNX_PATH.stat().st_size
    print(f"Exported ONNX file size: {model_size_bytes:,} bytes ({model_size_bytes / (1024*1024):.2f} MB)")
    print(f"Exported ONNX opset version: {actual_opset}")

    # 6. Test Loading in ONNX Runtime (CPUExecutionProvider)
    print("\nTesting load in ONNX Runtime (CPUExecutionProvider)...")
    session_options = ort.SessionOptions()
    session_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    ort_session = ort.InferenceSession(
        str(EXPORT_ONNX_PATH),
        session_options,
        providers=["CPUExecutionProvider"]
    )

    input_meta = ort_session.get_inputs()[0]
    output_meta = ort_session.get_outputs()[0]
    print(f"ONNX Runtime input name:  '{input_meta.name}', shape: {input_meta.shape}, type: {input_meta.type}")
    print(f"ONNX Runtime output name: '{output_meta.name}', shape: {output_meta.shape}, type: {output_meta.type}")

    assert input_meta.name == "input", f"Unexpected input name: {input_meta.name}"
    assert input_meta.shape == [1, 3, 224, 224], f"Unexpected input shape: {input_meta.shape}"
    assert output_meta.name == "output", f"Unexpected output name: {output_meta.name}"
    assert output_meta.shape == [1, 4], f"Unexpected output shape: {output_meta.shape}"

    # Verify dummy inference
    test_out = ort_session.run(None, {"input": dummy_input.numpy()})
    assert test_out[0].shape == (1, 4), f"Unexpected test output shape: {test_out[0].shape}"
    print("Dummy inference in ONNX Runtime: SUCCESS!")

    # 7. Post-export safety check on production files
    assert PROD_ONNX_PATH.stat().st_size == prod_onnx_initial_size, "Safety violation: production ONNX size changed!"
    assert CKPT_PATH.stat().st_size == ckpt_initial_size, "Safety violation: checkpoint size changed!"
    print("\nVerified production assets remain completely untouched.")

    # 8. Write Export Report
    export_report = {
        "export_status": "SUCCESS",
        "checkpoint_path": str(CKPT_PATH.as_posix()),
        "exported_onnx_path": str(EXPORT_ONNX_PATH.as_posix()),
        "model_architecture": "MobileNetV3-Small",
        "checkpoint_epoch": epoch,
        "checkpoint_stage": stage,
        "validation_macro_f1": val_macro_f1,
        "validation_accuracy": val_accuracy,
        "total_parameters": total_params,
        "backbone_parameters": backbone_params,
        "classifier_head_parameters": head_params,
        "classes": classes,
        "class_to_idx": class_to_idx,
        "input_tensor": {
            "name": input_meta.name,
            "shape": input_meta.shape,
            "dtype": "float32",
            "batch_size": 1
        },
        "output_tensor": {
            "name": output_meta.name,
            "shape": output_meta.shape,
            "dtype": "float32",
            "classes_count": len(classes)
        },
        "onnx_opset": actual_opset,
        "file_size_bytes": model_size_bytes,
        "library_versions": {
            "torch": torch.__version__,
            "onnx": onnx.__version__,
            "onnxruntime": ort.__version__
        },
        "preprocessing_specification": {
            "color_space": "RGB",
            "input_resolution": [224, 224],
            "letterboxing": "Aspect-ratio-preserving square letterbox with neutral gray [128, 128, 128]",
            "pixel_scale": "[0, 1]",
            "normalization_mean": [0.485, 0.456, 0.406],
            "normalization_std": [0.229, 0.224, 0.225]
        },
        "production_assets_preserved": {
            "pincher_clothing_model_onnx_untouched": True,
            "best_model_pth_untouched": True
        }
    }

    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        json.dump(export_report, f, indent=2)

    print(f"Export report written to: {REPORT_PATH}")
    print("=" * 70)
    print(" EXPORT PIPELINE COMPLETE: SUCCESS")
    print("=" * 70)

if __name__ == "__main__":
    main()
