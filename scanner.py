
import logging
import math
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta

from config import (
    COUNTRIES, DB_FILENAME, MIN_VOLUME, REPEAT_VOLUME, MIN_ODDS,
    MIN_MARKET_SHARE, ODDS_DROP_WARNING, ODDS_DROP_CRITICAL,
    ALERT_COOLDOWN_MINUTES, ALERT_LEVELS, ENABLE_TELEGRAM_ALERTS
)
from risk_engine import calculate_risk
from telegram_bot import send_alert

logger = logging.getLogger("NEXUS.SCANNER")
DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), DB_FILENAME)


# ============================================================
# DATABASE CONNECTION + AUTOMATIC MIGRATION
# ============================================================

def get_connection():
    con = sqlite3.connect(DB_PATH, timeout=20)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")

    con.executescript("""
        CREATE TABLE IF NOT EXISTS alert_state (
            item_key TEXT PRIMARY KEY,
            last_alert_volume REAL NOT NULL DEFAULT 0,
            last_alert_at TEXT
        );

        CREATE TABLE IF NOT EXISTS runner_snapshots (
            item_key TEXT PRIMARY KEY,
            odd REAL NOT NULL,
            volume REAL NOT NULL,
            observed_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS signal_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            signal_type TEXT NOT NULL,
            match TEXT NOT NULL,
            country TEXT NOT NULL,
            market TEXT NOT NULL,
            selection TEXT NOT NULL,
            odd REAL,
            volume REAL,
            risk_score INTEGER,
            risk_level TEXT,
            details TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scanner_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT NOT NULL
        );
    """)

    # Migrate old alert_state databases without deleting data.
    columns = {
        row["name"]
        for row in con.execute(
            "PRAGMA table_info(alert_state)"
        ).fetchall()
    }

    if "last_alert_volume" not in columns:
        con.execute("""
            ALTER TABLE alert_state
            ADD COLUMN last_alert_volume REAL NOT NULL DEFAULT 0
        """)

    if "last_alert_at" not in columns:
        con.execute("""
            ALTER TABLE alert_state
            ADD COLUMN last_alert_at TEXT
        """)

    con.commit()
    return con


# ============================================================
# GENERAL HELPERS
# ============================================================

def safe_float(value):
    try:
        number = float(value)
        return number if math.isfinite(number) else None
    except (TypeError, ValueError):
        return None


def get_country(event):
    value = (
        event.get("nexus_country_code")
        or event.get("country_code")
        or event.get("countryCode")
        or event.get("country")
    )

    if isinstance(value, dict):
        value = value.get("code") or value.get("country_code")

    if not isinstance(value, str):
        return None

    code = value.strip().upper()
    return code if code in COUNTRIES else None


def get_team_names(event):
    teams = event.get("teams")

    if isinstance(teams, dict):
        home = (
            teams.get("v1")
            or teams.get("home")
            or teams.get("home_team")
            or "Unknown"
        )
        away = (
            teams.get("v2")
            or teams.get("away")
            or teams.get("away_team")
            or "Unknown"
        )
        return f"{home} vs {away}"

    if isinstance(teams, list) and len(teams) >= 2:
        return f"{teams[0]} vs {teams[1]}"

    return str(
        event.get("name")
        or event.get("match_name")
        or "Unknown match"
    )


def get_event_league(event):
    for key in ("league", "competition", "tournament"):
        value = event.get(key)

        if isinstance(value, dict):
            value = (
                value.get("name")
                or value.get("display_name")
                or value.get("title")
            )

        if isinstance(value, str) and value.strip():
            return value.strip()

    for key in ("league_name", "competition_name", "tournament_name"):
        value = event.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()

    return "Unknown"


def get_event_score(event):
    for key in ("score", "scores", "current_score"):
        value = event.get(key)

        if isinstance(value, str) and value.strip():
            return value.strip()

        if isinstance(value, dict):
            home = (
                value.get("home")
                or value.get("home_score")
                or value.get("v1")
            )
            away = (
                value.get("away")
                or value.get("away_score")
                or value.get("v2")
            )

            if home is not None and away is not None:
                return f"{home}-{away}"

            if isinstance(value.get("current"), str):
                return value["current"]

        if isinstance(value, list) and len(value) >= 2:
            return f"{value[0]}-{value[1]}"

    home = event.get("home_score")
    away = event.get("away_score")

    if home is not None and away is not None:
        return f"{home}-{away}"

    return "N/A"


