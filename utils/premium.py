"""
utils/premium.py - Premium plans (no ads, unlimited links) paid with FamPay / any UPI app through FamGateway.

Flow
  1. a user hits the ad gate / the daily limit / "Verified" screen and sees  💎 GO PREMIUM  (a Telegram Mini App button)
  2. /premium (utils/premium_page.py, OUR OWN page - not FamGateway's checkout page) shows the plans
  3. /api/prem/create  -> POST https://famgateway.in/api/create-order  (header X-Api-Key)  -> UPI intent + QR + exact amount
  4. the page shows app buttons (PhonePe, Google Pay, Paytm ...), the QR and the UPI ID, and polls /api/prem/status
  5. FamGateway calls  POST /famgateway/webhook  (HMAC-SHA256 signed)  -> settle() -> Premium is ON, the user gets a
     message, and when he was waiting at an ad gate the files he asked for are delivered at once
     (/api/prem/status also asks FamGateway directly every few seconds, so a lost webhook is not a lost sale)

Rules
  * Premium members: no ad gate, no cooldown, and (Panel -> Premium -> Unlimited) no daily link limit
  * a payment is NEVER lost: an order that expired or was replaced by a newer one is still settled when its money arrives
  * settle() is atomic (find_one_and_update on the order) -> a webhook retry / a poll + a webhook can never add the days twice
  * renewals are added AFTER the current expiry, so no paid day is ever lost
  * turning Premium OFF in the panel only hides the buy buttons - members keep what they paid for
"""
import asyncio
import datetime as dt
import json
import logging
import os
import time

from aiohttp import ClientSession, ClientTimeout, web
from telegram import InlineKeyboardButton as B, InlineKeyboardMarkup as M, WebAppInfo
from telegram.error import TelegramError

import config
from database import db
from database.db import settings as S
from utils import premium_core as C
from utils import support as SUP
from utils.premium_page import LOGOS, PAGE
from utils.ui import esc, head, hl

log = logging.getLogger(__name__)

ORDER_TTL = 300        # FamGateway orders live 5 minutes
GRACE = 45             # seconds after that we still wait for a late confirmation before showing "expired"
POLL_GAP = 4           # min seconds between two FamGateway status calls of one order (they lock below 3 s)
CACHE_TTL = 20         # seconds a member's expiry is cached (every link open asks)
BTN_TEXT = "💎 GO PREMIUM"

_cache: dict = {}      # uid -> (checked_at, prem_until)
_rate: dict = {}
_creates: dict = {}
_tasks: set = set()

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
LOGO_EXT = {"png": "image/png", "svg": "image/svg+xml", "webp": "image/webp", "jpg": "image/jpeg", "jpeg": "image/jpeg"}


class FamError(Exception):
    """FamGateway refused / could not be reached."""


# ------------------------------------------------------------------ settings
def api_key() -> str:
    return config.FAMGATEWAY_API_KEY or str(S.get("prem_api_key") or "").strip()


def _keys() -> list:
    """Keys a webhook signature may be made with (API key and / or the separate Secret key)."""
    return [k for k in (config.FAMGATEWAY_SECRET, str(S.get("prem_secret") or "").strip(), api_key()) if k]


def plans() -> list:
    return C.clean_plans(S.get("prem_plans"))


def mini_app_ready() -> bool:
    return config.BASE_URL.startswith("https://")


def ready() -> bool:
    """Premium can be sold right now (owner turned it ON, API key is set, public https URL exists)."""
    return bool(S.get("prem_enabled") and api_key() and mini_app_ready())


def webhook_url() -> str:
    return f"{config.BASE_URL}/famgateway/webhook"


def unlimited() -> bool:
    return bool(S.get("prem_unlimited"))


# ------------------------------------------------------------------ buttons used by the other screens
def button(text: str = BTN_TEXT):
    return B(text, web_app=WebAppInfo(url=f"{config.BASE_URL}/premium"))


def row(text: str = BTN_TEXT) -> list:
    """[[💎 GO PREMIUM]] when Premium is on sale, else [] -> keyboard rows += premium.row()"""
    return [[button(text)]] if ready() else []


def attach(existing, text: str = BTN_TEXT):
    r = row(text)
    if not r:
        return existing
    rows = [list(x) for x in existing.inline_keyboard] if existing is not None else []
    return M(rows + r)


