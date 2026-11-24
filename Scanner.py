
import logging
from risk_engine import calculate_risk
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

# Αποθήκευση προηγούμενων μετρήσεων όσο λειτουργεί το bot
previous_data = {}

# Αποφυγή επαναλαμβανόμενων ειδοποιήσεων για το ίδιο runner
sent_alerts = set()


def get_team_names(event):
    teams = event.get("teams", {})

    if isinstance(teams, dict):
        home = teams.get("v1", "Unknown")
        away = teams.get("v2", "Unknown")
        return f"{home} - {away}"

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

    global previous_data

    if not isinstance(events, list):
        return "🔴 Μη έγκυρη μορφή δεδομένων από Betwatch."

    supported_events = []
    signals = []
    current_data = {}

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
                runner_name = runner.get("name", "Unknown selection")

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

                # Πρώτο scan: δημιουργούμε αρχική μέτρηση
                if old is None:
                    continue

                volume_change = volume - old["volume"]

                if old["odd"] <= 0:
                    continue

                odds_drop = (
                    (old["odd"] - odd) / old["odd"]
                ) * 100

                # Δεν ειδοποιούμε για μειώσεις όγκου
                if volume_change <= 0:
                    continue

                # Αρχικά συντηρητικά όρια ανίχνευσης
                level = None
                score = 0

                if volume_change >= 5000 and odds_drop >= 8:
                    level = "CRITICAL"
                    score = 95

                elif volume_change >= 2000 and odds_drop >= 5:
                    level = "HIGH"
                    score = 80

                if not level:
                    continue

                if key in sent_alerts:
                    continue

                details = (
                    f"League: {league}\n"
                    f"Market: {market_name}\n"
                    f"Selection: {runner_name}\n"
                    f"Previous volume: {old['volume']:.2f}\n"
                    f"Current volume: {volume:.2f}\n"
                    f"Volume increase: +{volume_change:.2f}\n"
                    f"Previous odds: {old['odd']:.2f}\n"
                    f"Current odds: {odd:.2f}\n"
                    f"Odds drop: {odds_drop:.2f}%"
                )

                signals.append({
                    "key": key,
                    "match": match_name,
                    "country": COUNTRIES[country_code],
                    "score": score,
                    "level": level,
                    "details": details,
                })

    # Ενημέρωση μετρήσεων για το επόμενο scan
    previous_data = current_data

    # Αποστολή ειδοποιήσεων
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
                sent_alerts.add(signal["key"])
                sent_count += 1

        except Exception:
            logger.exception("ALERT SENDING FAILED")

    # Δημιουργία αναφοράς για το /scan
    lines = [
        "🚀 NEXUS SCANNER REPORT",
        "",
        f"🌍 Αγώνες στις 6 χώρες: {len(supported_events)}",
        f"🚨 Νέα alerts: {sent_count}",
        "",
    ]

    if not supported_events:
        lines.append("Δεν βρέθηκαν αγώνες στις επιλεγμένες χώρες.")

    for event in supported_events[:15]:
        lines.append(
            f"⚽ {event['name']}\n"
            f"🌍 {event['country']}\n"
            f"🏆 {event['league']}"
        )
        lines.append("")

    if not signals:
        lines.append(
            "📊 Δεν εντοπίστηκε κίνηση που να περνάει "
            "τα αρχικά όρια ειδοποίησης."
        )

    if previous_data:
        lines.append(
            "📡 Οι μετρήσεις αποθηκεύτηκαν για σύγκριση "
            "στο επόμενο scan."
        )

    return "\n".join(lines)


if __name__ == "__main__":
    print("NEXUS SCANNER ENGINE READY")
