"""
tests/test_ads_postback.py - Monetag postback hardening: valued-only, per-attempt ymid, same user, brute-force guard.
Run:  python tests/test_ads_postback.py
"""
import asyncio, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "test_ads_rotation.py"), encoding="utf-8").read()
exec(compile(src.split("async def main():")[0], "test_ads_rotation_preamble", "exec"))

class _Resp:
    def __init__(self, text="", status=200, **kw): self.text, self.status = text, status
class _Exc(Exception):
    def __init__(self, text="", **kw): self.text = text
class web:
    Response = _Resp
    HTTPForbidden = HTTPTooManyRequests = _Exc
ads.web = web

S._data.update(ads_enabled=True, ads_ag_enabled=False, ads_postback=True, ads_pb_valued=True, ads_block_adblock=False,
               ads_dl_enabled=False, ads_secret="sec")
ads.zone = lambda: "13042"

class R:
    def __init__(self, q, ip="1.2.3.4"):
        self.query, self.headers, self.remote = q, {"X-Forwarded-For": ip}, ip

async def pb(ymid, ev="impression", rev="valued", tid=None, secret="sec", ip="1.2.3.4"):
    q = {"secret": secret, "ymid": ymid, "event_type": ev, "reward_event_type": rev, "zone_id": "13042",
         "sub_zone_id": "1", "estimated_price": "0.001"}
    if tid is not None: q["telegram_id"] = str(tid)
    try:
        return await ads.postback(R(q, ip))
    except _Exc as e:
        return e

async def fresh():
    s = await new_gate(1); use_session(s["_id"])
    a = await ads.api_attempt(req())
    await db.ads_col.update_one({"_id": s["_id"]}, {"$set": {"prov": "monetag"}})   # force the SDK network
    return s["_id"], a

async def seen(sid):
    return bool((await db.ads_col.find_one({"_id": sid})).get("ad_seen"))

async def main():
    print("1) ymid carries the attempt number")
    sid, a = await fresh()
    check(a["ymid"] == f"{sid}01", f"ymid = {a['ymid']}")

    print("2) only a VALUED impression unlocks")
    await pb(a["ymid"], ev="click", rev="valued", tid=UID);            check(not await seen(sid), "click does NOT verify")
    await pb(a["ymid"], ev="impression", rev="non_valued", tid=UID);   check(not await seen(sid), "non_valued impression does NOT verify")
    await pb(a["ymid"], ev="impression", rev="valued", tid=UID + 1);   check(not await seen(sid), "valued impression of ANOTHER telegram user does NOT verify")
    await pb(sid, ev="impression", rev="valued", tid=UID);             check(not await seen(sid), "ymid without attempt number does NOT verify")
    await pb(a["ymid"], ev="impression", rev="valued", tid=UID);       check(await seen(sid), "valued impression of this user + attempt verifies")

    print("3) stale postback of an older attempt")
    sid, a1 = await fresh()
    await db.ads_col.update_one({"_id": sid}, {"$set": {"attempt_started": time.time() - 5, "outcome_n": 1}})
    a2 = await ads.api_attempt(req())
    await db.ads_col.update_one({"_id": sid}, {"$set": {"prov": "monetag"}})
    check(a2["ymid"] == f"{sid}02", "second attempt -> suffix 02")
    await pb(a1["ymid"], tid=UID)
    check(not await seen(sid), "late postback of attempt 1 can NOT confirm attempt 2")
    await pb(a2["ymid"], tid=UID)
    check(await seen(sid), "postback of attempt 2 does")

    print("4) a postback can not confirm a non-Monetag attempt")
    sid, a = await fresh()
    await db.ads_col.update_one({"_id": sid}, {"$set": {"prov": "adsgram"}})
    await pb(a["ymid"], tid=UID)
    check(not await seen(sid), "valued impression for an Adsgram attempt is ignored")

    print("5) legacy switch")
    S._data["ads_pb_valued"] = False
    sid, a = await fresh()
    await pb(a["ymid"], ev="click", rev="", tid=UID)
    check(await seen(sid), "legacy mode: click unlocks (weak, off by default)")
    S._data["ads_pb_valued"] = True

    print("6) brute force on the secret")
    codes = []
    for i in range(22):
        r = await pb("x", secret="wrong", ip="9.9.9.9")
        codes.append(type(r).__name__)
    check(codes[0] == "_Exc" and codes[-1] == "_Exc", "wrong secret rejected")
    ads._bad_secret.clear()
    for i in range(20): await pb("x", secret="wrong", ip="8.8.8.8")
    r = await pb("x", secret="sec", ip="8.8.8.8")
    check(isinstance(r, _Exc), "after 20 wrong secrets the IP is blocked even with the right one")

    print()
    print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(main())
