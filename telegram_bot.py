
import logging
import os
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("NEXUS.TELEGRAM")


def send_alert(match, country, risk_score, risk_level, details):
    token = (
        os.getenv("BOT_TOKEN")
        or os.getenv("TELEGRAM_BOT_TOKEN")
        or os.getenv("TELEGRAM_TOKEN")
        or os.getenv("TOKEN")
    )
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        logger.error("Telegram credentials are missing")
        return False

    details = str(details or "")

    def get_value(label):
        for line in details.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                if key.strip().lower() == label.lower():
                    return value.strip()
        return ""

    league = get_value("League") or str(country or "Unknown")
    score = get_value("Score") or "N/A"
    market = get_value("Market") or details.strip() or "N/A"

    message = (
        "New Match Detected!\n\n"
        f"League: {league}\n"
        f"Match: {match}\n"
        f"Score: {score}\n"
        f"Market: {market}"
    )

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    try:
        response = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "text": message
            },
            timeout=15
        )

        result = response.json()

        if response.status_code != 200 or not result.get("ok"):
            logger.error(
                "Telegram send failed: %s",
                result.get("description", response.text[:300])
            )
            return False

        return True

    except (requests.RequestException, ValueError):
        logger.exception("Telegram alert request failed")
        return False
