
import os
import logging
import requests

logger = logging.getLogger("NEXUS.TELEGRAM")

BOT_TOKEN = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def send_alert(match, country, risk_score, risk_level, details):

    if not BOT_TOKEN:
        logger.error("TELEGRAM BOT TOKEN MISSING")
        return False

    if not CHAT_ID:
        logger.error("TELEGRAM CHAT ID MISSING")
        return False

    message = (
        "🚨 NEXUS SCANNER ALERT\n\n"
        f"⚽ Match: {match}\n"
        f"🌍 Country: {country}\n\n"
        f"📊 Risk Score: {risk_score}/100\n"
        f"⚠️ Level: {risk_level}\n\n"
        f"🔎 Analysis:\n{details}\n\n"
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

        response.raise_for_status()

        result = response.json()

        if result.get("ok"):
            logger.info("TELEGRAM ALERT SENT")
            return True

        logger.error("TELEGRAM API REJECTED ALERT")
        return False

    except requests.RequestException:
        logger.exception("TELEGRAM ALERT FAILED")
        return False
