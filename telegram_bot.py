
import os
import logging
import requests

logger = logging.getLogger("NEXUS.TELEGRAM")

BOT_TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
)

CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def send_alert(match, country, risk_score, risk_level, details):

    if not BOT_TOKEN or not CHAT_ID:
        logger.error("TELEGRAM CREDENTIALS MISSING")
        return False

    levels = {
        "LOW": "🟢 ΑΔΥΝΑΜΟ",
        "MEDIUM": "🟡 ΜΕΤΡΙΟ",
        "HIGH": "🔴 ΔΥΝΑΤΟ",
        "CRITICAL": "🔴 ΠΟΛΥ ΔΥΝΑΤΟ",
    }

    level = levels.get(risk_level, "🟡 ΜΕΤΡΙΟ")

    message = (
        "🚨 NEXUS ALERT\n\n"
        f"{level} | {risk_score}/100\n\n"
        f"⚽ {match}\n"
        f"🌍 {country}\n\n"
        f"{details}\n\n"
        "━━━━━━━━━━━━━━\n"
        "NEXUS SCANNER"
    )

    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

    try:
        response = requests.post(
            url,
            json={
                "chat_id": CHAT_ID,
                "text": message
            },
            timeout=15
        )

        result = response.json()

        if response.status_code != 200 or not result.get("ok"):
            logger.error(
                "TELEGRAM ERROR: %s",
                result.get("description", response.text)
            )
            return False

        logger.info("ALERT SENT: %s", match)
        return True

    except requests.RequestException:
        logger.exception("TELEGRAM CONNECTION FAILED")
        return False

    except Exception:
        logger.exception("TELEGRAM ERROR")
        return False
