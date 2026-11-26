from typing import Dict
from pydantic import BaseModel, Field

class ClassificationResponse(BaseModel):
    success: bool = Field(default=True, description="Whether the inference succeeded")
    category: str = Field(..., description="Predicted clothing category (bottoms, dresses, outerwear, tops)")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Confidence score between 0.0 and 1.0")
    probabilities: Dict[str, float] = Field(..., description="Probabilities for each class summing to approximately 1.0")
    model_version: str = Field(default="pincher_4class_small_v1", description="Model version identifier")
