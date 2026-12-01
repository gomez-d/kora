
from io import BytesIO
from threading import Lock

import torch
from huggingface_hub import hf_hub_download
from PIL import Image, UnidentifiedImageError
from transformers import CLIPModel, CLIPProcessor
from ultralytics import YOLO


class VisionClient:
    _models_cache = None
    _models_lock = Lock()

    def __init__(self):
        self.yolo_model = None
        self.clip_processor = None
        self.clip_model = None

        self.device = "cuda" if torch.cuda.is_available() else "cpu"

        self.ingredients = [
            "rice", "beans", "grilled beef", "chicken", "pork",
            "turkey", "fish", "salmon", "tuna", "shrimp", "egg",
            "cheese", "milk", "yogurt", "bread", "tortilla",
            "pasta", "noodles", "oatmeal", "cereal", "potato",
            "sweet potato", "french fries", "mashed potatoes",
            "carrot", "broccoli", "cauliflower", "spinach",
            "lettuce", "cabbage", "cucumber", "tomato", "onion",
            "garlic", "bell pepper", "jalapeno", "corn", "peas",
            "green beans", "zucchini", "eggplant", "mushroom",
            "avocado", "pumpkin", "beetroot", "celery", "asparagus",
            "radish", "chickpeas", "lentils", "apple", "banana",
            "orange", "lemon", "lime", "strawberry", "blueberry",
            "raspberry", "blackberry", "grape", "watermelon",
            "melon", "pineapple", "mango", "papaya", "kiwi",
            "peach", "pear", "plum", "cherry", "coconut",
            "pomegranate", "walnut", "almond", "peanut", "cashew",
            "pistachio", "chia seeds", "flax seeds",
            "sunflower seeds", "peanut butter", "olive oil",
            "butter", "honey", "sugar", "salt", "tomato sauce",
            "mayonnaise", "mustard", "ketchup", "guacamole",
            "hummus", "salsa", "chocolate", "tofu", "tempeh",
            "granola"
        ]

        self.search_texts = [
            f"a photo of {ingredient}, food"
            for ingredient in self.ingredients
        ]

    def _load_models(self):
        if VisionClient._models_cache is not None:
            (
                self.yolo_model,
                self.clip_processor,
                self.clip_model,
            ) = VisionClient._models_cache
            return

        with VisionClient._models_lock:
            if VisionClient._models_cache is None:
                model_path = hf_hub_download(
                    repo_id="arunapb/yolo11l-food-segmentation",
                    filename="best.pt"
                )

                yolo_model = YOLO(model_path)

                clip_model_name = "openai/clip-vit-base-patch32"

                clip_processor = CLIPProcessor.from_pretrained(
                    clip_model_name
                )

                clip_model = CLIPModel.from_pretrained(
                    clip_model_name
                )

                clip_model.to(self.device)
                clip_model.eval()

                VisionClient._models_cache = (
                    yolo_model,
                    clip_processor,
                    clip_model,
                )

            (
                self.yolo_model,
                self.clip_processor,
                self.clip_model,
            ) = VisionClient._models_cache

    def analyze(self, image):
        """
        Analyze a food image using YOLO and CLIP.

        Args:
            image: Image bytes or an image file path.

        Returns:
            Dictionary containing detected food and confidence.
        """

        if image is None:
            raise ValueError("Image is required")

        if isinstance(image, bytes):
            if not image:
                raise ValueError("Image bytes are empty")

            image_source = BytesIO(image)
        else:
            image_source = image

        try:
            with Image.open(image_source) as opened_image:
                opened_image.load()
                original_image = opened_image.convert("RGB")

        except (UnidentifiedImageError, OSError, ValueError) as exc:
            raise ValueError("Invalid or corrupted image") from exc

        if original_image.width <= 0 or original_image.height <= 0:
            raise ValueError("Image dimensions are invalid")

        self._load_models()

        # YOLO detection
        try:
            results = self.yolo_model.predict(
                source=original_image,
                conf=0.25,
                imgsz=640
            )

            if not results:
                raise RuntimeError("YOLO returned an invalid response")

            result = results[0]

        except Exception as exc:
            raise RuntimeError("YOLO inference failed") from exc

        if result.boxes is None or len(result.boxes) == 0:
            return {
                "success": True,
                "message": "YOLO did not detect any food",
                "yolo": [],
                "clip": [],
                "detections": []
            }

        try:
            boxes = result.boxes.xyxy.cpu().numpy()
            confidences = result.boxes.conf.cpu().numpy()
            classes = result.boxes.cls.cpu().numpy()

        except Exception as exc:
            raise RuntimeError("Invalid YOLO detection results") from exc

        yolo_results = []

        for index, box in enumerate(boxes):
            class_id = int(classes[index])

            class_name = self.yolo_model.names.get(
                class_id,
                str(class_id)
            )

            yolo_results.append({
                "food": str(class_name),
                "confidence": round(float(confidences[index]), 4),
                "class_id": class_id,
                "box": [
                    round(float(value), 2)
                    for value in box
                ]
            })

        # Crop detected food regions
        image_crops = []

        for box in boxes:
            x_min, y_min, x_max, y_max = box

            crop = original_image.crop((
                int(x_min),
                int(y_min),
                int(x_max),
                int(y_max)
            ))

            if crop.width > 0 and crop.height > 0:
                image_crops.append(crop)

        if not image_crops:
            return {
                "success": True,
                "yolo": yolo_results,
                "clip": [],
                "detections": []
            }

        # CLIP classification
        clip_results = []

        for index, image_crop in enumerate(image_crops):
            try:
                inputs = self.clip_processor(
                    text=self.search_texts,
                    images=image_crop,
                    return_tensors="pt",
                    padding=True
                )

                inputs = {
                    key: value.to(self.device)
                    for key, value in inputs.items()
                }

                with torch.no_grad():
                    outputs = self.clip_model(**inputs)

                logits = outputs.logits_per_image

                if logits is None or logits.ndim != 2:
                    raise ValueError("CLIP returned invalid logits")

                if logits.shape[0] != 1:
                    raise ValueError("Unexpected CLIP batch size")

                if logits.shape[1] != len(self.ingredients):
                    raise ValueError("Unexpected CLIP prediction count")

                probabilities = logits.softmax(dim=1)[0].cpu().numpy()

                top_indices = probabilities.argsort()[-5:][::-1]

                top_5 = [
                    {
                        "food": self.ingredients[int(prediction_index)],
                        "confidence": round(
                            float(probabilities[prediction_index]), 4
                        )
                    }
                    for prediction_index in top_indices
                ]

                clip_results.append({
                    "crop": index + 1,
                    "prediction": top_5[0],
                    "top_5": top_5
                })

            except Exception as exc:
                raise RuntimeError("CLIP inference failed") from exc

        # Filter final predictions
        confidence_threshold = 0.10

        detections = []
        detected_ingredients = set()

        for clip_result in clip_results:
            prediction = clip_result["prediction"]

            if prediction["confidence"] >= confidence_threshold:
                food = prediction["food"]

                detections.append({
                    "food": food,
                    "confidence": prediction["confidence"]
                })

                detected_ingredients.add(food)

        return {
            "success": True,
            "yolo": yolo_results,
            "clip": clip_results,
            "detections": detections
        }
