from fastapi import APIRouter, HTTPException, Depends

from app.schemas.ai import (
    AIErrorResponse,
    AIRequest,
    LLMResponse,
)
from app.services.ai_service import AIService
from app.security.internal_auth import validate_internal_request

router = APIRouter()

ai_service = AIService()


@router.post(
    "/ai/process",
    response_model=LLMResponse,
    responses={
        400: {
            "model": AIErrorResponse,
            "description": "Invalid AI request or missing prompt.",
        }
    },
)
def process_ai(
    request: AIRequest,
    authenticated_user_id: str = Depends(validate_internal_request)
):
    if request.type != "llm":
        raise HTTPException(
            status_code=400,
            detail="This endpoint only supports LLM requests",
        )

    if not request.prompt:
        raise HTTPException(
            status_code=400,
            detail="Prompt is required",
        )

    # Use the user identifier validated through internal authentication.
    # Never trust a user_id supplied directly in the request body.
    return ai_service.process_llm(
        request.prompt,
        user_id=authenticated_user_id,
        conversation_id=request.conversation_id,
        user_context=request.user_context,
        history=request.history,
        clear_memory=request.clear_memory,
    )


@router.get("/results/{request_id}")
def get_ai_results(
    request_id: str,
    authenticated_user_id: str = Depends(validate_internal_request)
):
    """
    Retrieve stored AI results for the authenticated user.

    The user identifier is obtained exclusively from the
    validated internal Gateway request.
    """

    # Delegate retrieval using the authenticated user identifier.
    result = ai_service.get_results(
        request_id=request_id,
        user_id=authenticated_user_id
    )

    if not result.get("success"):
        error = result.get("error")
        status_code = result.get("status_code")

        # Do not reveal whether a request belongs to another user.
        if status_code == 404:
            raise HTTPException(
                status_code=404,
                detail="AI results not found."
            )

        if error == "invalid_request_id":
            raise HTTPException(
                status_code=400,
                detail="Invalid request identifier."
            )

        # Avoid exposing internal communication errors.
        raise HTTPException(
            status_code=503,
            detail="AI results are temporarily unavailable."
        )

    # Return only the validated results from the data service.
    return result["data"]