
from unittest.mock import Mock, patch

from app.messaging.handlers import handle_food_recognition


@patch("app.messaging.handlers._get_ai_service")
@patch("app.messaging.handlers._resolve_image_path")
@patch("app.messaging.handlers._publish_result")
@patch("app.messaging.handlers._store_status_in_redis")
def test_food_recognition_success(
    mock_status,
    mock_publish,
    mock_path,
    mock_service
):
    mock_path.return_value.read_bytes.return_value = b"fake-image"

    mock_service.return_value.process_vision.return_value = {
        "success": True,
        "type": "food_recognition",
        "detections": [
            {
                "food": "rice",
                "confidence": 0.85
            }
        ]
    }

    event = {
        "data": {
            "request_id": "test-001",
            "user_id": "user-001",
            "payload": {
                "image_reference": "storage://images/test.png"
            }
        }
    }

    result = handle_food_recognition(event)

    assert result["status"] == "completed"

    assert result["result"]["detections"] == [
        {
            "food": "rice",
            "confidence": 0.85
        }
    ]

    mock_service.return_value.process_vision.assert_called_once_with(
        b"fake-image"
    )

    mock_publish.assert_called_once()