async def attach_for(uid: int, existing):
    """Keyboard + the Premium button: '💎 GO PREMIUM' for everybody, '💎 MY PREMIUM' for members."""
    member = await is_active(uid)
    if not ready() and not member:
        return existing
    rows = [list(x) for x in existing.inline_keyboard] if existing is not None else []
    return M(rows + [[button("💎 MY PREMIUM" if member else BTN_TEXT)]])


async def status_line(uid: int) -> str:
    """'💎 PREMIUM ▸ 23 DAYS LEFT' for members, '' for everybody else."""
    end = await until(uid)
    return f"💎 PREMIUM ▸ <b>{C.days_left(end, time.time())}</b> DAYS LEFT" if end > time.time() else ""


# ------------------------------------------------------------------ membership
async def until(uid: int, fresh: bool = False) -> float:
    """Unix time Premium ends (0 = never was / revoked). Cached for a few seconds."""
    now = time.time()
    hit = _cache.get(uid)
    if hit and not fresh and now - hit[0] < CACHE_TTL:
        return hit[1]
    doc = await db.users_col.find_one({"_id": uid}, {"prem_until": 1})
    val = float((doc or {}).get("prem_until") or 0)
    _cache[uid] = (now, val)
    if len(_cache) > 20000:
        _cache.clear()
    return val


async def is_active(uid: int) -> bool:
    return await until(uid) > time.time()


async def grant(uid: int, days: int) -> float:
    """Add `days` of Premium (after the current expiry when still active). Atomic. Returns the new expiry."""
    now, secs = time.time(), int(days) * C.DAY
    flags = {"prem_warn": False, "prem_exp": False}
    r = await db.users_col.update_one({"_id": uid, "prem_until": {"$gt": now}},
                                      {"$inc": {"prem_until": secs}, "$set": flags})
    if not r.modified_count:                                  # not a member (or expired): starts now
        await db.users_col.update_one(
            {"_id": uid}, {"$set": {"prem_until": now + secs, **flags},
                           "$setOnInsert": {"joined": now, "banned": False, "blocked": False}}, upsert=True)
    _cache.pop(uid, None)
    return await until(uid, fresh=True)


async def revoke(uid: int):
    await db.users_col.update_one({"_id": uid}, {"$set": {"prem_until": 0, "prem_exp": True}})
    _cache.pop(uid, None)


async def active_count() -> int:
    return await db.users_col.count_documents({"prem_until": {"$gt": time.time()}})


async def sales(since: float | None = None) -> tuple:
    """(paid orders, money) - everything, or only orders paid since a unix time."""
    match = {"status": "paid"}
    if since:
        match["paid_at"] = {"$gte": since}
    rows = await db.prem_col.aggregate([{"$match": match},
                                        {"$group": {"_id": None, "n": {"$sum": 1}, "rev": {"$sum": "$price"}}}]).to_list(1)
    return (int(rows[0]["n"]), float(rows[0]["rev"])) if rows else (0, 0.0)


async def last_sales(n: int = 5) -> list:
    return await db.prem_col.find({"status": "paid"}).sort("paid_at", -1).limit(n).to_list(n)


# ------------------------------------------------------------------ FamGateway
async def fg_create(order_id: str, amount, name: str) -> dict:
    """POST /api/create-order -> {order_id, payable_amount, upi_id, qr_url, upi_intent, ...}"""
    body = {"order_id": order_id, "amount": float(amount), "customer_name": (name or "Telegram user")[:60],
            "webhook_url": webhook_url()}
    try:
        async with ClientSession(timeout=ClientTimeout(total=15)) as s:
            async with s.post(f"{config.FAMGATEWAY_URL}/api/create-order", json=body,
                              headers={"X-Api-Key": api_key(), "Content-Type": "application/json"}) as r:
                status = r.status
                try:
                    data = await r.json(content_type=None)
                except Exception:
                    data = None
    except Exception as e:
        raise FamError(f"gateway unreachable ({type(e).__name__})")
    if status != 200 or not isinstance(data, dict) or data.get("status") != "success" \
            or not isinstance(data.get("data"), dict) or not str(data["data"].get("upi_intent", "")).startswith("upi://"):
        msg = (data or {}).get("message") if isinstance(data, dict) else ""
        raise FamError(str(msg or f"HTTP {status}")[:120])
    return data["data"]


