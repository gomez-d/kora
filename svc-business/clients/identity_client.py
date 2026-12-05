import requests
from django.conf import settings


def user_exists(user_id, authorization=None):
    url = (
        f"{settings.IDENTITY_SERVICE_URL}"
        f"/api/users/users/{user_id}/"
    )

    if not authorization:
        return None

    try:
        response = requests.get(
            url,
            headers={"Authorization": authorization},
            timeout=5
        )
    except requests.RequestException:
        return None

    if response.status_code == 200:
        return True

    if response.status_code == 404:
        return False

    return None


def get_user_details(user_id, authorization=None):
    """
    Retrieve user details from the Identity service.

    Returns:
        dict: User data when the request succeeds.
        False: When the user does not exist.
        None: When the request cannot be completed.
    """

    if not authorization:
        return None

    url = (
        f"{settings.IDENTITY_SERVICE_URL}"
        f"/api/users/users/{user_id}/"
    )

    try:
        response = requests.get(
            url,
            headers={"Authorization": authorization},
            timeout=5
        )
    except requests.RequestException:
        return None

    if response.status_code == 404:
        return False

    if response.status_code != 200:
        return None

    try:
        payload = response.json()
    except ValueError:
        return None

    if not isinstance(payload, dict):
        return None

    if payload.get("success") is not True:
        return None

    user_data = payload.get("data")

    if not isinstance(user_data, dict):
        return None

    return user_data
