
import os
import requests

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


def send_alert(match, country, risk_score, risk_level, details):
    if not BOT_TOKEN or not CHAT_ID:
        print("NEXUS: Missing Telegram credentials")
        return False

    message = f"""
🚨 NEXUS SCANNER ALERT

⚽ Match: {match}
🌍 Country: {country}

📊 Risk Score: {risk_score}/100
⚠️ Level: {risk_level}

🔎 Analysis:
{details}

━━━━━━━━━━━━━━
NEXUS SCANNER
"""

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
        return response.json().get("ok", False)

    except requests.RequestException as error:
        print("Telegram error:", error)
        return False