def _market_is_open(market):
    status = str(market.get("status", "OPEN")).upper()
    return status not in {
        "CLOSED", "SUSPENDED", "SETTLED", "INACTIVE", "REMOVED"
    }


def _runner_values(runners):
    valid = []

    for runner in runners:
        if not isinstance(runner, dict):
            continue

        volume = safe_float(runner.get("volume"))
        odd = safe_float(runner.get("odd"))

        if volume is None or odd is None or volume < 0 or odd <= 1:
            continue

        valid.append({
            "name": str(runner.get("name") or "Unknown"),
            "volume": volume,
            "odd": odd,
            "id": str(
                runner.get("runner_id")
                or runner.get("runner_identifier")
                or runner.get("id")
                or ""
            ),
        })

    return valid


# ============================================================
# SCANNER SETTINGS
# ============================================================

def _is_paused(con):
    row = con.execute(
        "SELECT setting_value FROM scanner_settings "
        "WHERE setting_key='paused'"
    ).fetchone()

    return bool(row and row[0] == "1")


def set_paused(paused):
    with closing(get_connection()) as con:
        con.execute(
            """INSERT INTO scanner_settings(setting_key,setting_value)
               VALUES('paused',?)
               ON CONFLICT(setting_key) DO UPDATE
               SET setting_value=excluded.setting_value""",
            ("1" if paused else "0",)
        )
        con.commit()


def is_paused():
    with closing(get_connection()) as con:
        return _is_paused(con)


# ============================================================
# ALERT COOLDOWN
# ============================================================

def _recent_alert_allowed(con, key, current_volume):
    row = con.execute(
        """SELECT last_alert_volume,last_alert_at
           FROM alert_state WHERE item_key=?""",
        (key,)
    ).fetchone()

    if not row:
        return current_volume >= MIN_VOLUME

    last_volume = float(row["last_alert_volume"] or 0)
    last_at = row["last_alert_at"]

    if current_volume < last_volume + REPEAT_VOLUME:
        return False

    if last_at:
        try:
            last_dt = datetime.fromisoformat(last_at)

            if datetime.now(timezone.utc) - last_dt < timedelta(
                minutes=ALERT_COOLDOWN_MINUTES
            ):
                return False
        except (ValueError, TypeError):
            pass

    return True


# ============================================================
# SIGNAL HISTORY
# ============================================================

