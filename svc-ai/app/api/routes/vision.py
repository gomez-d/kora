from fastapi import APIRouter, File, UploadFile, HTTPException, Depends

from app.services.ai_service import AIService
from app.schemas.ai import AIErrorResponse, VisionResponse
from app.security.internal_auth import validate_internal_request


router = APIRouter()

ai_service = AIService()


@router.post(
        "/vision/analyze",
        response_model = VisionResponse, 
        responses = {
            400: {
                "model": AIErrorResponse,
                "description": (
                    "Invalid, empty, or unsupported image."
                ),
            },
        },
    )
async def analyze_vision(
    image: UploadFile = File(...),
    authenticated_user_id: str = Depends(validate_internal_request)
):

    # Internal authentication must succeed before processing the image.
    # The authenticated user identifier is forwarded for result persistence.
    if not image.content_type:
        raise HTTPException(
            status_code=400,
            detail="Image type is required"
        )

    if not image.content_type.startswith("image/"):
        raise HTTPException(
            status_code=400,
            detail="The uploaded file must be an image"
        )

    contents = await image.read()

    if not contents:
        raise HTTPException(
            status_code=400,
            detail="The image is empty"
        )

    # Pass the authenticated user identifier to the vision service.
    # Never use a user identifier supplied directly by the client.
    return ai_service.process_vision(
        contents,
        user_id=authenticated_user_id
    )