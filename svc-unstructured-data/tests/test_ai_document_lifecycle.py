
from uuid import uuid4

from django.test import SimpleTestCase

from documents.serializers import FlexibleDocumentSerializer


class AIDocumentLifecycleTests(SimpleTestCase):
    """
    Verify AI document validation throughout the processing lifecycle.
    """

    def setUp(self):
        self.user_id = str(uuid4())

    def build_payload(self, document_type, processing_status=None):
        """
        Build a minimal AI document without a generated result.
        """
        document = {
            "request_id": str(uuid4()),
            "user_id": self.user_id,
            "model": "test-model",
            "input_context": {"source": "text"},
        }

        if processing_status is not None:
            document["status"] = processing_status

        return {
            "document_type": document_type,
            "document": document,
        }

    def test_pending_llm_without_result(self):
        """
        Accept pending LLM documents without recommendations.
        """
        serializer = FlexibleDocumentSerializer(
            data=self.build_payload("ai_recommendations", "pending")
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_processing_llm_without_result(self):
        """
        Accept processing LLM documents without recommendations.
        """
        serializer = FlexibleDocumentSerializer(
            data=self.build_payload("ai_recommendations", "processing")
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_failed_llm_without_result(self):
        """
        Accept failed LLM documents without recommendations.
        """
        serializer = FlexibleDocumentSerializer(
            data=self.build_payload("ai_recommendations", "failed")
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_pending_vision_without_result(self):
        """
        Accept pending vision documents without detections.
        """
        serializer = FlexibleDocumentSerializer(
            data=self.build_payload("ml_results", "pending")
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_completed_llm_requires_recommendation(self):
        """
        Reject completed LLM documents without recommendations.
        """
        serializer = FlexibleDocumentSerializer(
            data=self.build_payload("ai_recommendations", "completed")
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("document", serializer.errors)

    def test_completed_vision_requires_result(self):
        """
        Reject completed vision documents without results.
        """
        serializer = FlexibleDocumentSerializer(
            data=self.build_payload("ml_results", "completed")
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("document", serializer.errors)

    def test_legacy_llm_requires_recommendation(self):
        """
        Preserve validation for existing documents without a status.
        """
        serializer = FlexibleDocumentSerializer(
            data=self.build_payload("ai_recommendations")
        )

        self.assertFalse(serializer.is_valid())

    def test_completed_llm_with_recommendation(self):
        """
        Accept completed LLM documents with generated recommendations.
        """
        payload = self.build_payload("ai_recommendations", "completed")
        payload["document"]["recommendation"] = {
            "content": "Test recommendation"
        }

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_completed_vision_with_result(self):
        """
        Accept completed vision documents with generated detections.
        """
        payload = self.build_payload("ml_results", "completed")
        payload["document"]["result"] = {
            "detections": []
        }

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)
