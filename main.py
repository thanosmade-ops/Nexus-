
import os
import logging
import asyncio

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

from betwatch import get_live_events

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    force=True
)

# Απόκρυψη URL που μπορεί να περιέχει το Telegram Bot Token
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger("NEXUS")

TOKEN = os.getenv("BOT_TOKEN")

COUNTRIES = {
    "CO": "Colombia",
    "PY": "Paraguay",
    "IN": "India",
    "GR": "Greece",
    "EC": "Ecuador",
    "MX": "Mexico",
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🚀 Καλώς ήρθες στο NEXUS SCANNER!\n"
        "Το Telegram bot είναι ενεργό.\n"
        "Χρησιμοποίησε /help."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📡 NEXUS SCANNER\n\n"
        "/start - Εκκίνηση\n"
        "/status - Κατάσταση\n"
        "/scan - Έλεγχος Betwatch\n"
        "/help - Βοήθεια"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🟢 Telegram: Συνδεδεμένο\n"
        "🌍 Χώρες: CO, PY, IN, GR, EC, MX\n"
        "📡 Betwatch: Μέσω /scan"
    )


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    logger.info("SCAN COMMAND RECEIVED")

    await update.effective_message.reply_text(
        "🔎 Ξεκίνησε ο έλεγχος Betwatch..."
    )

    try:
        logger.info("Calling Betwatch API")

        events = await asyncio.to_thread(get_live_events)

        logger.info(
            "Betwatch returned: %s",
            type(events).__name__
        )

        if events is None:
            await update.effective_message.reply_text(
                "🔴 Το Betwatch δεν επέστρεψε δεδομένα.\n"
                "Έλεγξε τα logs για το ακριβές σφάλμα."
            )
            return

        if isinstance(events, list):
            count = len(events)
        elif isinstance(events, dict):
            data = events.get("data")
            count = len(data) if isinstance(data, list) else 1
        else:
            count = 0

        await update.effective_message.reply_text(
            "🟢 Το Betwatch απάντησε!\n\n"
            f"📊 Εγγραφές: {count}"
        )

    except Exception:
        logger.exception("SCAN FAILED")

        await update.effective_message.reply_text(
            "🔴 Σφάλμα στον έλεγχο. Δες τα FadeHost logs."
        )


async def post_init(application: Application):
    logger.info("NEXUS SCANNER STARTED")
    logger.info("Countries: %s", list(COUNTRIES.keys()))


def main():
    if not TOKEN:
        raise ValueError("BOT_TOKEN is missing")

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .build()
    )

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("scan", scan))

    logger.info("Starting NEXUS SCANNER...")
    app.run_polling()


if __name__ == "__main__":
    main()
