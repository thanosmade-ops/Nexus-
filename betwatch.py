
import os
import json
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

COUNTRIES = {
    "CO": "Colombia",
    "PY": "Paraguay",
    "IN": "India",
    "GR": "Greece",
    "EC": "Ecuador",
    "MX": "Mexico",
}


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
        logger.info("BETWATCH: Connecting...")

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
                "BETWATCH ERROR: %s",
                response.text[:1000]
            )
            return None

        data = response.json()

        # Εντοπισμός λίστας αγώνων
        if isinstance(data, list):
            events = data
        elif isinstance(data, dict):
            events = None

            for key in ("data", "events", "matches", "results"):
                if isinstance(data.get(key), list):
                    events = data[key]
                    break

            if events is None:
                events = [data]
        else:
            logger.error("UNKNOWN BETWATCH RESPONSE FORMAT")
            return None

        logger.info("BETWATCH CONNECTION SUCCESS")
        logger.info("TOTAL EVENTS: %s", len(events))

        # Εμφάνιση δομής δεδομένων για έλεγχο
        logger.info(
            "BETWATCH DATA SAMPLE:\n%s",
            json.dumps(
                events[:2],
                indent=2,
                ensure_ascii=False,
                default=str
            )[:10000]
        )

        return events

    except requests.RequestException:
        logger.exception("BETWATCH CONNECTION ERROR")
        return None

    except ValueError:
        logger.exception("BETWATCH INVALID JSON")
        return None


def filter_supported_countries(events):

    filtered = []

    for event in events:
        country_code = (
            event.get("country_code")
            or event.get("countryCode")
            or event.get("country")
        )

        if isinstance(country_code, dict):
            country_code = (
                country_code.get("code")
                or country_code.get("country_code")
            )

        if not isinstance(country_code, str):
            continue

        country_code = country_code.upper()

        if country_code in COUNTRIES:
            event["nexus_country_code"] = country_code
            event["nexus_country_name"] = COUNTRIES[country_code]
            filtered.append(event)

    return filtered


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    events = get_live_events()

    if events is not None:
        supported = filter_supported_countries(events)

        print("TOTAL EVENTS:", len(events))
        print("SUPPORTED COUNTRY EVENTS:", len(supported))

        for event in supported:
            print(
                event.get("name", "Unknown match"),
                event.get("nexus_country_name")
            )
