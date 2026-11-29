"""
tests/test_ads_directlink.py - Direct-Link ads (Monetag / Adsterra): server-side 15 s rule.
Run:  python tests/test_ads_directlink.py
"""
import asyncio, copy, os, sys, time
from unittest.mock import AsyncMock, MagicMock

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, "test_ads_rotation.py"), encoding="utf-8").read()
exec(compile(src.split("async def main():")[0], "test_ads_rotation_preamble", "exec"))   # stubs + helpers

# aiohttp is a stub in these offline tests -> give utils.ads tiny real stand-ins for Response / HTTPFound
class _Resp:
    def __init__(self, text="", status=200, **kw):
        self.text, self.status = text, status

class _Found(Exception):
    def __init__(self, location, headers=None):
        self.location = location

class _web:
    Response = _Resp
    HTTPFound = _Found
web = _web
ads.web = web

S._data.update(ads_enabled=True, ads_ag_enabled=False, ads_postback=True, ads_block_adblock=False,
               ads_dl_enabled=True, ads_dl_mt="https://mt.example/direct?z=1", ads_dl_as="https://ast.example/abc",
               ads_dl_secs=15)
ads.zone = lambda: ""            # direct-link ONLY setup


def check_raises_redirect(coro_result):
    return isinstance(coro_result, web.HTTPFound)


async def run_go(tok):
    r = req(); r.match_info = {"tok": tok}
    try:
        resp = await ads.go(r)
        return resp
    except web.HTTPFound as e:
        return e


