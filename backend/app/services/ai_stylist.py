import asyncio
import json
import logging
import os
import uuid
from typing import Any, Dict, List, Optional

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from app.core.config import settings
from app.schemas.outfits import OutfitScoreDetails, RecommendedOutfit
from app.schemas.wardrobe import WardrobeItemResponse
from app.services.color_harmony import calculate_harmony_score
from app.services.daily_planner import get_day_profile

logger = logging.getLogger("pincher-api.ai-stylist")

DEFAULT_OCCASION_PROMPT = "casual everyday"
GEMINI_TIMEOUT_SECONDS = 15.0
FALLBACK_GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3.5-flash")


class AIStylistUnavailableError(Exception):
    """Raised when Gemini API credentials are missing or invalid."""


class AIStylistError(Exception):
    """Raised when Gemini fails, times out, or returns unusable outfit data."""


class GeminiOutfitSuggestion(BaseModel):
    """Structured single-outfit schema enforced on Gemini 2.5 Flash."""

    item_ids: List[int] = Field(
        ...,
        min_length=1,
        description="List of valid integer IDs strictly chosen from the provided wardrobe items.",
    )
    outfit_name: str = Field(
        ...,
        min_length=2,
        max_length=80,
        description="Short catchy title (e.g., 'Crisp Smart-Casual').",
    )
    stylist_note: str = Field(
        ...,
        min_length=10,
        max_length=400,
        description="1-2 sentence fashion explanation referencing the colors, weather, and occasion.",
    )


class GeminiOutfitPlan(BaseModel):
    """Top-level structured output returned by Gemini."""

    outfits: List[GeminiOutfitSuggestion] = Field(
        ...,
        min_length=1,
        max_length=3,
        description="2 to 3 complete outfits composed strictly from the user's wardrobe item IDs.",
    )


