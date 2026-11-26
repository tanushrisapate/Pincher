import io
import logging
import threading
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import onnxruntime as ort
from PIL import Image

logger = logging.getLogger("pincher-api.classifier")

CLASSES = ["bottoms", "dresses", "outerwear", "tops"]
MODEL_VERSION = "pincher_4class_small_v1"
MODEL_REL_PATH = Path("models") / "exports" / f"{MODEL_VERSION}.onnx"


def letterbox_crop(
    crop_img: Image.Image,
    target_size: int = 224,
    pad_color: Tuple[int, int, int] = (128, 128, 128)
) -> Image.Image:
    """Aspect-ratio-preserving letterbox with neutral gray [128, 128, 128] padding and Lanczos resampling."""
    w, h = crop_img.size
    scale = float(target_size) / max(w, h)
    new_w = min(target_size, max(1, int(round(w * scale))))
    new_h = min(target_size, max(1, int(round(h * scale))))

    resized = crop_img.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas = Image.new("RGB", (target_size, target_size), pad_color)
    paste_x = (target_size - new_w) // 2
    paste_y = (target_size - new_h) // 2
    canvas.paste(resized, (paste_x, paste_y))
    return canvas


def preprocess_image(image: Image.Image) -> np.ndarray:
    """Preprocess PIL Image into normalized NCHW float32 tensor."""
    if image.mode != "RGB":
        image = image.convert("RGB")

    letterboxed = letterbox_crop(image, target_size=224, pad_color=(128, 128, 128))

    # Pixel scaling to [0, 1]
    img_np = np.array(letterboxed, dtype=np.float32) / 255.0

    # ImageNet normalization
    mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
    std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
    normed = (img_np - mean) / std

    # Transpose to NCHW format: (1, 3, 224, 224)
    chw = np.transpose(normed, (2, 0, 1))
    nchw = np.expand_dims(chw, axis=0).astype(np.float32)
    return nchw


def softmax(x: np.ndarray) -> np.ndarray:
    """Compute numerically stable softmax probabilities."""
    e_x = np.exp(x - np.max(x))
    return e_x / np.sum(e_x)


class ClothingClassifierService:
    """Singleton service for ONNX-based 4-class clothing classification."""

    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self.session: ort.InferenceSession = None
        self.input_name: str = ""
        self.output_name: str = ""
        self.model_path: Path = self._resolve_model_path()
        self._initialize_session()

    @classmethod
    def get_instance(cls) -> "ClothingClassifierService":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _resolve_model_path(self) -> Path:
        """Resolve the model path across different working directories."""
        candidate_roots = [
            Path(__file__).resolve().parents[3],  # repo root (PIncher)
            Path.cwd(),
            Path.cwd().parent,
        ]

        for root in candidate_roots:
            candidate = root / MODEL_REL_PATH
            if candidate.is_file():
                return candidate

        raise FileNotFoundError(
            f"ONNX model not found at '{MODEL_REL_PATH}'. Checked roots: {[str(r) for r in candidate_roots]}"
        )

    def _initialize_session(self) -> None:
        """Initialize the ONNX Runtime session."""
        logger.info(f"Initializing ONNX Runtime session with model: {self.model_path}")
        session_options = ort.SessionOptions()
        session_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        
        self.session = ort.InferenceSession(
            str(self.model_path),
            session_options,
            providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.output_name = self.session.get_outputs()[0].name
        logger.info(
            f"ONNX session loaded successfully. Input: '{self.input_name}', Output: '{self.output_name}'"
        )

    def classify_image(self, image: Image.Image) -> Dict:
        """Run classification on a PIL image and return predictions."""
        if self.session is None:
            raise RuntimeError("Inference session is not initialized")

        input_tensor = preprocess_image(image)
        outputs = self.session.run([self.output_name], {self.input_name: input_tensor})
        logits = outputs[0][0]

        probs = softmax(logits)
        best_idx = int(np.argmax(probs))
        predicted_category = CLASSES[best_idx]
        confidence = float(probs[best_idx])

        probabilities_dict = {
            CLASSES[i]: round(float(probs[i]), 4)
            for i in range(len(CLASSES))
        }

        return {
            "success": True,
            "category": predicted_category,
            "confidence": round(confidence, 4),
            "probabilities": probabilities_dict,
            "model_version": MODEL_VERSION,
        }

    def classify_bytes(self, image_bytes: bytes) -> Dict:
        """Open raw bytes with Pillow, validate image, and run inference."""
        try:
            image = Image.open(io.BytesIO(image_bytes))
            image.load()  # Ensure image data is fully loaded and decoded
        except Exception as e:
            raise ValueError(f"Failed to decode image: {e}")

        return self.classify_image(image)
