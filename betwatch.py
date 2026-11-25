import logging
import os
import requests
from dotenv import load_dotenv

from config import COUNTRIES, REQUEST_TIMEOUT

load_dotenv()
logger = logging.getLogger("BETWATCH")
API_KEY = os.getenv("BETWATCH_API_KEY")
BASE_URL = os.getenv("BETWATCH_BASE_URL", "https://api.betwatch.fr/api/v1").rstrip("/")


def _extract_events(data):
    """Betwatch currently documents a root list; accept common wrapped forms too."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("data", "events", "matches", "results"):
            value = data.get(key)
            if isinstance(value, list):
                return value
        # Some APIs wrap the actual list one level deeper.
        nested = data.get("data")
        if isinstance(nested, dict):
            for key in ("events", "matches", "results"):
                if isinstance(nested.get(key), list):
                    return nested[key]
    raise ValueError("Unrecognized Betwatch response format")


def get_live_events():
    if not API_KEY:
        logger.error("BETWATCH_API_KEY is missing")
        return None

    url = f"{BASE_URL}/football/live"
    headers = {"Authorization": f"Token {API_KEY}", "Accept": "application/json"}
    try:
        response = requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT)
        if response.status_code == 429:
            logger.warning("Betwatch rate limit reached (HTTP 429)")
            return None
        response.raise_for_status()
        events = _extract_events(response.json())
        logger.info("Betwatch returned %d live events", len(events))
        return events
    except requests.RequestException:
        logger.exception("Betwatch request failed")
    except (ValueError, TypeError):
        logger.exception("Betwatch returned invalid/unrecognized JSON")
    return None


def get_event_country_code(event):
    value = (event.get("country_code") or event.get("countryCode")
             or event.get("country") or event.get("nexus_country_code"))
    if isinstance(value, dict):
        value = value.get("code") or value.get("country_code")
    if not isinstance(value, str):
        return None
    code = value.strip().upper()
    return code if code in COUNTRIES else None


def filter_supported_countries(events):
    filtered = []
    for event in events or []:
        if not isinstance(event, dict):
            continue
        code = get_event_country_code(event)
        if code:
            event["nexus_country_code"] = code
            event["nexus_country_name"] = COUNTRIES[code]
            filtered.append(event)
    return filtered


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    events = get_live_events()
    supported = filter_supported_countries(events or [])
    print(f"Total live events: {len(events or [])}")
    print(f"Supported-country events: {len(supported)}")
    for event in supported:
        print(event.get("match_id"), event.get("teams"), event.get("nexus_country_name"))
