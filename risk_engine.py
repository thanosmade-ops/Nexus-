
# NEXUS SCANNER - RISK ENGINE

def calculate_risk(
    odds_drop=0,
    turnover_ratio=1,
    asian_line_change=0,
    source_confirmations=1
):
    score = 0

    # Odds movement
    if odds_drop >= 15:
        score += 35
    elif odds_drop >= 8:
        score += 20
    elif odds_drop >= 5:
        score += 10

    # Turnover activity
    if turnover_ratio >= 5:
        score += 30
    elif turnover_ratio >= 3:
        score += 20
    elif turnover_ratio >= 2:
        score += 10

    # Asian handicap movement
    if abs(asian_line_change) >= 1:
        score += 20
    elif abs(asian_line_change) >= 0.5:
        score += 10

    # Independent source confirmations
    if source_confirmations >= 2:
        score += 15

    score = min(score, 100)

    if score >= 90:
        level = "CRITICAL"
    elif score >= 75:
        level = "HIGH"
    elif score >= 50:
        level = "MEDIUM"
    else:
        level = "LOW"

    return {
        "risk_score": score,
        "risk_level": level
    }


if __name__ == "__main__":
    result = calculate_risk(
        odds_drop=12,
        turnover_ratio=4,
        asian_line_change=0.5,
        source_confirmations=2
    )

    print("NEXUS RISK ENGINE:", result)
