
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

HIGH_VOLUME_CHANGE = float(os.getenv("HIGH_VOLUME_CHANGE", "2000"))
CRITICAL_VOLUME_CHANGE = float(os.getenv("CRITICAL_VOLUME_CHANGE", "5000"))
HIGH_ODDS_DROP = float(os.getenv("HIGH_ODDS_DROP", "5"))
CRITICAL_ODDS_DROP = float(os.getenv("CRITICAL_ODDS_DROP", "8"))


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


def safe_float(value, default=0):
    try:
        result = float(value)

        if not math.isfinite(result):
            return default

        return result

    except (TypeError, ValueError):
        return default


def analyze_runner(
    old_volume,
    old_odd,
    volume,
    odd
):
    volume_change = volume - old_volume

    odds_drop = (
        (old_odd - odd) / old_odd
    ) * 100 if old_odd > 0 else 0

    reasons = []
    level = None
    score = 0

    # Συνδυασμός μεγάλου τζίρου και πτώσης απόδοσης
    if (
        volume_change >= CRITICAL_VOLUME_CHANGE
        and odds_drop >= CRITICAL_ODDS_DROP
    ):
        level = "CRITICAL"
        score = 95
        reasons.append("CRITICAL VOLUME + ODDS MOVEMENT")

    elif (
        volume_change >= HIGH_VOLUME_CHANGE
        and odds_drop >= HIGH_ODDS_DROP
    ):
        level = "HIGH"
        score = 80
        reasons.append("HIGH VOLUME + ODDS MOVEMENT")

    # Ανεξάρτητος έλεγχος πτώσης αποδόσεων
    if odds_drop >= CRITICAL_ODDS_DROP:
        if level != "CRITICAL":
            level = "CRITICAL"
            score = max(score, 90)

        reasons.append("CRITICAL ODDS DROP")

    elif odds_drop >= HIGH_ODDS_DROP:
        if level is None:
            level = "HIGH"
            score = 75

        reasons.append("HIGH ODDS DROP")

    # Ανεξάρτητος έλεγχος αύξησης τζίρου
    if volume_change >= CRITICAL_VOLUME_CHANGE:
        if level != "CRITICAL":
            level = "CRITICAL"
            score = max(score, 90)

        reasons.append("CRITICAL VOLUME INCREASE")

    elif volume_change >= HIGH_VOLUME_CHANGE:
        if level is None:
            level = "HIGH"
            score = 75

        reasons.append("HIGH VOLUME INCREASE")

    if not level:
        return None

    if odds_drop > 0:
        direction = "ODDS SHORTENING"
        candidate = "Η συγκεκριμένη επιλογή παρουσιάζει πτώση απόδοσης."
    elif odds_drop < 0:
        direction = "ODDS DRIFT"
        candidate = "Η συγκεκριμένη επιλογή παρουσιάζει άνοδο απόδοσης."
    else:
        direction = "NO ODDS MOVEMENT"
        candidate = "Δεν υπάρχει επιβεβαιωμένη κατεύθυνση απόδοσης."

    return {
        "level": level,
        "score": score,
        "volume_change": volume_change,
        "odds_drop": odds_drop,
        "direction": direction,
        "candidate": candidate,
        "reasons": list(dict.fromkeys(reasons)),
    }


def analyze_events(events):

    if not isinstance(events, list):
        return "🔴 Μη έγκυρη μορφή δεδομένων από Betwatch."

    connection = get_connection()
    cursor = connection.cursor()

    supported_events = []
    current_data = {}
    signals = []

    baseline_count = 0
    checked_runners = 0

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

                    details = (
                        f"🏆 League: {league}\n"
                        f"📊 Market: {market_name}\n"
                        f"🎯 Selection: {selection}\n\n"

                        f"📈 Previous volume: {old_volume:.2f}\n"
                        f"📈 Current volume: {volume:.2f}\n"
                        f"💰 Volume increase: "
                        f"+{result['volume_change']:.2f}\n\n"

                        f"📉 Previous odds: {old_odd:.2f}\n"
                        f"📉 Current odds: {odd:.2f}\n"
                        f"📊 Odds movement: "
                        f"{result['odds_drop']:.2f}%\n\n"

                        f"🚨 Signal: {', '.join(result['reasons'])}\n"
                        f"📡 Direction: {result['direction']}\n"
                        f"🎯 Analysis: {result['candidate']}\n"
                    )

                    signals.append({
                        "match": match_name,
                        "country": COUNTRIES[country_code],
                        "score": result["score"],
                        "level": result["level"],
                        "details": details,
                        "market": market_name,
                        "selection": selection,
                        "direction": result["direction"],
                    })

        # Αποθήκευση τελευταίων μετρήσεων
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
        logger.exception("SCANNER DATABASE/ANALYSIS ERROR")
        raise

    finally:
        connection.close()

    # Αποστολή Telegram alerts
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
            logger.exception("ALERT SENDING FAILED")

    # Δημιουργία αναφοράς
    lines = [
        "🚀 NEXUS SCANNER REPORT",
        "",
        f"🌍 Αγώνες στις 6 χώρες: {len(supported_events)}",
        f"🔎 Runners που ελέγχθηκαν: {checked_runners}",
        f"🆕 Νέες μετρήσεις: {baseline_count}",
        f"📡 Σήματα που εντοπίστηκαν: {len(signals)}",
        f"🚨 Alerts που στάλθηκαν: {sent_count}",
        "",
    ]

    # Παρουσίαση σημάτων
    if signals:

        lines.append("🚨 DETECTED MARKET MOVEMENTS")
        lines.append("")

        for signal in signals[:10]:

            lines.extend([
                f"⚽ {signal['match']}",
                f"🌍 {signal['country']}",
                f"📊 Market: {signal['market']}",
                f"🎯 Selection: {signal['selection']}",
                f"📡 Direction: {signal['direction']}",
                f"⚠️ Risk: {signal['level']} ({signal['score']})",
                "",
            ])

    else:

        lines.extend([
            "📊 Δεν εντοπίστηκαν νέα σήματα.",
            "ℹ️ Οι μετρήσεις βάσης καταγράφηκαν για μελλοντική σύγκριση.",
            "",
        ])

    if not supported_events:
        lines.append(
            "Δεν βρέθηκαν αγώνες στις 6 επιλεγμένες χώρες."
        )

    lines.append(
        "💾 Οι μετρήσεις αποθηκεύτηκαν στη βάση δεδομένων."
    )

    return "\n".join(lines)