def _get_gemini_api_key() -> str:
    key = (settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY") or "").strip()
    if not key or key == "your_gemini_api_key_here":
        raise AIStylistUnavailableError("GEMINI_API_KEY is not configured.")
    return key


def _serialize_wardrobe_for_prompt(wardrobe_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build a compact, token-efficient summary of wardrobe items without base64 images."""
    compact_items: List[Dict[str, Any]] = []
    for item in wardrobe_items:
        if item.get("id") is None:
            continue
        compact_items.append(
            {
                "id": int(item["id"]),
                "name": item.get("name") or "Unnamed Garment",
                "category": (item.get("category") or "").lower(),
                "subcategory": item.get("subcategory") or None,
                "dominant_color": item.get("color_name") or item.get("color_hex") or "Neutral",
                "color_hex": item.get("color_hex") or None,
                "season": item.get("season") or "all",
                "occasion": item.get("occasion") or "casual",
            }
        )
    return compact_items


def _build_stylist_prompt(
    compact_items: List[Dict[str, Any]],
    weather_data: Dict[str, Any],
    occasion_prompt: str,
    day_label: str,
    persona: str,
    preferred_color: Optional[str],
    avoid_color: Optional[str],
    num_outfits: int,
) -> str:
    weather_payload = {
        "temperature_c": weather_data.get("temperature"),
        "feels_like_c": weather_data.get("feels_like"),
        "condition": weather_data.get("condition"),
        "humidity_pct": weather_data.get("humidity"),
        "wind_speed_kmh": weather_data.get("wind_speed"),
        "precipitation_mm": weather_data.get("precipitation_mm"),
        "city": weather_data.get("locality") or weather_data.get("city"),
        "advisory": weather_data.get("recommendation_summary"),
    }
    preferences_payload = {
        "occasion_or_vibe": occasion_prompt,
        "day_of_week": day_label,
        "style_persona": persona,
        "preferred_color": preferred_color,
        "avoid_color": avoid_color,
    }

    return (
        f"Create {num_outfits} distinct, wearable outfit recommendations using ONLY the wardrobe items below.\n\n"
        f"USER CONTEXT:\n{json.dumps(preferences_payload, indent=2)}\n\n"
        f"LIVE WEATHER:\n{json.dumps({k: v for k, v in weather_payload.items() if v is not None}, indent=2)}\n\n"
        f"AVAILABLE WARDROBE ITEMS (choose item_ids strictly from these integer id values):\n"
        f"{json.dumps(compact_items, indent=2)}\n\n"
        "RULES:\n"
        "1. Every ID in item_ids MUST be an exact integer id from AVAILABLE WARDROBE ITEMS.\n"
        "2. Each outfit must make physical sense: pair a top + bottom (or a dress), plus optional outerwear if weather is cool/rainy, and optional shoes/accessories if present.\n"
        "3. Respect temperature and weather conditions (e.g., avoid shorts/sandals and include outerwear or warm tops when <18°C or rainy).\n"
        "4. Never invent clothes or item IDs not present in the JSON list.\n"
        "5. Provide a catchy outfit_name and a concise 1-2 sentence stylist_note referencing colors, weather, and occasion."
    )


def _map_suggestion_to_recommended_outfit(
    suggestion: GeminiOutfitSuggestion,
    packet_number: int,
    items_by_id: Dict[int, Dict[str, Any]],
    weather_temp: float,
    weather_condition: str,
    occasion_label: str,
    day_label: str,
    model_used: str,
) -> Optional[RecommendedOutfit]:
    """Validate IDs against PostgreSQL wardrobe items and build a RecommendedOutfit."""
    seen_ids = set()
    validated_items: List[Dict[str, Any]] = []

    for raw_id in suggestion.item_ids:
        if raw_id not in items_by_id:
            logger.warning("Gemini returned non-existent wardrobe item_id=%s; rejecting outfit '%s'.", raw_id, suggestion.outfit_name)
            return None
        if raw_id not in seen_ids:
            seen_ids.add(raw_id)
            validated_items.append(items_by_id[raw_id])

    if not validated_items:
        return None

    top_item = None
    bottom_item = None
    outerwear_item = None
    shoes_item = None
    dress_item = None
    accessory_items: List[WardrobeItemResponse] = []

    for item in validated_items:
        cat = (item.get("category") or "").lower().strip()
        if cat == "tops" and top_item is None:
            top_item = item
        elif cat == "bottoms" and bottom_item is None:
            bottom_item = item
        elif cat == "outerwear" and outerwear_item is None:
            outerwear_item = item
        elif cat == "dresses" and dress_item is None:
            dress_item = item
        elif cat == "shoes" and shoes_item is None:
            shoes_item = item
        elif cat == "accessories":
            accessory_items.append(WardrobeItemResponse(**item))

    # Compute consistent harmony & climate scores for UI badges
    if top_item and bottom_item:
        harmony = calculate_harmony_score(
            top_item.get("color_hex") or "#111111",
            bottom_item.get("color_hex") or "#111111",
        )
        harmony_score = harmony["score"]
        harmony_tag = harmony["type"]
    elif top_item and outerwear_item:
        harmony = calculate_harmony_score(
            top_item.get("color_hex") or "#111111",
            outerwear_item.get("color_hex") or "#111111",
        )
        harmony_score = harmony["score"]
        harmony_tag = harmony["type"]
    else:
        harmony_score = 94.0
        harmony_tag = "AI Curated"

    is_cold = weather_temp < 18.0
    weather_fit = 96.0 if (not is_cold or outerwear_item is not None or dress_item is None) else 88.0
    persona_match = 95.0
    total_score = round((harmony_score * 0.45) + (weather_fit * 0.35) + (persona_match * 0.20), 1)

    rules_applied = [f"✨ Styled by Gemini ({model_used})"]
    if is_cold:
        rules_applied.append("❄️ Cold-weather layering considered (<18°C)")
    elif any(w in weather_condition.lower() for w in ("rain", "drizzle", "shower", "storm")):
        rules_applied.append("🌧️ Wet-weather protection considered")

    outfit_title = suggestion.outfit_name.strip()
    stylist_note = suggestion.stylist_note.strip()

    return RecommendedOutfit(
        id=str(uuid.uuid4())[:8],
        packet_number=packet_number,
        title=outfit_title,
        outfit_name=outfit_title,
        day_of_week=day_label,
        occasion=occasion_label,
        top=WardrobeItemResponse(**top_item) if top_item else None,
        bottom=WardrobeItemResponse(**bottom_item) if bottom_item else None,
        outerwear=WardrobeItemResponse(**outerwear_item) if outerwear_item else None,
        shoes=WardrobeItemResponse(**shoes_item) if shoes_item else None,
        accessories=accessory_items[:2],
        dress=WardrobeItemResponse(**dress_item) if dress_item else None,
        scores=OutfitScoreDetails(
            color_harmony=harmony_score,
            weather_fit=weather_fit,
            persona_match=persona_match,
            total_score=total_score,
        ),
        explanation=stylist_note,
        stylist_note=stylist_note,
        weather_badge=f"{round(weather_temp)}°C • {weather_condition}",
        harmony_tag=harmony_tag,
        weather_rules_applied=rules_applied,
        ai_powered=True,
        source=model_used,
    )


async def generate_ai_outfit_recommendations(
    wardrobe_items: List[Dict[str, Any]],
    weather_data: Dict[str, Any],
    occasion_prompt: Optional[str] = None,
    day_of_week: Optional[str] = None,
    persona: Optional[str] = None,
    preferred_color: Optional[str] = None,
    avoid_color: Optional[str] = None,
    max_outfits: int = 3,
    timeout_seconds: float = GEMINI_TIMEOUT_SECONDS,
) -> List[RecommendedOutfit]:
    """
    Generate 2-3 outfits strictly grounded in user's wardrobe items using Gemini 2.5 Flash
    Structured Outputs. Raises AIStylistUnavailableError / AIStylistError on any failure
    so callers can safely fall back to the deterministic rule-based recommender.
    """
    if not wardrobe_items:
        return []

    api_key = _get_gemini_api_key()
    clean_occasion = (occasion_prompt or "").strip() or DEFAULT_OCCASION_PROMPT
    num_outfits = max(2, min(3, max_outfits or 3))
    day_prof = get_day_profile(day_of_week)
    day_label = day_prof["label"]
    active_persona = (persona or "classic").strip()

    items_by_id = {int(item["id"]): item for item in wardrobe_items if item.get("id") is not None}
    compact_items = _serialize_wardrobe_for_prompt(wardrobe_items)
    if not compact_items:
        raise AIStylistError("No valid wardrobe item IDs available for AI styling.")

    weather_temp = float(weather_data.get("temperature") if weather_data.get("temperature") is not None else 22.0)
    weather_condition = str(weather_data.get("condition") or "Clear")

    prompt = _build_stylist_prompt(
        compact_items=compact_items,
        weather_data=weather_data,
        occasion_prompt=clean_occasion,
        day_label=day_label,
        persona=active_persona,
        preferred_color=preferred_color,
        avoid_color=avoid_color,
        num_outfits=num_outfits,
    )

    client = genai.Client(api_key=api_key)
    config = types.GenerateContentConfig(
        system_instruction=(
            "You are Pincher's luxury personal fashion stylist. "
            "Recommend cohesive, weather-appropriate outfits composed exclusively from the user's real wardrobe IDs."
        ),
        temperature=0.6,
        response_mime_type="application/json",
        response_schema=GeminiOutfitPlan,
    )

    candidate_models: List[str] = []
    for candidate in (settings.GEMINI_MODEL, *FALLBACK_GEMINI_MODELS):
        if candidate and candidate not in candidate_models:
            candidate_models.append(candidate)

    response = None
    used_model = settings.GEMINI_MODEL
    last_error: Optional[Exception] = None

    for candidate_model in candidate_models:
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(
                    model=candidate_model,
                    contents=prompt,
                    config=config,
                ),
                timeout=timeout_seconds,
            )
            used_model = candidate_model
            break
        except asyncio.TimeoutError as exc:
            raise AIStylistError(f"Gemini request timed out after {timeout_seconds}s.") from exc
        except Exception as exc:
            last_error = exc
            err_str = str(exc)
            if "404" in err_str or "NOT_FOUND" in err_str:
                logger.warning("Gemini model '%s' unavailable (%s); trying next fallback model.", candidate_model, exc)
                continue
            raise AIStylistError(f"Gemini API call failed: {exc}") from exc

    if response is None:
        raise AIStylistError(f"Gemini API call failed across candidate models {candidate_models}: {last_error}")

    parsed_plan: Optional[GeminiOutfitPlan] = getattr(response, "parsed", None)
    if parsed_plan is None:
        raw_text = (getattr(response, "text", None) or "").strip()
        if not raw_text:
            raise AIStylistError("Gemini returned an empty response.")
        try:
            parsed_plan = GeminiOutfitPlan.model_validate_json(raw_text)
        except Exception as exc:
            raise AIStylistError(f"Failed to parse Gemini structured output: {exc}") from exc

    recommendations: List[RecommendedOutfit] = []
    for idx, suggestion in enumerate(parsed_plan.outfits, start=1):
        mapped = _map_suggestion_to_recommended_outfit(
            suggestion=suggestion,
            packet_number=len(recommendations) + 1,
            items_by_id=items_by_id,
            weather_temp=weather_temp,
            weather_condition=weather_condition,
            occasion_label=clean_occasion,
            day_label=day_label,
            model_used=used_model,
        )
        if mapped is not None:
            recommendations.append(mapped)

    if not recommendations:
        raise AIStylistError("Gemini returned no outfits with valid wardrobe item IDs.")

    return recommendations[:num_outfits]
