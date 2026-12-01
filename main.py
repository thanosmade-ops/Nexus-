
import asyncio
import logging
import os
from collections import Counter

from dotenv import load_dotenv
load_dotenv()

from telegram import Update
from telegram.ext import Application, CommandHandler, ContextTypes

from betwatch import get_live_events, filter_supported_countries
from config import (
    COUNTRIES, SCAN_INTERVAL, SETTLEMENT_INTERVAL, LOG_LEVEL,
    MIN_VOLUME, MIN_ODDS, MIN_MARKET_SHARE, ODDS_DROP_WARNING
)
from scanner import (
    analyze_events, get_history, get_stats, get_top_signals,
    is_paused, set_paused, get_connection, settle_pending_alerts
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=getattr(logging, LOG_LEVEL.upper(), logging.INFO),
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

scan_lock = asyncio.Lock()

last_scan_status = {
    "ok": False,
    "message": "Δεν έχει εκτελεστεί ακόμη scan."
}


async def perform_scan():
    async with scan_lock:
        events = await asyncio.to_thread(get_live_events)

        if events is None:
            last_scan_status.update(
                ok=False,
                message="Betwatch API error / no data"
            )
            return None

        supported = filter_supported_countries(events)

        report = await asyncio.to_thread(
            analyze_events, supported
        )

        last_scan_status.update(
            ok=True,
            message=f"OK · {len(supported)} supported matches"
        )

        return report


async def reply(update, text):
    await update.effective_message.reply_text(str(text)[:4000])


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(
        update,
        "🚀 NEXUS SCANNER\n\n"
        "Market Intelligence System\n"
        "9 χώρες · Automatic scanning · Odds movement\n\n"
        "Χρησιμοποίησε /help για όλες τις εντολές."
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(
        update,
        "🚀 NEXUS SCANNER COMMAND CENTER\n\n"
        "📡 SYSTEM\n"
        "/status — κατάσταση συστήματος\n"
        "/scan — χειροκίνητο scan\n"
        "/countries — χώρες\n"
        "/leagues — διαθέσιμα πρωταθλήματα live\n\n"
        "💰 MARKET INTELLIGENCE\n"
        "/bigmoney — money signals\n"
        "/volume — καταγεγραμμένος όγκος\n"
        "/steam — απότομες πτώσεις αποδόσεων\n"
        "/asian — Asian Handicap signals\n"
        "/suspicious — υψηλά risk signals\n"
        "/intel — συνολική ανάλυση\n"
        "/top — κορυφαία signals\n\n"
        "📊 REPORTS\n"
        "/history — ιστορικό\n"
        "/stats — στατιστικά\n"
        "/settings — ενεργά thresholds\n\n"
        "⚙️ CONTROL\n"
        "/pause — παύση scanner\n"
        "/resume — συνέχιση scanner\n"
        "/help — εντολές"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "📡 NEXUS SYSTEM STATUS\n\n"
        f"Telegram: {'🟢 Configured' if TOKEN and os.getenv('TELEGRAM_CHAT_ID') else '🔴 Missing credentials'}\n"
        f"Betwatch key: {'🟢 Set' if os.getenv('BETWATCH_API_KEY') else '🔴 Missing'}\n"
        f"Last scan: {last_scan_status['message']}\n"
        f"Auto scan: every {SCAN_INTERVAL}s\n"
        f"Settlement check: every {SETTLEMENT_INTERVAL}s\n"
        f"Scanner: {'⏸️ PAUSED' if is_paused() else '🟢 RUNNING'}\n"
        f"Countries: {', '.join(COUNTRIES.keys())}"
    )
    await reply(update, text)


async def scan(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, "🔎 Ξεκίνησε χειροκίνητος έλεγχος...")

    try:
        report = await perform_scan()
        await reply(
            update,
            report if report else
            "🔴 Δεν λήφθηκαν δεδομένα από το Betwatch."
        )
    except Exception:
        logger.exception("Manual scan failed")
        await reply(update, "🔴 Σφάλμα κατά την ανάλυση. Έλεγξε τα logs.")


async def countries(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lines = [f"🌍 NEXUS COUNTRIES ({len(COUNTRIES)})", ""]
    lines.extend(
        f"{code} — {name}"
        for code, name in COUNTRIES.items()
    )
    lines += [
        "",
        "Οι αγώνες εμφανίζονται εφόσον υπάρχουν στο live feed."
    ]
    await reply(update, "\n".join(lines))


def get_league(event):
    keys = (
        "league", "competition", "tournament",
        "league_name", "competition_name", "tournament_name"
    )

    for key in keys:
        value = event.get(key)

        if isinstance(value, dict):
            value = value.get("name") or value.get("title")

        if isinstance(value, str) and value.strip():
            return value.strip()

    return None


async def leagues(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, "🏆 Αναζήτηση διαθέσιμων πρωταθλημάτων...")

    try:
        events = await asyncio.to_thread(get_live_events)

        if events is None:
            await reply(update, "🔴 Δεν υπάρχουν δεδομένα από το Betwatch.")
            return

        supported = filter_supported_countries(events)
        counts = Counter()

        for event in supported:
            league = get_league(event)
            country = event.get("nexus_country_code", "?")
            if league:
                counts[f"{country} · {league}"] += 1

        if not counts:
            await reply(
                update,
                "Δεν βρέθηκαν ονόματα πρωταθλημάτων στα διαθέσιμα live δεδομένα."
            )
            return

        lines = ["🏆 NEXUS LIVE LEAGUES", ""]
        for name, count in counts.most_common(30):
            lines.append(f"🌍 {name}\n⚽ Live matches: {count}")

        await reply(update, "\n\n".join(lines))

    except Exception:
        logger.exception("League lookup failed")
        await reply(update, "🔴 Αποτυχία αναζήτησης πρωταθλημάτων.")


async def bigmoney(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, "💰 NEXUS BIG MONEY\n\n" + get_history("BIG_MONEY", 8))


async def steam(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, "📉 NEXUS STEAM MOVES\n\n" + get_history("STEAM", 8))


async def suspicious(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_connection() as con:
        rows = con.execute(
            """
            SELECT * FROM signal_history
            WHERE risk_level IN ('HIGH','CRITICAL')
            ORDER BY id DESC LIMIT 10
            """
        ).fetchall()

    if not rows:
        await reply(update, "Δεν υπάρχουν ακόμη HIGH/CRITICAL ενδείξεις.")
        return

    lines = ["🚨 NEXUS HIGH-RISK INDICATORS", ""]
    for row in rows:
        lines.append(
            f"🚨 {row['risk_score']}/100 · {row['risk_level']}\n"
            f"🌍 {row['country']}\n"
            f"🏟️ {row['match']}\n"
            f"🎯 {row['selection']} @ {row['odd'] or 0:.2f}\n"
            f"📊 {row['market']}"
        )

    await reply(update, "\n\n".join(lines))


async def asian(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_connection() as con:
        rows = con.execute(
            """
            SELECT * FROM signal_history
            WHERE LOWER(market) LIKE '%asian%'
               OR LOWER(market) LIKE '%handicap%'
            ORDER BY id DESC LIMIT 10
            """
        ).fetchall()

    if not rows:
        await reply(
            update,
            "⚽ NEXUS ASIAN HANDICAP\n\n"
            "Δεν έχουν καταγραφεί ακόμη Asian Handicap signals."
        )
        return

    lines = ["⚽ NEXUS ASIAN HANDICAP", ""]
    for row in rows:
        lines.append(
            f"🌍 {row['country']}\n"
            f"🏟️ {row['match']}\n"
            f"📊 {row['market']}\n"
            f"🎯 {row['selection']} @ {row['odd'] or 0:.2f}\n"
            f"🧠 Score: {row['risk_score']}/100"
        )

    await reply(update, "\n\n".join(lines))


async def volume(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_connection() as con:
        total = con.execute(
            "SELECT COUNT(*), COALESCE(SUM(volume),0) FROM signal_history"
        ).fetchone()

        countries_rows = con.execute(
            """
            SELECT country, COUNT(*), COALESCE(SUM(volume),0)
            FROM signal_history
            GROUP BY country ORDER BY SUM(volume) DESC
            """
        ).fetchall()

    lines = [
        "💰 NEXUS VOLUME REPORT",
        "",
        f"📊 Recorded signals: {total[0]}",
        f"💵 Recorded signal volume: {total[1]:,.2f}",
        "",
        "🌍 BY COUNTRY"
    ]

    for row in countries_rows:
        lines.append(f"{row[0]} · {row[1]} signals · {row[2]:,.2f}")

    lines += [
        "",
        "Note: αφορά τον όγκο των καταγεγραμμένων signals, "
        "όχι το συνολικό turnover όλων των αγορών."
    ]
    await reply(update, "\n".join(lines))


async def intel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with get_connection() as con:
        total = con.execute(
            "SELECT COUNT(*) FROM signal_history"
        ).fetchone()[0]

        high = con.execute(
            """
            SELECT COUNT(*) FROM signal_history
            WHERE risk_level IN ('HIGH','CRITICAL')
            """
        ).fetchone()[0]

        rows = con.execute(
            """
            SELECT * FROM signal_history
            ORDER BY risk_score DESC, id DESC LIMIT 5
            """
        ).fetchall()

    lines = [
        "🧠 NEXUS MARKET INTELLIGENCE",
        "",
        f"📊 Total recorded signals: {total}",
        f"🚨 High-risk indicators: {high}",
        "",
        "🏆 TOP MARKET MOVEMENTS"
    ]

    if not rows:
        lines.append("Δεν υπάρχουν ακόμη δεδομένα.")
    else:
        for row in rows:
            lines.append(
                f"\n{row['risk_score']}/100 · {row['risk_level']}\n"
                f"🌍 {row['country']} · {row['match']}\n"
                f"🎯 {row['selection']} @ {row['odd'] or 0:.2f}\n"
                f"📊 {row['market']}"
            )

    lines += [
        "",
        "Οι βαθμολογίες είναι ενδείξεις βάσει κανόνων, "
        "όχι απόδειξη χειραγώγησης."
    ]
    await reply(update, "\n".join(lines))


async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, get_top_signals())


async def history(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, "📚 NEXUS HISTORY\n\n" + get_history(None, 10))


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(update, get_stats())


async def settings(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await reply(
        update,
        "⚙️ NEXUS SETTINGS\n\n"
        f"Scan interval: {SCAN_INTERVAL}s\n"
        f"Minimum matched volume: {MIN_VOLUME:,.0f}\n"
        f"Minimum odds: {MIN_ODDS:.2f}\n"
        f"Minimum market share: {MIN_MARKET_SHARE * 100:.0f}%\n"
        f"Steam warning: {ODDS_DROP_WARNING:.1f}% per scan\n"
        "Alert levels: HIGH / CRITICAL\n"
        f"Scanner: {'PAUSED' if is_paused() else 'RUNNING'}"
    )


async def pause(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_paused(True)
    await reply(update, "⏸️ Scanner paused. Χρησιμοποίησε /resume για συνέχεια.")


async def resume(update: Update, context: ContextTypes.DEFAULT_TYPE):
    set_paused(False)
    await reply(update, "🟢 Ο scanner συνεχίζει κανονικά.")


async def auto_scan_loop(application: Application):
    logger.info("Automatic scan loop started (%ss)", SCAN_INTERVAL)

    while True:
        try:
            if not is_paused():
                report = await perform_scan()
                if report:
                    logger.info("Automatic scan completed")
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Automatic scan failed")

        await asyncio.sleep(SCAN_INTERVAL)


async def settlement_loop(application: Application):
    logger.info(
        "Automatic settlement loop started (%ss)",
        SETTLEMENT_INTERVAL
    )

    while True:
        try:
            settled = await asyncio.to_thread(settle_pending_alerts)
            if settled:
                logger.info("Settled %s Telegram alerts", settled)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Settlement check failed")

        await asyncio.sleep(SETTLEMENT_INTERVAL)


async def post_init(application: Application):
    application.bot_data["auto_scan_task"] = application.create_task(
        auto_scan_loop(application),
        name="nexus-auto-scanner"
    )
    application.bot_data["settlement_task"] = application.create_task(
        settlement_loop(application),
        name="nexus-settlement"
    )


async def post_shutdown(application: Application):
    for name in ("auto_scan_task", "settlement_task"):
        task = application.bot_data.get(name)
        if task:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN is missing.")

    app = (
        Application.builder()
        .token(TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )

    handlers = {
        "start": start,
        "help": help_command,
        "status": status,
        "scan": scan,
        "countries": countries,
        "leagues": leagues,
        "bigmoney": bigmoney,
        "steam": steam,
        "suspicious": suspicious,
        "asian": asian,
        "volume": volume,
        "intel": intel,
        "top": top,
        "history": history,
        "stats": stats,
        "settings": settings,
        "pause": pause,
        "resume": resume,
    }

    for command, callback in handlers.items():
        app.add_handler(CommandHandler(command, callback))

    logger.info("Starting NEXUS SCANNER")
    logger.info("Countries: %s", list(COUNTRIES.keys()))
    logger.info("Scan interval: %s seconds", SCAN_INTERVAL)

    app.run_polling()


if __name__ == "__main__":
    main()
