def calculate_risk(odds_drop=0, volume_share=0, volume_increase=0, source_confirmations=1):
    """Transparent heuristic score; it is not a trained ML model."""
    score = 0
    if odds_drop >= 15:
        score += 40
    elif odds_drop >= 8:
        score += 25
    elif odds_drop >= 5:
        score += 10

    if volume_share >= 0.90:
        score += 25
    elif volume_share >= 0.80:
        score += 15
    elif volume_share >= 0.65:
        score += 8

    if volume_increase >= 1000:
        score += 20
    elif volume_increase >= 500:
        score += 12
    elif volume_increase >= 250:
        score += 6

    if source_confirmations >= 2:
        score += 15

    score = min(score, 100)
    level = "CRITICAL" if score >= 90 else "HIGH" if score >= 75 else "MEDIUM" if score >= 50 else "LOW"
    return {"risk_score": score, "risk_level": level}
