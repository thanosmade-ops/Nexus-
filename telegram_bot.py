
import logging
import os
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("NEXUS.TELEGRAM")


def _credentials():
    token = (
        os.getenv("BOT_TOKEN")
        or os.getenv("TELEGRAM_BOT_TOKEN")
        or os.getenv("TELEGRAM_TOKEN")
        or os.getenv("TOKEN")
    )
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    return token, chat_id


def send_alert(match, country, risk_score, risk_level, details):
    token, chat_id = _credentials()

    if not token or not chat_id:
        logger.error("Telegram credentials are missing")
        return None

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
    market = get_value("Market") or "N/A"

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
            json={"chat_id": chat_id, "text": message},
            timeout=15
        )
        result = response.json()

        if response.status_code != 200 or not result.get("ok"):
            logger.error(
                "Telegram send failed: %s",
                result.get("description", response.text[:300])
            )
            return None

        sent = result["result"]

        return {
            "chat_id": str(sent["chat"]["id"]),
            "message_id": int(sent["message_id"]),
            "text": message
        }

    except (requests.RequestException, ValueError, KeyError):
        logger.exception("Telegram alert request failed")
        return None


def edit_alert_result(chat_id, message_id, original_text, status):
    token, configured_chat_id = _credentials()

    if not token:
        logger.error("Telegram bot token is missing")
        return False

    chat_id = chat_id or configured_chat_id

    labels = {
        "WON": "\n\n🟢 ✅ WON",
        "LOST": "\n\n🔴 ❌ LOST",
        "VOID": "\n\n⚪ VOID"
    }

    status = str(status).upper()

    if status not in labels or not chat_id or not message_id:
        logger.error("Invalid Telegram settlement arguments")
        return False

    text = str(original_text or "") + labels[status]

    url = f"https://api.telegram.org/bot{token}/editMessageText"

    try:
        response = requests.post(
            url,
            json={
                "chat_id": chat_id,
                "message_id": int(message_id),
                "text": text
            },
            timeout=15
        )

        result = response.json()

        if response.status_code != 200 or not result.get("ok"):
            description = result.get("description", "")

            if "message is not modified" in description.lower():
                return True

            logger.error("Telegram edit failed: %s", description)
            return False

        logger.info("Alert %s settled as %s", message_id, status)
        return True

    except (requests.RequestException, ValueError):
        logger.exception("Telegram edit request failed")
        return False
