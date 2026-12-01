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
