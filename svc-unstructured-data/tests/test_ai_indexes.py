
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase
from pymongo.errors import OperationFailure

from documents.database import ensure_ai_processing_indexes


class AIProcessingIndexesTests(SimpleTestCase):
    """
    Verify AI processing index initialization.
    """

    @patch("documents.database.ml_results_collection.create_index")
    @patch("documents.database.ai_recommendations_collection.create_index")
    def test_creates_unique_partial_indexes(
        self,
        mock_ai_create_index,
        mock_ml_create_index
    ):
        """
        Create unique compound indexes for both AI collections.
        """
        ensure_ai_processing_indexes()

        for mock_create_index, expected_name in (
            (mock_ai_create_index, "unique_ai_request_user"),
            (mock_ml_create_index, "unique_ml_request_user")
        ):
            mock_create_index.assert_called_once()

            args, kwargs = mock_create_index.call_args

            self.assertEqual(
                args[0],
                [("request_id", 1), ("user_id", 1)]
            )
            self.assertTrue(kwargs["unique"])
            self.assertEqual(kwargs["name"], expected_name)
            self.assertEqual(
                kwargs["partialFilterExpression"],
                {
                    "request_id": {"$type": "string"},
                    "user_id": {"$exists": True}
                }
            )

    @patch(
        "documents.management.commands.ensure_ai_indexes."
        "ensure_ai_processing_indexes"
    )
    def test_management_command_success(self, mock_ensure_indexes):
        """
        Execute index initialization through the Django command.
        """
        output = StringIO()

        call_command("ensure_ai_indexes", stdout=output)

        mock_ensure_indexes.assert_called_once()
        self.assertIn(
            "AI processing indexes initialized successfully.",
            output.getvalue()
        )

    @patch(
        "documents.management.commands.ensure_ai_indexes."
        "ensure_ai_processing_indexes"
    )
    def test_management_command_database_error(self, mock_ensure_indexes):
        """
        Report MongoDB index initialization failures.
        """
        mock_ensure_indexes.side_effect = OperationFailure(
            "Index creation failed"
        )

        with self.assertRaises(CommandError):
            call_command("ensure_ai_indexes", stdout=StringIO())
