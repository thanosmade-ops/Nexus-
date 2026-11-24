
import logging
from datetime import datetime, timezone

from risk_engine import calculate_risk
from telegram_bot import send_alert

logger = logging.getLogger(__name__)

# NEXUS monitored countries
COUNTRIES = ["CO", "PY", "IN", "GR", "EC", "MX"]

# Avoid duplicate alerts
sent_alerts = set()


def analyze_match(match):
    """
    Expected input:
    {
        'id': '123',
        'name': 'Team A - Team B',
        'country': 'Greece',
        'odds_drop': 10,
        'turnover_ratio': 3,
        'asian_line_change': 0.5,
        'source_confirmations': 2
    }
    """

    result = calculate_risk(
        odds_drop=match.get("odds_drop", 0),
        turnover_ratio=match.get("turnover_ratio", 1),
        asian_line_change=match.get("asian_line_change", 0),
        source_confirmations=match.get("source_confirmations", 1)
    )

    return result


def process_matches(matches):
    alerts = []

    for match in matches:
        if match.get("country_code") not in COUNTRIES:
            continue

        result = analyze_match(match)

        score = result["risk_score"]
        level = result["risk_level"]

        if level not in ("HIGH", "CRITICAL"):
            continue

        match_id = str(match.get("id", match.get("name", "")))

        if not match_id or match_id in sent_alerts:
            continue

        details = (
            f"Odds drop: {match.get('odds_drop', 0)}%\n"
            f"Turnover ratio: {match.get('turnover_ratio', 1)}x\n"
            f"Asian movement: {match.get('asian_line_change', 0)}\n"
            f"Sources: {match.get('source_confirmations', 1)}"
        )

        country = match.get("country", match["country_code"])

        success = send_alert(
            match=match.get("name", "Unknown match"),
            country=country,
            risk_score=score,
            risk_level=level,
            details=details
        )

        if success:
            sent_alerts.add(match_id)
            alerts.append(match_id)

    return alerts


if __name__ == "__main__":
    print("NEXUS SCANNER ENGINE READY")
    print("Countries:", ", ".join(COUNTRIES))
    print("Time:", datetime.now(timezone.utc).isoformat())
