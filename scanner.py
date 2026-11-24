
import logging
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

previous_data = {}
sent_alerts = set()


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

    country = country.upper()
    return country if country in COUNTRIES else None


def analyze_events(events):
    global previous_data

    if not isinstance(events, list):
        return "🔴 Μη έγκυρα δεδομένα Betwatch."

    current_data = {}
    supported_events = []
    sent_count = 0

    for event in events:
        if not isinstance(event, dict):
            continue

        country_code = get_country(event)

        if not country_code:
            continue

        match_id = str(event.get("match_id", ""))
        match_name = get_team_names(event)
        league = event.get("league", "Unknown league")

        if not match_id:
            continue

        supported_events.append(
            (match_name, COUNTRIES[country_code], league)
        )

        for market in event.get("markets", []):
            if not isinstance(market, dict):
                continue

            if market.get("status") != "OPEN":
                continue

            market_id = str(market.get("market_id", ""))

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

                old = previous_data.get(key)

                if old is None:
                    continue

                volume_change = volume - old["volume"]

                if volume_change <= 0 or old["odd"] <= 0:
                    continue

                odds_drop = (
                    (old["odd"] - odd) / old["odd"]
                ) * 100

                level = None
                score = 0

                if volume_change >= 5000 and odds_drop >= 8:
                    level = "CRITICAL"
                    score = 95
                elif volume_change >= 2000 and odds_drop >= 5:
                    level = "HIGH"
                    score = 80

                if not level or key in sent_alerts:
                    continue

                details = (
                    f"League: {league}\n"
                    f"Market: {market.get('name', 'Unknown')}\n"
                    f"Selection: {runner.get('name', 'Unknown')}\n"
                    f"Volume increase: +{volume_change:.2f}\n"
                    f"Odds: {old['odd']:.2f} → {odd:.2f}\n"
                    f"Odds drop: {odds_drop:.2f}%"
                )

                success = send_alert(
                    match=match_name,
                    country=COUNTRIES[country_code],
                    risk_score=score,
                    risk_level=level,
                    details=details,
                )

                if success:
                    sent_alerts.add(key)
                    sent_count += 1

    previous_data = current_data

    lines = [
        "🚀 NEXUS SCANNER REPORT",
        "",
        f"🌍 Αγώνες στις 6 χώρες: {len(supported_events)}",
        f"🚨 Alerts που στάλθηκαν: {sent_count}",
        "",
    ]

    for name, country, league in supported_events[:15]:
        lines.extend([
            f"⚽ {name}",
            f"🌍 {country}",
            f"🏆 {league}",
            "",
        ])

    if not supported_events:
        lines.append("Δεν βρέθηκαν αγώνες στις επιλεγμένες χώρες.")

    if not sent_count:
        lines.append(
            "📊 Δεν εντοπίστηκε νέα κίνηση που να περνάει "
            "τα αρχικά όρια ειδοποίησης."
        )

    lines.append(
        "📡 Οι μετρήσεις αποθηκεύτηκαν για το επόμενο scan."
    )

    return "\n".join(lines)
