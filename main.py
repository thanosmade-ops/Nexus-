
import os
import logging
import asyncio

from dotenv import load_dotenv

load_dotenv()

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
)

from betwatch import get_live_events
from scanner import analyze_events

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    force=True
)

logging.getLogger("httpx").setLevel(logging.WARNING)

logger = logging.getLogger("NEXUS")

TOKEN = (
    os.getenv("BOT_TOKEN")
    or os.getenv("TELEGRAM_BOT_TOKEN")
    or os.getenv("TELEGRAM_TOKEN")
    or os.getenv("TOKEN")
)

SCAN_INTERVAL = 60
scan_lock = asyncio.Lock()


async def perform_scan():
    async with scan_lock:
        logger.info("NEXUS SCAN STARTED")

        events = await asyncio.to_thread(get_live_events)

        if events is None:
            logger.error("BETWATCH RETURNED NO DATA")
            return None

        report = await asyncio.to_thread(
            analyze_events,
            events
        )

        logger.info("NEXUS SCAN COMPLETED")
        return report


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🚀 Καλώς ήρθες στο NEXUS SCANNER!\n\n"
        "🟢 Αυτόματη παρακολούθηση ενεργή.\n"
        "⏱ Έλεγχος κάθε 60 δευτερόλεπτα.\n\n"
        "Χρησιμοποίησε /scan για χειροκίνητο έλεγχο."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📡 NEXUS SCANNER\n\n"
        "/start - Εκκίνηση\n"
        "/help - Βοήθεια\n"
        "/status - Κατάσταση\n"
        "/scan - Χειροκίνητη ανάλυση"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🟢 Telegram: Συνδεδεμένο\n"
        "🟢 Αυτόματο scan: Κάθε 60 δευτερόλεπτα\n"
        "🟢 Betwatch: Ενεργό μέσω scanner\n"
        "🌍 Χώρες: CO, PY, IN, GR, EC, MX"
    )


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🔎 Ξεκίνησε χειροκίνητος έλεγχος..."
    )

    try:
        report = await perform_scan()

        if report is None:
            await update.effective_message.reply_text(
                "🔴 Το Betwatch δεν επέστρεψε δεδομένα. "
                "Έλεγξε τα FadeHost logs."
            )
            return

        await update.effective_message.reply_text(report[:4000])

    except Exception:
        logger.exception("MANUAL SCAN FAILED")
        await update.effective_message.reply_text(
            "🔴 Σφάλμα κατά την ανάλυση. Έλεγξε τα logs."
        )


async def auto_scan_loop(application: Application):
    logger.info("AUTOMATIC SCANNER STARTED: every %s seconds", SCAN_INTERVAL)

    while True:
        try:
            await perform_scan()

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception("AUTOMATIC SCAN FAILED")

        await asyncio.sleep(SCAN_INTERVAL)


async def post_init(application: Application):
    logger.info("NEXUS SCANNER STARTED")
    logger.info("Automatic scan interval: %s seconds", SCAN_INTERVAL)

    application.bot_data["auto_scan_task"] = application.create_task(
        auto_scan_loop(application),
        name="nexus-auto-scanner"
    )


async def post_shutdown(application: Application):
    task = application.bot_data.get("auto_scan_task")

    if task:
        task.cancel()

        try:
            await task
        except asyncio.CancelledError:
            pass

    logger.info("NEXUS SCANNER STOPPED")


def main():
    if not TOKEN:
        raise ValueError(
            "Bot token missing. Set BOT_TOKEN or TELEGRAM_BOT_TOKEN."
        )

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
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

