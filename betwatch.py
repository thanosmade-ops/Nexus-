
import os
import logging
import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger(__name__)

API_KEY = os.getenv("BETWATCH_API_KEY")
BASE_URL = os.getenv(
    "BETWATCH_BASE_URL",
    "https://api.betwatch.fr/api/v1"
).rstrip("/")


def get_headers():
    if not API_KEY:
        raise ValueError("Missing BETWATCH_API_KEY")

    return {
        "Authorization": f"Bearer {API_KEY}",
        "Accept": "application/json"
    }


def get_live_events():
    url = f"{BASE_URL}/football/live"

    try:
        response = requests.get(
            url,
            headers=get_headers(),
            timeout=20
        )

        response.raise_for_status()
        data = response.json()

        logger.info("Betwatch live data received")
        return data

    except requests.RequestException:
        logger.exception("Betwatch API request failed")
        return None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    events = get_live_events()

    if events is not None:
        print("BETWATCH CONNECTION RESPONSE:")
        print(events)
    else:
        print("BETWATCH CONNECTION FAILED")
