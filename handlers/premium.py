"""
handlers/premium.py - Panel -> 💰 Monetization -> 💎 Premium (owner only).

  turn ON / OFF          sell Premium (OFF only hides the buy buttons - members keep what they paid for)
  💳 Plans               add / edit / remove plans  ("Name | Days | Price | best")
  🔑 API Key / 🔐 Secret FamGateway credentials (the typed message is deleted right after it is saved)
  ♾ Unlimited            members also skip the daily link limit
  ➕ Grant / ➖ Revoke    give or take Premium by hand (gifts, refunds, support)
  📈 Sales               today / 7 days / 30 days / all time + the last sales
  📡 Webhook             the URL FamGateway calls (sent with every order, nothing to paste in the dashboard)
"""
import datetime as dt
import logging
import re
import time

from telegram.error import TelegramError

import config
from database import db
from database.db import settings as S
from handlers.admin import action, ask, done, show, state, warn
from utils import premium
from utils import premium_core as C
from utils.helpers import owner_only
from utils.keyboards import grid, kb, nm, ub
from utils.ui import ago, esc, head, hl, note, onoff

log = logging.getLogger(__name__)


def _mask(key: str) -> str:
    key = key or ""
    return "NOT SET" if not key else (key[:4] + "…" + key[-4:] if len(key) > 10 else "••••")


def _since_today() -> float:
    return dt.datetime.combine(dt.datetime.now(db.LIMIT_TZ).date(), dt.time.min, tzinfo=db.LIMIT_TZ).timestamp()


# ------------------------------------------------------------------ main screen
@action("prem")
@owner_only
async def a_prem(update, context, args):
    msg, a = "", (args[0] if args else "")
    if a == "t":
        if not S.get("prem_enabled") and not premium.api_key():
            msg = "⚠️ SET THE FAMGATEWAY API KEY FIRST."
        elif not S.get("prem_enabled") and not premium.mini_app_ready():
            msg = "⚠️ BASE_URL MUST BE A PUBLIC HTTPS URL."
        else:
            await S.set("prem_enabled", not S.get("prem_enabled"))
    elif a == "unl":
        await S.set("prem_unlimited", not S.get("prem_unlimited"))
    elif a == "key":
        env = "\n⚠️ <code>FAMGATEWAY_API_KEY</code> IS SET IN .ENV AND WINS OVER THIS." if config.FAMGATEWAY_API_KEY else ""
        await ask(update, context, "prem_key",
                  head("🔑", "API Key", f"NOW ▸ <code>{_mask(premium.api_key())}</code>\n\n"
                                        "SEND YOUR <b>FAMGATEWAY API KEY</b> (famgateway.in → API KEYS). THE MESSAGE IS DELETED AFTER SAVING." + env))
        return
    elif a == "sec":
        await ask(update, context, "prem_sec",
                  head("🔐", "Secret Key", f"NOW ▸ <code>{_mask(str(S.get('prem_secret') or ''))}</code>\n\n"
                                           "ONLY IF YOUR FAMGATEWAY DASHBOARD SHOWS A SEPARATE <b>SECRET KEY</b>: SEND IT. "
                                           "SEND <code>-</code> TO CLEAR. WEBHOOKS SIGNED WITH THE API KEY ARE ALWAYS ACCEPTED."))
        return
    elif a == "plans":
        await show_plans(update)
        return
    elif a == "grant":
        await ask(update, context, "prem_grant",
                  head("➕", "Grant Premium", "SEND <code>USER_ID DAYS</code>\nEXAMPLE ▸ <code>123456789 30</code>"))
        return
    elif a == "rev":
        await ask(update, context, "prem_rev", head("➖", "Revoke Premium", "SEND THE <b>USER ID</b> TO REMOVE PREMIUM FROM."))
        return
    elif a == "sales":
        await show_sales(update)
        return
    elif a == "hook":
        await show_hook(update)
        return
    await show_main(update, msg)


