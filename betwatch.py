
import logging
import os
import time
import copy
import threading
from email.utils import parsedate_to_datetime
from datetime import datetime, timezone

import requests
from dotenv import load_dotenv

from config import COUNTRIES, REQUEST_TIMEOUT

load_dotenv()

logger = logging.getLogger("BETWATCH")

API_KEY = os.getenv("BETWATCH_API_KEY")
BASE_URL = os.getenv(
    "BETWATCH_BASE_URL",
    "https://api.betwatch.fr/api/v1"
).rstrip("/")

# Cache settings
CACHE_TTL = 45
MAX_BACKOFF = 300
INITIAL_BACKOFF = 30

_cached_events = None
_cache_time = 0
_blocked_until = 0
_backoff = INITIAL_BACKOFF

_lock = threading.Lock()

session = requests.Session()


def _extract_events(data):
    """Extract events from common Betwatch response formats."""

    if isinstance(data, list):
        return data

    if isinstance(data, dict):
        for key in ("data", "events", "matches", "results"):
            value = data.get(key)
            if isinstance(value, list):
                return value

        nested = data.get("data")

        if isinstance(nested, dict):
            for key in ("events", "matches", "results"):
                if isinstance(nested.get(key), list):
                    return nested[key]

    raise ValueError("Unrecognized Betwatch response format")


def _get_retry_after(response):
    """Read Retry-After from Betwatch."""

    value = response.headers.get("Retry-After")

    if not value:
        return None

    try:
        return max(0, int(value))
    except (ValueError, TypeError):
        pass

    try:
        retry_date = parsedate_to_datetime(value)

        if retry_date.tzinfo is None:
            retry_date = retry_date.replace(tzinfo=timezone.utc)

        seconds = (
            retry_date - datetime.now(timezone.utc)
        ).total_seconds()

        return max(0, int(seconds))

    except (ValueError, TypeError, OverflowError):
        return None


def _get_cached_events():
    if _cached_events is None:
        return None

    return copy.deepcopy(_cached_events)


def get_live_events():

    global _cached_events
    global _cache_time
    global _blocked_until
    global _backoff

    if not API_KEY:
        logger.error("BETWATCH_API_KEY is missing")
        return None

    with _lock:

        now = time.monotonic()

        # Return fresh cached data
        if (
            _cached_events is not None
            and now - _cache_time < CACHE_TTL
        ):
            logger.debug("Using cached Betwatch events")
            return _get_cached_events()

        # Respect rate-limit cooldown
        if now < _blocked_until:
            remaining = int(_blocked_until - now)

            logger.warning(
                "Betwatch cooldown active: %d seconds remaining",
                remaining
            )

            return _get_cached_events()

        url = f"{BASE_URL}/football/live"

        headers = {
            "Authorization": f"Token {API_KEY}",
            "Accept": "application/json"
        }

        try:

            response = session.get(
                url,
                headers=headers,
                timeout=REQUEST_TIMEOUT
            )

            # Rate limit handling
            if response.status_code == 429:

                retry_after = _get_retry_after(response)

                wait_time = max(
                    _backoff,
                    retry_after or 0
                )

                wait_time = min(wait_time, MAX_BACKOFF)

                _blocked_until = now + wait_time

                logger.warning(
                    "Betwatch HTTP 429. "
                    "Waiting %d seconds before next request.",
                    wait_time
                )

                _backoff = min(
                    _backoff * 2,
                    MAX_BACKOFF
                )

                # Use last successful data if available
                return _get_cached_events()

            response.raise_for_status()

            events = _extract_events(response.json())

            # Save successful response
            _cached_events = copy.deepcopy(events)
            _cache_time = time.monotonic()

            # Reset backoff after success
            _backoff = INITIAL_BACKOFF
            _blocked_until = 0

            logger.info(
                "Betwatch returned %d live events",
                len(events)
            )

            return copy.deepcopy(events)

        except requests.RequestException:

            logger.exception("Betwatch request failed")

        except (ValueError, TypeError):

            logger.exception(
                "Betwatch returned invalid/unrecognized JSON"
            )

        # Fallback to previous successful response
        return _get_cached_events()


def get_event_country_code(event):

    value = (
        event.get("country_code")
        or event.get("countryCode")
        or event.get("country")
        or event.get("nexus_country_code")
    )

    if isinstance(value, dict):
        value = (
            value.get("code")
            or value.get("country_code")
        )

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

        print(
            event.get("match_id"),
            event.get("teams"),
            event.get("nexus_country_name")
        )