async def main():
    print("1) settings")
    check(ads.providers() == ["mtdl", "asdl"], f"providers = {ads.providers()}")
    S._data["ads_dl_secs"] = 5
    check(ads.dl_secs() == 15, "wait can never be set below 15 s")
    S._data["ads_dl_secs"] = 30
    check(ads.dl_secs() == 30, "wait can be raised")
    S._data["ads_dl_secs"] = 15
    S._data["ads_dl_as"] = "http://insecure.example"
    check(ads.providers() == ["mtdl"], "non-https direct link is ignored")
    S._data["ads_dl_as"] = "https://ast.example/abc"
    seq = [ads.pick_provider(k, ["mtdl", "asdl"]) for k in range(4)]
    check(seq == ["mtdl", "asdl", "mtdl", "asdl"], f"round-robin {seq}")

    print("2) full happy path")
    s = await new_gate(1)
    sid = s["_id"]; use_session(sid)
    a = await ads.api_attempt(req())
    check(a["ok"] and a["prov"] in ads.DL_PROVS and a["secs"] == 15, f"attempt -> {a['prov']}")
    v = await ads.api_dl_verify(req())
    check(v["state"] == "not_opened", f"verify before opening the link -> {v['state']}")
    c = await ads.api_claim(req())
    check(not c["ok"] and c["state"] == "not_verified", "claim before opening is refused")
    o = await ads.api_dl_open(req())
    check(o["ok"] and "/go/" in o["url"], "server hands out OUR tracking url, not the raw direct link")
    tok = o["url"].rsplit("/go/", 1)[1]
    resp = await run_go(tok)
    check(isinstance(resp, web.HTTPFound) and resp.location.startswith("https://"), f"/go redirects to the direct link")
    d = await db.ads_col.find_one({"_id": sid})
    check(d["dl_at"] > 0, "server stamped the click time")
    v = await ads.api_dl_verify(req())
    check(v["state"] == "early", f"verify straight after the click -> {v['state']}")
    check((await db.ads_col.find_one({"_id": sid}))["dl_at"] == 0.0, "coming back early THROWS AWAY the clock")
    c = await ads.api_claim(req())
    check(not c["ok"], "claim after an early return is refused")
    await run_go(tok)                                       # must open the link again
    first = (await db.ads_col.find_one({"_id": sid}))["dl_at"]
    check(first > 0, "re-opening starts a fresh clock")
    await run_go(tok)
    check((await db.ads_col.find_one({"_id": sid}))["dl_at"] == first, "extra clicks keep the FIRST click time")

    print("3) 14 s is not enough, 15 s is")
    await db.ads_col.update_one({"_id": sid}, {"$set": {"dl_at": time.time() - 14}})
    v = await ads.api_dl_verify(req())
    check(v["state"] == "early", f"14 s -> {v['state']}")
    await db.ads_col.update_one({"_id": sid}, {"$set": {"dl_at": time.time() - 15.5}})
    v = await ads.api_dl_verify(req())
    check(v["state"] == "ready", f"15.5 s -> {v['state']}")
    c = await ads.api_claim(req())
    check(c["ok"] and c["state"] == "done", f"claim after verify -> {c['state']}")

    print("3b) strict away mode")
    S._data["ads_dl_strict"] = True
    s = await new_gate(1); sid = s["_id"]; use_session(sid)
    await ads.api_attempt(req()); o = await ads.api_dl_open(req()); tok = o["url"].rsplit("/go/", 1)[1]
    await run_go(tok)
    await db.ads_col.update_one({"_id": sid}, {"$set": {"dl_at": time.time() - 20}})
    v = await ads.api_dl_verify(req({"away": 2}))
    check(v["state"] == "early", "20 s passed but app was away only 2 s -> early")
    await run_go(tok)
    await db.ads_col.update_one({"_id": sid}, {"$set": {"dl_at": time.time() - 20}})
    v = await ads.api_dl_verify(req({"away": 16}))
    check(v["state"] == "ready", "20 s passed and app was away 16 s -> ready")
    S._data["ads_dl_strict"] = False

    print("4) bypass attempts")
    s = await new_gate(1)
    sid = s["_id"]; use_session(sid)
    a = await ads.api_attempt(req())
    await db.ads_col.update_one({"_id": sid}, {"$set": {"attempt_started": time.time() - 60}})
    r = await ads.api_shown(req())
    check(r["state"] == "no_attempt", "client 'shown' call is ignored for a direct-link ad")
    c = await ads.api_claim(req())
    check(not c["ok"], "shown + claim does not unlock files")
    f = await ads.api_fail(req({"reason": "timeout"}))
    check(f["state"] == "no_attempt", "client 'fail' (no-fill) can not be abused on a direct-link ad")
    await db.ads_col.update_one({"_id": sid}, {"$set": {"ad_seen": True, "shown": True}})   # e.g. a forged postback
    c = await ads.api_claim(req())
    check(not c["ok"], "ad_seen / shown alone never verify a direct-link ad (needs dl_ok)")
    bad = await run_go("does-not-exist-123")
    check(isinstance(bad, web.Response) and bad.status == 410, "unknown /go token -> 410")
    # a new attempt must wipe the old click
    await db.ads_col.update_one({"_id": sid}, {"$set": {"outcome_n": 1, "attempts": 1}})
    await db.ads_col.update_one({"_id": sid}, {"$set": {"attempt_started": time.time() - 5}})
    a2 = await ads.api_attempt(req())
    d = await db.ads_col.find_one({"_id": sid})
    check(a2["ok"] and d["dl_at"] == 0.0 and not d["dl_ok"], "new attempt resets click time + dl_ok")

    print("5) two ads in one gate")
    s = await new_gate(2)
    sid = s["_id"]; use_session(sid)
    for n in (1, 2):
        a = await ads.api_attempt(req())
        o = await ads.api_dl_open(req()); tok = o["url"].rsplit("/go/", 1)[1]
        await run_go(tok)
        await db.ads_col.update_one({"_id": sid}, {"$set": {"dl_at": time.time() - 16}})
        v = await ads.api_dl_verify(req())
        check(v["state"] == "ready", f"ad {n} verified")
        c = await ads.api_claim(req())
        check(c["ok"] and c["state"] == ("next" if n == 1 else "done"), f"ad {n} claim -> {c['state']}")
        if n == 1:
            await asyncio.sleep(1.1)          # ATTEMPT_GAP

    print()
    print("ALL OK" if not fails else f"{len(fails)} FAILED: {fails}")
    sys.exit(1 if fails else 0)

asyncio.run(main())
