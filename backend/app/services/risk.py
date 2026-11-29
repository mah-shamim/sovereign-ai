def score_transaction(tx: dict) -> tuple[int, list[str]]:
    # Transparent demo heuristics only. Not a production fraud model or regulatory decision.
    score, reasons = 0, []
    if tx["amount"] >= 500_000:
        score += 35; reasons.append("High transaction amount threshold")
    if tx["country"] not in {"BD"}:
        score += 20; reasons.append("Cross-border transaction requires review")
    if tx["channel"].lower() in {"unknown", "unverified"}:
        score += 30; reasons.append("Unverified channel")
    if tx["amount"] >= 100_000 and tx["channel"].lower() == "cash":
        score += 15; reasons.append("Large cash transaction")
    return min(score,100), reasons
