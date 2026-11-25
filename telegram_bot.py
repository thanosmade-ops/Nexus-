import logging
import os
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("NEXUS.TELEGRAM")


def send_alert(match, country, risk_score, risk_level, details):
    token = os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or os.getenv("TELEGRAM_TOKEN") or os.getenv("TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        logger.error("Telegram credentials are missing")
        return False

    score_text = f"{risk_score}/100" if risk_score is not None else "—"
    message = (
        "⚽ NEXUS MARKET ALERT\n\n"
        f"🌍 {country}\n"
        f"🏟️ {match}\n"
        f"🧠 Signal score: {score_text} ({risk_level})\n"
        f"{details}\n\n"
        "NEXUS SCANNER · market activity indicator, not proof of match-fixing"
    )
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        response = requests.post(url, json={"chat_id": chat_id, "text": message}, timeout=15)
        result = response.json()
        if response.status_code != 200 or not result.get("ok"):
            logger.error("Telegram send failed: %s", result.get("description", response.text[:300]))
            return False
        return True
    except (requests.RequestException, ValueError):
        logger.exception("Telegram alert request failed")
        return False