def _sdk_status(order_id: str):
    """Order status through the official SDK (it knows the status endpoint). Needs:  pip install famgateway"""
    from famgateway import FamGateway
    st = FamGateway(api_key=api_key(), timeout=10).get_status(order_id)
    return {"paid": bool(getattr(st, "is_paid", False)), "expired": bool(getattr(st, "is_expired", False)),
            "utr": getattr(st, "utr", None), "sender": getattr(st, "sender_name", None)}


async def fg_status(order_id: str):
    """{'paid','expired','utr','sender'} or None when the SDK is missing / FamGateway did not answer."""
    try:
        return await asyncio.to_thread(_sdk_status, order_id)
    except ImportError:
        log.warning("famgateway SDK not installed - relying on webhooks only (pip install famgateway)")
    except Exception as e:
        log.debug("FamGateway status check failed: %s", e)
    return None


# ------------------------------------------------------------------ orders
def view(o: dict) -> dict:
    """What the payment page may see of an order."""
    intent = str(o.get("intent") or "")
    qr = str(o.get("qr") or "")
    return {"order": o["_id"], "plan": o.get("plan_name", ""), "days": o["days"], "price": o["price"],
            "payable": o.get("payable") or o["price"], "upi_id": o.get("upi_id") or "",
            "q": intent.split("?", 1)[1] if intent.startswith("upi://") and "?" in intent else "",
            "qr": qr if qr.startswith("https://") else "", "exp": o["exp"], "now": time.time()}


async def create_order(uid: int, name: str, plan_id: str) -> dict:
    """Order for `plan_id` -> view(). Re-opening the page re-uses the unpaid order of the same plan.
    Raises ValueError('plan' | 'rate') or FamError."""
    plan = next((p for p in plans() if p["id"] == plan_id), None)
    if not plan:
        raise ValueError("plan")
    now = time.time()
    cur = await db.prem_col.find_one({"uid": uid, "status": "pending", "plan": plan["id"], "price": plan["price"],
                                      "exp": {"$gt": now + 60}})
    if cur:
        return view(cur)
    hits = [t for t in _creates.get(uid, []) if now - t < 3600]
    if len(hits) >= 10:
        raise ValueError("rate")
    hits.append(now)
    _creates[uid] = hits
    if len(_creates) > 20000:
        _creates.clear()

    oid = C.new_order_id()
    data = await fg_create(oid, plan["price"], f"{name} ({uid})")
    try:
        payable = float(data.get("payable_amount") or plan["price"])
    except (TypeError, ValueError):
        payable = float(plan["price"])
    await db.prem_col.update_many({"uid": uid, "status": "pending"}, {"$set": {"status": "cancelled"}})
    doc = {"_id": oid, "uid": uid, "plan": plan["id"], "plan_name": plan["name"], "days": plan["days"],
           "price": plan["price"], "payable": payable, "status": "pending", "created": now, "exp": now + ORDER_TTL,
           "last_poll": 0.0, "upi_id": str(data.get("upi_id") or "")[:80], "intent": str(data["upi_intent"])[:1000],
           "qr": str(data.get("qr_url") or "")[:500],
           "expire_at": dt.datetime.fromtimestamp(now + 86400, dt.timezone.utc)}
    await db.prem_col.insert_one(doc)
    return view(doc)


async def settle(bot, oid: str, utr=None, sender=None, via: str = "webhook") -> bool:
    """Mark the order paid and switch Premium on - exactly once, whoever sees the payment first."""
    now = time.time()
    o = await db.prem_col.find_one_and_update(
        {"_id": oid, "status": {"$in": ["pending", "expired", "cancelled"]}},
        {"$set": {"status": "paid", "paid_at": now, "utr": str(utr or "")[:30], "payer": str(sender or "")[:60], "via": via},
         "$unset": {"expire_at": ""}})
    if not o:
        return False                                           # unknown order, or already settled
    new_until = await grant(o["uid"], o["days"])
    await db.stat_inc(prem_sales=1, prem_rev=float(o["price"]))
    task = asyncio.create_task(_after_paid(bot, o, new_until))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return True


