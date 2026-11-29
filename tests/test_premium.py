"""
tests/test_premium.py - Premium (FamGateway) logic. Reuses the stubs + in-memory Mongo of test_channel_opts.py.
Run:  python3 tests/test_premium.py
"""
import asyncio, copy, hashlib, hmac, json, os, sys, time
from unittest.mock import AsyncMock, MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "test_channel_opts.py"), encoding="utf-8").read()
exec(compile(src.split("fails = []")[0], "preamble", "exec"))

# --- fake Mongo additions: $gt, $unset, $setOnInsert
_old_match, _old_apply = _match, _apply
def _match2(doc, flt):
    for k, cond in flt.items():
        if isinstance(cond, dict) and "$gt" in cond:
            v = doc.get(k)
            if not (v is not None and v > cond["$gt"]): return False
            rest = {kk: vv for kk, vv in cond.items() if kk != "$gt"}
            if rest and not _old_match(doc, {k: rest}): return False
            others = {kk: vv for kk, vv in flt.items() if kk != k}
            return _match2(doc, others) if others else True
    return _old_match(doc, flt)
def _apply2(doc, upd):
    _old_apply(doc, upd)
    for k in upd.get("$unset", {}): doc.pop(k, None)
_match, _apply = _match2, _apply2
globals().update(_match=_match2, _apply=_apply2)

async def _upd(self, flt, upd, upsert=False):
    for doc in self.d.values():
        if _match2(doc, flt):
            before = copy.deepcopy(doc); _apply2(doc, upd)
            return MagicMock(modified_count=1)
    if upsert and "_id" in flt:
        doc = {"_id": flt["_id"]}; _apply2(doc, upd); self.d[doc["_id"]] = doc
    return MagicMock(modified_count=0)
async def _foau(self, flt, upd, **kw):
    for doc in self.d.values():
        if _match2(doc, flt):
            before = copy.deepcopy(doc); _apply2(doc, upd); return before
async def _fo(self, flt=None, proj=None, **kw):
    for doc in self.d.values():
        if _match2(doc, flt or {}): return copy.deepcopy(doc)
Col.update_one, Col.find_one_and_update, Col.find_one = _upd, _foau, _fo
for n in ("prem_col", "users_col", "ads_col", "stats_col"):
    setattr(db, n, Col())

from utils import premium as P, premium_core as C  # noqa
config.FAMGATEWAY_API_KEY = "k" * 32
S._data.update(prem_enabled=True, prem_unlimited=True)
S.set = AsyncMock()

fails = []
def ok(cond, name):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond: fails.append(name)

# ---- core
ok(C.clean_plans([])[1]["best"] and len(C.clean_plans(None)) == 3, "empty plans -> defaults")
ok(C.parse_plan_line("Monthly | 30 | 79 | best") == {"id": "monthly", "name": "Monthly", "days": 30, "price": 79, "best": True}, "plan line parses")
ok(C.parse_plan_line("x | 0 | 5") is None and C.parse_plan_line("x | 5 | 0") is None, "bad plans rejected")
raw = b'{"status":"paid","order_id":"PM1"}'
sig = hmac.new(b"secret", raw, hashlib.sha256).hexdigest()
ok(C.verify_signature(raw, sig, ["x", "secret"]) and not C.verify_signature(raw, sig, ["x"]) and not C.verify_signature(raw, "", ["secret"]), "HMAC check")
ok(C.paid_payload({"status": "paid"}) and C.paid_payload({"status": "success"}) and not C.paid_payload({"status": "pending"}), "paid payloads")
ok(C.amount_ok("79.01", 79) and C.amount_ok(None, 79) and not C.amount_ok("50", 79), "amount check")
ok(C.extend_until(1000 + 5 * 86400, 1000, 30) == 1000 + 35 * 86400 and C.extend_until(0, 1000, 1) == 1000 + 86400, "renewal adds after expiry")

async def main():
    now = time.time()
    # ---- grant / renew / revoke
    e1 = await P.grant(7, 30)
    e2 = await P.grant(7, 30)
    ok(abs(e1 - (now + 30 * 86400)) < 5 and abs(e2 - e1 - 30 * 86400) < 1, "grant then renew stacks days")
    ok(await P.is_active(7), "member active")
    await P.revoke(7)
    ok(not await P.is_active(7), "revoke works")

    # ---- settle is idempotent
    bot = MagicMock(); bot.send_message = AsyncMock()
    await db.prem_col.insert_one({"_id": "PMX", "uid": 9, "plan": "monthly", "plan_name": "Monthly", "days": 30, "price": 79,
                                  "status": "pending", "exp": now + 200, "last_poll": 0.0})
    r1 = await P.settle(bot, "PMX", "123", "a@b")
    r2 = await P.settle(bot, "PMX", "123", "a@b")
    await asyncio.sleep(0.05)
    ok(r1 and not r2, "second settle does nothing")
    ok(abs(await P.until(9, fresh=True) - (now + 30 * 86400)) < 5, "days added once")
    ok(bot.send_message.await_count >= 2, "user + owner notified")

    # ---- a cancelled / expired order that gets paid is still settled
    await db.prem_col.insert_one({"_id": "PMY", "uid": 10, "plan": "w", "plan_name": "W", "days": 7, "price": 29, "status": "cancelled", "exp": now - 900})
    ok(await P.settle(bot, "PMY") and await P.is_active(10), "late payment of an old order still counts")

    # ---- gate + delivery bypass
    link = {"_id": "tok", "ids": [1]}
    ok(await ads.gate(bot, 9, link) is False, "ads.gate skips Premium member")
    ok(P.row() and P.row()[0][0].web_app is not None, "premium button is a web_app")

    # ---- webhook end to end
    class Req:
        def __init__(s, body, sig): s._b, s.headers, s.app = body, {"X-FamGateway-Signature": sig}, {"bot": bot}
        async def read(s): return s._b
    await db.prem_col.insert_one({"_id": "PMZ", "uid": 11, "plan": "m", "plan_name": "M", "days": 30, "price": 79, "status": "pending", "exp": now + 200})
    body = json.dumps({"event": "payment.success", "status": "paid", "order_id": "PMZ", "amount": "79.00", "utr": "42"}).encode()
    P.web.json_response = lambda d, **k: d
    class Unauth(Exception):
        def __init__(self, *a, **k): pass
    P.web.HTTPUnauthorized = Unauth
    try:
        await P.webhook(Req(body, "bad")); bad = False
    except Unauth: bad = True
    ok(bad and not await P.is_active(11), "bad signature rejected")
    good = hmac.new(config.FAMGATEWAY_API_KEY.encode(), body, hashlib.sha256).hexdigest()
    res = await P.webhook(Req(body, good)); await asyncio.sleep(0.05)
    ok(res == {"status": "acknowledged"} and await P.is_active(11), "signed webhook activates Premium")
    body2 = json.dumps({"status": "paid", "order_id": "PMW", "amount": "5"}).encode()
    await db.prem_col.insert_one({"_id": "PMW", "uid": 12, "plan": "m", "plan_name": "M", "days": 30, "price": 79, "status": "pending", "exp": now + 200})
    await P.webhook(Req(body2, hmac.new(config.FAMGATEWAY_API_KEY.encode(), body2, hashlib.sha256).hexdigest()))
    ok(not await P.is_active(12), "under-paid webhook does NOT activate")

asyncio.run(main())
print("\nFAILED: %s" % fails if fails else "\nALL PASSED")
sys.exit(1 if fails else 0)
