def contains_phrase(text: str | None, phrase: str) -> bool:
    if not text:
        return False
    return phrase.lower() in text.lower()


def decide_action(
    confidence: float | None,
    order_amount: int = 0,
    sentiment: str = "neutral",
    order_status: str = "",
    delivery_confirmed: bool = True,
    customer_claim: str = "",
    consecutive_failures: int = 0,
) -> dict:
    """Deterministic multi-signal escalation policy (no early short-circuit)."""
    signals: list[str] = []
    norm_sentiment = (sentiment or "neutral").strip().lower()

    if confidence is None or confidence < 0.7:
        signals.append("LOW_CONFIDENCE")

    if order_amount > 2000 and norm_sentiment == "angry":
        signals.append("HIGH_VALUE_ANGRY")

    has_conflict = (
        order_status.lower() == "out_for_delivery"
        and not delivery_confirmed
        and contains_phrase(customer_claim, "not received")
    )
    if has_conflict:
        signals.append("DELIVERY_CONFLICT")

    if consecutive_failures >= 2:
        signals.append("DOWNSTREAM_REPEATED_FAILURE")

    context = {
        "confidence": confidence,
        "amount": order_amount,
        "sentiment": norm_sentiment,
        "conflict": has_conflict,
        "consecutive_failures": consecutive_failures,
    }

    if signals:
        return {
            "action": "ESCALATE",
            "reason": ", ".join(signals),
            "context": context,
        }

    return {"action": "AUTO_ANSWER", "context": context}