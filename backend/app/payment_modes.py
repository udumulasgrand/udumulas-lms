from typing import Optional

from fastapi import HTTPException

PAYMENT_MODE_ALIASES = {
    "cash": "cash",
    "card": "card",
    "credit_card": "card",
    "debit_card": "card",
    "upi": "upi",
    "bhim": "upi",
    "phonepe": "phonepe",
    "phone_pe": "phonepe",
    "phone_pay": "phonepe",
    "gpay": "gpay",
    "google_pay": "gpay",
    "paytm": "paytm",
    "online": "online",
    "online_transfer": "online",
    "bank": "bank_transfer",
    "bank_transfer": "bank_transfer",
    "banktransfer": "bank_transfer",
    "neft": "bank_transfer",
    "imps": "bank_transfer",
    "rtgs": "bank_transfer",
}

ALLOWED_PAYMENT_MODES = sorted(set(PAYMENT_MODE_ALIASES.values()))


def normalize_payment_mode(value: Optional[str], *, field_name: str = "payment_mode") -> str:
    """Normalize and validate payment mode values used by the UI/API.

    This prevents direct API calls from creating inconsistent report buckets like
    "invalidpay" while still accepting common India payment aliases.
    """
    raw = (value or "cash").strip().lower().replace(" ", "_").replace("-", "_")
    normalized = PAYMENT_MODE_ALIASES.get(raw)
    if not normalized:
        allowed = ", ".join(ALLOWED_PAYMENT_MODES)
        raise HTTPException(status_code=400, detail=f"Invalid {field_name}. Use one of: {allowed}.")
    return normalized
