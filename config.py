
"""Central configuration for NEXUS SCANNER."""

COUNTRIES = {
    "CO": "Colombia",
    "PY": "Paraguay",
    "IN": "India",
    "GR": "Greece",
    "EC": "Ecuador",
    "MX": "Mexico",
    "UG": "Uganda",
    "KE": "Kenya",
    "ID": "Indonesia",
}

SCAN_INTERVAL = 60
REQUEST_TIMEOUT = 25

MIN_VOLUME = 800.0
REPEAT_VOLUME = 1000.0
MIN_ODDS = 1.70
MIN_MARKET_SHARE = 0.80

ODDS_DROP_WARNING = 8.0
ODDS_DROP_CRITICAL = 15.0

ALERT_COOLDOWN_MINUTES = 15
ALERT_LEVELS = ("HIGH", "CRITICAL")
ENABLE_TELEGRAM_ALERTS = True

# Settlement checks run separately from the live scanner.
SETTLEMENT_INTERVAL = 60

LOG_LEVEL = "INFO"
DB_FILENAME = "nexus_data.db"