async def _after_paid(bot, o: dict, new_until: float):
    uid = o["uid"]
    perks = "NO ADS" + (" · NO DAILY LIMIT" if unlimited() else "")
    try:
        await bot.send_message(uid, head("💎", "Premium Activated",
                                         f"PLAN ▸ <b>{esc(o.get('plan_name', ''))}</b> · {o['days']} DAYS\n"
                                         f"VALID TILL ▸ <b>{C.fmt_date(new_until)}</b>\n\n" + hl(perks + ". ENJOY.")))
    except TelegramError as e:
        log.info("Premium message to %s failed: %s", uid, e)
    try:
        await bot.send_message(config.OWNER_ID, head("💰", "New Premium Sale",
                                                     f"<b>{C.money(o['price'])}</b> · {esc(o.get('plan_name', ''))} · {o['days']} DAYS\n"
                                                     f"USER ▸ <code>{uid}</code> · UTR ▸ <code>{esc(o.get('utr') or '-')}</code>"))
    except TelegramError:
        pass
    try:                                                       # he was waiting at an ad gate -> send his files now
        s = await db.ads_col.find_one_and_update({"uid": uid, "status": "open", "exp": {"$gt": time.time()}},
                                                 {"$set": {"status": "done", "done_at": time.time()}})
        if s:
            from utils import ads
            await ads._deliver_after_ad(bot, s)
    except Exception:
        log.exception("Delivery after Premium purchase failed")


async def check(bot, o: dict) -> str:
    """'paid' | 'pending' | 'expired'. Asks FamGateway directly (at most every POLL_GAP s per order)."""
    if o["status"] == "paid":
        return "paid"
    now = time.time()
    if o["status"] == "pending":
        got = await db.prem_col.find_one_and_update(
            {"_id": o["_id"], "status": "pending", "last_poll": {"$lte": now - POLL_GAP}}, {"$set": {"last_poll": now}})
        if got:
            st = await fg_status(o["_id"])
            if st and st["paid"]:
                await settle(bot, o["_id"], st.get("utr"), st.get("sender"), via="poll")
        fresh = await db.prem_col.find_one({"_id": o["_id"]}) or o
        if fresh["status"] == "paid":
            return "paid"
        if now > fresh["exp"] + GRACE:
            await db.prem_col.update_one({"_id": o["_id"], "status": "pending"}, {"$set": {"status": "expired"}})
            return "expired"
        return "pending"
    fresh = await db.prem_col.find_one({"_id": o["_id"]}) or o
    return "paid" if fresh["status"] == "paid" else "expired"


# ------------------------------------------------------------------ Mini App API
def _limited(uid: int) -> bool:
    now = time.time()
    hits = [t for t in _rate.get(uid, []) if now - t < 60]
    hits.append(now)
    _rate[uid] = hits
    if len(_rate) > 20000:
        _rate.clear()
    return len(hits) > 120


async def _auth(request):
    from utils.ads import validate_init_data              # lazy: utils.ads imports this module
    try:
        body = await request.json()
    except Exception:
        raise web.HTTPBadRequest(text="bad json")
    user = validate_init_data(str(body.get("initData", "")))
    if not user:
        raise web.HTTPUnauthorized(text="bad init data")
    if _limited(user["id"]):
        raise web.HTTPTooManyRequests(text="slow down")
    return body, user


def _reply(**kw):
    return web.json_response(kw, headers={"Cache-Control": "no-store"})


async def api_init(request):
    body, user = await _auth(request)
    uid, now, on = user["id"], time.time(), ready()
    end = await until(uid, fresh=True)
    pend = None
    if on:
        o = await db.prem_col.find_one({"uid": uid, "status": "pending", "exp": {"$gt": now + 15}})
        pend = view(o) if o else None
    return _reply(ok=True, on=on, plans=plans() if on else [], until=end, left=C.days_left(end, now), now=now,
                  pending=pend, unlimited=unlimited(), support=SUP.url() or "")


async def api_create(request):
    body, user = await _auth(request)
    if not ready():
        return _reply(ok=False, error="off")
    try:
        order = await create_order(user["id"], str(user.get("first_name") or "")[:40], str(body.get("plan", ""))[:20])
    except ValueError as e:
        return _reply(ok=False, error=str(e))
    except FamError as e:
        log.warning("FamGateway create-order failed: %s", e)
        return _reply(ok=False, error="gateway")
    return _reply(ok=True, **order)


async def api_status(request):
    body, user = await _auth(request)
    o = await db.prem_col.find_one({"_id": str(body.get("order", ""))[:40]})
    if not o or o["uid"] != user["id"]:
        raise web.HTTPForbidden(text="not your order")
    state = await check(request.app["bot"], o)
    if state == "paid":
        end = await until(user["id"], fresh=True)
        return _reply(ok=True, state="paid", until=end, left=C.days_left(end, time.time()))
    return _reply(ok=True, state=state, left=max(0, int(o["exp"] - time.time())))


