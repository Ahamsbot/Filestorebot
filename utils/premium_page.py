"""utils/premium_page.py - OUR OWN Premium payment page (Telegram Mini App served at /premium) + the app / UPI logos.

Same look as the landing page (utils/home.py) and the ad-blocker / Private-DNS page (utils/ads_page.py):
light sky blue, round home.png on top, white card, "Always Online" footer, Baloo Bhai 2 in different weights
(400 fine print, 500 text, 600 labels, 700 buttons, 800 titles + prices).
No FamGateway page is used: plans -> pay (app buttons / QR / UPI ID) -> done are all drawn here; only the order is
created and checked through the FamGateway API (utils/premium.py).

Logos: LOGOS holds simple built-in marks. To use the OFFICIAL logo of an app just copy a file named like the key into
static/logos/  (phonepe.png, gpay.png, paytm.png, bhim.png, cred.png, fampay.png, amazonpay.png, upi.png - also .svg / .webp);
it replaces the built-in one automatically, nothing else to change.
"""


def _tile(inner: str, bg: str = "#fff") -> str:
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 96 96"><rect width="96" height="96" rx="22" fill="%s"/>%s</svg>'
            % (bg, inner))


_F = 'font-family="Arial,Helvetica,sans-serif"'
LOGOS = {
    "upi": _tile(f'<text x="38" y="58" text-anchor="middle" {_F} font-size="31" font-weight="800" font-style="italic" fill="#3b3b3b">UPI</text>'
                 '<path d="M66 33l11 15-11 15h-9l11-15-11-15z" fill="#ed752e"/><path d="M78 33l11 15-11 15h-9l11-15-11-15z" fill="#097939"/>'),
    "phonepe": _tile(f'<text x="48" y="62" text-anchor="middle" {_F} font-size="44" font-weight="800" fill="#fff">पे</text>', "#5f259f"),
    "gpay": _tile(f'<text x="48" y="58" text-anchor="middle" {_F} font-size="52" font-weight="800" fill="#4285f4">G</text>'
                  f'<text x="48" y="80" text-anchor="middle" {_F} font-size="17" font-weight="700" fill="#5f6368">Pay</text>'),
    "paytm": _tile(f'<text x="48" y="57" text-anchor="middle" {_F} font-size="25" font-weight="800">'
                   '<tspan fill="#002e6e">pay</tspan><tspan fill="#00b9f1">tm</tspan></text>'),
    "bhim": _tile('<path d="M24 28l9-6h12l-9 6zM42 28l9-6h12l-9 6z" fill="#f26a21"/><path d="M60 28l9-6h4l-9 6z" fill="#0a9b4a"/>'
                  f'<text x="48" y="62" text-anchor="middle" {_F} font-size="26" font-weight="800" fill="#24456f">BHIM</text>'),
    "cred": _tile(f'<text x="48" y="58" text-anchor="middle" {_F} font-size="25" font-weight="800" letter-spacing="2" fill="#fff">CRED</text>', "#0d0d0d"),
    "fampay": _tile(f'<text x="48" y="60" text-anchor="middle" {_F} font-size="34" font-weight="800" fill="#ffd000">fam</text>', "#111"),
    "amazonpay": _tile(f'<text x="48" y="43" text-anchor="middle" {_F} font-size="19" font-weight="800" fill="#232f3e">amazon</text>'
                       f'<text x="48" y="62" text-anchor="middle" {_F} font-size="19" font-weight="800" fill="#232f3e">pay</text>'
                       '<path d="M25 70q23 12 46 0" fill="none" stroke="#ff9900" stroke-width="4" stroke-linecap="round"/>'),
}

PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="referrer" content="no-referrer">
<meta name="theme-color" content="#9bd7fa">
<title>Go Premium</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Baloo+Bhai+2:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<script src="https://telegram.org/js/telegram-web-app.js"></script>
<style>
  :root{--sky:#87cefa;--sky2:#5bb7ef;--sky-d:#2b8fd8;--ink:#12354d;--muted:#4d7088;--line:#b5defa;--bg1:#eaf6fe;--bg2:#c9e8fb;--ok:#1f9d63;--gold1:#ffe9a8;--gold2:#f6b93b}
  *{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
  html,body{margin:0;min-height:100%}
  body{min-height:100vh;color:var(--ink);font-family:"Baloo Bhai 2",system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;font-weight:500;
    line-height:1.4;background:linear-gradient(180deg,var(--bg1),var(--bg2)) fixed;overflow-x:hidden;position:relative}
  .sky{position:fixed;inset:0 0 auto 0;height:340px;pointer-events:none;z-index:0;
    background:linear-gradient(180deg,#9bd7fa 0%,rgba(155,215,250,.55) 45%,rgba(234,246,254,0) 100%)}
  .sky i{position:absolute;border-radius:50%;background:#fff;opacity:.55}
  .sky i:nth-child(1){width:150px;height:46px;left:-40px;top:70px}
  .sky i:nth-child(2){width:110px;height:34px;right:-24px;top:120px;opacity:.45}
  .sky i:nth-child(3){width:80px;height:26px;left:62%;top:36px;opacity:.35}
  main{position:relative;z-index:1;max-width:440px;margin:0 auto;display:flex;flex-direction:column;align-items:center;
    padding:max(26px,env(safe-area-inset-top)) 16px max(24px,env(safe-area-inset-bottom))}
  .ringwrap{width:min(34vw,128px);aspect-ratio:1;border-radius:50%;padding:4px;background:#fff;position:relative;z-index:2;
    box-shadow:0 0 0 4px var(--sky2),0 14px 30px rgba(35,120,180,.25);animation:up .5s ease both}
  .ring{width:100%;height:100%;border-radius:50%;overflow:hidden;background:#dff1fd}
  .ring img{width:100%;height:100%;object-fit:cover;display:block}
  .card{width:100%;margin-top:-46px;padding:60px 18px 20px;border-radius:26px;background:#fff;border:1px solid var(--line);text-align:center;
    box-shadow:0 14px 36px rgba(43,143,216,.16);animation:up .55s .08s ease both}
  .noimg .card{margin-top:0;padding-top:22px}
  .hide{display:none!important}
  h1{margin:6px 0 0;font-weight:800;font-size:clamp(1.9rem,9vw,2.35rem);line-height:1.08;letter-spacing:-.2px}
  h1 span{background:linear-gradient(100deg,#4db3f0,#1f7cc6);-webkit-background-clip:text;background-clip:text;color:transparent}
  .sub{margin:6px auto 0;max-width:340px;color:var(--muted);font-weight:500;font-size:1.06rem;line-height:1.35}
  .chip{display:inline-flex;align-items:center;gap:6px;padding:2px 12px 3px 9px;border-radius:999px;
    background:linear-gradient(180deg,var(--gold1),#ffdd7a);border:1px solid #f2cf6c;color:#6a4700;font-weight:800;font-size:.78rem;letter-spacing:1.4px;text-transform:uppercase}
  .chip svg{width:15px;height:15px}
  .perks{list-style:none;margin:14px 0 4px;padding:0;display:flex;flex-wrap:wrap;gap:8px;justify-content:center}
  .perks li{display:flex;align-items:center;gap:6px;padding:4px 11px 5px 8px;border-radius:999px;background:#f1f9ff;border:1px solid var(--line);
    font-weight:600;font-size:.92rem;color:var(--ink)}
  .perks svg{width:15px;height:15px;flex:none}
  .div{display:flex;align-items:center;gap:10px;margin:18px 0 10px;color:#5f819a;font-size:.8rem;font-weight:700;letter-spacing:1.6px;text-transform:uppercase}
  .div:before,.div:after{content:"";flex:1;height:1px;background:var(--line)}
  /* plans */
  .plans{display:flex;flex-direction:column;gap:12px;margin:16px 0 0;text-align:left}
  .plan{position:relative;display:flex;align-items:center;gap:12px;width:100%;padding:14px 14px 14px 13px;border-radius:18px;background:#f1f9ff;
    border:2px solid var(--line);color:var(--ink);font:inherit;cursor:pointer;text-align:left;transition:border-color .15s,background .15s,box-shadow .15s,transform .1s}
  .plan:active{transform:scale(.99)}
  .plan[aria-checked=true]{background:#fff;border-color:var(--sky-d);box-shadow:0 10px 22px rgba(43,143,216,.2)}
  .rd{flex:none;width:24px;height:24px;border-radius:50%;border:2px solid #9fcfef;background:#fff;display:grid;place-items:center}
  .rd svg{width:14px;height:14px;opacity:0;transition:opacity .15s}
  .plan[aria-checked=true] .rd{background:var(--sky-d);border-color:var(--sky-d)}
  .plan[aria-checked=true] .rd svg{opacity:1}
  .pn{font-weight:700;font-size:1.22rem;line-height:1.1}
  .pd{display:block;margin-top:2px;color:var(--muted);font-weight:500;font-size:.94rem}
  .pr{margin-left:auto;text-align:right;font-weight:800;font-size:1.7rem;line-height:1}
  .pr small{display:block;margin-top:3px;color:var(--muted);font-weight:500;font-size:.8rem}
  .tag{position:absolute;top:-11px;right:16px;padding:0 10px 1px;border-radius:999px;background:linear-gradient(180deg,#ffd466,var(--gold2));
    color:#5a3b00;font-weight:800;font-size:.7rem;letter-spacing:1px;text-transform:uppercase;box-shadow:0 3px 8px rgba(246,185,59,.35)}
  /* buttons */
  button.btn,a.btn{position:relative;overflow:hidden;display:flex;align-items:center;justify-content:center;gap:8px;width:100%;margin-top:18px;padding:13px 18px 14px;
    border:0;border-radius:15px;color:#fff;text-decoration:none;font:700 1.24rem/1.2 "Baloo Bhai 2",system-ui,sans-serif;cursor:pointer;
    background:linear-gradient(180deg,#4db3f0,#2b8fd8);box-shadow:0 8px 18px rgba(43,143,216,.32)}
  .btn:active{transform:translateY(1px);box-shadow:0 4px 10px rgba(43,143,216,.3)}
  .btn:before{content:"";position:absolute;top:0;bottom:0;left:-60%;width:40%;transform:skewX(-20deg);background:linear-gradient(90deg,transparent,rgba(255,255,255,.35),transparent);animation:shine 3.4s ease-in-out infinite}
  .btn[disabled]{opacity:.65}
  button.alt{margin-top:10px;width:100%;padding:12px;border-radius:14px;background:#fff;border:2px solid var(--sky);color:var(--ink);font:700 1.1rem/1.2 "Baloo Bhai 2",system-ui,sans-serif;cursor:pointer}
  button.alt:active{background:#eef8fe}
  .secure{display:flex;flex-direction:column;align-items:center;gap:8px;margin-top:16px;color:var(--muted);font-weight:600;font-size:.92rem}
  .secure b{display:flex;align-items:center;gap:6px;font-weight:600}
  .secure svg{width:15px;height:15px}
  .logos{display:flex;gap:8px;justify-content:center;flex-wrap:wrap}
  .logos img{width:34px;height:34px;border-radius:10px;border:1px solid #d6ebf9;background:#fff;object-fit:contain;display:block}
  /* pay */
  .top{display:flex;align-items:center;justify-content:space-between;gap:10px;text-align:left}
  .top b{display:block;font-weight:700;font-size:1.25rem;line-height:1.1}
  .top small{display:block;color:var(--muted);font-weight:500;font-size:.92rem}
  .timer{flex:none;padding:3px 12px 4px;border-radius:999px;background:#f1f9ff;border:1px solid var(--line);font-weight:800;font-size:1.05rem;color:var(--sky-d);font-variant-numeric:tabular-nums}
  .timer.low{background:#fff1ef;border-color:#f5c3bc;color:#d0453a}
  .amt{margin:14px 0 0;padding:12px 10px 10px;border-radius:18px;background:linear-gradient(180deg,#f1f9ff,#e4f3fe);border:1px solid var(--line)}
  .amt small{display:block;color:var(--muted);font-weight:600;font-size:.82rem;letter-spacing:1.4px;text-transform:uppercase}
  .amt b{display:block;font-weight:800;font-size:2.7rem;line-height:1.05;letter-spacing:-.5px}
  .amt em{display:block;margin-top:2px;font-style:normal;color:#b06a00;font-weight:600;font-size:.9rem}
  .apps{display:grid;grid-template-columns:repeat(4,1fr);gap:9px}
  .app{display:flex;flex-direction:column;align-items:center;gap:5px;padding:9px 2px 7px;border-radius:15px;text-decoration:none;color:var(--ink);background:#f1f9ff;border:1px solid var(--line);
    font-weight:600;font-size:.76rem;line-height:1.1}
  .app:active{background:#e3f3fe}
  .app img{width:46px;height:46px;border-radius:13px;display:block;object-fit:contain;background:#fff;border:1px solid #e1effa}
  .hint{margin:10px 0 0;color:#6c8ca3;font-weight:400;font-size:.86rem}
  .qr{width:182px;height:182px;margin:0 auto;padding:9px;border-radius:20px;background:#fff;border:1px solid var(--line);box-shadow:0 8px 20px rgba(43,143,216,.12)}
  .qr img{width:100%;height:100%;display:block;object-fit:contain;border-radius:10px}
  .upi{display:flex;align-items:center;gap:10px;margin-top:14px;padding:9px 10px 9px 14px;border-radius:15px;background:#f1f9ff;border:1px solid var(--line);text-align:left}
  .upi div{flex:1;min-width:0}
  .upi small{display:block;color:var(--muted);font-weight:600;font-size:.74rem;letter-spacing:1.3px;text-transform:uppercase}
  .upi b{display:block;font-weight:700;font-size:1.08rem;line-height:1.2;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
  .mini{flex:none;padding:7px 14px 8px;border:0;border-radius:11px;background:var(--sky);color:var(--ink);font:700 .98rem/1 "Baloo Bhai 2",system-ui,sans-serif;cursor:pointer}
  .mini:active{background:var(--sky2)}
  .wait{display:flex;align-items:center;gap:12px;margin-top:16px;padding:11px 14px;border-radius:15px;background:#fff;border:1px dashed #9fcfef;text-align:left}
  .wait b{display:block;font-weight:700;font-size:1.04rem;line-height:1.15}
  .wait small{display:block;color:var(--muted);font-weight:500;font-size:.84rem;line-height:1.25}
  .pulse{flex:none;width:12px;height:12px;border-radius:50%;background:var(--sky-d);animation:pl 1.3s ease-in-out infinite}
  .spin{width:40px;height:40px;margin:22px auto 6px;border-radius:50%;border:4px solid #d6eefb;border-top-color:var(--sky-d);animation:r .9s linear infinite}
  /* done / active */
  .okc{width:92px;height:92px;margin:4px auto 6px;display:block}
  .okc circle{fill:#e6f6ef;stroke:var(--ok);stroke-width:4;stroke-dasharray:290;stroke-dashoffset:290;animation:dr .6s .1s ease forwards}
  .okc path{fill:none;stroke:var(--ok);stroke-width:7;stroke-linecap:round;stroke-linejoin:round;stroke-dasharray:60;stroke-dashoffset:60;animation:dr .4s .6s ease forwards}
  .big{margin:12px auto 0;padding:10px 14px;border-radius:18px;background:linear-gradient(180deg,#f1f9ff,#e4f3fe);border:1px solid var(--line);max-width:260px}
  .big b{display:block;font-weight:800;font-size:2.5rem;line-height:1}
  .big small{display:block;margin-top:2px;color:var(--muted);font-weight:600;font-size:.9rem}
  .note{margin:14px 0 0;padding:11px 14px;border-radius:13px;background:#eef8fe;border:1px solid #cfe8f9;color:var(--muted);font-weight:500;font-size:.98rem;line-height:1.35;text-align:left}
  .on{margin-top:16px;color:var(--muted);font-size:1rem;font-weight:600}
  .on b{display:inline-block;width:8px;height:8px;border-radius:50%;background:var(--sky-d);margin-right:8px;vertical-align:1px}
  .help{margin-top:4px;color:var(--muted);font-size:.98rem;font-weight:600;text-decoration:underline;text-underline-offset:3px;background:none;border:0;font-family:inherit;cursor:pointer}
  .fine{margin-top:10px;color:#6c8ca3;font-size:.8rem;font-weight:400;text-align:center}
  @keyframes up{from{opacity:0;transform:translateY(10px)}to{opacity:1;transform:none}}
  @keyframes r{to{transform:rotate(360deg)}}
  @keyframes dr{to{stroke-dashoffset:0}}
  @keyframes pl{0%,100%{transform:scale(.8);opacity:.6}50%{transform:scale(1.15);opacity:1}}
  @keyframes shine{0%,55%{left:-60%}100%{left:130%}}
  @media (prefers-reduced-motion:reduce){*{animation:none!important}.okc circle,.okc path{stroke-dashoffset:0}}
</style>
</head>
<body>
<div class="sky"><i></i><i></i><i></i></div>
<main>
  <div class="ringwrap" id="ring"><div class="ring"><img src="/assets/home-image" alt="" width="128" height="128" onerror="document.body.classList.add('noimg');document.getElementById('ring').style.display='none'"></div></div>
  <section class="card">

    <div id="s-load"><h1>Please <span>wait</span></h1><div class="spin"></div></div>

    <div id="s-plans" class="hide">
      <span class="chip"><svg viewBox="0 0 24 24"><path fill="#b07a00" d="M3 7l4.5 4L12 4l4.5 7L21 7l-2 11H5z"/><rect x="5" y="19" width="14" height="2" rx="1" fill="#b07a00"/></svg>Premium</span>
      <h1>Go <span>Premium</span></h1>
      <p class="sub">Open every link instantly. No ads, no waiting.</p>
      <ul class="perks" id="perks"></ul>
      <div class="plans" id="plans" role="radiogroup" aria-label="Plans"></div>
      <button class="btn" id="go"></button>
      <div class="secure"><b><svg viewBox="0 0 24 24"><path fill="#1f9d63" d="M12 2l8 3v6c0 5-3.4 9.3-8 11-4.6-1.7-8-6-8-11V5z"/><path d="M8 12l3 3 5-6" fill="none" stroke="#fff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>Secure UPI payment</b>
        <div class="logos"><img src="/assets/pay/upi" alt="UPI"><img src="/assets/pay/phonepe" alt="PhonePe"><img src="/assets/pay/gpay" alt="Google Pay"><img src="/assets/pay/paytm" alt="Paytm"><img src="/assets/pay/bhim" alt="BHIM"><img src="/assets/pay/fampay" alt="FamPay"></div></div>
    </div>

    <div id="s-active" class="hide">
      <span class="chip"><svg viewBox="0 0 24 24"><path fill="#b07a00" d="M3 7l4.5 4L12 4l4.5 7L21 7l-2 11H5z"/><rect x="5" y="19" width="14" height="2" rx="1" fill="#b07a00"/></svg>Active</span>
      <h1>You are <span>Premium</span></h1>
      <div class="big"><b id="a-days">0</b><small id="a-sm">days left</small></div>
      <p class="sub" id="a-till"></p>
      <ul class="perks" id="perks2"></ul>
      <button class="btn" id="a-ext">Extend Premium</button>
      <button class="alt" id="a-close">Back to chat</button>
    </div>

    <div id="s-pay" class="hide">
      <div class="top"><div><b id="p-name"></b><small id="p-days"></small></div><div class="timer" id="p-time">05:00</div></div>
      <div class="amt"><small>Amount to pay</small><b id="p-amt"></b><em id="p-exact" class="hide"></em></div>
      <div class="div">Pay with</div>
      <div class="apps" id="apps"></div>
      <p class="hint">App did not open? Scan the QR or copy the UPI ID.</p>
      <div class="div">Scan QR</div>
      <div class="qr" id="qrbox"><img id="qr" alt="UPI QR code"></div>
      <div class="upi"><div><small>UPI ID</small><b id="p-upi"></b></div><button class="mini" id="copy">Copy</button></div>
      <div class="wait"><span class="pulse"></span><div><b>Waiting for payment…</b><small>It is detected automatically within seconds. Keep this page open.</small></div></div>
      <button class="alt" id="change">Change plan</button>
    </div>

    <div id="s-done" class="hide">
      <svg class="okc" viewBox="0 0 100 100"><circle cx="50" cy="50" r="46"/><path d="M30 52l14 14 27-30"/></svg>
      <h1>Premium <span>Activated</span></h1>
      <p class="sub" id="d-till"></p>
      <ul class="perks" id="perks3"></ul>
      <div class="note">Opening a link right now? Your files are on their way to the chat.</div>
      <button class="btn" id="d-close">Back to chat</button>
    </div>

    <div id="s-msg" class="hide">
      <h1 id="m-title"></h1>
      <p class="sub" id="m-text"></p>
      <button class="btn hide" id="m-btn"></button>
    </div>

  </section>
  <div class="on"><b></b>Always Online</div>
  <button class="help hide" id="help">Payment problem? Contact support</button>
  <div class="fine">Payments are made with UPI. Premium starts as soon as the payment is confirmed.</div>
</main>
<script>
(function(){
"use strict";
var tg = window.Telegram && window.Telegram.WebApp;
var BOOT = __BOOT__;
var $ = function(id){return document.getElementById(id)};
var SCREENS = ["s-load","s-plans","s-active","s-pay","s-done","s-msg"];
var IOS = /iP(hone|ad|od)/.test(navigator.userAgent);
var CHECK = '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="#fff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
var TICK = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="11" fill="#d9f2e6"/><path d="M7 12.5l3.5 3.5L17 9" fill="none" stroke="#1f9d63" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
var st = {plans:[], sel:null, order:null, off:0, unlimited:true, timer:0, poll:0, closeT:0};

function show(id){ SCREENS.forEach(function(s){ $(s).classList.toggle("hide", s!==id); }); window.scrollTo(0,0); }
function inr(x){ x=+x; return "\u20B9"+(x%1 ? x.toFixed(2) : x); }
function esc(s){ return String(s).replace(/[&<>"]/g,function(c){return {"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]}); }
function dateStr(ts){ return new Date(ts*1000).toLocaleDateString("en-GB",{day:"2-digit",month:"short",year:"numeric",timeZone:"Asia/Kolkata"}); }
function msg(title, text, btn, fn){
  $("m-title").innerHTML = title; $("m-text").textContent = text||"";
  var b=$("m-btn"); b.classList.toggle("hide", !btn); if(btn){ b.textContent=btn; b.onclick=fn; }
  show("s-msg");
}
function perks(el){
  el.innerHTML = [["No ads"],[st.unlimited?"Unlimited links":"Skip every ad"],["Instant access"]].map(function(p){return "<li>"+TICK+p[0]+"</li>"}).join("");
}
function closeApp(){ try{ tg.close(); }catch(e){} }
function openSupport(){
  if(!BOOT.support) return;
  try{ if(tg && tg.openTelegramLink){ tg.openTelegramLink(BOOT.support); return; } }catch(e){}
  window.open(BOOT.support, "_blank");
}
async function api(path, data){
  var body = Object.assign({initData: tg.initData}, data||{});
  var r = await fetch("/api/prem/"+path, {method:"POST", cache:"no-store", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  if(!r.ok) throw new Error("http "+r.status);
  return r.json();
}
function stopTimers(){ clearInterval(st.timer); clearTimeout(st.poll); st.timer = 0; st.poll = 0; }

/* ---------------------------------------------------------------- plans */
function renderPlans(){
  var box = $("plans");
  box.innerHTML = st.plans.map(function(p){
    var per = p.price/p.days;
    return '<button class="plan" role="radio" data-id="'+esc(p.id)+'" aria-checked="false">'
      + (p.best ? '<span class="tag">Best value</span>' : '')
      + '<span class="rd">'+CHECK+'</span>'
      + '<span><span class="pn">'+esc(p.name)+'</span><span class="pd">'+p.days+(p.days===1?' day':' days')+'</span></span>'
      + '<span class="pr">'+inr(p.price)+(per<10?'<small>'+inr(per.toFixed(1))+' / day</small>':'')+'</span></button>';
  }).join("");
  Array.prototype.forEach.call(box.querySelectorAll(".plan"), function(b){
    b.onclick = function(){ pick(b.getAttribute("data-id")); try{tg.HapticFeedback.selectionChanged();}catch(e){} };
  });
  var best = st.plans.filter(function(p){return p.best})[0] || st.plans[0];
  pick(st.sel && st.plans.some(function(p){return p.id===st.sel}) ? st.sel : best.id);
}
function pick(id){
  st.sel = id;
  Array.prototype.forEach.call($("plans").querySelectorAll(".plan"), function(b){ b.setAttribute("aria-checked", b.getAttribute("data-id")===id ? "true" : "false"); });
  var p = st.plans.filter(function(x){return x.id===id})[0];
  $("go").textContent = p ? "Pay "+inr(p.price)+" \u00B7 "+p.name : "Pay";
}
function showPlans(){
  stopTimers(); perks($("perks")); renderPlans(); $("go").disabled = false; show("s-plans");
}
async function create(){
  var b=$("go"); b.disabled = true;
  var label=b.textContent; b.textContent = "Creating payment\u2026";
  try{
    var o = await api("create",{plan:st.sel});
    if(!o.ok){
      b.disabled=false; b.textContent=label;
      alert(o.error==="rate" ? "Too many tries. Please wait a little and try again." :
            o.error==="plan" ? "This plan is no longer available." :
            o.error==="off" ? "Premium is not available right now." : "Payment service is busy. Please try again in a moment.");
      return;
    }
    showPay(o);
  }catch(e){ b.disabled=false; b.textContent=label; alert("Network problem. Please try again."); }
}

/* ---------------------------------------------------------------- pay */
function generic(q){ return "upi://pay?"+q; }
var APPS = [
  ["phonepe","PhonePe",function(q){return "phonepe://pay?"+q}],
  ["gpay","Google Pay",function(q){return (IOS?"gpay://upi/pay?":"tez://upi/pay?")+q}],
  ["paytm","Paytm",function(q){return "paytmmp://pay?"+q}],
  ["bhim","BHIM",generic],
  ["fampay","FamPay",generic],
  ["cred","CRED",generic],
  ["amazonpay","Amazon Pay",generic],
  ["upi","Any UPI app",generic]
];
function showPay(o){
  stopTimers(); st.order = o; st.off = o.now - Date.now()/1000;
  $("p-name").textContent = o.plan; $("p-days").textContent = o.days+(o.days===1?" day":" days")+" of Premium";
  $("p-amt").textContent = inr(o.payable);
  var ex=$("p-exact"); var diff = Math.abs(o.payable - o.price) > 0.001;
  ex.classList.toggle("hide", !diff); if(diff) ex.textContent = "Pay exactly "+inr(o.payable)+" so it is detected";
  $("apps").innerHTML = o.q ? APPS.map(function(a){
    return '<a class="app" href="'+esc(a[2](o.q))+'"><img src="/assets/pay/'+a[0]+'" alt="" width="46" height="46"><span>'+a[1]+'</span></a>';
  }).join("") : "";
  var qr=$("qr"), box=$("qrbox"); box.classList.toggle("hide", !o.qr);
  qr.onerror = function(){ box.classList.add("hide"); }; if(o.qr) qr.src = o.qr;
  $("p-upi").textContent = o.upi_id || "-";
  $("copy").onclick = function(){ copy(o.upi_id); };
  $("change").onclick = function(){ showPlans(); };
  show("s-pay"); tick(); st.timer = setInterval(tick, 1000); schedulePoll(1200);
}
function copy(t){
  var done=function(){ var b=$("copy"); b.textContent="Copied"; setTimeout(function(){b.textContent="Copy"},1600); try{tg.HapticFeedback.notificationOccurred("success");}catch(e){} };
  if(navigator.clipboard && navigator.clipboard.writeText){ navigator.clipboard.writeText(t).then(done,function(){fallbackCopy(t);done();}); }
  else { fallbackCopy(t); done(); }
}
function fallbackCopy(t){ var a=document.createElement("textarea"); a.value=t; a.style.cssText="position:fixed;opacity:0"; document.body.appendChild(a); a.select(); try{document.execCommand("copy")}catch(e){} a.remove(); }
function tick(){
  if(!st.order) return;
  var left = Math.max(0, Math.round(st.order.exp - (Date.now()/1000 + st.off)));
  var m = Math.floor(left/60), s = left%60;
  var t = $("p-time"); t.textContent = (m<10?"0":"")+m+":"+(s<10?"0":"")+s; t.classList.toggle("low", left<=60);
}
function schedulePoll(ms){ clearTimeout(st.poll); st.poll = setTimeout(pollNow, ms); }
async function pollNow(){
  if(!st.order) return;
  var id = st.order.order;
  try{
    var r = await api("status",{order:id});
    if(!st.order || st.order.order!==id) return;
    if(r.state==="paid"){ return done(r); }
    if(r.state==="expired"){ stopTimers(); return msg('Time <span>ran out</span>', "The payment window ended. If you already paid, Premium starts by itself within a minute.", "Try again", showPlans); }
  }catch(e){}
  if(st.order) schedulePoll(3000);
}
function done(r){
  stopTimers(); st.order = null;
  $("d-till").textContent = "Valid till "+dateStr(r.until)+" \u00B7 "+r.left+(r.left===1?" day":" days")+" left";
  perks($("perks3")); show("s-done");
  try{ tg.HapticFeedback.notificationOccurred("success"); }catch(e){}
  $("d-close").onclick = closeApp; st.closeT = setTimeout(closeApp, 7000);
}
document.addEventListener("visibilitychange", function(){ if(!document.hidden && st.order) schedulePoll(200); });

/* ---------------------------------------------------------------- start */
async function run(){
  if(!tg || !tg.initData){ msg("Open inside <span>Telegram</span>", "This page works only from the bot's button in Telegram."); return; }
  try{ tg.ready(); tg.expand(); if(tg.disableVerticalSwipes) tg.disableVerticalSwipes(); }catch(e){}
  if(BOOT.support) $("help").classList.remove("hide");
  $("help").onclick = openSupport;
  var i;
  try{ i = await api("init"); }catch(e){ msg("Session <span>invalid</span>", "Close this window and open Premium from the bot again."); return; }
  st.plans = i.plans || []; st.unlimited = i.unlimited;
  if(i.pending && i.on){ showPay(i.pending); return; }
  if(i.left > 0){
    $("a-days").textContent = i.left; $("a-sm").textContent = i.left===1 ? "day left" : "days left";
    $("a-till").textContent = "Valid till "+dateStr(i.until); perks($("perks2"));
    var ext = $("a-ext"); ext.classList.toggle("hide", !i.on); ext.onclick = showPlans; $("a-close").onclick = closeApp;
    show("s-active"); return;
  }
  if(!i.on || !st.plans.length){ msg("Premium is <span>unavailable</span>", "Premium is not on sale right now. Please check again later."); return; }
  $("go").onclick = create; showPlans();
}
$("go").onclick = create;
run().catch(function(){ msg("Something went <span>wrong</span>", "Close this window and open Premium again."); });
})();
</script>
</body>
</html>
"""
