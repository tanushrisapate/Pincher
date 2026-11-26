import logging
from fastapi import APIRouter, File, HTTPException, UploadFile, status
from app.schemas.classifier import ClassificationResponse
from app.services.classifier import ClothingClassifierService

logger = logging.getLogger("pincher-api.classify-router")

router = APIRouter(prefix="/api/classify", tags=["Classification"])

ALLOWED_CONTENT_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp"
}

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB


@router.post(
    "",
    response_model=ClassificationResponse,
    status_code=status.HTTP_200_OK,
    summary="Classify a clothing garment image",
    description="Upload an image (JPEG, PNG, WebP up to 10MB) to predict clothing category among tops, bottoms, dresses, and outerwear."
)
async def classify_clothing(file: UploadFile = File(...)):
    # 1. Validate content type header
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{file.content_type}'. Supported types: JPEG, PNG, WebP."
        )

    # 2. Read and validate file content & size
    try:
        contents = await file.read()
    except Exception as e:
        logger.error(f"Error reading uploaded file: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not read uploaded file content."
        )

    if not contents or len(contents) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty."
        )

    if len(contents) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"File size exceeds 10 MB maximum limit (received {len(contents)} bytes)."
        )

    # 3. Obtain classifier service singleton
    try:
        classifier_service = ClothingClassifierService.get_instance()
    except Exception as e:
        logger.error(f"Failed to initialize classifier service: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Clothing classification model service is unavailable."
        )

    # 4. Perform inference
    try:
        result = classifier_service.classify_bytes(contents)
    except ValueError as e:
        logger.warning(f"Corrupt or invalid image payload: {e}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupt image content. Could not decode image."
        )
    except Exception as e:
        logger.error(f"Inference execution failed: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Inference execution failed."
        )

    return result
