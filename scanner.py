
import os
import logging
import sqlite3
import math

from telegram_bot import send_alert

logger = logging.getLogger("NEXUS.SCANNER")

COUNTRIES = {
    "CO": "CO",
    "PY": "PY",
    "IN": "IN",
    "GR": "GR",
    "EC": "EC",
    "MX": "MX",
}

DB_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "nexus_data.db"
)

MIN_VOLUME = 800.0
REPEAT_VOLUME = 1000.0
MIN_DOMINANCE = 80.0
MIN_ODDS = 1.70


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=20)

    connection.execute("""
        CREATE TABLE IF NOT EXISTS alert_state (
            item_key TEXT PRIMARY KEY,
            last_alert_volume REAL NOT NULL,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    return connection


def safe_float(value):
    try:
        number = float(value)

        if not math.isfinite(number):
            return None

        return number

    except (TypeError, ValueError):
        return None


def get_country(event):
    country = event.get("country", "")

    if isinstance(country, dict):
        country = country.get("code", "")

    if not isinstance(country, str):
        return None

    code = country.upper()
    return code if code in COUNTRIES else None


def get_team_names(event):
    teams = event.get("teams", {})

    if isinstance(teams, dict):
        return (
            f"{teams.get('v1', 'Unknown')} vs "
            f"{teams.get('v2', 'Unknown')}"
        )

    return str(event.get("name", "Unknown match"))


def calculate_dominance(runners):
    valid = []

    for runner in runners:

        if not isinstance(runner, dict):
            continue

        volume = safe_float(runner.get("volume"))
        odd = safe_float(runner.get("odd"))

        if volume is None or odd is None:
            continue

        if volume < 0 or odd <= 1:
            continue

        valid.append({
            "name": runner.get("name", "Unknown"),
            "volume": volume,
            "odd": odd,
            "id": str(runner.get("runner_id", "")),
        })

    if len(valid) < 2:
        return None

    valid.sort(
        key=lambda x: x["volume"],
        reverse=True
    )

    leader = valid[0]
    opponent = valid[1]

    if opponent["volume"] <= 0:
        return None

    dominance = (
        (leader["volume"] - opponent["volume"])
        / opponent["volume"]
    ) * 100

    return {
        "leader": leader,
        "opponent": opponent,
        "dominance": dominance,
    }


def analyze_events(events):

    if not isinstance(events, list):
        return "🔴 Invalid API data."

    connection = get_connection()
    cursor = connection.cursor()

    supported_events = 0
    checked_markets = 0
    eligible_signals = 0
    sent_count = 0

    try:

        for event in events:

            if not isinstance(event, dict):
                continue

            country = get_country(event)

            if not country:
                continue

            match_id = str(event.get("match_id", ""))

            if not match_id:
                continue

            supported_events += 1

            match = get_team_names(event)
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

                checked_markets += 1

                result = calculate_dominance(runners)

                if not result:
                    continue

                leader = result["leader"]
                opponent = result["opponent"]
                dominance = result["dominance"]

                # Minimum volume requirement
                if leader["volume"] < MIN_VOLUME:
                    continue

                # Minimum odds requirement
                if leader["odd"] < MIN_ODDS:
                    continue

                # Opposite selection comparison
                if dominance < MIN_DOMINANCE:
                    continue

                runner_id = leader["id"]

                if not runner_id:
                    continue

                key = f"{match_id}:{market_id}:{runner_id}"

                cursor.execute(
                    """
                    SELECT last_alert_volume
                    FROM alert_state
                    WHERE item_key = ?
                    """,
                    (key,)
                )

                previous = cursor.fetchone()

                # First alert at 800€
                if previous is None:
                    should_alert = True

                else:
                    last_alert_volume = previous[0]

                    # New alert only after another 1000€
                    should_alert = (
                        leader["volume"]
                        >= last_alert_volume + REPEAT_VOLUME
                    )

                if not should_alert:
                    continue

                eligible_signals += 1

                details = (
                    f"📊 {market_name}\n"
                    f"🎯 {leader['name']}\n"
                    f"💰 Money: {leader['volume']:,.2f}€\n"
                    f"📈 Odds: {leader['odd']:.2f}\n"
                    f"⚖️ Opposite: {opponent['volume']:,.2f}€\n"
                    f"📊 Difference: {dominance:.1f}%"
                )

                success = send_alert(
                    match=match,
                    country=country,
                    risk_score=None,
                    risk_level="STRONG",
                    details=details,
                )

                if success:
                    sent_count += 1

                    cursor.execute("""
                        INSERT INTO alert_state (
                            item_key,
                            last_alert_volume,
                            updated_at
                        )
                        VALUES (?, ?, CURRENT_TIMESTAMP)

                        ON CONFLICT(item_key) DO UPDATE SET
                            last_alert_volume = excluded.last_alert_volume,
                            updated_at = CURRENT_TIMESTAMP
                    """, (
                        key,
                        leader["volume"]
                    ))

                    connection.commit()

    except Exception:
        connection.rollback()
        logger.exception("NEXUS SCANNER ERROR")
        raise

    finally:
        connection.close()

    return "\n".join([
        "🚀 NEXUS MONEY SCANNER",
        "",
        f"🌍 Matches: {supported_events}",
        f"📊 Markets checked: {checked_markets}",
        f"🎯 Eligible signals: {eligible_signals}",
        f"🚨 Alerts sent: {sent_count}",
        "",
        "💰 Minimum money: 800€",
        "📈 Repeat threshold: +1,000€",
        "⚖️ Opposite difference: 80%",
        "📉 Minimum odds: 1.70",
        "",
        "NEXUS SCANNER"
    ])

