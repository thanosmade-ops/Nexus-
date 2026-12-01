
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

CACHE_TTL = 45
MAX_BACKOFF = 300
INITIAL_BACKOFF = 30
EVENT_REQUEST_GAP = 10

_cached_events = None
_cache_time = 0
_blocked_until = 0
_backoff = INITIAL_BACKOFF

_event_cache = {}
_last_event_request = 0

_lock = threading.Lock()
_event_lock = threading.Lock()
session = requests.Session()


def _extract_events(data):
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


def _unwrap_event(data):
    if isinstance(data, dict):
        for key in ("event", "match", "data", "result"):
            value = data.get(key)
            if isinstance(value, dict):
                return value
    return data


def _get_retry_after(response):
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
        return max(
            0,
            int((retry_date - datetime.now(timezone.utc)).total_seconds())
        )
    except (ValueError, TypeError, OverflowError):
        return None


def _get_cached_events():
    if _cached_events is None:
        return None
    return copy.deepcopy(_cached_events)


def _request_json(url):
    headers = {
        "Authorization": f"Token {API_KEY}",
        "Accept": "application/json"
    }
    response = session.get(
        url, headers=headers, timeout=REQUEST_TIMEOUT
    )
    response.raise_for_status()
    return response.json()


def get_live_events():
    global _cached_events, _cache_time
    global _blocked_until, _backoff

    if not API_KEY:
        logger.error("BETWATCH_API_KEY is missing")
        return None

    with _lock:
        now = time.monotonic()

        if (
            _cached_events is not None
            and now - _cache_time < CACHE_TTL
        ):
            return _get_cached_events()

        if now < _blocked_until:
            logger.warning(
                "Betwatch cooldown: %d seconds",
                int(_blocked_until - now)
            )
            return _get_cached_events()

        try:
            response = session.get(
                f"{BASE_URL}/football/live",
                headers={
                    "Authorization": f"Token {API_KEY}",
                    "Accept": "application/json"
                },
                timeout=REQUEST_TIMEOUT
            )

            if response.status_code == 429:
                wait = min(
                    max(_backoff, _get_retry_after(response) or 0),
                    MAX_BACKOFF
                )
                _blocked_until = now + wait
                _backoff = min(_backoff * 2, MAX_BACKOFF)
                logger.warning("Betwatch HTTP 429; waiting %s seconds", wait)
                return _get_cached_events()

            response.raise_for_status()
            events = _extract_events(response.json())

            _cached_events = copy.deepcopy(events)
            _cache_time = time.monotonic()
            _backoff = INITIAL_BACKOFF
            _blocked_until = 0

            logger.info("Betwatch returned %d live events", len(events))
            return copy.deepcopy(events)

        except (requests.RequestException, ValueError, TypeError):
            logger.exception("Betwatch live request failed")
            return _get_cached_events()


def get_event_details(match_id):
    """Fetch one event, respecting Betwatch's 10-second endpoint limit."""
    global _last_event_request

    if not API_KEY or not match_id:
        return None

    match_id = str(match_id)
    now = time.monotonic()

    cached = _event_cache.get(match_id)
    if cached and now - cached[0] < 30:
        return copy.deepcopy(cached[1])

    with _event_lock:
        now = time.monotonic()
        cached = _event_cache.get(match_id)

        if cached and now - cached[0] < 30:
            return copy.deepcopy(cached[1])

        wait = EVENT_REQUEST_GAP - (now - _last_event_request)
        if wait > 0:
            time.sleep(wait)

        try:
            data = _request_json(
                f"{BASE_URL}/football/event/{match_id}"
            )
            event = _unwrap_event(data)

            if not isinstance(event, dict):
                return None

            _last_event_request = time.monotonic()
            _event_cache[match_id] = (
                time.monotonic(),
                copy.deepcopy(event)
            )
            return event

        except requests.HTTPError as exc:
            _last_event_request = time.monotonic()
            logger.warning(
                "Betwatch event lookup failed for %s: %s",
                match_id, exc
            )
            return None

        except (requests.RequestException, ValueError, TypeError):
            _last_event_request = time.monotonic()
            logger.exception("Betwatch event lookup failed: %s", match_id)
            return None


def get_event_score(event):
    if not isinstance(event, dict):
        return "N/A"

    def parse(value):
        if isinstance(value, dict):
            home = next(
                (value[k] for k in (
                    "home", "home_score", "homeScore", "v1"
                ) if value.get(k) is not None),
                None
            )
            away = next(
                (value[k] for k in (
                    "away", "away_score", "awayScore", "v2"
                ) if value.get(k) is not None),
                None
            )
            if home is not None and away is not None:
                return f"{home}-{away}"

            for key in ("current", "score", "display", "value"):
                if value.get(key) is not None:
                    result = parse(value[key])
                    if result != "N/A":
                        return result

        if isinstance(value, (list, tuple)) and len(value) >= 2:
            return f"{value[0]}-{value[1]}"

        if isinstance(value, str) and value.strip():
            return value.strip()

        return "N/A"

    for key in (
        "score", "scores", "current_score", "currentScore",
        "live_score", "liveScore", "result"
    ):
        result = parse(event.get(key))
        if result != "N/A":
            return result

    for home_key, away_key in (
        ("home_score", "away_score"),
        ("homeScore", "awayScore"),
        ("score_home", "score_away")
    ):
        home = event.get(home_key)
        away = event.get(away_key)
        if home is not None and away is not None:
            return f"{home}-{away}"

    return "N/A"


def is_event_finished(event):
    """Only return True when the provider explicitly marks the event finished."""
    if not isinstance(event, dict):
        return False

    for key in ("is_finished", "finished", "completed", "isCompleted"):
        if event.get(key) is True:
            return True

    for key in ("status", "state", "match_status", "matchStatus"):
        value = event.get(key)

        if isinstance(value, dict):
            value = (
                value.get("type")
                or value.get("name")
                or value.get("description")
                or value.get("status")
            )

        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {
                "finished", "full time", "ft", "ended",
                "completed", "complete", "final", "after penalties"
            }:
                return True

    return False


def get_country_code(event):
    value = (
        event.get("country_code")
        or event.get("countryCode")
        or event.get("country")
        or event.get("nexus_country_code")
    )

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

        code = get_country_code(event)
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
            event.get("match_id") or event.get("id"),
            event.get("teams"),
            get_event_score(event),
            event.get("nexus_country_name")
        )