async def show_main(update, msg: str = ""):
    on = bool(S.get("prem_enabled"))
    n, rev = await premium.sales()
    _, rev30 = await premium.sales(time.time() - 30 * 86400)
    warns = []
    if not config.BASE_URL.startswith("https://"):
        warns.append("BASE_URL MUST BE A PUBLIC HTTPS URL.")
    if not premium.api_key():
        warns.append("FAMGATEWAY API KEY IS NOT SET.")
    elif on and not S.get("prem_last_webhook"):
        warns.append("NO WEBHOOK RECEIVED YET. MAKE A <b>₹1</b> TEST PLAN AND BUY IT YOURSELF.")
    text = (note(msg) + head("💎", "Premium",
                             f"STATUS ▸ <b>{onoff(on)}</b> · MEMBERS ▸ <b>{await premium.active_count()}</b>\n"
                             f"SALES ▸ <b>{n}</b> · <b>{C.money(rev)}</b> (30 DAYS ▸ <b>{C.money(rev30)}</b>)\n"
                             f"LAST WEBHOOK ▸ <b>{ago(S.get('prem_last_webhook'))}</b>")
            + "".join(f"\n⚠️ {w}" for w in warns))
    await show(update, text,
               kb([[ub("🔕 Turn OFF" if on else "🔔 Turn ON", "adm:prem:t")]]
                  + grid([("💳 Plans", "adm:prem:plans"), ("📈 Sales", "adm:prem:sales"),
                          ("🔑 API Key", "adm:prem:key"), ("🔐 Secret", "adm:prem:sec"),
                          (f"♾ Unlimited: {onoff(S.get('prem_unlimited'))}", "adm:prem:unl"), ("📡 Webhook", "adm:prem:hook"),
                          ("➕ Grant", "adm:prem:grant"), ("➖ Revoke", "adm:prem:rev")]),
                  ub("🔙 Back", "adm:monet")))


# ------------------------------------------------------------------ plans
@action("premplan")
@owner_only
async def a_premplan(update, context, args):
    a = args[0] if args else ""
    msg = ""
    plans = premium.plans()
    if a == "add":
        await ask(update, context, "prem_plan",
                  head("➕", "Add / Edit Plan",
                       "SEND <code>NAME | DAYS | PRICE</code>\nADD <code>| best</code> FOR THE <b>BEST VALUE</b> BADGE.\n"
                       "THE SAME NAME EDITS THAT PLAN.\n\nEXAMPLE ▸ <code>Monthly | 30 | 79 | best</code>"))
        return
    if a == "del" and len(args) > 1:
        left = [p for p in plans if p["id"] != args[1]]
        if len(left) == len(plans):
            msg = "⚠️ PLAN NOT FOUND."
        elif not left:
            msg = "⚠️ KEEP AT LEAST ONE PLAN (OR TURN PREMIUM OFF)."
        else:
            await S.set("prem_plans", left)
            msg = "✅ PLAN REMOVED."
    elif a == "def":
        await S.set("prem_plans", [])
        msg = "✅ DEFAULT PLANS RESTORED."
    await show_plans(update, msg)


async def show_plans(update, msg: str = ""):
    plans = premium.plans()
    lines = "\n".join(f"{i}) <b>{esc(p['name'])}</b> · {p['days']} D · <b>{C.money(p['price'])}</b>" + (" · ⭐ BEST" if p.get("best") else "")
                      for i, p in enumerate(plans, 1))
    await show(update, note(msg) + head("💳", "Plans", lines + f"\n\nMAX {C.MAX_PLANS} PLANS. MINIMUM PRICE ₹1 (USE A ₹1 PLAN TO TEST)."),
               kb(grid([(f"➕ Add / Edit", "adm:premplan:add"), ("♻️ Defaults", "adm:premplan:def")]
                       + [nm(f"🗑 {p['name']}", f"adm:premplan:del:{p['id']}") for p in plans]),
                  ub("🔙 Back", "adm:prem")))


@state("prem_plan")
async def st_prem_plan(update, context):
    plan = C.parse_plan_line(update.effective_message.text or "")
    if not plan:
        await warn(update, "SEND <code>NAME | DAYS | PRICE</code> - EXAMPLE <code>Monthly | 30 | 79</code> (DAYS 1-3650, PRICE ₹1+).")
        return
    plans = premium.plans()
    if plan.get("best"):
        for p in plans:
            p.pop("best", None)
    idx = next((i for i, p in enumerate(plans) if p["id"] == plan["id"]), None)
    if idx is None:
        if len(plans) >= C.MAX_PLANS:
            await warn(update, f"MAX {C.MAX_PLANS} PLANS. REMOVE ONE FIRST.")
            return
        plans.append(plan)
    else:
        plans[idx] = plan
    await S.set("prem_plans", C.clean_plans(plans))
    await done(update, context, f"✅ PLAN SAVED ▸ <b>{esc(plan['name'])}</b> · {plan['days']} D · {C.money(plan['price'])}", "premplan:list")


