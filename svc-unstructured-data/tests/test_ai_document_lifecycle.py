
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
            "processing_type": (
                "llm_recommendation"
                if document_type == "ai_recommendations"
                else "food_identification"
            ),
            "input_context": {
                "source": (
                    "text"
                    if document_type == "ai_recommendations"
                    else "image"
                )
            },
            "metadata": {"service": "svc-ai"}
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


    def test_invalid_processing_status_is_rejected(self):
        """
        Reject unsupported processing status values.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "finished"
        )

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors["document"])

    def test_non_string_processing_status_is_rejected(self):
        """
        Reject processing status values with invalid data types.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        payload["document"]["status"] = 123

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors["document"])

    def test_valid_processing_statuses_are_accepted(self):
        """
        Accept all supported non-final processing states.
        """
        for processing_status in ("pending", "processing", "failed"):
            with self.subTest(status=processing_status):
                payload = self.build_payload(
                    "ai_recommendations",
                    processing_status
                )

                serializer = FlexibleDocumentSerializer(data=payload)

                self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_invalid_vision_processing_status_is_rejected(self):
        """
        Reject unsupported processing states in vision documents.
        """
        payload = self.build_payload(
            "ml_results",
            "unknown"
        )

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("status", serializer.errors["document"])


    def test_pending_request_accepts_valid_uuid(self):
        """
        Accept valid UUID identifiers for pending AI requests.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        payload["document"]["request_id"] = str(uuid4())

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_pending_request_rejects_invalid_uuid(self):
        """
        Reject invalid UUID identifiers for pending requests.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        payload["document"]["request_id"] = "invalid-request-id"

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("request_id", serializer.errors["document"])

    def test_empty_request_id_is_rejected(self):
        """
        Reject empty request identifiers.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        payload["document"]["request_id"] = ""

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("request_id", serializer.errors["document"])

    def test_pending_request_rejects_null_request_id(self):
        """
        Reject null request identifiers for pending AI documents.
        """
        for document_type in ("ai_recommendations", "ml_results"):
            with self.subTest(document_type=document_type):
                payload = self.build_payload(document_type, "pending")
                payload["document"]["request_id"] = None

                serializer = FlexibleDocumentSerializer(data=payload)

                # Verify that null identifiers violate the document contract.
                self.assertFalse(serializer.is_valid())
                self.assertIn(
                    "request_id",
                    serializer.errors["document"]
                )

    def test_pending_vision_rejects_invalid_uuid(self):
        """
        Reject invalid request identifiers for vision processing.
        """
        payload = self.build_payload(
            "ml_results",
            "pending"
        )
        payload["document"]["request_id"] = "invalid-vision-id"

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("request_id", serializer.errors["document"])

    def test_completed_document_accepts_legacy_request_id(self):
        """
        Preserve compatibility with historical completed documents.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "completed"
        )
        payload["document"]["request_id"] = "legacy-request-id"
        payload["document"]["recommendation"] = {
            "content": "Historical recommendation"
        }

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)


    def test_pending_llm_requires_request_id(self):
        """
        Reject pending LLM documents without a request identifier.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        del payload["document"]["request_id"]

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("request_id", serializer.errors["document"])

    def test_processing_vision_requires_request_id(self):
        """
        Reject processing vision documents without a request identifier.
        """
        payload = self.build_payload(
            "ml_results",
            "processing"
        )
        del payload["document"]["request_id"]

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("request_id", serializer.errors["document"])

    def test_failed_llm_requires_request_id(self):
        """
        Reject failed LLM documents without a request identifier.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "failed"
        )
        del payload["document"]["request_id"]

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("request_id", serializer.errors["document"])

    def test_legacy_completed_document_without_request_id(self):
        """
        Preserve compatibility with completed documents lacking request IDs.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "completed"
        )
        del payload["document"]["request_id"]

        payload["document"]["recommendation"] = {
            "content": "Historical recommendation"
        }

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)


    def test_pending_llm_rejects_generated_recommendation(self):
        """
        Reject recommendations supplied before LLM processing.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        payload["document"]["recommendation"] = {
            "content": "Premature recommendation"
        }

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("recommendation", serializer.errors["document"])

    def test_pending_vision_rejects_generated_result(self):
        """
        Reject vision results supplied before processing.
        """
        payload = self.build_payload(
            "ml_results",
            "pending"
        )
        payload["document"]["result"] = {
            "detections": []
        }

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("result", serializer.errors["document"])

    def test_pending_document_rejects_unexpected_fields(self):
        """
        Reject fields outside the initial processing contract.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        payload["document"]["unauthorized_field"] = "unexpected"

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn(
            "unauthorized_field",
            serializer.errors["document"]
        )

    def test_pending_document_rejects_managed_timestamps(self):
        """
        Prevent clients from assigning service-managed timestamps.
        """
        payload = self.build_payload(
            "ai_recommendations",
            "pending"
        )
        payload["document"]["created_at"] = (
            "2026-11-30T10:00:00Z"
        )
        payload["document"]["updated_at"] = (
            "2026-11-30T10:00:00Z"
        )

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("created_at", serializer.errors["document"])
        self.assertIn("updated_at", serializer.errors["document"])


    def test_pending_llm_rejects_invalid_processing_type(self):
        """
        Reject a processing type inconsistent with the document collection.
        """
        payload = self.build_payload("ai_recommendations", "pending")
        payload["document"]["processing_type"] = "food_identification"
        payload["document"]["metadata"] = {"service": "svc-ai"}

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("processing_type", serializer.errors["document"])

    def test_pending_vision_rejects_invalid_source(self):
        """
        Reject a vision request with a text input source.
        """
        payload = self.build_payload("ml_results", "pending")
        payload["document"]["processing_type"] = "food_identification"
        payload["document"]["metadata"] = {"service": "svc-ai"}
        payload["document"]["input_context"]["source"] = "text"

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("input_context", serializer.errors["document"])

    def test_pending_llm_rejects_invalid_service_metadata(self):
        """
        Reject an unexpected service identifier.
        """
        payload = self.build_payload("ai_recommendations", "pending")
        payload["document"]["processing_type"] = "llm_recommendation"
        payload["document"]["metadata"] = {"service": "unknown-service"}

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertFalse(serializer.is_valid())
        self.assertIn("metadata", serializer.errors["document"])

    def test_pending_llm_accepts_valid_internal_contract(self):
        """
        Accept a pending LLM request with a valid internal contract.
        """
        payload = self.build_payload("ai_recommendations", "pending")
        payload["document"]["processing_type"] = "llm_recommendation"
        payload["document"]["metadata"] = {"service": "svc-ai"}

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)

    def test_pending_vision_accepts_valid_internal_contract(self):
        """
        Accept a pending vision request with a valid internal contract.
        """
        payload = self.build_payload("ml_results", "pending")
        payload["document"]["processing_type"] = "food_identification"
        payload["document"]["metadata"] = {"service": "svc-ai"}

        serializer = FlexibleDocumentSerializer(data=payload)

        self.assertTrue(serializer.is_valid(), serializer.errors)
