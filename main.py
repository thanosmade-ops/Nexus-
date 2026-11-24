
import os
import logging

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

TOKEN = os.getenv("BOT_TOKEN")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🚀 Καλώς ήρθες στο NEXUS SCANNER!\n\n"
        "Το σύστημα είναι ενεργό.\n"
        "Χρησιμοποίησε /help για τις εντολές."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📡 NEXUS SCANNER\n\n"
        "/start - Εκκίνηση\n"
        "/status - Κατάσταση συστήματος\n"
        "/help - Βοήθεια"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🟢 NEXUS TELEGRAM: ONLINE\n"
        "📡 Scanner: Αναμονή σύνδεσης\n"
        "🌍 Χώρες: CO, PY, IN, GR, EC, MX\n"
        "⏱ Έλεγχος: 60 δευτερόλεπτα (στόχος)"
    )


def main():
    if not TOKEN:
        raise ValueError("Δεν έχει οριστεί το BOT_TOKEN")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status))

    logging.info("NEXUS SCANNER STARTED")

    app.run_polling()


if __name__ == "__main__":
    main()