# ------------------------------------------------------------------ credentials
@state("prem_key")
async def st_prem_key(update, context):
    key = (update.effective_message.text or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.\-]{16,200}", key):
        await warn(update, "THAT DOES NOT LOOK LIKE AN API KEY. COPY IT FROM famgateway.in → API KEYS.")
        return
    await S.set("prem_api_key", key)
    await done(update, context, f"✅ API KEY SAVED ▸ <code>{_mask(key)}</code>", "prem")
    try:
        await update.effective_message.delete()                  # do not leave the key in the chat
    except TelegramError:
        pass


@state("prem_sec")
async def st_prem_sec(update, context):
    sec = (update.effective_message.text or "").strip()
    if sec != "-" and not re.fullmatch(r"[A-Za-z0-9_.\-]{8,200}", sec):
        await warn(update, "SEND THE SECRET KEY, OR <code>-</code> TO CLEAR IT.")
        return
    await S.set("prem_secret", "" if sec == "-" else sec)
    await done(update, context, "✅ SECRET CLEARED." if sec == "-" else f"✅ SECRET SAVED ▸ <code>{_mask(sec)}</code>", "prem")
    try:
        await update.effective_message.delete()
    except TelegramError:
        pass


# ------------------------------------------------------------------ grant / revoke
@state("prem_grant")
async def st_prem_grant(update, context):
    m = re.fullmatch(r"(\d{5,15})\s+(\d{1,4})", (update.effective_message.text or "").strip())
    if not m or not 1 <= int(m.group(2)) <= 3650:
        await warn(update, "SEND <code>USER_ID DAYS</code> - EXAMPLE <code>123456789 30</code>.")
        return
    uid, days = int(m.group(1)), int(m.group(2))
    end = await premium.grant(uid, days)
    sent = True
    try:
        await context.bot.send_message(uid, head("💎", "Premium Added", f"<b>{days} DAYS</b> OF PREMIUM WERE ADDED.\n"
                                                                         f"VALID TILL ▸ <b>{C.fmt_date(end)}</b>"))
    except TelegramError:
        sent = False
    await done(update, context, f"✅ <b>{days} DAYS</b> ADDED TO <code>{uid}</code> · TILL <b>{C.fmt_date(end)}</b>"
                                + ("" if sent else "\n⚠️ THE USER COULD NOT BE MESSAGED (HE NEVER STARTED / BLOCKED THE BOT)."), "prem")


@state("prem_rev")
async def st_prem_rev(update, context):
    t = (update.effective_message.text or "").strip()
    if not re.fullmatch(r"\d{5,15}", t):
        await warn(update, "SEND THE USER ID (DIGITS ONLY).")
        return
    uid = int(t)
    was = await premium.is_active(uid)
    await premium.revoke(uid)
    await done(update, context, f"✅ PREMIUM REMOVED FROM <code>{uid}</code>." if was else f"ℹ️ <code>{uid}</code> HAD NO ACTIVE PREMIUM.", "prem")


# ------------------------------------------------------------------ sales + webhook
async def show_sales(update):
    now = time.time()
    rows = [("TODAY", await premium.sales(_since_today())), ("7 DAYS", await premium.sales(now - 7 * 86400)),
            ("30 DAYS", await premium.sales(now - 30 * 86400)), ("ALL TIME", await premium.sales())]
    body = "\n".join(f"{name} ▸ <b>{C.money(rev)}</b> · {n} SALE{'' if n == 1 else 'S'}" for name, (n, rev) in rows)
    last = await premium.last_sales(5)
    if last:
        body += "\n\n" + "\n".join(f"{ago(o.get('paid_at'))} · <b>{C.money(o['price'])}</b> · {esc(o.get('plan_name', ''))} · <code>{o['uid']}</code>" for o in last)
    await show(update, head("📈", "Premium Sales", body), kb(grid([("🔄 Refresh", "adm:prem:sales"), ("🔙 Back", "adm:prem")])))


async def show_hook(update):
    await show(update, head("📡", "Webhook",
                            f"URL ▸ <code>{esc(premium.webhook_url())}</code>\n\n"
                            "NOTHING TO PASTE IN FAMGATEWAY: THE URL IS SENT WITH EVERY ORDER.\n"
                            "TO TEST, OPEN IT IN A BROWSER - IT MUST SAY <b>ok</b>.\n\n"
                            + hl("IF PAYMENTS ARE NOT DETECTED, SEND THE SECRET KEY OF YOUR FAMGATEWAY DASHBOARD WITH 🔐 SECRET.")),
               kb(grid([("🔙 Back", "adm:prem")])))
