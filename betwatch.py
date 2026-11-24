
import os
import logging
import requests
from dotenv import load_dotenv

load_dotenv()

logger = logging.getLogger("BETWATCH")

API_KEY = os.getenv("BETWATCH_API_KEY")

BASE_URL = os.getenv(
    "BETWATCH_BASE_URL",
    "https://api.betwatch.fr/api/v1"
).rstrip("/")


def get_live_events():

    if not API_KEY:
        logger.error("BETWATCH_API_KEY NOT FOUND")
        return None

    url = f"{BASE_URL}/football/live"

    headers = {
        "Authorization": f"Token {API_KEY}",
        "Accept": "application/json"
    }

    try:
        logger.info("BETWATCH: Sending authenticated request")

        response = requests.get(
            url,
            headers=headers,
            timeout=30
        )

        logger.info(
            "BETWATCH HTTP STATUS: %s",
            response.status_code
        )

        if response.status_code != 200:
            logger.error(
                "BETWATCH ERROR RESPONSE: %s",
                response.text[:1000]
            )
            return None

        data = response.json()

        logger.info("BETWATCH CONNECTION SUCCESS")
        logger.info(
            "BETWATCH EVENTS RECEIVED: %s",
            len(data) if isinstance(data, list) else "JSON object"
        )

        return data

    except requests.RequestException:
        logger.exception("BETWATCH CONNECTION ERROR")
        return None

    except ValueError:
        logger.exception("BETWATCH INVALID JSON")
        return None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    get_live_events()
