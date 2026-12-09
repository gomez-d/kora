"""Test conversation memory and guardrail activity integration."""

import unittest

from unittest.mock import Mock, patch
from uuid import uuid4

from app.services.llm_service import (
    ConversationMemory,
    LLMService,
)


class ConversationActivityTests(unittest.TestCase):
    """Test conversation management activity events."""

    def setUp(self):
        self.user_id = str(uuid4())
        self.request_id = str(uuid4())
        self.conversation_id = str(uuid4())

        self.redis = Mock()
        self.redis.get.return_value = None
        self.redis.delete.return_value = 1

        self.memory = ConversationMemory(
            redis_conn=self.redis,
        )

        self.llm_client = Mock()

        self.llm_client.generate.return_value = (
            "Synthetic nutritional response."
        )

        self.service = LLMService(
            llm_client=self.llm_client,
            memory=self.memory,
        )

        activity_patcher = patch(
            "app.services.llm_service.record_activity_event"
        )

        self.activity = activity_patcher.start()

        self.addCleanup(activity_patcher.stop)

    def process(
        self,
        prompt="Suggest a healthy breakfast.",
        **kwargs,
    ):
        arguments = {
            "prompt": prompt,
            "user_id": self.user_id,
            "request_id": self.request_id,
            "conversation_id": self.conversation_id,
            "processing_mode": "sync",
        }

        arguments.update(kwargs)

        return self.service.process(**arguments)

    def test_memory_clear_records_activity(self):
        result = self.process(clear_memory=True)

        self.assertTrue(result["success"])

        self.activity.assert_called_once_with(
            event="conversation_memory_cleared",
            actor_id=self.user_id,
            data={
                "conversation_id": self.conversation_id,
                "user_id": self.user_id,
            },
        )

        expected_key = (
            f"ai:conversation:v2:"
            f"{self.user_id}:{self.conversation_id}"
        )

        self.redis.delete.assert_called_once_with(
            expected_key
        )

        self.assertEqual(
            self.llm_client.generate.call_args.kwargs["history"],
            [],
        )

    def test_async_memory_clear_has_null_actor(self):
        result = self.process(
            clear_memory=True,
            processing_mode="async",
        )

        self.assertTrue(result["success"])

        self.activity.assert_called_once_with(
            event="conversation_memory_cleared",
            actor_id=None,
            data={
                "conversation_id": self.conversation_id,
                "user_id": self.user_id,
            },
        )

    def test_missing_memory_does_not_record_activity(self):
        self.redis.delete.return_value = 0

        result = self.process(clear_memory=True)

        self.assertTrue(result["success"])
        self.activity.assert_not_called()

    def test_failed_memory_clear_does_not_record_activity(self):
        self.redis.delete.side_effect = RuntimeError(
            "Synthetic Redis error."
        )

        result = self.process(clear_memory=True)

        self.assertTrue(result["success"])
        self.activity.assert_not_called()

    def test_memory_is_isolated_by_user(self):
        another_user_id = str(uuid4())

        first_key = self.memory._key(
            self.conversation_id,
            self.user_id,
        )

        second_key = self.memory._key(
            self.conversation_id,
            another_user_id,
        )

        self.assertNotEqual(
            first_key,
            second_key,
        )

        self.memory.clear(
            self.conversation_id,
            user_id=self.user_id,
        )

        self.redis.delete.assert_called_once_with(
            first_key
        )

    def test_invalid_user_cannot_clear_memory(self):
        result = self.memory.clear(
            self.conversation_id,
            user_id="invalid-user",
        )

        self.assertFalse(result)
        self.redis.delete.assert_not_called()
        self.activity.assert_not_called()

    def test_clear_memory_ignores_supplied_history(self):
        history = [
            {
                "role": "user",
                "content": "Synthetic previous message.",
            },
        ]

        result = self.process(
            clear_memory=True,
            history=history,
        )

        self.assertTrue(result["success"])

        self.assertEqual(
            self.llm_client.generate.call_args.kwargs["history"],
            [],
        )

    def test_medical_guardrail_records_activity(self):
        result = self.process(
            prompt="Necesito un diagnóstico médico."
        )

        self.assertTrue(result["success"])

        self.assertFalse(
            result["meta"]["model_called"]
        )

        self.llm_client.generate.assert_not_called()

        self.activity.assert_called_once_with(
            event="llm_guardrail_triggered",
            actor_id=self.user_id,
            data={
                "request_id": self.request_id,
                "guardrail_type": "medical_diagnosis_redirect",
                "model_called": False,
            },
        )

    def test_out_of_scope_guardrail_records_activity(self):
        result = self.process(
            prompt="Explícame cómo funciona bitcoin."
        )

        self.assertTrue(result["success"])

        self.assertFalse(
            result["meta"]["model_called"]
        )

        self.llm_client.generate.assert_not_called()

        self.activity.assert_called_once_with(
            event="llm_guardrail_triggered",
            actor_id=self.user_id,
            data={
                "request_id": self.request_id,
                "guardrail_type": "out_of_scope",
                "model_called": False,
            },
        )

    def test_async_guardrail_has_null_actor(self):
        result = self.process(
            prompt="Explícame cómo funciona bitcoin.",
            processing_mode="async",
        )

        self.assertTrue(result["success"])

        self.activity.assert_called_once_with(
            event="llm_guardrail_triggered",
            actor_id=None,
            data={
                "request_id": self.request_id,
                "guardrail_type": "out_of_scope",
                "model_called": False,
            },
        )

    def test_normal_prompt_does_not_record_guardrail(self):
        result = self.process()

        self.assertTrue(result["success"])

        self.llm_client.generate.assert_called_once()

        self.activity.assert_not_called()

    def test_guardrail_without_request_id(self):
        result = self.process(
            prompt="Necesito un diagnóstico médico.",
            request_id=None,
        )

        self.assertTrue(result["success"])

        self.llm_client.generate.assert_not_called()

        self.activity.assert_not_called()

    def test_memory_activity_failure_is_non_blocking(self):
        self.activity.side_effect = RuntimeError(
            "Synthetic activity delivery error."
        )

        result = self.process(clear_memory=True)

        self.assertTrue(result["success"])

        self.llm_client.generate.assert_called_once()

        self.activity.assert_called_once()

    def test_guardrail_activity_failure_is_non_blocking(self):
        self.activity.side_effect = RuntimeError(
            "Synthetic activity delivery error."
        )

        result = self.process(
            prompt="Necesito un diagnóstico médico."
        )

        self.assertTrue(result["success"])

        self.llm_client.generate.assert_not_called()

        self.activity.assert_called_once()


if __name__ == "__main__":
    unittest.main()