 
import os
import logging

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
    level=logging.INFO
)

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
    await update.message.reply_text(
        "🚀 Καλώς ήρθες στο NEXUS SCANNER!\n\n"
        "Το Telegram bot είναι ενεργό.\n"
        "Χρησιμοποίησε /help για τις εντολές."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📡 NEXUS SCANNER\n\n"
        "/start - Εκκίνηση\n"
        "/status - Κατάσταση συστήματος\n"
        "/scan - Δοκιμή σύνδεσης Betwatch\n"
        "/help - Βοήθεια"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🟢 Telegram: Συνδεδεμένο\n"
        "🌍 Χώρες: CO, PY, IN, GR, EC, MX\n"
        "📡 Betwatch: Έλεγχος μέσω /scan"
    )


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🔎 NEXUS: Ελέγχω τη σύνδεση με το Betwatch..."
    )

    try:
        events = get_live_events()

        if events is None:
            await update.message.reply_text(
                "🔴 Δεν πήρα δεδομένα από το Betwatch.\n"
                "Έλεγξε τα Logs του FadeHost."
            )
            return

        if isinstance(events, list):
            count = len(events)
        elif isinstance(events, dict):
            count = len(events.get("data", [])) if isinstance(
                events.get("data"), list
            ) else 1
        else:
            count = 0

        await update.message.reply_text(
            "🟢 BETWATCH API: Απάντησε!\n\n"
            f"📊 Αριθμός εγγραφών: {count}\n"
            "⚠️ Χρειάζεται ακόμη έλεγχος των πεδίων και των χωρών."
        )

        logger.info("Betwatch response received: %s", type(events).__name__)

    except Exception:
        logger.exception("Betwatch scan error")
        await update.message.reply_text(
            "🔴 Παρουσιάστηκε σφάλμα κατά τον έλεγχο.\n"
            "Δες τα Logs του FadeHost."
        )


async def post_init(application: Application):
    logger.info("NEXUS SCANNER started successfully")
    logger.info("Monitoring countries: %s", list(COUNTRIES.keys()))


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
