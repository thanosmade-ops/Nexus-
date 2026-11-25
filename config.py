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
}

SCAN_INTERVAL = 60
REQUEST_TIMEOUT = 25

# Matched volume thresholds (same unit/currency returned by Betwatch).
MIN_VOLUME = 800.0
REPEAT_VOLUME = 1000.0
MIN_ODDS = 1.70
MIN_MARKET_SHARE = 0.80

# Odds movement between consecutive scanner observations.
ODDS_DROP_WARNING = 8.0
ODDS_DROP_CRITICAL = 15.0

# Alerts are deliberately limited to avoid flooding Telegram.
ALERT_COOLDOWN_MINUTES = 15
ALERT_LEVELS = ("HIGH", "CRITICAL")
ENABLE_TELEGRAM_ALERTS = True

LOG_LEVEL = "INFO"
DB_FILENAME = "nexus_data.db"