def _record_signal(
    con, signal_type, match, country, market,
    selection, odd, volume, risk, details
):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    con.execute(
        """INSERT INTO signal_history
           (signal_type,match,country,market,selection,odd,volume,
            risk_score,risk_level,details,created_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
        (
            signal_type, match, country, market, selection, odd,
            volume, risk["risk_score"], risk["risk_level"], details, now
        )
    )

    return now


# ============================================================
# MAIN SCANNER
# ============================================================

def analyze_events(events):
    if not isinstance(events, list):
        return "🔴 Μη έγκυρα δεδομένα από το API."

    con = get_connection()

    supported_events = 0
    checked_markets = 0
    eligible_signals = 0
    sent_count = 0
    big_money_count = 0
    steam_count = 0

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    try:
        if _is_paused(con):
            return (
                "⏸️ Το NEXUS SCANNER βρίσκεται σε παύση. "
                "Χρησιμοποίησε /resume."
            )

        for event in events:
            if not isinstance(event, dict):
                continue

            country = get_country(event)
            match_id = str(
                event.get("match_id") or event.get("id") or ""
            )

            if not country or not match_id:
                continue

            supported_events += 1

            match = get_team_names(event)
            league = get_event_league(event)
            score = get_event_score(event)

            markets = event.get("markets") or []

            if not isinstance(markets, list):
                continue

            for market in markets:
                if (
                    not isinstance(market, dict)
                    or not _market_is_open(market)
                ):
                    continue

                market_id = str(
                    market.get("market_id") or market.get("id") or ""
                )

                market_name = str(
                    market.get("name") or "Unknown market"
                )

                runners = _runner_values(
                    market.get("runners") or []
                )

                if not market_id or len(runners) < 2:
                    continue

                checked_markets += 1

                total_volume = sum(r["volume"] for r in runners)

                if total_volume <= 0:
                    continue

                leader = max(
                    runners,
                    key=lambda item: item["volume"]
                )

                share = leader["volume"] / total_volume

                for runner in runners:
                    runner_id = runner["id"]

                    if not runner_id:
                        continue

                    key = f"{match_id}:{market_id}:{runner_id}"

                    previous = con.execute(
                        """SELECT odd,volume,observed_at
                           FROM runner_snapshots
                           WHERE item_key=?""",
                        (key,)
                    ).fetchone()

                    previous_volume = (
                        float(previous["volume"])
                        if previous else runner["volume"]
                    )

                    volume_increase = max(
                        0.0,
                        runner["volume"] - previous_volume
                    )

                    odds_drop = 0.0

                    if previous and float(previous["odd"]) > 0:
                        odds_drop = max(
                            0.0,
                            (
                                float(previous["odd"]) - runner["odd"]
                            ) / float(previous["odd"]) * 100
                        )

                    signal_types = []

                    # HARD FILTER: minimum odds is MIN_ODDS.
                    if runner["odd"] >= MIN_ODDS:

                        # BIG MONEY
                        if (
                            runner["id"] == leader["id"]
                            and runner["volume"] >= MIN_VOLUME
                            and share >= MIN_MARKET_SHARE
                        ):
                            if _recent_alert_allowed(
                                con, key, runner["volume"]
                            ):
                                signal_types.append("BIG_MONEY")

                        # STEAM
                        if (
                            odds_drop >= ODDS_DROP_WARNING
                            and runner["volume"] >= MIN_VOLUME
                        ):
                            cutoff = (
                                datetime.now(timezone.utc)
                                - timedelta(
                                    minutes=ALERT_COOLDOWN_MINUTES
                                )
                            ).isoformat(timespec="seconds")

                            recent_steam = con.execute(
                                """SELECT 1 FROM signal_history
                                   WHERE signal_type='STEAM'
                                   AND match=? AND market=?
                                   AND selection=? AND created_at>=?
                                   LIMIT 1""",
                                (
                                    match,
                                    market_name,
                                    runner["name"],
                                    cutoff
                                )
                            ).fetchone()

                            if not recent_steam:
                                signal_types.append("STEAM")

                    # FINAL FAIL-SAFE
                    if runner["odd"] < MIN_ODDS:
                        signal_types.clear()

                    for signal_type in signal_types:

                        if runner["odd"] < MIN_ODDS:
                            logger.warning(
                                "Blocked signal below MIN_ODDS: %s @ %.2f",
                                runner["name"],
                                runner["odd"]
                            )
                            continue

                        risk = calculate_risk(
                            odds_drop=odds_drop,
                            volume_share=(
                                share
                                if runner["id"] == leader["id"]
                                else runner["volume"] / total_volume
                            ),
                            volume_increase=volume_increase
                        )

                        if (
                            signal_type == "STEAM"
                            and odds_drop >= ODDS_DROP_CRITICAL
                        ):
                            risk["risk_score"] = max(
                                risk["risk_score"], 75
                            )

                            risk["risk_level"] = (
                                "HIGH"
                                if risk["risk_score"] < 90
                                else "CRITICAL"
                            )

                        # Telegram message fields
                        # Market shows the selection, e.g. Over 7.25.
                        details = (
                            f"League: {league}\n"
                            f"Score: {score}\n"
                            f"Market: {runner['name']}\n"
                            f"Market type: {market_name}\n"
                            f"Odds: {runner['odd']:.2f}\n"
                            f"Matched volume: {runner['volume']:,.2f}\n"
                            f"Market share: "
                            f"{runner['volume'] / total_volume * 100:.1f}%\n"
                            f"Odds drop: {odds_drop:.1f}%"
                        )

                        _record_signal(
                            con,
                            signal_type,
                            match,
                            country,
                            market_name,
                            runner["name"],
                            runner["odd"],
                            runner["volume"],
                            risk,
                            details
                        )

                        eligible_signals += 1

                        if signal_type == "STEAM":
                            steam_count += 1
                        else:
                            big_money_count += 1

                        should_send = (
                            ENABLE_TELEGRAM_ALERTS
                            and risk["risk_level"] in ALERT_LEVELS
                        )

                        if should_send and send_alert(
                            match,
                            country,
                            risk["risk_score"],
                            risk["risk_level"],
                            details
                        ):
                            sent_count += 1

                        if signal_type == "BIG_MONEY":
                            con.execute(
                                """INSERT INTO alert_state
                                   (item_key,last_alert_volume,last_alert_at)
                                   VALUES(?,?,?)
                                   ON CONFLICT(item_key) DO UPDATE SET
                                   last_alert_volume=excluded.last_alert_volume,
                                   last_alert_at=excluded.last_alert_at""",
                                (key, runner["volume"], now)
                            )

                    # Save snapshots, including odds below MIN_ODDS.
                    con.execute(
                        """INSERT INTO runner_snapshots
                           (item_key,odd,volume,observed_at)
                           VALUES(?,?,?,?)
                           ON CONFLICT(item_key) DO UPDATE SET
                           odd=excluded.odd,
                           volume=excluded.volume,
                           observed_at=excluded.observed_at""",
                        (key, runner["odd"], runner["volume"], now)
                    )

        con.commit()

    except Exception:
        con.rollback()
        logger.exception("NEXUS scanner analysis failed")
        raise

    finally:
        con.close()

    return "\n".join([
        "🚀 NEXUS SCANNER REPORT",
        "",
        f"🌍 Supported matches: {supported_events}",
        f"📊 Markets checked: {checked_markets}",
        f"💰 Big-money signals: {big_money_count}",
        f"📉 Steam signals: {steam_count}",
        f"🎯 Total signals: {eligible_signals}",
        f"🚨 Telegram alerts sent: {sent_count}",
        "",
        "Οι ενδείξεις δείχνουν ασυνήθιστη δραστηριότητα αγοράς, "
        "όχι απόδειξη χειραγώγησης."
    ])


# ============================================================
# HISTORY
# ============================================================

def get_history(signal_type=None, limit=8):
    with closing(get_connection()) as con:
        if signal_type:
            rows = con.execute(
                """SELECT * FROM signal_history
                   WHERE signal_type=?
                   ORDER BY id DESC LIMIT ?""",
                (signal_type, limit)
            ).fetchall()
        else:
            rows = con.execute(
                """SELECT * FROM signal_history
                   ORDER BY id DESC LIMIT ?""",
                (limit,)
            ).fetchall()

    if not rows:
        return "Δεν υπάρχουν ακόμη σήματα στο ιστορικό."

    lines = []

    for row in rows:
        lines.append(
            f"{row['created_at'][:16].replace('T',' ')} UTC · "
            f"{row['signal_type']} · {row['country']}\n"
            f"{row['match']}\n"
            f"{row['selection']} @ {row['odd'] or 0:.2f} · "
            f"Score {row['risk_score']}/100 ({row['risk_level']})"
        )

    return "\n\n".join(lines)


# ============================================================
# STATISTICS
# ============================================================

def get_stats():
    with closing(get_connection()) as con:
        total = con.execute(
            "SELECT COUNT(*) FROM signal_history"
        ).fetchone()[0]

        today = con.execute(
            """SELECT COUNT(*) FROM signal_history
               WHERE created_at >= ?""",
            (datetime.now(timezone.utc).date().isoformat(),)
        ).fetchone()[0]

        big = con.execute(
            """SELECT COUNT(*) FROM signal_history
               WHERE signal_type='BIG_MONEY'"""
        ).fetchone()[0]

        steam = con.execute(
            """SELECT COUNT(*) FROM signal_history
               WHERE signal_type='STEAM'"""
        ).fetchone()[0]

    return (
        f"📊 NEXUS STATISTICS\n\n"
        f"Signals total: {total}\n"
        f"Signals today: {today}\n"
        f"Big money: {big}\n"
        f"Steam moves: {steam}\n"
        f"Scanner: {'PAUSED' if is_paused() else 'RUNNING'}"
    )


# ============================================================
# TOP SIGNALS
# ============================================================

def get_top_signals(limit=5):
    with closing(get_connection()) as con:
        rows = con.execute(
            """SELECT * FROM signal_history
               ORDER BY risk_score DESC,id DESC LIMIT ?""",
            (limit,)
        ).fetchall()

    if not rows:
        return "Δεν υπάρχουν ακόμη καταγεγραμμένα signals."

    return "🏆 NEXUS TOP SIGNALS\n\n" + "\n\n".join(
        f"{r['risk_score']}/100 · {r['risk_level']} · {r['country']}\n"
        f"{r['match']}\n"
        f"{r['selection']} @ {r['odd'] or 0:.2f}"
        for r in rows
    )
