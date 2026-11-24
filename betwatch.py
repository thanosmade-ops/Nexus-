
import os
import requests
import logging

logger = logging.getLogger(__name__)

API_KEY = os.getenv("BETWATCH_API_KEY")
BASE_URL = os.getenv("BETWATCH_BASE_URL", "").rstrip("/")


def get_headers():
    if not API_KEY:
        raise ValueError("Missing BETWATCH_API_KEY")

    return {
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json"
    }


def get_events():
    if not BASE_URL:
        raise ValueError("Missing BETWATCH_BASE_URL")

    url = f"{BASE_URL}/events"

    try:
        response = requests.get(
            url,
            headers=get_headers(),
            timeout=20
        )

        response.raise_for_status()
        data = response.json()

        return data

    except requests.RequestException:
        logger.exception("Betwatch API request failed")
        return None


if __name__ == "__main__":
    events = get_events()
    print("BETWATCH RESPONSE:")
    print(events)
