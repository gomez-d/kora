
import json
import logging
from pathlib import Path
from uuid import uuid4

import redis

from django.conf import settings

from rest_framework import status
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import HasSelfBusinessPermission
from messaging.contracts import build_ai_processing_request
from messaging.publisher import publish_event
from clients.redis_client import redis_client

from activity.event_catalog import (
    FOOD_RECOGNITION_REQUESTED,
    FOOD_RECOGNITION_CONFIRMED,
    FOOD_RECOGNITION_REJECTED,
    LLM_RECOMMENDATION_REQUESTED,
)
from activity.event_service import record_activity_event


logger = logging.getLogger(__name__)


class FoodRecognitionView(APIView):
    """
    Receives a food image and publishes an asynchronous
    recognition request through Redis Streams.
    HU-041 / HU-042
    """

    parser_classes = [MultiPartParser, FormParser]
    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission,
    ]

    required_permissions = {
        "POST": "food_recognition.create_self",
    }

    allowed_content_types = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
    }

    def post(self, request):
        image = request.FILES.get("image")

        if image is None:
            return Response(
                {
                    "success": False,
                    "code": "image_required",
                    "message": "An image file is required.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        extension = self.allowed_content_types.get(image.content_type)

        if extension is None:
            return Response(
                {
                    "success": False,
                    "code": "unsupported_image_type",
                    "message": "Only JPEG, PNG and WebP images are supported.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        filename = f"{uuid4().hex}{extension}"
        image_path = Path(settings.AI_IMAGES_DIR) / filename

        try:
            with image_path.open("wb") as destination:
                for chunk in image.chunks():
                    destination.write(chunk)

        except OSError:
            logger.exception("Unable to store food recognition image.")

            return Response(
                {
                    "success": False,
                    "code": "image_storage_failed",
                    "message": "Unable to store the uploaded image.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        image_reference = f"storage://images/{filename}"

        event = build_ai_processing_request(
            user_id=request.user.user_id,
            operation="food_recognition",
            payload={
                "image_reference": image_reference,
            },
        )

        try:
            redis_client.setex(
                f"ai:status:{event['data']['request_id']}",
                86400,
                json.dumps(
                    {
                        "request_id": event["data"]["request_id"],
                        "status": "processing",
                        "updated_at": event["timestamp"],
                        "result": None,
                        "error": None,
                        "user_id": str(request.user.user_id),
                    },
                    ensure_ascii=False,
                ),
            )
        except redis.RedisError:
            logger.warning("Could not store initial status in Redis.")

        try:
            publish_event(event)

        except redis.RedisError:
            logger.exception(
                "Unable to publish food recognition request."
            )

            image_path.unlink(missing_ok=True)

            return Response(
                {
                    "success": False,
                    "code": "event_publication_failed",
                    "message": "Unable to submit the image for processing.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Record successful food recognition request publication.
        record_activity_event(
            event=FOOD_RECOGNITION_REQUESTED,
            actor_id=request.user.user_id,
            data={
                "user_id": request.user.user_id,
                "request_id": event["data"]["request_id"],
            },
            after_commit=False,
        )

        return Response(
            {
                "request_id": event["data"]["request_id"],
                "status": "processing",
                "message": "Food recognition request accepted. Poll the status endpoint for results.",
            },
            status=status.HTTP_202_ACCEPTED,
        )


class AIRequestStatusView(APIView):
    """
    Returns the current status of an asynchronous AI request.
    Used by the Frontend to know when food recognition or LLM
    processing has finished (HU-042).
    """

    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission,
    ]

    required_permissions = {
        "GET": "food_recognition.create_self",
    }

    def get(self, request, request_id):
        key = f"ai:status:{request_id}"

        try:
            raw = redis_client.get(key)
        except redis.RedisError:
            logger.exception("Redis error while reading AI status.")
            return Response(
                {
                    "success": False,
                    "code": "status_unavailable",
                    "message": "Unable to retrieve request status.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if raw is None:
            return Response(
                {
                    "success": False,
                    "code": "request_not_found",
                    "message": "No status found for the given request_id.",
                    "request_id": request_id,
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return Response(
                {
                    "success": False,
                    "code": "invalid_status_payload",
                    "message": "Stored status is corrupted.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if data.get("user_id") != str(request.user.user_id):
            return Response(
                {
                    "success": False,
                    "code": "request_forbidden",
                    "message": "You do not have access to this request.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        return Response(
            {
                "success": True,
                "request_id": data.get("request_id", request_id),
                "status": data.get("status", "unknown"),
                "updated_at": data.get("updated_at"),
                "result": data.get("result"),
                "error": data.get("error"),
            },
            status=status.HTTP_200_OK,
        )


class FoodRecognitionConfirmView(APIView):
    """
    Allows the user to confirm, modify or reject foods identified by AI.
    Only confirmed detections may be used later to create a consumption record
    (HU-045).
    """

    parser_classes = [JSONParser]
    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission,
    ]

    required_permissions = {
        "POST": "food_recognition.create_self",
    }

    def post(self, request, request_id):
        key = f"ai:status:{request_id}"

        with redis_client.pipeline() as pipeline:
            try:
                pipeline.watch(key)

                return self._process_confirmation(
                    request,
                    request_id,
                    key,
                    pipeline,
                )

            except redis.WatchError:
                return Response(
                    {
                        "success": False,
                        "code": "concurrent_status_update",
                        "message": (
                            "The recognition status was modified "
                            "by another request."
                        ),
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            
            except redis.RedisError:
                logger.exception(
                    "Unable to monitor recognition status."
                )

                return Response(
                    {
                        "success": False,
                        "code": "status_unavailable",
                        "message": "Unable to retrieve request status."
                    },
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )

    def _process_confirmation(self, request, request_id, key, pipeline):

        try:
            raw = pipeline.get(key)
        except redis.RedisError:
            return Response(
                {
                    "success": False,
                    "code": "status_unavailable",
                    "message": "Unable to retrieve request status.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        if raw is None:
            return Response(
                {
                    "success": False,
                    "code": "request_not_found",
                    "message": "No recognition result found for this request_id.",
                },
                status=status.HTTP_404_NOT_FOUND,
            )

        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            return Response(
                {
                    "success": False,
                    "code": "invalid_status_payload",
                    "message": "Stored status is corrupted.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        if data.get("user_id") != str(request.user.user_id):
            return Response(
                {
                    "success": False,
                    "code": "request_forbidden",
                    "message": "You do not have access to this request.",
                },
                status=status.HTTP_403_FORBIDDEN,
            )

        if data.get("status") != "completed":
            return Response(
                {
                    "success": False,
                    "code": "not_ready",
                    "message": "Recognition is not completed yet.",
                    "current_status": data.get("status"),
                },
                status=status.HTTP_409_CONFLICT,
            )

        result = data.get("result") or {}

        if not isinstance(result, dict):
            return Response(
                {
                    "success": False,
                    "code": "invalid_result",
                    "message": "Stored result is invalid.",
                },
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        # Prevent re-confirming or confirming after rejection
        previous_action = result.get("user_action")
        if previous_action == "rejected":
            return Response(
                {
                    "success": False,
                    "code": "already_rejected",
                    "message": "This recognition was already rejected and cannot be confirmed.",
                },
                status=status.HTTP_409_CONFLICT,
            )
        if previous_action == "confirmed" and request.data.get("action", "confirm") == "confirm":
            return Response(
                {
                    "success": False,
                    "code": "already_confirmed",
                    "message": "This recognition was already confirmed.",
                    "confirmed_foods": result.get("confirmed_foods", []),
                },
                status=status.HTTP_409_CONFLICT,
            )

        action = request.data.get("action", "confirm")
        confirmed_foods = request.data.get("confirmed_foods")

        if action == "reject":
            result["confirmed"] = False
            result["confirmed_foods"] = []
            result["user_action"] = "rejected"

        elif action == "confirm":
            if confirmed_foods is None:
                confirmed_foods = result.get("detections", [])

            if not isinstance(confirmed_foods, list):
                return Response(
                    {
                        "success": False,
                        "code": "invalid_confirmed_foods",
                        "message": "confirmed_foods must be a list.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            if len(confirmed_foods) == 0:
                return Response(
                    {
                        "success": False,
                        "code": "empty_confirmed_foods",
                        "message": "confirmed_foods cannot be empty. Use action 'reject' to discard detections.",
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            validated = []
            for idx, item in enumerate(confirmed_foods):
                if not isinstance(item, dict):
                    return Response(
                        {
                            "success": False,
                            "code": "invalid_food_item",
                            "message": f"Item at index {idx} must be an object with 'food' and optional 'confidence'.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                food_name = item.get("food")
                if not isinstance(food_name, str) or not food_name.strip():
                    return Response(
                        {
                            "success": False,
                            "code": "invalid_food_name",
                            "message": f"Item at index {idx} has an empty or invalid food name.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                food_name = food_name.strip()
                if len(food_name) > 200:
                    return Response(
                        {
                            "success": False,
                            "code": "invalid_food_name",
                            "message": f"Item at index {idx} has a food name that is too long.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                confidence = item.get("confidence", 1.0)
                if confidence is None:
                    confidence = 1.0
                try:
                    confidence = float(confidence)
                except (TypeError, ValueError):
                    return Response(
                        {
                            "success": False,
                            "code": "invalid_confidence",
                            "message": f"Item at index {idx} has a non-numeric confidence.",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if confidence < 0.0 or confidence > 1.0:
                    return Response(
                        {
                            "success": False,
                            "code": "invalid_confidence",
                            "message": f"Item at index {idx} has confidence outside the range [0, 1].",
                        },
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                validated.append({
                    "food": food_name,
                    "confidence": confidence,
                })

            result["confirmed"] = True
            result["confirmed_foods"] = validated
            result["user_action"] = "confirmed"

        else:
            return Response(
                {
                    "success": False,
                    "code": "invalid_action",
                    "message": "action must be 'confirm' or 'reject'.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        data["result"] = result

        try:
            # Start the Redis transaction after validating the state.
            pipeline.multi()

            pipeline.setex(
                key,
                86400,
                json.dumps(data, ensure_ascii=False),
            )

            results = pipeline.execute()

            if results != [True]:
                raise redis.RedisError(
                    "Recognition status update was not confirmed."
                )

        except redis.WatchError:
            raise

        except redis.RedisError:
            logger.exception("Unable to update confirmation status.")

            return Response(
                {
                    "success": False,
                    "code": "status_update_failed",
                    "message": "Unable to store confirmation.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Determine the activity event from the persisted action.
        activity_event = (
            FOOD_RECOGNITION_CONFIRMED
            if action == "confirm"
            else FOOD_RECOGNITION_REJECTED
        )

        # Record the successfully persisted recognition decision.
        record_activity_event(
            event=activity_event,
            actor_id=request.user.user_id,
            data={
                "user_id": request.user.user_id,
                "request_id": request_id,
            },
            after_commit=False,
        )

        return Response(
            {
                "success": True,
                "request_id": request_id,
                "action": action,
                "confirmed": result.get("confirmed", False),
                "confirmed_foods": result.get("confirmed_foods", []),
                "message": (
                    "Foods confirmed. You may now register consumption "
                    "using only the confirmed items."
                    if result.get("confirmed")
                    else "Recognition result rejected."
                ),
            },
            status=status.HTTP_200_OK,
        )


class LLMRecommendationAsyncView(APIView):
    """
    Publishes an asynchronous LLM conversational / recommendation request (HU-044).

    Returns 202 + request_id. Poll status endpoint for the structured result.
    """

    parser_classes = [JSONParser]
    permission_classes = [
        IsAuthenticated,
        HasSelfBusinessPermission,
    ]

    required_permissions = {
        "POST": "food_recognition.create_self",
    }

    def post(self, request):
        prompt = request.data.get("prompt")

        if not prompt or not isinstance(prompt, str) or not prompt.strip():
            return Response(
                {
                    "success": False,
                    "code": "prompt_required",
                    "message": "A non-empty prompt is required.",
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        payload = {
            "prompt": prompt.strip(),
        }

        conversation_id = request.data.get("conversation_id")
        if conversation_id and isinstance(conversation_id, str) and conversation_id.strip():
            payload["conversation_id"] = conversation_id.strip()

        user_context = request.data.get("user_context")
        if isinstance(user_context, dict):
            allowed = {
                "sex", "age", "weight_kg", "height_cm",
                "activity_level", "goal", "dietary_restrictions", "notes",
            }
            cleaned = {k: v for k, v in user_context.items() if k in allowed}
            if cleaned:
                payload["user_context"] = cleaned

        history = request.data.get("history")
        if isinstance(history, list):
            cleaned_history = []

            for turn in history[-20:]:
                if not isinstance(turn, dict):
                    continue

                role = turn.get("role")
                content = turn.get("content")

                if role in ("user", "assistant") and content and isinstance(content, str):
                    cleaned_history.append({
                        "role": role,
                        "content": content.strip()[:4000],
                    })

            if cleaned_history:
                payload["history"] = cleaned_history

        if request.data.get("clear_memory") is True:
            payload["clear_memory"] = True

        event = build_ai_processing_request(
            user_id=request.user.user_id,
            operation="llm_recommendation",
            payload=payload,
        )

        try:
            redis_client.setex(
                f"ai:status:{event['data']['request_id']}",
                86400,
                json.dumps(
                    {
                        "request_id": event["data"]["request_id"],
                        "status": "processing",
                        "updated_at": event["timestamp"],
                        "result": None,
                        "error": None,
                        "user_id": str(request.user.user_id),
                    },
                    ensure_ascii=False,
                ),
            )
        except redis.RedisError:
            logger.warning("Could not store initial LLM status.")

        try:
            publish_event(event)
        except redis.RedisError:
            logger.exception("Unable to publish LLM recommendation request.")
            return Response(
                {
                    "success": False,
                    "code": "event_publication_failed",
                    "message": "Unable to submit the recommendation request.",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        # Record successful LLM recommendation request publication.
        record_activity_event(
            event=LLM_RECOMMENDATION_REQUESTED,
            actor_id=request.user.user_id,
            data={
                "user_id": request.user.user_id,
                "request_id": event["data"]["request_id"],
            },
            after_commit=False,
        )

        return Response(
            {
                "request_id": event["data"]["request_id"],
                "status": "processing",
                "message": "LLM recommendation request accepted. Poll status endpoint for results.",
            },
            status=status.HTTP_202_ACCEPTED,
        )
