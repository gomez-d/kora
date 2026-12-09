"""
Tests for the professional conversational LLM service.
Does not touch vision / food recognition.
"""

from unittest.mock import MagicMock, patch

import pytest

from app.services.llm_service import (
    LLMService,
    ConversationMemory,
    _build_system_prompt,
    _looks_like_medical_diagnosis_request,
    DISCLAIMER,
)
from app.clients.llm_client import LLMClientError


class TestSystemPrompt:
    def test_base_prompt_contains_safety_rules(self):
        prompt = _build_system_prompt()
        assert "diagnósticos médicos" in prompt.lower() or "diagnosticos medicos" in prompt.lower() or "NUNCA des diagnósticos" in prompt
        assert "Kora" in prompt

    def test_prompt_with_user_context(self):
        ctx = {
            "sex": "female",
            "age": 29,
            "weight_kg": 62,
            "goal": "maintain",
            "dietary_restrictions": ["vegetarian"],
        }
        prompt = _build_system_prompt(ctx)
        assert "29" in prompt
        assert "vegetarian" in prompt
        assert "maintain" in prompt


class TestGuardrails:
    def test_medical_diagnosis_detected(self):
        assert _looks_like_medical_diagnosis_request(
            "¿Puedes diagnosticar si tengo diabetes?"
        )
        assert _looks_like_medical_diagnosis_request(
            "Necesito una receta para bajar de peso"
        )

    def test_normal_nutrition_not_flagged(self):
        assert not _looks_like_medical_diagnosis_request(
            "¿Qué desayuno saludable me recomiendas?"
        )


class TestConversationMemory:
    def test_append_and_load(self):
        redis_mock = MagicMock()
        redis_mock.get.return_value = None
        memory = ConversationMemory(redis_conn=redis_mock)

        memory.append("conv-1", "Hola", "¡Hola! ¿En qué te ayudo?")
        redis_mock.setex.assert_called_once()
        args = redis_mock.setex.call_args
        assert "conv-1" in args[0][0]
        assert "Hola" in args[0][2]


class TestLLMService:
    @patch("app.services.llm_service.LLMClient")
    def test_successful_generation(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client.generate.return_value = (
            "Una opción sencilla es avena con fruta y yogur natural."
        )
        mock_client_cls.return_value = mock_client

        redis_mock = MagicMock()
        redis_mock.get.return_value = None

        service = LLMService(
            llm_client=mock_client,
            memory=ConversationMemory(redis_conn=redis_mock),
        )

        result = service.process(
            prompt="¿Qué puedo desayunar de forma saludable?",
            user_context={"goal": "maintain"},
        )

        assert result["success"] is True
        assert result["type"] == "llm"
        assert "avena" in result["response"].lower() or "saludable" in result["response"].lower() or len(result["response"]) > 10
        assert result["disclaimer"] == DISCLAIMER
        assert result["meta"]["model_called"] is True
        assert "conversation_id" in result
        mock_client.generate.assert_called_once()

    @patch("app.services.llm_service.LLMClient")
    def test_medical_guardrail_skips_model(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client_cls.return_value = mock_client

        redis_mock = MagicMock()
        redis_mock.get.return_value = None

        service = LLMService(
            llm_client=mock_client,
            memory=ConversationMemory(redis_conn=redis_mock),
        )

        result = service.process(
            prompt="¿Puedes diagnosticarme diabetes según lo que como?",
        )

        assert result["success"] is True
        assert result["meta"]["guardrail"] == "medical_diagnosis_redirect"
        assert result["meta"]["model_called"] is False
        mock_client.generate.assert_not_called()
        assert "médico" in result["response"].lower() or "profesional" in result["response"].lower()

    @patch("app.services.llm_service.LLMClient")
    def test_llm_error_is_returned_cleanly(self, mock_client_cls):
        mock_client = MagicMock()
        mock_client.generate.side_effect = LLMClientError("provider down")
        mock_client_cls.return_value = mock_client

        redis_mock = MagicMock()
        redis_mock.get.return_value = None

        service = LLMService(
            llm_client=mock_client,
            memory=ConversationMemory(redis_conn=redis_mock),
        )

        result = service.process(prompt="Dame ideas de cena")

        assert result["success"] is False
        assert result["error"]["code"] == "llm_error"
