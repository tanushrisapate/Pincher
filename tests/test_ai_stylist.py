import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR / "backend"))

from app.main import app
from app.services import ai_stylist
from app.services.ai_stylist import (
    AIStylistError,
    AIStylistUnavailableError,
    GeminiOutfitPlan,
    GeminiOutfitSuggestion,
    generate_ai_outfit_recommendations,
)


SAMPLE_WARDROBE = [
    {
        "id": 101,
        "user_id": 1,
        "name": "Ivory Silk Shirt",
        "category": "tops",
        "subcategory": "shirt",
        "color_hex": "#F8FAFC",
        "color_name": "Ivory / Off-White",
        "season": "all",
        "occasion": "work",
        "image_url": "data:image/jpeg;base64,AAA",
    },
    {
        "id": 102,
        "user_id": 1,
        "name": "Tailored Charcoal Trousers",
        "category": "bottoms",
        "subcategory": "trousers",
        "color_hex": "#27272A",
        "color_name": "Charcoal Black",
        "season": "all",
        "occasion": "formal",
        "image_url": "data:image/jpeg;base64,BBB",
    },
    {
        "id": 103,
        "user_id": 1,
        "name": "Navy Wool Blazer",
        "category": "outerwear",
        "subcategory": "blazer",
        "color_hex": "#1E293B",
        "color_name": "Navy Blue",
        "season": "autumn",
        "occasion": "work",
        "image_url": "data:image/jpeg;base64,CCC",
    },
]


def test_ai_stylist_missing_key_raises_unavailable(monkeypatch):
    monkeypatch.setattr(ai_stylist.settings, "GEMINI_API_KEY", None)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(AIStylistUnavailableError):
        asyncio.run(
            generate_ai_outfit_recommendations(
                wardrobe_items=SAMPLE_WARDROBE,
                weather_data={"temperature": 16.0, "condition": "Rainy"},
                occasion_prompt="Office presentation",
            )
        )


def test_ai_stylist_validates_wardrobe_ids_and_maps_slots(monkeypatch):
    monkeypatch.setattr(ai_stylist.settings, "GEMINI_API_KEY", "test-key")

    mock_plan = GeminiOutfitPlan(
        outfits=[
            GeminiOutfitSuggestion(
                item_ids=[101, 102, 103],
                outfit_name="Crisp Smart-Casual",
                stylist_note="Ivory silk pairs cleanly with charcoal trousers and a navy blazer for 16°C rain.",
            ),
            GeminiOutfitSuggestion(
                item_ids=[99999, 101],  # Hallucinated ID must be rejected
                outfit_name="Invalid Hallucinated Look",
                stylist_note="Should be dropped because 99999 is not in the user's wardrobe.",
            ),
        ]
    )

    mock_response = SimpleNamespace(parsed=mock_plan, text=None)
    mock_generate = AsyncMock(return_value=mock_response)
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = mock_generate

    with patch("app.services.ai_stylist.genai.Client", return_value=mock_client):
        outfits = asyncio.run(
            generate_ai_outfit_recommendations(
                wardrobe_items=SAMPLE_WARDROBE,
                weather_data={"temperature": 16.0, "condition": "Rainy"},
                occasion_prompt="Office presentation",
            )
        )

    assert len(outfits) == 1
    outfit = outfits[0]
    assert outfit.outfit_name == "Crisp Smart-Casual"
    assert outfit.title == "Crisp Smart-Casual"
    assert "charcoal trousers" in outfit.stylist_note.lower()
    assert outfit.ai_powered is True
    assert outfit.top.id == 101
    assert outfit.bottom.id == 102
    assert outfit.outerwear.id == 103


def test_ai_stylist_rejects_all_invalid_ids(monkeypatch):
    monkeypatch.setattr(ai_stylist.settings, "GEMINI_API_KEY", "test-key")

    mock_plan = GeminiOutfitPlan(
        outfits=[
            GeminiOutfitSuggestion(
                item_ids=[8888],
                outfit_name="Ghost Outfit",
                stylist_note="Non-existent item should trigger AIStylistError for fallback.",
            )
        ]
    )
    mock_client = MagicMock()
    mock_client.aio.models.generate_content = AsyncMock(
        return_value=SimpleNamespace(parsed=mock_plan, text=None)
    )

    with patch("app.services.ai_stylist.genai.Client", return_value=mock_client):
        with pytest.raises(AIStylistError):
            asyncio.run(
                generate_ai_outfit_recommendations(
                    wardrobe_items=SAMPLE_WARDROBE,
                    weather_data={"temperature": 22.0, "condition": "Clear"},
                )
            )


def test_recommend_endpoint_falls_back_to_rule_based_on_ai_error(monkeypatch):
    client = TestClient(app)

    fake_cursor = MagicMock()
    fake_cursor.fetchall.return_value = SAMPLE_WARDROBE
    fake_ctx = MagicMock()
    fake_ctx.__enter__.return_value = fake_cursor
    fake_ctx.__exit__.return_value = False

    monkeypatch.setattr("app.routers.outfits.get_db_cursor", lambda *a, **kw: fake_ctx)
    monkeypatch.setattr(
        "app.routers.outfits.generate_ai_outfit_recommendations",
        AsyncMock(side_effect=AIStylistError("Simulated timeout")),
    )
    app.dependency_overrides = {}

    from app.core.security import get_current_user

    app.dependency_overrides[get_current_user] = lambda: {
        "userId": 1,
        "name": "Tani",
        "email": "tani@example.com",
        "persona": "classic",
    }

    try:
        resp = client.post(
            "/api/outfits/recommend",
            json={
                "occasion": "work",
                "prompt": "Office presentation",
                "temperature": 15.0,
                "weather_condition": "Rainy",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert data["engine"] == "rule-based"
        assert len(data["recommendations"]) >= 1
        rec = data["recommendations"][0]
        assert rec["ai_powered"] is False
        assert rec["outfit_name"]
        assert rec["stylist_note"]
    finally:
        app.dependency_overrides.clear()
