"""Offline stand in for the vision model so the frontend can develop without an API key.
Returns one fake clue in the lower middle of the frame. Set PRIVACY_MOCK=1."""
from PIL import Image


def mock_analyze(img: Image.Image) -> dict:
    W, H = img.size
    return {
        "mock": True,
        "clues": [{
            "id": "c0", "type": "text_sign", "reveals": "city", "importance": 4,
            "description": "MOCK: street sign text that names the city",
            "box": [W // 3, H // 2, 2 * W // 3, 3 * H // 4],
        }],
        "guess": {"place": "Mock City", "country": "Nowhere", "lat": 0.0, "lon": 0.0,
                  "confidence": "medium", "reasoning": "mock mode"},
    }
