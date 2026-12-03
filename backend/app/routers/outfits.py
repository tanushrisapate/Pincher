import logging
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, status, Depends
from app.core.database import get_db_cursor
from app.core.security import get_current_user
from app.schemas.wardrobe import WardrobeItemResponse
from app.schemas.outfits import (
    OutfitRecommendationRequest,
    OutfitRecommendationResponse,
    OutfitSaveRequest,
    OutfitCollectionResponse
)
from app.services.ai_stylist import (
    AIStylistError,
    AIStylistUnavailableError,
    generate_ai_outfit_recommendations,
)
from app.services.recommender import generate_outfit_recommendations
from app.services.weather_service import WeatherServiceError, fetch_weather_by_coords

logger = logging.getLogger("pincher-api.outfits-router")
router = APIRouter(prefix="/api/outfits", tags=["Outfits & Recommendations"])

@router.post("/recommend", response_model=OutfitRecommendationResponse)
async def recommend_outfits(
    request: OutfitRecommendationRequest,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user["userId"]
    persona = request.persona or current_user.get("persona", "classic")
    request.persona = persona

    # 1. Resolve live weather context (use provided values or fetch from Open-Meteo if coords supplied)
    weather_data: Dict[str, Any] = {}
    temp = request.temperature
    cond = request.weather_condition

    if (temp is None or not cond) and request.latitude is not None and request.longitude is not None:
        try:
            live_weather = await fetch_weather_by_coords(request.latitude, request.longitude)
            weather_data = live_weather.model_dump()
            if temp is None:
                temp = live_weather.temperature
            if not cond:
                cond = live_weather.condition
        except WeatherServiceError as exc:
            logger.warning("Open-Meteo weather lookup failed during recommendation (%s); using safe defaults.", exc)

    if temp is None:
        temp = 22.0
    if not cond:
        cond = "Clear"

    weather_data.setdefault("temperature", temp)
    weather_data.setdefault("condition", cond)

    # 2. Fetch user's wardrobe items
    with get_db_cursor() as cur:
        cur.execute("SELECT * FROM wardrobe_items WHERE user_id = %s", (user_id,))
        items = cur.fetchall()

    if not items:
        return OutfitRecommendationResponse(
            success=True,
            weather_context={
                "temperature": temp,
                "condition": cond,
                "message": "No wardrobe items found. Please upload items first to get personalized outfit recommendations."
            },
            engine="rule-based",
            recommendations=[]
        )

    # 3. Try Gemini AI Stylist first; automatically fall back to rule-based recommender
    occasion_parts = []
    if request.occasion and request.occasion.lower() not in ("daily", "all", "any"):
        occasion_parts.append(request.occasion.strip())
    if request.prompt and request.prompt.strip():
        occasion_parts.append(request.prompt.strip())
    occasion_prompt = " — ".join(occasion_parts) if occasion_parts else "casual everyday"

    engine_used = "rule-based"
    recommendations = []

    try:
        recommendations = await generate_ai_outfit_recommendations(
            wardrobe_items=items,
            weather_data=weather_data,
            occasion_prompt=occasion_prompt,
            day_of_week=request.day_of_week,
            persona=persona,
            preferred_color=request.preferred_color,
            avoid_color=request.avoid_color,
            max_outfits=min(3, request.max_packets or 3),
        )
        if recommendations:
            engine_used = recommendations[0].source
    except AIStylistUnavailableError as exc:
        logger.info("Gemini AI Stylist skipped (%s); using rule-based recommender.", exc)
    except AIStylistError as exc:
        logger.warning("Gemini AI Stylist failed (%s); falling back to rule-based recommender.", exc)
    except Exception as exc:
        logger.exception("Unexpected error in Gemini AI Stylist (%s); falling back to rule-based recommender.", exc)

    if not recommendations:
        recommendations = generate_outfit_recommendations(
            wardrobe_items=items,
            request=request,
            weather_temp=temp,
            weather_condition=cond
        )
        for rec in recommendations:
            rec.outfit_name = rec.outfit_name or rec.title
            rec.stylist_note = rec.stylist_note or rec.explanation
            rec.ai_powered = False
            rec.source = "rule-based"
        engine_used = "rule-based"

    return OutfitRecommendationResponse(
        success=True,
        weather_context={
            "temperature": temp,
            "condition": cond,
            "occasion": request.occasion,
            "prompt": occasion_prompt,
            "persona": persona
        },
        total_packets=len(recommendations),
        engine=engine_used,
        recommendations=recommendations
    )

@router.post("/save", status_code=status.HTTP_201_CREATED)
async def save_outfit(
    outfit_in: OutfitSaveRequest,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user["userId"]
    insert_sql = """
    INSERT INTO outfit_collections (
        user_id, title, top_item_id, bottom_item_id, outerwear_item_id,
        shoes_item_id, accessory_item_id, occasion, season,
        weather_temp, weather_condition, harmony_score, explanation
    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
    RETURNING *;
    """
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            insert_sql,
            (
                user_id,
                outfit_in.title,
                outfit_in.top_item_id,
                outfit_in.bottom_item_id,
                outfit_in.outerwear_item_id,
                outfit_in.shoes_item_id,
                outfit_in.accessory_item_id,
                outfit_in.occasion,
                outfit_in.season,
                outfit_in.weather_temp,
                outfit_in.weather_condition,
                outfit_in.harmony_score,
                outfit_in.explanation
            )
        )
        saved = cur.fetchone()

    return {
        "success": True,
        "message": "Outfit saved to collection successfully.",
        "outfit": OutfitCollectionResponse(**saved)
    }

@router.get("/saved")
async def get_saved_outfits(current_user: dict = Depends(get_current_user)):
    user_id = current_user["userId"]
    query = """
    SELECT 
        o.*,
        row_to_json(top_item.*) AS top,
        row_to_json(bot_item.*) AS bottom,
        row_to_json(out_item.*) AS outerwear,
        row_to_json(shoe_item.*) AS shoes,
        row_to_json(acc_item.*) AS accessory
    FROM outfit_collections o
    LEFT JOIN wardrobe_items top_item ON o.top_item_id = top_item.id
    LEFT JOIN wardrobe_items bot_item ON o.bottom_item_id = bot_item.id
    LEFT JOIN wardrobe_items out_item ON o.outerwear_item_id = out_item.id
    LEFT JOIN wardrobe_items shoe_item ON o.shoes_item_id = shoe_item.id
    LEFT JOIN wardrobe_items acc_item ON o.accessory_item_id = acc_item.id
    WHERE o.user_id = %s
    ORDER BY o.created_at DESC;
    """
    with get_db_cursor() as cur:
        cur.execute(query, (user_id,))
        rows = cur.fetchall()

    return {
        "success": True,
        "outfits": rows,
        "total": len(rows)
    }

@router.delete("/{outfit_id}")
async def delete_saved_outfit(
    outfit_id: int,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user["userId"]
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            "DELETE FROM outfit_collections WHERE id = %s AND user_id = %s RETURNING id",
            (outfit_id, user_id)
        )
        deleted = cur.fetchone()

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Outfit #{outfit_id} not found."
        )

    return {"success": True, "message": f"Outfit #{outfit_id} deleted successfully."}

@router.patch("/{outfit_id}/favorite")
async def toggle_outfit_favorite(
    outfit_id: int,
    current_user: dict = Depends(get_current_user)
):
    user_id = current_user["userId"]
    with get_db_cursor(commit=True) as cur:
        cur.execute(
            """
            UPDATE outfit_collections
            SET is_favorite = NOT is_favorite
            WHERE id = %s AND user_id = %s
            RETURNING id, is_favorite;
            """,
            (outfit_id, user_id)
        )
        updated = cur.fetchone()

    if not updated:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Outfit #{outfit_id} not found."
        )

    return {
        "success": True,
        "outfit_id": updated["id"],
        "is_favorite": updated["is_favorite"]
    }
