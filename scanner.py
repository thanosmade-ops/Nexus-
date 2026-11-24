
import os
import logging
import sqlite3
import math

from telegram_bot import send_alert

logger = logging.getLogger("NEXUS.SCANNER")

COUNTRIES = {
    "CO": "Colombia",
    "PY": "Paraguay",
    "IN": "India",
    "GR": "Greece",
    "EC": "Ecuador",
    "MX": "Mexico",
}

DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "nexus_data.db"
)

MIN_ALERT_ODDS = float(os.getenv("MIN_ALERT_ODDS", "1.70"))

LOW_VOLUME = float(os.getenv("LOW_VOLUME_CHANGE", "1000"))
MEDIUM_VOLUME = float(os.getenv("HIGH_VOLUME_CHANGE", "2000"))
CRITICAL_VOLUME = float(os.getenv("CRITICAL_VOLUME_CHANGE", "5000"))

LOW_DROP = float(os.getenv("LOW_ODDS_DROP", "3"))
MEDIUM_DROP = float(os.getenv("HIGH_ODDS_DROP", "5"))
CRITICAL_DROP = float(os.getenv("CRITICAL_ODDS_DROP", "8"))


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=20)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS snapshots (
            item_key TEXT PRIMARY KEY,
            volume REAL NOT NULL,
            odd REAL NOT NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    return connection


def safe_float(value, default=0):
    try:
        result = float(value)
        return result if math.isfinite(result) else default
    except (TypeError, ValueError):
        return default


def get_team_names(event):
    teams = event.get("teams", {})

    if isinstance(teams, dict):
        return (
            f"{teams.get('v1', 'Unknown')} - "
            f"{teams.get('v2', 'Unknown')}"
        )

    return str(event.get("name", "Unknown match"))


def get_country(event):
    country = event.get("country", "")

    if isinstance(country, dict):
        country = country.get("code", "")

    if not isinstance(country, str):
        return None

    code = country.upper()
    return code if code in COUNTRIES else None


def analyze_runner(old_volume, old_odd, volume, odd):

    if old_odd <= 0 or odd < MIN_ALERT_ODDS:
        return None

    volume_change = volume - old_volume

    odds_drop = (
        (old_odd - odd) / old_odd
    ) * 100

    reasons = []

    # ΚΟΚΚΙΝΟ: πολύ ισχυρή ένδειξη
    if (
        odds_drop >= CRITICAL_DROP
        or volume_change >= CRITICAL_VOLUME
    ):
        level = "CRITICAL"
        score = 90
        reasons.append("CRITICAL MOVEMENT")

    # ΚΙΤΡΙΝΟ: μέτρια ένδειξη
    elif (
        odds_drop >= MEDIUM_DROP
        or volume_change >= MEDIUM_VOLUME
    ):
        level = "HIGH"
        score = 75
        reasons.append("MEDIUM MOVEMENT")

    # ΠΡΑΣΙΝΟ: ασθενέστερη ένδειξη
    elif (
        odds_drop >= LOW_DROP
        or volume_change >= LOW_VOLUME
    ):
        level = "LOW"
        score = 55
        reasons.append("LOW MOVEMENT")

    else:
        return None

    if odds_drop > 0:
        direction = "ΠΤΩΣΗ ΑΠΟΔΟΣΗΣ"
    elif odds_drop < 0:
        direction = "ΑΝΟΔΟΣ ΑΠΟΔΟΣΗΣ"
    else:
        direction = "ΣΤΑΘΕΡΗ ΑΠΟΔΟΣΗ"

    return {
        "level": level,
        "score": score,
        "volume_change": volume_change,
        "odds_drop": odds_drop,
        "direction": direction,
        "reasons": reasons,
    }


def analyze_events(events):

    if not isinstance(events, list):
        return "🔴 Μη έγκυρα δεδομένα."

    connection = get_connection()
    cursor = connection.cursor()

    supported_events = []
    current_data = {}
    signals = []

    checked_runners = 0
    filtered_odds = 0
    baseline_count = 0

    try:

        for event in events:

            if not isinstance(event, dict):
                continue

            country_code = get_country(event)

            if not country_code:
                continue

            match_id = str(event.get("match_id", ""))

            if not match_id:
                continue

            match_name = get_team_names(event)
            league = event.get("league", "Unknown league")

            supported_events.append({
                "name": match_name,
                "country": COUNTRIES[country_code],
                "league": league,
            })

            markets = event.get("markets", [])

            if not isinstance(markets, list):
                continue

            for market in markets:

                if not isinstance(market, dict):
                    continue

                if str(market.get("status", "")).upper() != "OPEN":
                    continue

                market_id = str(market.get("market_id", ""))
                market_name = market.get("name", "Unknown market")

                runners = market.get("runners", [])

                if not market_id or not isinstance(runners, list):
                    continue

                for runner in runners:

                    if not isinstance(runner, dict):
                        continue

                    runner_id = str(runner.get("runner_id", ""))

                    volume = safe_float(runner.get("volume"))
                    odd = safe_float(runner.get("odd"))

                    if not runner_id or odd <= 1:
                        continue

                    key = f"{match_id}:{market_id}:{runner_id}"

                    current_data[key] = {
                        "volume": volume,
                        "odd": odd,
                    }

                    # Κάτω από 1.70 δεν επιτρέπεται alert
                    if odd < MIN_ALERT_ODDS:
                        filtered_odds += 1
                        continue

                    cursor.execute(
                        """
                        SELECT volume, odd
                        FROM snapshots
                        WHERE item_key = ?
                        """,
                        (key,)
                    )

                    old = cursor.fetchone()

                    if old is None:
                        baseline_count += 1
                        continue

                    old_volume, old_odd = old

                    checked_runners += 1

                    result = analyze_runner(
                        old_volume,
                        old_odd,
                        volume,
                        odd
                    )

                    if not result:
                        continue

                    selection = runner.get("name", "Unknown")

                    # Σύντομο Telegram alert
                    details = (
                        f"🏆 {league}\n"
                        f"📊 {market_name}\n"
                        f"🎯 Επιλογή: {selection}\n\n"
                        f"💰 Τζίρος: {volume:,.2f}\n"
                        f"📈 Μεταβολή τζίρου: "
                        f"+{result['volume_change']:,.2f}\n\n"
                        f"📉 Απόδοση: {old_odd:.2f} → {odd:.2f}\n"
                        f"📊 Κίνηση: "
                        f"{result['odds_drop']:+.2f}%\n"
                        f"📡 {result['direction']}"
                    )

                    signals.append({
                        "match": match_name,
                        "country": COUNTRIES[country_code],
                        "score": result["score"],
                        "level": result["level"],
                        "details": details,
                    })

        # Αποθήκευση νέων μετρήσεων
        for key, values in current_data.items():

            cursor.execute("""
                INSERT INTO snapshots (
                    item_key,
                    volume,
                    odd,
                    updated_at
                )
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)

                ON CONFLICT(item_key) DO UPDATE SET
                    volume = excluded.volume,
                    odd = excluded.odd,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                key,
                values["volume"],
                values["odd"]
            ))

        connection.commit()

    except Exception:
        connection.rollback()
        logger.exception("SCANNER ERROR")
        raise

    finally:
        connection.close()

    # Αποστολή alerts
    sent_count = 0

    for signal in signals:

        try:
            success = send_alert(
                match=signal["match"],
                country=signal["country"],
                risk_score=signal["score"],
                risk_level=signal["level"],
                details=signal["details"],
            )

            if success:
                sent_count += 1

        except Exception:
            logger.exception("ALERT FAILED")

    # Report
    lines = [
        "🚀 NEXUS SCANNER REPORT",
        "",
        f"🌍 Αγώνες: {len(supported_events)}",
        f"🔎 Runners checked: {checked_runners}",
        f"🆕 Νέες μετρήσεις: {baseline_count}",
        f"🚫 Αποδόσεις κάτω από 1.70: {filtered_odds}",
        f"📡 Σήματα: {len(signals)}",
        f"🚨 Alerts sent: {sent_count}",
        "",
    ]

    if signals:
        lines.append("📊 DETECTED SIGNALS")

        for signal in signals[:10]:
            emoji = (
                "🔴" if signal["level"] == "CRITICAL"
                else "🟡" if signal["level"] == "HIGH"
                else "🟢"
            )

            lines.append(
                f"{emoji} {signal['match']} "
                f"({signal['score']}/100)"
            )

    else:
        lines.append("📊 Δεν εντοπίστηκαν νέα σήματα.")

    if not supported_events:
        lines.append("Δεν βρέθηκαν αγώνες στις 6 χώρες.")

    lines.extend([
        "",
        "💾 Database updated.",
        "NEXUS SCANNER"
    ])

    return "\n".join(lines)
