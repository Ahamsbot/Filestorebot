"""
utils/premium_core.py - pure helpers of the Premium feature (no Telegram / MongoDB / aiohttp here, so it is
trivial to test). Everything that touches the outside world lives in utils/premium.py.

  plans        clean_plans()      validate / normalise the plan list kept in the panel settings
  webhook      verify_signature() HMAC-SHA256 of the RAW body, header  X-FamGateway-Signature
               paid_payload()     does this webhook say "paid"?
               amount_ok()        the paid amount must cover the plan price
  time         extend_until()     renewal adds days AFTER the current expiry (never loses paid days)
               days_left() / fmt_date() / money()
"""
import datetime as dt
import hashlib
import hmac
import re
import secrets
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
DAY = 86400

DEFAULT_PLANS = [
    {"id": "weekly", "name": "Weekly", "days": 7, "price": 29},
    {"id": "monthly", "name": "Monthly", "days": 30, "price": 79, "best": True},
    {"id": "quarterly", "name": "Quarterly", "days": 90, "price": 199},
]
MAX_PLANS = 6
PAID_WORDS = {"paid", "success", "successful", "captured", "completed", "complete"}


# ------------------------------------------------------------------ plans
def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", str(name).lower()).strip("-")[:16]
    return s or "plan"


def _num(v):
    """int when whole, else float with 2 decimals; None when not a usable positive number."""
    try:
        x = float(str(v).replace("₹", "").replace(",", "").strip())
    except (TypeError, ValueError):
        return None
    if x != x or x in (float("inf"), float("-inf")) or x < 1 or x > 100000:
        return None
    x = round(x, 2)
    return int(x) if x == int(x) else x


def clean_plan(raw) -> dict | None:
    """One plan dict {id, name, days, price[, best]} or None when invalid."""
    if not isinstance(raw, dict):
        return None
    name = re.sub(r"\s+", " ", str(raw.get("name") or "")).strip()[:20]
    try:
        days = int(raw.get("days"))
    except (TypeError, ValueError):
        return None
    price = _num(raw.get("price"))
    if not name or not 1 <= days <= 3650 or price is None:
        return None
    plan = {"id": slug(raw.get("id") or name), "name": name, "days": days, "price": price}
    if raw.get("best"):
        plan["best"] = True
    return plan


def clean_plans(raw) -> list:
    """Valid plans only, unique ids, at most MAX_PLANS, one 'best'. Empty / broken settings -> the defaults."""
    out, seen = [], set()
    for item in raw if isinstance(raw, list) else []:
        p = clean_plan(item)
        if p and p["id"] not in seen:
            seen.add(p["id"])
            out.append(p)
    if not out:
        out = [dict(p) for p in DEFAULT_PLANS]
    out = out[:MAX_PLANS]
    best = [p for p in out if p.get("best")]
    for p in best[1:]:
        p.pop("best", None)
    return out


def parse_plan_line(text: str) -> dict | None:
    """'Monthly | 30 | 79'  or  'Monthly | 30 | 79 | best'  ->  plan dict (None when it does not parse)."""
    parts = [p.strip() for p in re.split(r"[|,;]", text or "") if p.strip()]
    if len(parts) < 3:
        return None
    return clean_plan({"name": parts[0], "days": parts[1], "price": parts[2],
                       "best": len(parts) > 3 and parts[3].lower() in ("best", "popular", "yes", "1", "true")})


# ------------------------------------------------------------------ webhook
def verify_signature(raw: bytes, signature: str, keys) -> bool:
    """HMAC-SHA256(raw body, key) as hex == X-FamGateway-Signature, for ANY of the given keys.
    (FamGateway's docs name the API key in one place and the Secret key in another, so both are accepted.)"""
    sig = (signature or "").strip().lower()
    if sig.startswith("sha256="):
        sig = sig[7:]
    if not sig or not raw:
        return False
    ok = False
    for k in keys:
        if not k:
            continue
        calc = hmac.new(str(k).encode(), raw, hashlib.sha256).hexdigest()
        ok = hmac.compare_digest(calc, sig) or ok
    return ok


def paid_payload(data) -> bool:
    if not isinstance(data, dict):
        return False
    if str(data.get("status", "")).strip().lower() in PAID_WORDS:
        return True
    return str(data.get("event", "")).strip().lower() in ("payment.success", "payment.paid", "order.paid")


def amount_ok(paid, price) -> bool:
    """The webhook amount (when present) must cover the plan price. A +0.01 'micro-paisa' is fine, less is not."""
    if paid in (None, ""):
        return True
    try:
        return float(str(paid).replace(",", "")) + 0.005 >= float(price)
    except (TypeError, ValueError):
        return False


# ------------------------------------------------------------------ time / text
def extend_until(current: float, now: float, days: int) -> float:
    """New expiry: renewal is added after the current expiry when still active, otherwise after now."""
    return max(float(current or 0), float(now)) + int(days) * DAY


def days_left(until: float, now: float) -> int:
    """Whole days still left, rounded UP (23 h left = 1 day). 0 when expired."""
    left = float(until or 0) - float(now)
    return 0 if left <= 0 else int(-(-left // DAY))


def fmt_date(ts: float) -> str:
    return dt.datetime.fromtimestamp(float(ts), IST).strftime("%d %b %Y")


def money(x) -> str:
    x = float(x or 0)
    return f"₹{int(x)}" if x == int(x) else f"₹{x:.2f}"


def new_order_id() -> str:
    """Our own order id: 'PM' + 16 hex. Unique per order, also the only thing the payment page needs to poll."""
    return "PM" + secrets.token_hex(8).upper()
