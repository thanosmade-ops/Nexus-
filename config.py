
# ==================================
# NEXUS SCANNER - CONFIGURATION
# ==================================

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

# Scanner settings
SCAN_INTERVAL = 60

# Odds movement detection
ODDS_DROP_WARNING = 8.0
ODDS_DROP_CRITICAL = 15.0

# Market monitoring
MONITOR_MARKETS = [
    "1X2",
    "Over/Under",
    "Asian Handicap",
]

# Suspicious activity thresholds
MIN_ODDS_MOVEMENT = 5.0
HIGH_RISK_SCORE = 75
CRITICAL_RISK_SCORE = 90

# Alert settings
ENABLE_TELEGRAM_ALERTS = True
ALERT_LEVELS = [
    "HIGH",
    "CRITICAL",
]

# Logging
LOG_LEVEL = "INFO"

print("NEXUS SCANNER CONFIG LOADED")
