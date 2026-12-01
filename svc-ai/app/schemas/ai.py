from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class AIRequest(BaseModel):
    type: Literal["llm", "vision"]

    prompt: Optional[str] = Field(
        default=None,
        min_length=1,
    )

    user_id: Optional[str] = None
    conversation_id: Optional[str] = None
    user_context: Optional[dict[str, Any]] = None
    history: Optional[list[dict[str, str]]] = None
    clear_memory: bool = False


class Detection(BaseModel):
    food: str
    confidence: float = Field(
        ge=0.0,
        le=1.0,
    )


class LLMResponse(BaseModel):
    success: bool
    type: Literal["llm"]
    response: Optional[str] = None
    conversation_id: Optional[str] = None
    disclaimer: Optional[str] = None
    meta: Optional[dict[str, Any]] = None
    error: Optional[str] = None


class AIErrorResponse(BaseModel):
    detail: str


class VisionResponse(BaseModel):
    success: bool
    detections: list[Detection]
