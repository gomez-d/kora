"""
Facade kept for the synchronous HTTP routes of the AI microservice.
Vision remains unchanged. LLM path now delegates to the professional LLMService.
"""

from app.clients.vision_client import VisionClient
from app.services.llm_service import LLMService


class AIService:

    def __init__(self):
        self.vision_client = VisionClient()
        self.llm_service = LLMService()

    def process_llm(self, prompt: str, **kwargs):
        """
        Synchronous LLM helper (used by the /ai/process route).
        kwargs may include conversation_id, user_context, history, clear_memory.
        """
        result = self.llm_service.process(prompt=prompt, **kwargs)

        if not result.get("success"):
            return {
                "success": False,
                "type": "llm",
                "error": result.get("error", {}).get("message", "LLM error"),
            }

        return {
            "success": True,
            "type": "llm",
            "response": result.get("response"),
            "conversation_id": result.get("conversation_id"),
            "disclaimer": result.get("disclaimer"),
            "meta": result.get("meta"),
        }

    def process_vision(self, image):
        try:
            return self.vision_client.analyze(image)
        except Exception as e:
            return {
                "success": False,
                "detections": [],
                "error": str(e),
            }
