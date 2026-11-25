import asyncio
import logging
import os
from dotenv import load_dotenv

load_dotenv()
from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from betwatch import get_live_events, filter_supported_countries
from config import COUNTRIES, SCAN_INTERVAL, LOG_LEVEL, MIN_VOLUME, MIN_ODDS, MIN_MARKET_SHARE, ODDS_DROP_WARNING
from scanner import (analyze_events, get_history, get_stats, get_top_signals,
                     is_paused, set_paused)

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
                    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO), force=True)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger("NEXUS")
TOKEN = (os.getenv("BOT_TOKEN") or os.getenv("TELEGRAM_BOT_TOKEN") or
         os.getenv("TELEGRAM_TOKEN") or os.getenv("TOKEN"))
scan_lock = asyncio.Lock()
last_scan_status = {"ok": False, "message": "Δεν έχει εκτελεστεί ακόμη scan."}


async def perform_scan():
    async with scan_lock:
        events = await asyncio.to_thread(get_live_events)
        if events is None:
            last_scan_status.update(ok=False, message="Betwatch API error / no data")
            return None
        supported = filter_supported_countries(events)
        report = await asyncio.to_thread(analyze_events, supported)
        last_scan_status.update(ok=True, message=f"OK · {len(supported)} supported matches")
        return report


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "🚀 NEXUS SCANNER\n\n"
        "Παρακολούθηση market volume και odds movement.\n"
        "Χρησιμοποίησε /help για όλες τις εντολές."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "📡 NEXUS SCANNER COMMANDS\n\n"
        "/status — κατάσταση συστήματος\n"
        "/scan — χειροκίνητο scan\n"
        "/countries — χώρες παρακολούθησης\n"
        "/bigmoney — τελευταία money signals\n"
        "/steam — τελευταία απότομη πτώση αποδόσεων\n"
        "/suspicious — τελευταία ισχυρά signals\n"
        "/top — κορυφαία scores\n"
        "/history — πρόσφατο ιστορικό\n"
        "/stats — στατιστικά\n"
        "/settings — ενεργά thresholds\n"
        "/pause — παύση scanner\n"
        "/resume — συνέχιση scanner\n"
        "/help — αυτή η λίστα"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📡 NEXUS SYSTEM STATUS\n\n"
        f"Telegram: {'🟢 Configured' if TOKEN and os.getenv('TELEGRAM_CHAT_ID') else '🔴 Missing credentials'}\n"
        f"Betwatch key: {'🟢 Set' if os.getenv('BETWATCH_API_KEY') else '🔴 Missing'}\n"
        f"Last scan: {last_scan_status['message']}\n"
        f"Auto scan: every {SCAN_INTERVAL}s\n"
        f"Scanner: {'⏸️ PAUSED' if is_paused() else '🟢 RUNNING'}\n"
        f"Countries: {', '.join(COUNTRIES.keys())}"
    )
    await update.effective_message.reply_text(text)


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text("🔎 Ξεκίνησε χειροκίνητος έλεγχος...")
    try:
        report = await perform_scan()
        await update.effective_message.reply_text(report[:4000] if report else "🔴 Δεν λήφθηκαν δεδομένα από το Betwatch. Έλεγξε τα logs και το API key.")
    except Exception:
        logger.exception("Manual scan failed")
        await update.effective_message.reply_text("🔴 Σφάλμα κατά την ανάλυση. Έλεγξε τα logs.")


async def countries(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = [f"🌍 NEXUS COUNTRIES ({len(COUNTRIES)})", ""]
    lines.extend(f"{code} — {name}" for code, name in COUNTRIES.items())
    lines += ["", "Σημείωση: εμφανίζονται αγώνες μόνο όταν υπάρχουν στο live feed του Betwatch."]
    await update.effective_message.reply_text("\n".join(lines))


async def _send_report(update, text):
    await update.effective_message.reply_text(text[:4000])


async def bigmoney(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _send_report(update, get_history("BIG_MONEY", 8))


async def steam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _send_report(update, get_history("STEAM", 8))


async def suspicious(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Only HIGH/CRITICAL scores are shown; no claim that a match is fixed.
    from scanner import get_connection
    with get_connection() as con:
        rows = con.execute("SELECT * FROM signal_history WHERE risk_level IN ('HIGH','CRITICAL') ORDER BY id DESC LIMIT 8").fetchall()
    if not rows:
        text = "Δεν υπάρχουν ακόμη HIGH/CRITICAL ενδείξεις."
    else:
        text = "🚨 NEXUS HIGH-RISK INDICATORS\n\n" + "\n\n".join(
            f"{r['risk_score']}/100 · {r['risk_level']} · {r['country']}\n{r['match']}\n{r['signal_type']} — {r['selection']} @ {r['odd'] or 0:.2f}"
            for r in rows)
    await _send_report(update, text)


async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _send_report(update, get_top_signals())


async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _send_report(update, get_history(None, 10))


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(get_stats())


async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.effective_message.reply_text(
        "⚙️ NEXUS SETTINGS\n\n"
        f"Scan interval: {SCAN_INTERVAL}s\n"
        f"Minimum matched volume: {MIN_VOLUME:,.0f}\n"
        f"Minimum odds: {MIN_ODDS:.2f}\n"
        f"Minimum market share: {MIN_MARKET_SHARE * 100:.0f}%\n"
        f"Steam warning: {ODDS_DROP_WARNING:.1f}% per scan\n"
        "Alert levels: HIGH / CRITICAL"
    )


async def pause(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_paused(True)
    await update.effective_message.reply_text("⏸️ Ο scanner μπήκε σε παύση. Χρησιμοποίησε /resume για επανεκκίνηση.")


async def resume(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_paused(False)
    await update.effective_message.reply_text("🟢 Ο scanner συνεχίζει κανονικά.")


async def auto_scan_loop(application: Application):
    logger.info("Automatic scan loop started (%ss)", SCAN_INTERVAL)
    while True:
        try:
            if not is_paused():
                await perform_scan()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Automatic scan failed")
        await asyncio.sleep(SCAN_INTERVAL)


async def post_init(application: Application):
    application.bot_data["auto_scan_task"] = application.create_task(auto_scan_loop(application), name="nexus-auto-scanner")


async def post_shutdown(application: Application):
    task = application.bot_data.get("auto_scan_task")
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing. Add it to environment variables / GitHub Secrets.")
    app = Application.builder().token(TOKEN).post_init(post_init).post_shutdown(post_shutdown).build()
    handlers = {
        "start": start, "help": help_command, "status": status, "scan": scan,
        "countries": countries, "bigmoney": bigmoney, "steam": steam,
        "suspicious": suspicious, "top": top, "history": history,
        "stats": stats, "settings": settings, "pause": pause, "resume": resume,
    }
    for command, callback in handlers.items():
        app.add_handler(CommandHandler(command, callback))
    logger.info("Starting NEXUS SCANNER")
    app.run_polling()


if __name__ == "__main__":
    main()
