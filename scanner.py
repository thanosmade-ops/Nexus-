
import os
import logging
import sqlite3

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


def analyze_events(events):
    if not isinstance(events, list):
        return "🔴 Μη έγκυρη μορφή δεδομένων από Betwatch."

    connection = get_connection()
    cursor = connection.cursor()

    supported_events = []
    current_data = {}
    signals = []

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

                if market.get("status") != "OPEN":
                    continue

                market_id = str(market.get("market_id", ""))
                market_name = market.get("name", "Unknown market")

                for runner in market.get("runners", []):
                    if not isinstance(runner, dict):
                        continue

                    runner_id = str(runner.get("runner_id", ""))

                    try:
                        volume = float(runner.get("volume", 0))
                        odd = float(runner.get("odd", 0))
                    except (TypeError, ValueError):
                        continue

                    if not market_id or not runner_id or odd <= 0:
                        continue

                    key = f"{match_id}:{market_id}:{runner_id}"

                    current_data[key] = {
                        "volume": volume,
                        "odd": odd,
                    }

                    cursor.execute(
                        "SELECT volume, odd FROM snapshots WHERE item_key = ?",
                        (key,)
                    )
                    old = cursor.fetchone()

                    if old is None:
                        continue

                    old_volume, old_odd = old
                    volume_change = volume - old_volume

                    if volume_change <= 0 or old_odd <= 0:
                        continue

                    odds_drop = ((old_odd - odd) / old_odd) * 100

                    level = None
                    score = 0

                    if (
                        volume_change >= CRITICAL_VOLUME_CHANGE
                        and odds_drop >= CRITICAL_ODDS_DROP
                    ):
                        level = "CRITICAL"
                        score = 95

                    elif (
                        volume_change >= HIGH_VOLUME_CHANGE
                        and odds_drop >= HIGH_ODDS_DROP
                    ):
                        level = "HIGH"
                        score = 80

                    if level:
                        signals.append({
                            "key": key,
                            "match": match_name,
                            "country": COUNTRIES[country_code],
                            "score": score,
                            "level": level,
                            "details": (
                                f"League: {league}\n"
                                f"Market: {market_name}\n"
                                f"Selection: {runner.get('name', 'Unknown')}\n"
                                f"Previous volume: {old_volume:.2f}\n"
                                f"Current volume: {volume:.2f}\n"
                                f"Volume increase: +{volume_change:.2f}\n"
                                f"Previous odds: {old_odd:.2f}\n"
                                f"Current odds: {odd:.2f}\n"
                                f"Odds drop: {odds_drop:.2f}%"
                            )
                        })

        # Αποθήκευση των τελευταίων μετρήσεων για το επόμενο scan
        for key, values in current_data.items():
            cursor.execute("""
                INSERT INTO snapshots (item_key, volume, odd, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(item_key) DO UPDATE SET
                    volume = excluded.volume,
                    odd = excluded.odd,
                    updated_at = CURRENT_TIMESTAMP
            """, (key, values["volume"], values["odd"]))

        connection.commit()

    except Exception:
        connection.rollback()
        logger.exception("SCANNER DATABASE/ANALYSIS ERROR")
        raise

    finally:
        connection.close()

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

    lines = [
        "🚀 NEXUS SCANNER REPORT",
        "",
        f"🌍 Αγώνες στις 6 χώρες: {len(supported_events)}",
        f"🚨 Alerts που στάλθηκαν: {sent_count}",
        "",
    ]

    for event in supported_events[:15]:
        lines.extend([
            f"⚽ {event['name']}",
            f"🌍 {event['country']}",
            f"🏆 {event['league']}",
            "",
        ])

    if not supported_events:
        lines.append("Δεν βρέθηκαν αγώνες στις 6 επιλεγμένες χώρες.")

    if not signals:
        lines.append(
            "📊 Δεν εντοπίστηκε νέα κίνηση που να περνάει "
            "τα όρια ειδοποίησης."
        )

    lines.append("💾 Οι μετρήσεις αποθηκεύτηκαν στη βάση δεδομένων.")

    return "\n".join(lines)
