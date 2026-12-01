
import logging
import os
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("NEXUS.TELEGRAM")


def credentials():
    token = (
        os.getenv("BOT_TOKEN")
        or os.getenv("TELEGRAM_BOT_TOKEN")
        or os.getenv("TELEGRAM_TOKEN")
        or os.getenv("TOKEN")
    )
    return token, os.getenv("TELEGRAM_CHAT_ID")


def send_alert(match, country, risk_score, risk_level, details):
    token, chat_id = credentials()
    if not token or not chat_id:
        logger.error("Telegram credentials are missing")
        return None

    details = str(details or "")

    def value(label, default="N/A"):
        for line in details.splitlines():
            if ":" in line:
                key, val = line.split(":", 1)
                if key.strip().lower() == label.lower():
                    return val.strip() or default
        return default

    message = (
        "New Match Detected!\n\n"
        f"League: {value('League', str(country or 'Unknown'))}\n"
        f"Match: {match}\n"
        f"Score: {value('Score')}\n"
        f"Market: {value('Market')}"
    )

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/sendMessage",
            json={"chat_id": chat_id, "text": message},
            timeout=15
        )
        data = response.json()

        if not response.ok or not data.get("ok"):
            logger.error("Telegram send failed: %s", data)
            return None

        sent = data["result"]
        return {
            "chat_id": str(sent["chat"]["id"]),
            "message_id": int(sent["message_id"]),
            "text": message
        }

    except (requests.RequestException, ValueError, KeyError):
        logger.exception("Telegram send failed")
        return None


def edit_alert_result(chat_id, message_id, original_text, status):
    token, configured_chat = credentials()
    chat_id = chat_id or configured_chat

    labels = {
        "WON": "\n\n🟢 ✅ WON",
        "LOST": "\n\n🔴 ❌ LOST",
        "VOID": "\n\n⚪ VOID"
    }

    status = str(status).upper()
    if not token or not chat_id or not message_id or status not in labels:
        logger.error("Invalid Telegram edit arguments")
        return False

    text = str(original_text or "") + labels[status]

    try:
        response = requests.post(
            f"https://api.telegram.org/bot{token}/editMessageText",
            json={
                "chat_id": chat_id,
                "message_id": int(message_id),
                "text": text
            },
            timeout=15
        )
        data = response.json()

        if not response.ok or not data.get("ok"):
            description = str(data.get("description", ""))
            if "message is not modified" in description.lower():
                return True
            logger.error("Telegram edit failed: %s", description)
            return False

        return True

    except (requests.RequestException, ValueError):
        logger.exception("Telegram edit failed")
        return False
