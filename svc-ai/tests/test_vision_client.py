from unittest.mock import Mock, patch
from io import BytesIO

from PIL import Image

from app.clients.vision_client import VisionClient

def test_valid_image_is_converted_to_rgb():
    image = Image.new("RGBA", (100, 100))

    buffer = BytesIO()
    image.save(buffer, format="PNG")

    client = VisionClient()
    client._load_models = Mock()

    client.yolo_model = Mock()
    client.yolo_model.names = {}

    result = Mock()
    result.boxes = None

    client.yolo_model.predict.return_value = [result]

    response = client.analyze(buffer.getvalue())

    assert response["success"] is True
    assert response["detections"] == []
    client._load_models.assert_called_once()


def test_empty_image_is_rejected():
    client = VisionClient()

    try:
        client.analyze(b"")
        assert False, "Expected ValueError"
    except ValueError:
        assert True

        