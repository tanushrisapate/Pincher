import io
import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

# Ensure backend directory is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.main import app
from app.services.classifier import ClothingClassifierService, CLASSES, MODEL_VERSION

client = TestClient(app)

VAL_DIR = BASE_DIR / "dataset" / "val"


def test_classifier_singleton():
    """Verify ClothingClassifierService behaves as a singleton and reuses its session."""
    s1 = ClothingClassifierService.get_instance()
    s2 = ClothingClassifierService.get_instance()
    assert s1 is s2
    assert s1.session is s2.session
    assert s1.session is not None


@pytest.mark.parametrize("category", ["bottoms", "dresses", "outerwear", "tops"])
def test_classify_real_images(category):
    """Test image classification for all 4 categories with real validation images."""
    cat_dir = VAL_DIR / category
    image_files = list(cat_dir.glob("*.jpg")) + list(cat_dir.glob("*.png"))
    assert len(image_files) > 0, f"No validation images found in {cat_dir}"

    sample_img_path = image_files[0]
    with open(sample_img_path, "rb") as f:
        file_bytes = f.read()

    response = client.post(
        "/api/classify",
        files={"file": (sample_img_path.name, file_bytes, "image/jpeg")}
    )

    assert response.status_code == 200, f"Expected 200 OK, got {response.status_code}: {response.text}"
    data = response.json()

    # Schema checks
    assert data["success"] is True
    assert data["category"] in CLASSES
    assert 0.0 <= data["confidence"] <= 1.0
    assert data["model_version"] == MODEL_VERSION

    # Check probabilities dict
    probs = data["probabilities"]
    assert set(probs.keys()) == set(CLASSES)
    for c in CLASSES:
        assert 0.0 <= probs[c] <= 1.0

    prob_sum = sum(probs.values())
    assert abs(prob_sum - 1.0) < 0.02, f"Probabilities do not sum to 1.0: sum={prob_sum}"

    # Verify predictions
    print(f"\n[Test] Category: {category} -> Predicted: {data['category']} (confidence: {data['confidence']:.4f})")
    assert data["category"] == category, f"Expected {category}, got {data['category']}"


def test_classify_invalid_file_type():
    """Verify 400 Bad Request when uploading non-image MIME types."""
    response = client.post(
        "/api/classify",
        files={"file": ("notes.txt", b"Hello world text payload", "text/plain")}
    )
    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]


def test_classify_empty_file():
    """Verify 400 Bad Request when uploading 0-byte file."""
    response = client.post(
        "/api/classify",
        files={"file": ("empty.jpg", b"", "image/jpeg")}
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()


def test_classify_corrupted_image():
    """Verify 400 Bad Request when uploading unreadable/corrupted image data."""
    response = client.post(
        "/api/classify",
        files={"file": ("corrupt.jpg", b"\x00\x01\x02\x03\x04\x05GarbageContent", "image/jpeg")}
    )
    assert response.status_code == 400
    assert "Invalid or corrupt image content" in response.json()["detail"]


def test_classify_oversized_file():
    """Verify 413 Request Entity Too Large when uploading payload > 10 MB."""
    oversized_data = b"0" * (10 * 1024 * 1024 + 1024)  # 10 MB + 1 KB
    response = client.post(
        "/api/classify",
        files={"file": ("huge.jpg", oversized_data, "image/jpeg")}
    )
    assert response.status_code == 413
    assert "10 MB maximum limit" in response.json()["detail"]
