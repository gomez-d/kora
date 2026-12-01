"""
Professional LLM client for Kora AI microservice.

Supports:
- System + user messages
- Conversation history
- Configurable temperature / max_tokens
- Structured preference via system instructions
"""

from __future__ import annotations

import logging
import os
from typing import Any

from groq import Groq


logger = logging.getLogger(__name__)


class LLMClientError(Exception):
    """Raised when the LLM provider fails or returns an unusable response."""


class LLMClient:
    """
    Thin, production-oriented wrapper around the Groq chat completions API.
    """

    DEFAULT_MODEL = "openai/gpt-oss-120b"
    DEFAULT_TEMPERATURE = 0.35
    DEFAULT_MAX_TOKENS = 1024

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ):
        api_key = api_key or os.getenv("GROQ_API_KEY")
        if not api_key:
            raise RuntimeError("GROQ_API_KEY is not configured.")

        self.client = Groq(api_key=api_key)
        self.model = model or os.getenv("LLM_MODEL", self.DEFAULT_MODEL)
        self.temperature = (
            temperature
            if temperature is not None
            else float(os.getenv("LLM_TEMPERATURE", self.DEFAULT_TEMPERATURE))
        )
        self.max_tokens = (
            max_tokens
            if max_tokens is not None
            else int(os.getenv("LLM_MAX_TOKENS", self.DEFAULT_MAX_TOKENS))
        )

    def generate(
        self,
        *,
        system_prompt: str,
        user_message: str,
        history: list[dict[str, str]] | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
    ) -> str:
        """
        Generate a completion.

        Parameters
        ----------
        system_prompt:
            High-priority system instructions (role, rules, format).
        user_message:
            Current user turn.
        history:
            Optional previous turns as ``[{"role": "user"|"assistant", "content": "..."}]``.
            The system message is always injected first and is not part of history.
        """
        if not system_prompt or not system_prompt.strip():
            raise ValueError("system_prompt is required.")
        if not user_message or not user_message.strip():
            raise ValueError("user_message is required.")

        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt.strip()}
        ]

        if history:
            for turn in history:
                role = turn.get("role")
                content = turn.get("content")
                if role not in ("user", "assistant") or not content:
                    continue
                messages.append({"role": role, "content": str(content).strip()})

        messages.append({"role": "user", "content": user_message.strip()})

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=temperature if temperature is not None else self.temperature,
                max_tokens=max_tokens if max_tokens is not None else self.max_tokens,
            )
        except Exception as exc:
            logger.exception("Groq API call failed.")
            raise LLMClientError(f"LLM provider error: {type(exc).__name__}") from exc

        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as exc:
            raise LLMClientError("Malformed response from LLM provider.") from exc

        if not content or not str(content).strip():
            raise LLMClientError("LLM returned an empty response.")

        return str(content).strip()

    # Backward-compatible alias used by older sync code paths
    def generate_response(self, prompt: str) -> str:
        """Deprecated simple interface. Prefer ``generate``."""
        return self.generate(
            system_prompt=(
                "You are a helpful nutritional assistant for the Kora application."
            ),
            user_message=prompt,
        )
