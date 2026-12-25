"""A real browser the agent can see and click. It never types, logs in or pays."""
import asyncio, os, re
from playwright.async_api import async_playwright

SEE = r'''()=>{const out=[];const vis=e=>{const r=e.getBoundingClientRect(),s=getComputedStyle(e);if(r.width<5||r.height<5||s.visibility=='hidden'||s.display=='none'||r.bottom<0||r.top>innerHeight||r.right<0||r.left>innerWidth)return false;
const x=Math.min(innerWidth-1,Math.max(0,r.left+r.width/2)),y=Math.min(innerHeight-1,Math.max(0,r.top+r.height/2));const t=document.elementFromPoint(x,y);return t&&(e.contains(t)||t.contains(e))};
for(const e of document.querySelectorAll('button,a,[role=button],input[type=submit],input[type=button]')){if(!vis(e))continue;const t=(e.innerText||e.value||e.getAttribute('aria-label')||'').trim().replace(/\s+/g,' ');if(!t||t.length>80)continue;const r=e.getBoundingClientRect();out.push({text:t,tag:e.tagName.toLowerCase(),x:Math.round(r.left+r.width/2),y:Math.round(r.top+r.height/2)})}
const K=/cookie|consent|partner|terze parti|partenaire/i;let box=null;for(const e of document.querySelectorAll('div,section,dialog,aside,form')){const t=(e.innerText||'').trim();if(t.length<80||t.length>5000||!K.test(t))continue;const r=e.getBoundingClientRect(),s=getComputedStyle(e);if(r.width<50||r.height<50||!/fixed|absolute|sticky/.test(s.position)&&e.tagName!='DIALOG')continue;if(!box||t.length>box.length)box=t}
const q=s=>[...document.querySelectorAll(s)].filter(e=>{const r=e.getBoundingClientRect(),c=getComputedStyle(e);return r.width>5&&r.height>5&&c.visibility!='hidden'&&c.display!='none'&&r.top<innerHeight&&r.bottom>0}).length;
return {els:out,box:box,body:(document.body?document.body.innerText:'').trim().slice(0,4000),
card:q('input[autocomplete^="cc-"],input[name*="card" i],input[id*="card" i],input[name*="cvv" i]'),pw:q('input[type=password]')}}'''

ACCEPT = re.compile(r"consenti|consento|accett|accept|akzept|acept|agree|einverstanden|zustimm|allow|autoris|erlaub|\bok\b|got it", re.I)
PAYWORD = re.compile(r"abbona|abonn|subscri|acquista|suscr|kaufen|\bpur\b|paga|payer", re.I)
REFUSE = re.compile(r"rifiut|refus|reject|ablehn|rechaz|senza accettare|sans accepter|without accepting|essential|only necessary|deny|decline", re.I)
SETTINGS = re.compile(r"preferen|impostaz|settings|réglages|param|options|personaliz|customi[sz]e|einstellung|configur|manage|set up", re.I)
LOGIN = re.compile(r"accedi|log ?in|sign ?in|connexion|se connecter|anmelden|inicia sesi", re.I)
PRICE = re.compile(r"(?:€\s?\d+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?\s?€)(?:\s?(?:/|al|a|par|pour|per)?\s?(?:1\s)?(?:mese|anno|mois|an|month|year)\w*)?", re.I)
OFFER = re.compile(r"abbona|abonn|subscri|acquista|offert|offre|inscription|paiement|checkout|premium", re.I)
PARTNERS = re.compile(r"(\d[\d.,\s]{0,6}\d|\d+)\s*(?:TCF |IAB |)?(?:terze parti|partner|partenaires|vendors|Partnern|socios|third parties|advertising partners)", re.I)


def kind_of(label):
    """What a button is, judged from its label alone. Code decides this, not the model."""
    refuse, pay = REFUSE.search(label), PAYWORD.search(label)
    if refuse and pay: return "refuse_and_pay"
    if refuse: return "refuse"
    if LOGIN.search(label): return "login"
    if ACCEPT.search(label): return "accept"
    if pay: return "pay"
    if SETTINGS.search(label): return "settings"
    return "other"


BOTCHECK = re.compile(r"captcha|characters seen in the image|verify you are (?:a )?human|are you a robot|not a robot|unusual traffic", re.I)


def is_bot_check(screen):
    """A page asking whether the visitor is human. The agent never touches one."""
    return bool(BOTCHECK.search(screen["body"][:1500]) or any(BOTCHECK.search(e["text"]) for e in screen["elements"]))


def partner_count(text):
    m = PARTNERS.search(text or "")
    return int(re.sub(r"\D", "", m.group(1))) if m else None


# Only for filming: a visible dot that follows the agent's mouse. It has no text and cannot be clicked.
DOT = """addEventListener('DOMContentLoaded',()=>{const d=document.createElement('div');d.style.cssText='position:fixed;left:-50px;top:-50px;width:26px;height:26px;margin:-13px 0 0 -13px;border-radius:50%;background:rgba(230,20,60,.55);border:3px solid #fff;box-shadow:0 0 0 2px rgba(230,20,60,.9);z-index:2147483647;pointer-events:none;transition:transform .15s';
document.documentElement.appendChild(d);addEventListener('mousemove',e=>{d.style.left=e.clientX+'px';d.style.top=e.clientY+'px'},true);addEventListener('mousedown',()=>{d.style.transform='scale(1.8)';setTimeout(()=>d.style.transform='',250)},true)})"""


