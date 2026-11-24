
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
from scanner import analyze_events

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    force=True
)

# Απόκρυψη HTTP logs που ενδέχεται να περιέχουν tokens
logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger("NEXUS")

TOKEN = os.getenv("BOT_TOKEN")

COUNTRIES = ["CO", "PY", "IN", "GR", "EC", "MX"]


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🚀 Καλώς ήρθες στο NEXUS SCANNER!\n\n"
        "Το σύστημα είναι συνδεδεμένο με το Betwatch.\n"
        "Χρησιμοποίησε /scan για έλεγχο αγώνων."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📡 NEXUS SCANNER\n\n"
        "/start - Εκκίνηση\n"
        "/help - Βοήθεια\n"
        "/status - Κατάσταση\n"
        "/scan - Ανάλυση αγώνων Betwatch"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🟢 Telegram: Συνδεδεμένο\n"
        "🟢 Betwatch: Διαθέσιμο μέσω /scan\n"
        "🌍 Χώρες: CO, PY, IN, GR, EC, MX"
    )


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):

    logger.info("SCAN COMMAND RECEIVED")

    await update.effective_message.reply_text(
        "🔎 NEXUS SCANNER: Ξεκινάει η ανάλυση..."
    )

    try:
        events = await asyncio.to_thread(get_live_events)

        if events is None:
            await update.effective_message.reply_text(
                "🔴 Το Betwatch δεν επέστρεψε δεδομένα.\n"
                "Έλεγξε τα FadeHost logs."
            )
            return

        report = await asyncio.to_thread(
            analyze_events,
            events
        )

        # Το Telegram έχει όριο μήκους μηνύματος
        await update.effective_message.reply_text(
            report[:4000]
        )

        logger.info("SCAN COMPLETED")

    except Exception:
        logger.exception("SCAN FAILED")

        await update.effective_message.reply_text(
            "🔴 Παρουσιάστηκε σφάλμα στην ανάλυση.\n"
            "Έλεγξε τα FadeHost logs."
        )


async def post_init(application: Application):
    logger.info("NEXUS SCANNER STARTED")
    logger.info("Countries: %s", COUNTRIES)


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
