from fastapi import APIRouter, HTTPException, Depends

from app.schemas.ai import (
    AIErrorResponse,
    AIRequest,
    LLMResponse
)
from app.services.ai_service import AIService
from app.security.internal_auth import validate_internal_request

router = APIRouter()

ai_service = AIService()


@router.post(
        "/ai/process", response_model=LLMResponse,
        responses={
            400: {
                "model": AIErrorResponse,
                "description": 'Invalid AI request or missing prompt.',
            }
        }
    )
def process_ai(
    request: AIRequest, 
    authenticated_user_id: str = Depends(validate_internal_request)
):

    if request.type != "llm":
        raise HTTPException(
            status_code=400,
            detail="This endpoint only supports LLM requests"
        )

    if not request.prompt:
        raise HTTPException(
            status_code=400,
            detail="Prompt is required"
        )

    # Forward the user identifier for AI result persistence.
    # Use the user identifier validated through internal authentication.
    # Never trust a user_id supplied directly in the request body.
    return ai_service.process_llm(
        request.prompt,
        user_id=authenticated_user_id
    )