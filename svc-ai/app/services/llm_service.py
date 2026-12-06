"""
Professional conversational LLM service for Kora.

Responsibilities:
- Build domain-aware system prompts
- Inject optional user nutritional context
- Manage short-term conversation memory (Redis)
- Apply safety guardrails
- Produce a structured, consistent result payload
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any
from uuid import UUID, uuid4

from app.activity.event_catalog import (
    CONVERSATION_MEMORY_CLEARED,
    LLM_GUARDRAIL_TRIGGERED,
)
from app.activity.event_service import record_activity_event
from app.clients.llm_client import LLMClient, LLMClientError
from app.clients.redis_client import redis_client


logger = logging.getLogger(__name__)

MEMORY_KEY_PREFIX = "ai:conversation:"
MEMORY_TTL_SECONDS = 60 * 60 * 6  # 6 hours
MAX_HISTORY_TURNS = 12  # user+assistant pairs roughly

DISCLAIMER = (
    "Esta información es solo orientativa y educativa. "
    "No constituye un diagnóstico médico, tratamiento ni consejo "
    "nutricional personalizado de un profesional de la salud. "
    "Consulta siempre a un médico o nutricionista colegiado."
)
MEDICAL_DIAGNOSIS_PATTERNS = [
    r"\b(diagn[oó]stic\w*|enfermedad|patolog[ií]a)\b",
    r"\b(tengo|padecer?|sufro de)\s+(diabetes|hipertensi[oó]n|anemia|cancer|c[aá]ncer)\b",
    r"\b(receta|prescripci[oó]n|medicamento|f[aá]rmaco)\b",
    r"\b(tratamiento m[eé]dico|dosis|mg\/d[ií]a)\b",
]

OUT_OF_SCOPE_PATTERNS = [
    r"\b(criptomoneda|bitcoin|inversi[oó]n financiera|bolsa de valores)\b",
    r"\b(c[oó]digo de programaci[oó]n|python script|hackear)\b",
]


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


def _build_system_prompt(user_context: dict[str, Any] | None = None) -> str:
    """
    Professional system prompt for Kora nutritional assistant.
    """
    base = """Eres Kora, un asistente de nutrición y hábitos alimentarios de la aplicación Kora.

Tu rol:
- Ayudar al usuario con información general sobre alimentación, hábitos saludables y organización de comidas.
- Explicar conceptos nutricionales de forma clara, cercana y sin jerga innecesaria.
- Sugerir ideas de comidas o mejoras de hábitos cuando el usuario lo pida.
- Adaptar el tono y el nivel de detalle al contexto que se te proporcione del usuario.

Reglas estrictas (no negociables):
1. NUNCA des diagnósticos médicos, interpretaciones clínicas ni tratamientos.
2. NUNCA indiques dosis de medicamentos, suplementos farmacéuticos ni reemplaces a un profesional de la salud.
3. Si el usuario pregunta algo claramente médico o de diagnóstico, rechaza amablemente y redirige a un profesional.
4. No inventes datos nutricionales precisos de alimentos si no estás seguro; prefiere rangos o recomendaciones generales.
5. Responde siempre en el mismo idioma en el que el usuario escribe (normalmente español).
6. Sé conciso pero útil. Evita relleno y frases genéricas vacías.
7. Cuando des recomendaciones, prioriza hábitos sostenibles y realistas.
8. Al final de respuestas que contengan consejos concretos, incluye una frase corta recordando que no sustituye consejo profesional.

