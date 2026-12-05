
import unittest
from unittest.mock import Mock
from uuid import UUID

from app.services.ai_service import AIService


class AIServiceStatusTests(unittest.TestCase):
    """
    Verify processing status validation and delegation.
    """

    USER_ID = "00588cb3-1587-4b44-bd6d-a1ff7f722aec"
    REQUEST_ID = "test-request-id"

    def setUp(self):
        # Bypass model initialization during unit tests.
        self.service = AIService.__new__(AIService)
        self.service.unstructured_data_client = Mock()

        self.service.unstructured_data_client.update_processing_status.return_value = {
            "success": True,
            "status_code": 200
        }

    def test_valid_status_update(self):
        """
        Forward valid status updates to the data service.
        """
        result = self.service.update_processing_status(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ai_recommendations",
            new_status="processing"
        )

        self.assertTrue(result["success"])

        self.service.unstructured_data_client.update_processing_status.assert_called_once_with(
            request_id=self.REQUEST_ID,
            user_id=str(UUID(self.USER_ID)),
            document_type="ai_recommendations",
            new_status="processing",
            generated_result=None,
        )

    def test_invalid_user_id(self):
        """
        Reject invalid user identifiers before contacting the data service.
        """
        result = self.service.update_processing_status(
            request_id=self.REQUEST_ID,
            user_id="invalid-uuid",
            document_type="ai_recommendations",
            new_status="processing"
        )

        self.assertEqual(result["error"], "invalid_user_id")
        self.service.unstructured_data_client.update_processing_status.assert_not_called()

    def test_invalid_request_id(self):
        """
        Reject empty processing request identifiers.
        """
        result = self.service.update_processing_status(
            request_id="",
            user_id=self.USER_ID,
            document_type="ai_recommendations",
            new_status="processing"
        )

        self.assertEqual(result["error"], "invalid_request_id")
        self.service.unstructured_data_client.update_processing_status.assert_not_called()

    def test_invalid_document_type(self):
        """
        Reject unsupported document collections.
        """
        result = self.service.update_processing_status(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="logs",
            new_status="processing"
        )

        self.assertEqual(result["error"], "invalid_document_type")
        self.service.unstructured_data_client.update_processing_status.assert_not_called()

    def test_invalid_processing_status(self):
        """
        Reject unsupported processing states.
        """
        result = self.service.update_processing_status(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ai_recommendations",
            new_status="unknown"
        )

        self.assertEqual(result["error"], "invalid_processing_status")
        self.service.unstructured_data_client.update_processing_status.assert_not_called()


    def test_llm_document_preserves_request_id(self):
        """
        Preserve the original request ID in LLM result documents.
        """
        request_id = "llm-processing-request-123"

        # Mock the LLM client without initializing the model.
        self.service.llm_client = Mock()
        self.service.llm_client.model = "test-llm-model"

        document = self.service.build_llm_document(
            prompt="Test prompt",
            response="Test response",
            user_id=self.USER_ID,
            request_id=request_id
        )

        self.assertEqual(document["request_id"], request_id)
        self.assertEqual(document["user_id"], self.USER_ID)
        self.assertEqual(document["status"], "completed")
        self.assertEqual(
            document["processing_type"],
            "llm_recommendation"
        )

    def test_vision_document_preserves_request_id(self):
        """
        Preserve the original request ID in vision result documents.
        """
        request_id = "vision-processing-request-123"

        detections = [
            {
                "label": "apple",
                "confidence": 0.95
            }
        ]

        document = self.service.build_vision_document(
            detections=detections,
            user_id=self.USER_ID,
            request_id=request_id
        )

        self.assertEqual(document["request_id"], request_id)
        self.assertEqual(document["user_id"], self.USER_ID)
        self.assertEqual(document["status"], "completed")
        self.assertEqual(
            document["processing_type"],
            "food_identification"
        )
        self.assertEqual(
            document["result"]["detections"],
            detections
        )

    
    def test_completed_status_forwards_generated_result(self):
        """
        Forward the generated recommendation when completing a request.
        """
        recommendation = {
            "content": "Test recommendation"
        }

        result = self.service.update_processing_status(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ai_recommendations",
            new_status="completed",
            generated_result=recommendation
        )

        self.assertTrue(result["success"])

        self.service.unstructured_data_client.update_processing_status.assert_called_once_with(
            request_id=self.REQUEST_ID,
            user_id=str(UUID(self.USER_ID)),
            document_type="ai_recommendations",
            new_status="completed",
            generated_result=recommendation
        )

    
    def test_build_pending_llm_document(self):
        """
        Build a pending LLM document without a generated recommendation.
        """
        self.service.llm_client = Mock()
        self.service.llm_client.model = "test-llm-model"

        document = self.service.build_pending_document(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ai_recommendations"
        )

        self.assertEqual(document["request_id"], self.REQUEST_ID)
        self.assertEqual(document["user_id"], self.USER_ID)
        self.assertEqual(document["status"], "pending")
        self.assertEqual(document["processing_type"], "llm_recommendation")
        self.assertEqual(document["model"], "test-llm-model")
        self.assertEqual(document["input_context"]["source"], "text")
        self.assertNotIn("recommendation", document)

    def test_build_pending_vision_document(self):
        """
        Build a pending vision document without generated detections.
        """
        document = self.service.build_pending_document(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ml_results"
        )

        self.assertEqual(document["request_id"], self.REQUEST_ID)
        self.assertEqual(document["user_id"], self.USER_ID)
        self.assertEqual(document["status"], "pending")
        self.assertEqual(document["processing_type"], "food_identification")
        self.assertEqual(document["input_context"]["source"], "image")
        self.assertNotIn("result", document)

    def test_build_pending_document_invalid_type(self):
        """
        Reject unsupported document collections.
        """
        with self.assertRaises(ValueError):
            self.service.build_pending_document(
                request_id=self.REQUEST_ID,
                user_id=self.USER_ID,
                document_type="logs"
            )

    
    def test_create_processing_request_success(self):
        """
        Persist a pending request and return its identifier.
        """
        self.service.llm_client = Mock()
        self.service.llm_client.model = "test-llm-model"
        self.service.store_result = Mock(
            return_value={"success": True}
        )

        request_id = self.service.create_processing_request(
            user_id=self.USER_ID,
            document_type="ai_recommendations"
        )

        self.assertIsNotNone(request_id)
        self.assertIsInstance(UUID(request_id), UUID)

        self.service.store_result.assert_called_once()

        call_kwargs = self.service.store_result.call_args.kwargs
        document = call_kwargs["document"]

        self.assertEqual(
            call_kwargs["document_type"],
            "ai_recommendations"
        )
        self.assertEqual(document["request_id"], request_id)
        self.assertEqual(document["user_id"], self.USER_ID)
        self.assertEqual(document["status"], "pending")
        self.assertNotIn("recommendation", document)

    def test_create_vision_processing_request_success(self):
        """
        Persist a pending vision request without a generated result.
        """
        self.service.store_result = Mock(
            return_value={"success": True}
        )

        request_id = self.service.create_processing_request(
            user_id=self.USER_ID,
            document_type="ml_results"
        )

        self.assertIsNotNone(request_id)

        document = self.service.store_result.call_args.kwargs["document"]

        self.assertEqual(document["request_id"], request_id)
        self.assertEqual(document["status"], "pending")
        self.assertEqual(document["processing_type"], "food_identification")
        self.assertNotIn("result", document)

    def test_create_processing_request_storage_failure(self):
        """
        Return None when the initial document cannot be persisted.
        """
        self.service.llm_client = Mock()
        self.service.llm_client.model = "test-llm-model"
        self.service.store_result = Mock(
            return_value={
                "success": False,
                "error": "storage_unavailable"
            }
        )

        request_id = self.service.create_processing_request(
            user_id=self.USER_ID,
            document_type="ai_recommendations"
        )

        self.assertIsNone(request_id)
        self.service.store_result.assert_called_once()

    def test_create_processing_request_invalid_user(self):
        """
        Reject invalid user identifiers before storing a document.
        """
        self.service.store_result = Mock()

        request_id = self.service.create_processing_request(
            user_id="invalid-uuid",
            document_type="ai_recommendations"
        )

        self.assertIsNone(request_id)
        self.service.store_result.assert_not_called()

    
    def test_process_llm_completes_lifecycle(self):
        """
        Complete the LLM lifecycle using a single request identifier.
        """
        recommendation = "Test generated recommendation"

        self.service.llm_client = Mock()
        self.service.llm_client.model = "test-llm-model"
        self.service.llm_client.generate_response.return_value = recommendation

        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            return_value={"success": True}
        )
        self.service.store_result = Mock()

        result = self.service.process_llm(
            prompt="Test prompt",
            user_id=self.USER_ID
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["response"], recommendation)

        self.service.create_processing_request.assert_called_once_with(
            user_id=self.USER_ID,
            document_type="ai_recommendations"
        )

        self.assertEqual(
            self.service.update_processing_status.call_count,
            2
        )

        processing_call = (
            self.service.update_processing_status.call_args_list[0]
        )
        completed_call = (
            self.service.update_processing_status.call_args_list[1]
        )

        self.assertEqual(
            processing_call.kwargs["new_status"],
            "processing"
        )
        self.assertEqual(
            completed_call.kwargs["new_status"],
            "completed"
        )

        self.assertEqual(
            processing_call.kwargs["request_id"],
            self.REQUEST_ID
        )
        self.assertEqual(
            completed_call.kwargs["request_id"],
            self.REQUEST_ID
        )

        self.assertEqual(
            completed_call.kwargs["generated_result"],
            {"content": recommendation}
        )

        # The completed result must update the existing document.
        self.service.store_result.assert_not_called()

    def test_process_llm_records_failed_status(self):
        """
        Mark the processing request as failed when the LLM raises an error.
        """
        self.service.llm_client = Mock()
        self.service.llm_client.generate_response.side_effect = RuntimeError(
            "LLM processing failed"
        )

        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            return_value={"success": True}
        )

        result = self.service.process_llm(
            prompt="Test prompt",
            user_id=self.USER_ID
        )

        self.assertFalse(result["success"])
        self.assertEqual(result["type"], "llm")

        self.assertEqual(
            self.service.update_processing_status.call_count,
            2
        )

        failed_call = (
            self.service.update_processing_status.call_args_list[1]
        )

        self.assertEqual(
            failed_call.kwargs["request_id"],
            self.REQUEST_ID
        )
        self.assertEqual(
            failed_call.kwargs["new_status"],
            "failed"
        )

    def test_process_llm_continues_when_initial_storage_fails(self):
        """
        Preserve the LLM response when the initial request cannot be stored.
        """
        self.service.llm_client = Mock()
        self.service.llm_client.generate_response.return_value = (
            "Test response"
        )

        self.service.create_processing_request = Mock(
            return_value=None
        )
        self.service.update_processing_status = Mock()

        result = self.service.process_llm(
            prompt="Test prompt",
            user_id=self.USER_ID
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["response"], "Test response")

        self.service.update_processing_status.assert_not_called()

    def test_process_llm_skips_completion_when_processing_update_fails(self):
        """
        Avoid completing a request that never entered processing.
        """
        self.service.llm_client = Mock()
        self.service.llm_client.generate_response.return_value = (
            "Test response"
        )

        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            return_value={"success": False}
        )

        result = self.service.process_llm(
            prompt="Test prompt",
            user_id=self.USER_ID
        )

        self.assertTrue(result["success"])

        self.service.update_processing_status.assert_called_once_with(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ai_recommendations",
            new_status="processing"
        )

    
    def test_process_llm_continues_when_status_update_raises(self):
        """
        Preserve the LLM response when the initial status update raises.
        """
        self.service.llm_client = Mock()
        self.service.llm_client.generate_response.return_value = (
            "Test generated response"
        )

        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            side_effect=RuntimeError("Persistence service unavailable")
        )

        result = self.service.process_llm(
            prompt="Test prompt",
            user_id=self.USER_ID
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["type"], "llm")
        self.assertEqual(
            result["response"],
            "Test generated response"
        )

        self.service.llm_client.generate_response.assert_called_once_with(
            "Test prompt"
        )

        # Do not attempt completion when processing could not start.
        self.service.update_processing_status.assert_called_once_with(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ai_recommendations",
            new_status="processing"
        )

    
    def test_process_llm_preserves_response_when_completion_raises(self):
        """
        Preserve a successful LLM response when completion persistence fails.
        """
        recommendation = "Test generated recommendation"

        self.service.llm_client = Mock()
        self.service.llm_client.model = "test-llm-model"
        self.service.llm_client.generate_response.return_value = recommendation

        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )

        # The processing transition succeeds, but completion raises.
        self.service.update_processing_status = Mock(
            side_effect=[
                {"success": True},
                RuntimeError("Completion persistence unavailable")
            ]
        )

        result = self.service.process_llm(
            prompt="Test prompt",
            user_id=self.USER_ID
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["type"], "llm")
        self.assertEqual(result["response"], recommendation)

        self.service.llm_client.generate_response.assert_called_once_with(
            "Test prompt"
        )

        self.assertEqual(
            self.service.update_processing_status.call_count,
            2
        )

        completed_call = (
            self.service.update_processing_status.call_args_list[1]
        )

        self.assertEqual(
            completed_call.kwargs["request_id"],
            self.REQUEST_ID
        )
        self.assertEqual(
            completed_call.kwargs["new_status"],
            "completed"
        )
        self.assertEqual(
            completed_call.kwargs["generated_result"],
            {"content": recommendation}
        )

        # A persistence error must not trigger a false processing failure.
        self.assertNotIn(
            "failed",
            [
                call.kwargs["new_status"]
                for call in self.service.update_processing_status.call_args_list
            ]
        )

    
    def test_process_vision_completes_lifecycle(self):
        """
        Complete the vision lifecycle using the same request identifier.
        """
        detections = [{"label": "apple", "confidence": 0.95}]
        vision_result = {
            "success": True,
            "detections": detections
        }

        self.service.vision_client = Mock()
        self.service.vision_client.analyze.return_value = vision_result
        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            return_value={"success": True}
        )
        self.service.store_result = Mock()

        image = Mock()
        result = self.service.process_vision(image, self.USER_ID)

        self.assertEqual(result, vision_result)
        self.service.vision_client.analyze.assert_called_once_with(image)

        self.service.create_processing_request.assert_called_once_with(
            user_id=self.USER_ID,
            document_type="ml_results"
        )

        self.assertEqual(
            self.service.update_processing_status.call_count,
            2
        )

        processing_call, completed_call = (
            self.service.update_processing_status.call_args_list
        )

        self.assertEqual(processing_call.kwargs["new_status"], "processing")
        self.assertEqual(completed_call.kwargs["new_status"], "completed")
        self.assertEqual(processing_call.kwargs["request_id"], self.REQUEST_ID)
        self.assertEqual(completed_call.kwargs["request_id"], self.REQUEST_ID)
        self.assertEqual(
            completed_call.kwargs["generated_result"],
            {"detections": detections}
        )

        # Completion must update the existing document, not insert another.
        self.service.store_result.assert_not_called()

    def test_process_vision_records_failed_status(self):
        """
        Record a failed status when the vision model raises an exception.
        """
        self.service.vision_client = Mock()
        self.service.vision_client.analyze.side_effect = RuntimeError(
            "Vision processing failed"
        )
        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            return_value={"success": True}
        )

        result = self.service.process_vision(Mock(), self.USER_ID)

        self.assertFalse(result["success"])
        self.assertEqual(result["detections"], [])

        self.assertEqual(
            self.service.update_processing_status.call_count,
            2
        )
        failed_call = self.service.update_processing_status.call_args_list[1]
        self.assertEqual(failed_call.kwargs["new_status"], "failed")
        self.assertEqual(failed_call.kwargs["request_id"], self.REQUEST_ID)

    def test_process_vision_records_unsuccessful_result(self):
        """
        Record a failed status when the vision client returns success=False.
        """
        vision_result = {
            "success": False,
            "detections": [],
            "error": "No valid detections"
        }

        self.service.vision_client = Mock()
        self.service.vision_client.analyze.return_value = vision_result
        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            return_value={"success": True}
        )

        result = self.service.process_vision(Mock(), self.USER_ID)

        self.assertEqual(result, vision_result)
        self.assertEqual(
            self.service.update_processing_status.call_count,
            2
        )
        failed_call = self.service.update_processing_status.call_args_list[1]
        self.assertEqual(failed_call.kwargs["new_status"], "failed")

    def test_process_vision_continues_when_initial_storage_fails(self):
        """
        Preserve vision results when the initial request cannot be stored.
        """
        vision_result = {
            "success": True,
            "detections": []
        }

        self.service.vision_client = Mock()
        self.service.vision_client.analyze.return_value = vision_result
        self.service.create_processing_request = Mock(return_value=None)
        self.service.update_processing_status = Mock()

        result = self.service.process_vision(Mock(), self.USER_ID)

        self.assertEqual(result, vision_result)
        self.service.update_processing_status.assert_not_called()

    def test_process_vision_preserves_result_when_completion_raises(self):
        """
        Preserve successful vision results when completion persistence raises.
        """
        vision_result = {
            "success": True,
            "detections": [{"label": "apple", "confidence": 0.95}]
        }

        self.service.vision_client = Mock()
        self.service.vision_client.analyze.return_value = vision_result
        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            side_effect=[
                {"success": True},
                RuntimeError("Completion persistence unavailable")
            ]
        )

        result = self.service.process_vision(Mock(), self.USER_ID)

        self.assertEqual(result, vision_result)
        self.assertEqual(
            self.service.update_processing_status.call_count,
            2
        )
        self.assertNotIn(
            "failed",
            [
                call.kwargs["new_status"]
                for call in self.service.update_processing_status.call_args_list
            ]
        )

    
    def test_process_vision_continues_when_processing_update_fails(self):
        """
        Preserve vision results when the processing transition fails.
        """
        vision_result = {
            "success": True,
            "detections": [{"label": "apple", "confidence": 0.95}]
        }

        self.service.vision_client = Mock()
        self.service.vision_client.analyze.return_value = vision_result

        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            return_value={"success": False}
        )

        image = Mock()
        result = self.service.process_vision(image, self.USER_ID)

        self.assertEqual(result, vision_result)
        self.service.vision_client.analyze.assert_called_once_with(image)

        # Do not complete a request that has not entered processing.
        self.service.update_processing_status.assert_called_once_with(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ml_results",
            new_status="processing"
        )

    def test_process_vision_continues_when_processing_update_raises(self):
        """
        Preserve vision results when the processing transition raises.
        """
        vision_result = {
            "success": True,
            "detections": []
        }

        self.service.vision_client = Mock()
        self.service.vision_client.analyze.return_value = vision_result

        self.service.create_processing_request = Mock(
            return_value=self.REQUEST_ID
        )
        self.service.update_processing_status = Mock(
            side_effect=RuntimeError("Persistence service unavailable")
        )

        image = Mock()
        result = self.service.process_vision(image, self.USER_ID)

        self.assertEqual(result, vision_result)
        self.service.vision_client.analyze.assert_called_once_with(image)

        # The failure must not trigger further status transitions.
        self.service.update_processing_status.assert_called_once_with(
            request_id=self.REQUEST_ID,
            user_id=self.USER_ID,
            document_type="ml_results",
            new_status="processing"
        )

if __name__ == "__main__":
    unittest.main()
