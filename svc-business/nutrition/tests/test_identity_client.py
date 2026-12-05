
from unittest.mock import Mock, patch

from django.test import SimpleTestCase

from clients.identity_client import get_user_details


class GetUserDetailsTests(SimpleTestCase):

    def setUp(self):
        self.user_id = "12345678-1234-5678-1234-567812345678"
        self.authorization = "Bearer test-token"

    @patch("clients.identity_client.requests.get")
    def test_returns_user_data_when_identity_succeeds(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "success": True,
            "data": {
                "user_id": self.user_id,
                "date_of_birth": "1995-05-20",
            },
        }
        mock_get.return_value = mock_response

        result = get_user_details(
            self.user_id,
            self.authorization,
        )

        self.assertEqual(
            result["date_of_birth"],
            "1995-05-20",
        )
        mock_get.assert_called_once()

    @patch("clients.identity_client.requests.get")
    def test_returns_false_when_user_does_not_exist(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 404
        mock_get.return_value = mock_response

        result = get_user_details(
            self.user_id,
            self.authorization,
        )

        self.assertIs(result, False)

    @patch("clients.identity_client.requests.get")
    def test_returns_none_when_identity_is_unavailable(
        self,
        mock_get,
    ):
        import requests

        mock_get.side_effect = requests.ConnectionError()

        result = get_user_details(
            self.user_id,
            self.authorization,
        )

        self.assertIsNone(result)

    @patch("clients.identity_client.requests.get")
    def test_returns_none_when_authorization_is_missing(
        self,
        mock_get,
    ):
        result = get_user_details(
            self.user_id,
            authorization=None,
        )

        self.assertIsNone(result)
        mock_get.assert_not_called()

    @patch("clients.identity_client.requests.get")
    def test_returns_none_when_identity_response_is_invalid(
        self,
        mock_get,
    ):
        mock_response = Mock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "success": False,
        }
        mock_get.return_value = mock_response

        result = get_user_details(
            self.user_id,
            self.authorization,
        )

        self.assertIsNone(result)