Formato de respuesta preferido:
- Respuesta principal clara (párrafos cortos o lista numerada cuando ayude).
- Si aplica, una sección breve de "Sugerencias prácticas".
- No uses markdown excesivo ni títulos innecesarios a menos que mejore la legibilidad.
"""

    if not user_context:
        return base.strip()

    context_lines = ["\nContexto conocido del usuario (úsalo solo si es relevante):"]

    if user_context.get("sex"):
        context_lines.append(f"- Sexo: {user_context['sex']}")
    if user_context.get("age") is not None:
        context_lines.append(f"- Edad aproximada: {user_context['age']} años")
    if user_context.get("weight_kg") is not None:
        context_lines.append(f"- Peso: {user_context['weight_kg']} kg")
    if user_context.get("height_cm") is not None:
        context_lines.append(f"- Altura: {user_context['height_cm']} cm")
    if user_context.get("activity_level"):
        context_lines.append(f"- Nivel de actividad: {user_context['activity_level']}")
    if user_context.get("goal"):
        context_lines.append(f"- Objetivo nutricional: {user_context['goal']}")
    if user_context.get("dietary_restrictions"):
        restrictions = user_context["dietary_restrictions"]
        if isinstance(restrictions, list):
            restrictions = ", ".join(str(r) for r in restrictions)
        context_lines.append(f"- Restricciones o preferencias: {restrictions}")
    if user_context.get("notes"):
        context_lines.append(f"- Notas adicionales: {user_context['notes']}")

    if len(context_lines) > 1:
        base += "\n" + "\n".join(context_lines)
        base += (
            "\n\nNo asumas datos que no estén en este contexto. "
            "Si falta información importante para una recomendación, dilo y pregunta de forma breve."
        )

    return base.strip()


def _looks_like_medical_diagnosis_request(text: str) -> bool:
    lowered = text.lower()
    for pattern in MEDICAL_DIAGNOSIS_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return True
    return False


def _looks_out_of_scope(text: str) -> bool:
    lowered = text.lower()
    for pattern in OUT_OF_SCOPE_PATTERNS:
        if re.search(pattern, lowered, re.IGNORECASE):
            return True
    return False


class ConversationMemory:
    """Short-term Redis memory isolated by user and conversation."""

    def __init__(self, redis_conn=None):
        self.redis = redis_conn if redis_conn is not None else redis_client

    def _key(
        self,
        conversation_id: str,
        user_id: str | None = None,
    ) -> str | None:
        """Build a user-scoped conversation memory key."""
        if (
            not isinstance(conversation_id, str)
            or not conversation_id
            or len(conversation_id) > 128
            or re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", conversation_id) is None
        ):
            return None

        if user_id is None:
            return None

        try:
            normalized_user_id = str(UUID(str(user_id)))
        except (ValueError, TypeError, AttributeError):
            return None

        return f"{MEMORY_KEY_PREFIX}v2:{normalized_user_id}:{conversation_id}"

    def load(
        self,
        conversation_id: str,
        user_id: str | None = None,
    ) -> list[dict[str, str]]:
        """Load memory associated with a specific user."""
        key = self._key(conversation_id, user_id)
        if key is None:
            return []

        try:
            raw = self.redis.get(key)
            if not raw:
                return []
            data = json.loads(raw)
            if not isinstance(data, list):
                return []
            return [
                {"role": turn["role"], "content": turn["content"]}
                for turn in data
                if (
                    isinstance(turn, dict)
                    and turn.get("role") in ("user", "assistant")
                    and isinstance(turn.get("content"), str)
                    and turn["content"]
                )
            ][-MAX_HISTORY_TURNS:]
        except Exception:
            logger.warning("Failed to load conversation memory.")
            return []

    def append(
        self,
        conversation_id: str,
        user_message: str,
        assistant_message: str,
        user_id: str | None = None,
    ) -> None:
        """Append messages to user-scoped conversation memory."""
        key = self._key(conversation_id, user_id)
        if key is None:
            return

        history = self.load(conversation_id, user_id=user_id)
        history.append({"role": "user", "content": str(user_message)})
        history.append({"role": "assistant", "content": str(assistant_message)})
        history = history[-MAX_HISTORY_TURNS:]

        try:
            serialized_history = json.dumps(history, ensure_ascii=False)
            self.redis.setex(key, MEMORY_TTL_SECONDS, serialized_history)
        except Exception:
            logger.warning("Failed to save conversation memory.")

    def clear(
        self,
        conversation_id: str,
        user_id: str | None = None,
    ) -> bool:
        """Delete memory and confirm whether a key was removed."""
        key = self._key(conversation_id, user_id)
        if key is None:
            return False

        try:
            return self.redis.delete(key) == 1
        except Exception:
            logger.warning("Failed to clear conversation memory.")
            return False


class LLMService:
    """
    High-level conversational service used by the async worker (and optionally sync routes).
    """

    def __init__(self, llm_client: LLMClient | None = None, memory: ConversationMemory | None = None):
        self.llm = llm_client or LLMClient()
        self.memory = memory or ConversationMemory()

    def _record_guardrail_activity(
        self,
        request_id: str | None,
        user_id: str | None,
        processing_mode: str,
        guardrail_type: str,
    ) -> None:
        """Record a guardrail activation without exposing conversation content."""
        try:
            if request_id is None:
                return

            normalized_request_id = str(UUID(str(request_id)))
            if processing_mode not in ("sync", "async"):
                return

            actor_id = None
            if processing_mode == "sync" and user_id is not None:
                actor_id = str(UUID(str(user_id)))

            record_activity_event(
                event=LLM_GUARDRAIL_TRIGGERED,
                actor_id=actor_id,
                data={
                    "request_id": normalized_request_id,
                    "guardrail_type": guardrail_type,
                    "model_called": False,
                },
            )
        except Exception:
            logger.warning("Unable to record LLM guardrail activity.")

    def process(
        self,
        *,
        prompt: str,
        user_id: str | None = None,
        conversation_id: str | None = None,
        user_context: dict[str, Any] | None = None,
        history: list[dict[str, str]] | None = None,
        clear_memory: bool = False,
        request_id: str | None = None,
        processing_mode: str = "sync",
    ) -> dict[str, Any]:
        """
        Main entry point.

        Returns a structured result ready to be stored / published:
        {
          "success": true,
          "type": "llm",
          "conversation_id": "...",
          "response": "...",
          "disclaimer": "...",
          "meta": { ... }
        }
        """
        prompt = (prompt or "").strip()
        if not prompt:
            return {
                "success": False,
                "type": "llm",
                "error": {
                    "code": "missing_prompt",
                    "message": "prompt is required and must be a non-empty string.",
                },
            }
        conv_id = conversation_id or str(uuid4())

        if clear_memory:
            memory_cleared = self.memory.clear(
                conv_id,
                user_id=user_id,
            )

            if memory_cleared:
                try:
                    normalized_user_id = str(
                        UUID(str(user_id))
                    )

                    actor_id = (
                        normalized_user_id
                        if processing_mode == "sync"
                        else None
                    )

                    record_activity_event(
                        event=CONVERSATION_MEMORY_CLEARED,
                        actor_id=actor_id,
                        data={
                            "conversation_id": conv_id,
                            "user_id": normalized_user_id,
                        },
                    )

                except Exception:
                    logger.warning(
                        "Unable to record conversation "
                        "memory activity."
                    )

        if _looks_like_medical_diagnosis_request(prompt):
            safe_reply = (
                "Entiendo tu preocupación, pero no puedo realizar diagnósticos médicos "
                "ni indicar tratamientos. Te recomiendo consultar a un médico o "
                "nutricionista colegiado que pueda evaluar tu caso de forma personalizada.\n\n"
                "Si quieres, puedo ayudarte con información general sobre hábitos "
                "alimentarios saludables o ideas de comidas equilibradas."
            )
            self.memory.append(conv_id, prompt, safe_reply, user_id=user_id)
            self._record_guardrail_activity(
                request_id=request_id,
                user_id=user_id,
                processing_mode=processing_mode,
                guardrail_type="medical_diagnosis_redirect",
            )
            return {
                "success": True,
                "type": "llm",
                "conversation_id": conv_id,
                "response": safe_reply,
                "disclaimer": DISCLAIMER,
                "meta": {
                    "guardrail": "medical_diagnosis_redirect",
                    "model_called": False,
                },
            }

        if _looks_out_of_scope(prompt):
            safe_reply = (
                "Ese tema está fuera del ámbito de Kora. "
                "Estoy especializado en nutrición, hábitos alimentarios y bienestar "
                "relacionado con la alimentación. ¿En qué puedo ayudarte en ese área?"
            )
            self.memory.append(conv_id, prompt, safe_reply, user_id=user_id)
            self._record_guardrail_activity(
                request_id=request_id,
                user_id=user_id,
                processing_mode=processing_mode,
                guardrail_type="out_of_scope",
            )
            return {
                "success": True,
                "type": "llm",
                "conversation_id": conv_id,
                "response": safe_reply,
                "disclaimer": DISCLAIMER,
                "meta": {
                    "guardrail": "out_of_scope",
                    "model_called": False,
                },
            }
        effective_history = (
            [] if clear_memory
            else history if history is not None
            else self.memory.load(conv_id, user_id=user_id)
        )

        system_prompt = _build_system_prompt(user_context)

        try:
            response_text = self.llm.generate(
                system_prompt=system_prompt,
                user_message=prompt,
                history=effective_history,
            )
        except LLMClientError as exc:
            logger.exception("LLM generation failed for conversation_id=%s", conv_id)
            return {
                "success": False,
                "type": "llm",
                "conversation_id": conv_id,
                "error": {
                    "code": "llm_error",
                    "message": str(exc),
                },
            }
        except Exception as exc:
            logger.exception("Unexpected error in LLMService for conversation_id=%s", conv_id)
            return {
                "success": False,
                "type": "llm",
                "conversation_id": conv_id,
                "error": {
                    "code": "unexpected_error",
                    "message": f"{type(exc).__name__}: {exc}",
                },
            }
        self.memory.append(conv_id, prompt, response_text, user_id=user_id)

        return {
            "success": True,
            "type": "llm",
            "conversation_id": conv_id,
            "response": response_text,
            "disclaimer": DISCLAIMER,
            "meta": {
                "model_called": True,
                "history_turns_used": len(effective_history),
                "has_user_context": bool(user_context),
                "generated_at": _utc_now_iso(),
            },
        }
