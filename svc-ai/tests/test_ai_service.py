from unittest.mock import Mock

from app.services.ai_service import AIService


def test_process_vision_normalizes_response():

    vision_client = Mock()

    vision_client.analyze.return_value = {
        "success": True,
        "detections": [
            {
                "food": "rice",
                "confidence": 0.85
            }
        ]
    }

    service = AIService(
        vision_client=vision_client,
        llm_service=Mock()
    )

    result = service.process_vision(b"fake-image")

    assert result["success"] is True
    assert result["type"] == "food_recognition"
    assert result["detections"][0]["food"] == "rice"
    assert result["detections"][0]["confidence"] == 0.85

    vision_client.analyze.assert_called_once_with(b"fake-image")

def test_process_vision_rejects_invalid_response():

    vision_client = Mock()
    vision_client.analyze.return_value = None

    service = AIService(
        vision_client=vision_client,
        llm_service=Mock()
    )

    result = service.process_vision(b"fake-image")

    assert result["success"] is False
    assert result["detections"] == []