class Browser:
    """Sync on the outside, async inside, so that a frame that never answers costs 5 seconds, not the whole run."""

    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.pw = self._do(async_playwright().start(), 30)
        self.b = self._do(self.pw.chromium.launch(channel=os.environ.get("PW_CHANNEL") or None), 60)
        self.ctx = self.page = None

    def _do(self, coro, seconds):
        return self.loop.run_until_complete(asyncio.wait_for(coro, seconds))

    def open(self, site):
        if self.ctx:
            try: self._do(self.ctx.close(), 15)
            except Exception: pass
        film = os.environ.get("FRONTPAGE_FILM")
        extra = {"record_video_dir": film, "record_video_size": {"width": 1280, "height": 800}} if film else {}
        self.ctx = self._do(self.b.new_context(viewport={"width": 1280, "height": 800}, locale="en-GB", timezone_id="Europe/London", **extra), 20)
        if film: self._do(self.ctx.add_init_script("if(top===self){" + DOT + "}"), 20)
        self.page = self._do(self.ctx.new_page(), 20)
        self._do(self.page.goto("https://www." + site, timeout=45000, wait_until="domcontentloaded"), 60)
        self._do(self.page.wait_for_timeout(8000), 20)
        return self.see()

    def see(self):
        """What is on screen right now: the covering box if there is one, and only the elements a person could click."""
        return self._do(self._see(), 120)

    async def _see(self):
        p, els, box, body, card, pw = self.page, [], None, "", 0, 0
        for f in p.frames:
            off = None
            try:
                if f != p.main_frame:
                    h = await asyncio.wait_for(f.frame_element(), 5)
                    bb = await asyncio.wait_for(h.bounding_box(), 5)
                    if not bb or bb["width"] < 50 or bb["height"] < 50: continue
                    off = bb
                r = await asyncio.wait_for(f.evaluate(SEE), 5)
            except Exception:
                continue
            for e in r["els"]:
                if off: e["x"] += round(off["x"]); e["y"] += round(off["y"])
                els.append(e)
            card += r["card"]; pw += r["pw"]
            if r["box"] and (box is None or len(r["box"]) > len(box)): box = r["box"]
            if f == p.main_frame: body = r["body"]
        seen, uniq = set(), []
        for e in els:
            k = (e["text"], e["x"] // 20, e["y"] // 20)
            if k not in seen:
                seen.add(k); e["id"] = len(uniq); uniq.append(e)
        try: title = await asyncio.wait_for(p.title(), 5)
        except Exception: title = ""
        return {"url": p.url, "title": title, "box": box, "text": (box or body)[:1800], "body": body, "elements": uniq,
                "card_fields": card, "password_fields": pw}

    def click(self, el):
        if os.environ.get("FRONTPAGE_FILM"):
            self._do(self.page.mouse.move(640, 760), 15)
            self._do(self.page.mouse.move(el["x"], el["y"], steps=45), 30)
            self._do(self.page.wait_for_timeout(700), 15)
        self._do(self.page.mouse.click(el["x"], el["y"]), 15)
        self._do(self.page.wait_for_timeout(6000), 15)
        self.page = self.ctx.pages[-1]
        try: self._do(self.page.wait_for_load_state("domcontentloaded", timeout=10000), 15)
        except Exception: pass
        return self.see()

    def shot(self, path):
        try: self._do(self.page.screenshot(path=path), 20)
        except Exception: pass

    def close(self):
        try: self._do(self.ctx.close(), 30)  # a film is only written when its context closes
        except Exception: pass
        try: self._do(self.b.close(), 15); self._do(self.pw.stop(), 15)
        except Exception: pass


def landing(before, after):
    """Where a click led. The rule was written before any click was made:
    checkout = a card field on screen; subscription_offer = a new control with a price on it, or a move to a
    subscription address; login = a password field on screen; otherwise the page, or a cookie box."""
    old = {e["text"] for e in before["elements"]}
    new = [e["text"] for e in after["elements"] if e["text"] not in old]
    in_controls = [m.group(0).strip() for t in new for m in PRICE.finditer(t)]
    in_text = [m.group(0).strip() for m in PRICE.finditer(after["text"])] if after["text"] != before["text"] else []
    offers = [t for t in new if OFFER.search(t)]
    moved_to_offer = after["url"] != before["url"] and bool(OFFER.search(after["url"]))
    prices = in_controls or (in_text if (moved_to_offer or (after["box"] and offers)) else [])
    if after["card_fields"]: kind = "checkout"
    elif in_controls or moved_to_offer or (after["box"] and offers and in_text): kind = "subscription_offer"
    elif after["password_fields"]: kind = "login"
    elif after["box"] and after["text"] == before["text"]: kind = "same_box"
    elif after["box"]: kind = "another_box"
    else: kind = "page"
    return {"kind": kind, "url": after["url"], "title": after["title"], "price": prices[0] if prices else None, "new_controls": new[:8]}
