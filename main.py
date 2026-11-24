
import os
import logging
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)

load_dotenv()
logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("BOT_TOKEN")


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🚀 Καλώς ήρθες στο NEXUS SCANNER!\n\n"
        "Το σύστημα ξεκίνησε.\n"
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
        "🟢 Telegram: Συνδεδεμένο\n"
        "🌍 Χώρες: CO, PY, IN, GR, EC, MX\n"
        "📡 Scanner: Αναμονή σύνδεσης API"
    )


def main():
    if not TOKEN:
        raise ValueError("Δεν βρέθηκε το BOT_TOKEN στο .env")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("status", status))

    print("NEXUS SCANNER started!")
    app.run_polling()


if __name__ == "__main__":
    main()