# ------------------------------------------------------------------ FamGateway webhook
async def webhook(request):
    raw = await request.read()
    if not C.verify_signature(raw, request.headers.get("X-FamGateway-Signature", ""), _keys()):
        log.warning("FamGateway webhook rejected: bad signature (if your dashboard shows a separate Secret Key, "
                    "set it in Panel -> Premium -> Secret Key)")
        raise web.HTTPUnauthorized(text="invalid signature")
    try:
        data = json.loads(raw)
    except ValueError:
        raise web.HTTPBadRequest(text="bad json")
    if time.time() - float(S.get("prem_last_webhook") or 0) > 60:
        await S.set("prem_last_webhook", time.time())
    if C.paid_payload(data):
        oid = str(data.get("order_id", ""))[:40]
        o = await db.prem_col.find_one({"_id": oid})
        if o and C.amount_ok(data.get("amount"), o["price"]):
            await settle(request.app["bot"], oid, data.get("utr"), data.get("sender_upi") or data.get("sender_name"))
        elif o:
            log.warning("FamGateway webhook for %s paid %s but the plan costs %s - NOT activated", oid, data.get("amount"), o["price"])
    return web.json_response({"status": "acknowledged"})


# ------------------------------------------------------------------ page + logos
def _boot_json() -> str:
    return json.dumps({"support": SUP.url() or ""}).replace("</", "<\\/")


async def page(request):
    return web.Response(text=PAGE.replace("__BOOT__", _boot_json()), content_type="text/html", charset="utf-8", headers={
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer"})


async def logo(request):
    """App / UPI logos of the payment page. Drop your own file in static/logos/<name>.png|svg|webp to replace a built-in one."""
    name = request.match_info["name"]
    if name not in LOGOS:
        raise web.HTTPNotFound()
    for ext, mime in LOGO_EXT.items():
        p = os.path.join(STATIC, "logos", f"{name}.{ext}")
        if os.path.isfile(p):
            return web.FileResponse(p, headers={"Content-Type": mime, "Cache-Control": "public, max-age=3600"})
    return web.Response(text=LOGOS[name], content_type="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


async def ok(request):
    return web.Response(text="ok")


def setup_routes(app: web.Application):
    app.router.add_get("/premium", page)
    app.router.add_get("/assets/pay/{name:[a-z]{2,12}}", logo)
    app.router.add_post("/api/prem/init", api_init)
    app.router.add_post("/api/prem/create", api_create)
    app.router.add_post("/api/prem/status", api_status)
    app.router.add_post("/famgateway/webhook", webhook)
    app.router.add_get("/famgateway/webhook", ok)             # open it in a browser to check the URL is reachable


# ------------------------------------------------------------------ expiry notices
async def _notify_expiry(bot, doc: dict, now: float, ended: bool):
    uid, end = doc["_id"], float(doc["prem_until"])
    text = (head("⌛", "Premium Ended", "YOUR PREMIUM HAS ENDED. ADS AND THE DAILY LIMIT ARE BACK.") if ended else
            head("⏳", "Premium Ending Soon",
                 f"YOUR PREMIUM ENDS ON <b>{C.fmt_date(end)}</b> ({C.days_left(end, now)} DAY LEFT).\n"
                 "RENEW NOW - THE NEW DAYS ARE ADDED AFTER IT ENDS."))
    try:
        await bot.send_message(uid, text, reply_markup=attach(None, "💎 RENEW PREMIUM" if not ended else BTN_TEXT))
    except TelegramError:
        pass
    await db.users_col.update_one({"_id": uid}, {"$set": {"prem_exp" if ended else "prem_warn": True}})


async def expiry_loop(bot):
    """Every 15 min: one reminder 24 h before the end, one notice when it ended."""
    await asyncio.sleep(60)
    while True:
        try:
            now = time.time()
            soon = db.users_col.find({"prem_until": {"$gt": now, "$lte": now + C.DAY}, "prem_warn": {"$ne": True}}, {"prem_until": 1})
            for doc in await soon.to_list(200):
                await _notify_expiry(bot, doc, now, ended=False)
                await asyncio.sleep(0.05)
            gone = db.users_col.find({"prem_until": {"$gt": 0, "$lte": now}, "prem_exp": {"$ne": True}}, {"prem_until": 1})
            for doc in await gone.to_list(200):
                await _notify_expiry(bot, doc, now, ended=True)
                await asyncio.sleep(0.05)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Premium expiry loop")
        await asyncio.sleep(900)
