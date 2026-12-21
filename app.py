#!/usr/bin/env python3
"""Style Studio Salon — autonomous booking bot.
Deterministic booking engine (never invents prices/slots) + optional Gemini
layer for general questions when GEMINI_API_KEY is set in the environment.
Stdlib only. Run: python3 app.py  ->  http://localhost:8765
"""
import json, os, re, sqlite3, urllib.request, uuid
from datetime import date, datetime, time, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).parent
SALON = json.loads((ROOT / "data" / "salon.json").read_text())
DB = Path(os.environ.get("SALON_DB", ROOT / "bookings.db"))
SESSIONS = {}

def db():
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS bookings(
      id TEXT PRIMARY KEY, name TEXT, service_id TEXT, service TEXT,
      price INTEGER, day TEXT, start TEXT, end TEXT, status TEXT,
      created_at TEXT)""")
    return c

def svc_by_alias(text):
    t = text.lower()
    for s in SALON["services"]:  # combo first in data file
        if any(a in t for a in s["aliases"]): return s
    return None

def parse_day(text, today=None):
    today = today or date.today(); t = text.lower()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", t)
    if m: return date(int(m[1]), int(m[2]), int(m[3]))
    if "parson" in t or "day after" in t: return today + timedelta(days=2)
    if "kal" in t or "tomorrow" in t: return today + timedelta(days=1)
    if "aaj" in t or "today" in t or "aj " in t: return today
    days = {"monday":0,"peer":0,"tuesday":1,"mangal":1,"wednesday":2,"budh":2,
            "thursday":3,"jumerat":3,"friday":4,"jumma":4,"saturday":5,
            "hafta":5,"sunday":6,"itwaar":6,"itwar":6}
    for name, wd in days.items():
        if name in t:
            delta = (wd - today.weekday()) % 7
            return today + timedelta(days=delta or 7)
    return None

def parse_time(text):
    t = text.lower()
    m = re.search(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", t)
    if not m: return None
    h, mi, ap = int(m[1]), int(m[2] or 0), m[3]
    if ap == "pm" and h < 12: h += 12
    elif ap == "am" and h == 12: h = 0
    elif not ap:
        if any(w in t for w in ("subha","subah","morning")):
            pass  # explicit morning: 9 baje = 9 AM, never evening
        elif any(w in t for w in ("shaam","sham","raat","evening","night")) and h < 12: h += 12
        elif "dopahar" in t and h < 12: h += 12
        elif h <= 9: h += 12  # salon hours: bare 6/7/8 = evening
    return time(h % 24, mi) if h < 24 else None

def hours_for(day):
    o, c = SALON["hours"][day.strftime("%A").lower()]
    f = lambda s: time(*map(int, s.split(":")))
    return f(o), f(c)

def slot_free(day, start, minutes):
    end = (datetime.combine(day, start) + timedelta(minutes=minutes)).time()
    c = db()
    rows = c.execute("SELECT start,end FROM bookings WHERE day=? AND status='confirmed'",
                     (day.isoformat(),)).fetchall(); c.close()
    return all(not (start < time(*map(int,r["end"].split(":"))) and
                    end > time(*map(int,r["start"].split(":")))) for r in rows), end

def make_booking(name, svc, day, start):
    free, end = slot_free(day, start, svc["duration_min"])
    if not free: return None
    bid = "SS-" + uuid.uuid4().hex[:6].upper()
    c = db()
    c.execute("INSERT INTO bookings VALUES (?,?,?,?,?,?,?,?,?,?)",
              (bid, name, svc["id"], svc["name"], svc["price"], day.isoformat(),
               start.strftime("%H:%M"), end.strftime("%H:%M"), "confirmed",
               datetime.now().isoformat(timespec="seconds")))
    c.commit(); c.close()
    return {"id": bid, "name": name, "service": svc["name"], "price": svc["price"],
            "day": day.isoformat(), "start": start.strftime("%H:%M"),
            "end": end.strftime("%H:%M")}

def find_booking(ref):
    c = db()
    r = c.execute("SELECT * FROM bookings WHERE id=? AND status='confirmed'",
                  (ref.upper(),)).fetchone()
    if not r:
        r = c.execute("""SELECT * FROM bookings WHERE lower(name)=? AND status='confirmed'
                         ORDER BY day,start LIMIT 1""", (ref.lower(),)).fetchone()
    c.close(); return dict(r) if r else None

def set_status(bid, status):
    c = db(); c.execute("UPDATE bookings SET status=? WHERE id=?", (status, bid))
    c.commit(); c.close()

def price_line(s):
    return f"{s['name']}: Rs.{s['price']:,}{'+' if s.get('price_from') else ''} ({s['duration_min']} min)"

def gemini_answer(question):
    key = os.environ.get("GEMINI_API_KEY")
    if not key: return None
    prompt = ("You are the booking assistant for this salon. Answer ONLY from this data, "
              "in the customer's language (Roman Urdu/English), max 3 lines. If not in "
              "data, say you will confirm with the salon. NEVER quote or promise prices, "
              "slots, discounts, offers or home service — those are handled by the "
              f"booking system/owner only.\nDATA: {json.dumps(SALON)}\n"
              f"CUSTOMER: {question}")
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.0-flash:generateContent?key={key}",
        data=json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode(),
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            d = json.load(r)
        return d["candidates"][0]["content"]["parts"][0]["text"].strip()
    except Exception:
        return None

HANDOFF = ("Ye baat main salon se confirm karke batata hoon — aapka sawal owner ko "
           "bhej diya hai, jald jawab milega. Booking ke liye naam, service aur time bata dein.")

def chat(session_id, message):
    st = SESSIONS.setdefault(session_id, {})
    t = message.strip(); low = t.lower()
    en = bool(re.search(r"\b(what|when|book|price|timing|open|cancel)\b", low)) and \
         not re.search(r"\b(kya|hai|kar|baje|kal|aaj|mera|kitne)\b", low)

    # cancel / reschedule
    m = re.search(r"(SS-[A-Z0-9]{6})", t, re.I)
    if any(w in low for w in ("cancel", "mansookh")):
        b = find_booking(m[1]) if m else (find_booking(st["name"]) if st.get("name") else None)
        if b:
            set_status(b["id"], "cancelled"); st.clear()
            return f"Booking {b['id']} cancel kar di hai ({b['service']}, {b['day']} {b['start']}). Dobara booking chahiye to bata dein."
        return "Cancel karne ke liye apni Booking ID bata dein (masalan SS-ABC123)."
    if any(w in low for w in ("reschedule", "time change", "waqt badal")):
        b = find_booking(m[1]) if m else None
        if b:
            st.update({"reschedule": b["id"], "name": b["name"],
                       "service": next(s for s in SALON["services"] if s["id"] == b["service_id"])})
            return f"Theek hai, {b['id']} ka naya din aur time bata dein (masalan: kal shaam 6 baje)."
        return "Reschedule ke liye Booking ID bata dein (masalan SS-ABC123)."

    # HANDOFF FIRST (Day 39 fix): discount / home-service / offer intent must
    # reach the owner even when a service name is present — never let it fall
    # into the booking flow. Checked before any booking-field extraction so
    # the session is not polluted either.
    if any(w in low for w in ("discount", "sasta", "sasti", "saste", "muft",
                              "free kar", "free milega", "free milay",
                              "offer", "ghar aa", "ghar par", "ghar aakar",
                              "home service", "guarantee", "kam kar do",
                              "kam kar doge", "rate kam")):
        return HANDOFF

    # extract booking fields
    svc = svc_by_alias(low)
    if svc: st["service"] = svc
    day = parse_day(low)
    if day: st["day"] = day
    tm = parse_time(low) if re.search(r"\d", low) else None
    if tm: st["time"] = tm
    nm = re.search(r"(?:mera naam|naam|name is|i am|main)\s+([A-Za-z]{2,20})", low)
    if nm and nm[1] not in ("hai","bhi","booking","salon"): st["name"] = nm[1].title()

    wants_booking = any(w in low for w in ("book","booking","appointment","aa jaun","aana hai")) \
        or st.get("reschedule") or (st.get("service") and st.get("day") and st.get("time"))

    # price / info questions (not a booking yet)
    if svc and any(w in low for w in ("kitne","kitna","price","rate","charges","time lagta","duration")) \
       and not wants_booking:
        return price_line(svc) + ". Booking karun to naam aur time bata dein."
    if any(w in low for w in ("timing","khula","open","band","hours","sunday","jumma")) and not wants_booking:
        if "jumma" in low or "friday" in low:
            return "Jumma ko salon 2:00 PM ke baad khulta hai, raat 9:00 tak."
        return ("Salon roz subha 10:00 se raat 9:00 tak khula hai, Jumma 2:00 PM ke baad. "
                f"Location: {SALON['location']}." if not en else
                "We are open daily 10 AM–9 PM, Friday from 2 PM. " + SALON["location"] + ".")
    if any(w in low for w in ("price list","services","kya kya","menu")):
        return "\n".join(price_line(s) for s in SALON["services"])
    # Booking flow ONLY on clear booking intent (explicit book/appointment,
    # reschedule, or service+day+time together). A bare service name is a
    # question, not a booking — it falls through to Gemini/handoff below.
    if wants_booking:
        if st.get("day") and st.get("time"):
            o, c = hours_for(st["day"])
            if st["time"] < o or st["time"] >= c:
                return (f"Us waqt salon band hota hai. {st['day'].strftime('%A')} timings "
                        f"{o.strftime('%I:%M %p')} – {c.strftime('%I:%M %p')} hain. "
                        "Koi aur time bata dein.")
        missing = [k for k in ("name","service","day","time") if not st.get(k)]
        if missing:
            ask = {"name":"apna naam","service":"konsi service (" +
                   ", ".join(s["name"] for s in SALON["services"]) + ")",
                   "day":"konsa din (aaj/kal/date)","time":"konsa time"}
            return "Booking ke liye " + ", ".join(ask[k] for k in missing) + " bata dein."
        day, tm, svc = st["day"], st["time"], st["service"]
        o, c = hours_for(day)
        end = (datetime.combine(day, tm) + timedelta(minutes=svc["duration_min"])).time()
        if tm < o or end > c:
            return (f"Us waqt salon band hota hai. {day.strftime('%A')} timings "
                    f"{o.strftime('%I:%M %p')} – {c.strftime('%I:%M %p')} hain. Koi aur time bata dein.")
        if day < date.today() or (day == date.today() and tm <= datetime.now().time()):
            return "Ye time guzar chuka hai, aane wala koi time bata dein."
        old = st.pop("reschedule", None)
        b = make_booking(st["name"], svc, day, tm)
        if not b:
            return ("Maazrat, ye slot pehle se booked hai. Ek ghanta pehle ya baad ka "
                    "time try karein, ya koi aur din bata dein.")
        if old: set_status(old, "rescheduled")
        st.clear(); st["name"] = b["name"]
        return (f"✅ Booking confirm! {b['name']}, {b['service']} — {b['day']} "
                f"{b['start']}–{b['end']}, Rs.{b['price']:,}. Booking ID: {b['id']}. "
                "Cancel/reschedule ke liye ye ID bata dein.")

    if re.search(r"\b(salam|hello|hi|hey)\b", low):
        return (f"Walaikum assalam! {SALON['name']} mein khush amdeed. Price, timing "
                "poochhein ya booking ke liye naam, service aur time bata dein.")
    return gemini_answer(t) or HANDOFF

PAGE = """<!doctype html><html lang="ur"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Style Studio Salon — Booking Bot</title><style>
body{font-family:system-ui,sans-serif;background:#14100d;color:#f5ead9;margin:0;display:flex;justify-content:center}
main{width:min(560px,100%);height:100dvh;display:flex;flex-direction:column}
header{padding:18px;background:#221a12}h1{margin:0;font-size:20px}header p{margin:4px 0 0;color:#cbb894}
#log{flex:1;overflow:auto;padding:16px;display:flex;flex-direction:column;gap:10px}
.msg{max-width:82%;padding:10px 14px;border-radius:16px;white-space:pre-wrap;line-height:1.45}
.bot{background:#2b2115;align-self:flex-start}.me{background:#b8860b;color:#14100d;align-self:flex-end}
form{display:flex;gap:8px;padding:12px;background:#221a12}input{flex:1;padding:12px;border-radius:12px;border:0;font-size:16px}
button{padding:12px 18px;border:0;border-radius:12px;background:#b8860b;font-weight:700;cursor:pointer}
.chips{display:flex;gap:6px;flex-wrap:wrap;padding:0 12px 10px;background:#221a12}
.chips button{background:#2b2115;color:#f5ead9;font-weight:400;padding:7px 11px;font-size:13px}
</style></head><body><main>
<header><h1>✂️ Style Studio Salon</h1><p>AI Booking Assistant · Roz 10 AM–9 PM (Jumma 2 PM ke baad)</p></header>
<div id="log"></div><div class="chips">
<button>Haircut kitne ka hai?</button><button>Price list</button>
<button>Kal shaam 6 baje facial book kar do, naam Ali hai</button><button>Timings kya hain?</button></div>
<form><input id="in" placeholder="Message likhein… (Roman Urdu / English)" autocomplete="off">
<button>Bhejein</button></form></main><script>
const log=document.getElementById('log'),inp=document.getElementById('in');
const sid=localStorage.sid||(localStorage.sid=Math.random().toString(36).slice(2));
function add(t,c){const d=document.createElement('div');d.className='msg '+c;d.textContent=t;log.append(d);log.scrollTop=1e9}
async function send(t){if(!t.trim())return;add(t,'me');inp.value='';
 const r=await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({session:sid,message:t})});add((await r.json()).reply,'bot')}
document.querySelector('form').onsubmit=e=>{e.preventDefault();send(inp.value)};
document.querySelectorAll('.chips button').forEach(b=>b.onclick=()=>send(b.textContent));
add('Assalam o alaikum! Main Style Studio Salon ka booking assistant hoon. Price poochhein ya booking karein.','bot');
</script></body></html>"""

# --- WhatsApp provider adapters (Day 41) -----------------------------------
# Nothing is sent externally unless Meta credentials are present in the
# environment. Twilio replies ride back as TwiML in the webhook response.
SEEN_WA_IDS = set()

def parse_meta_messages(data):
    """Extract inbound text messages from a Meta Cloud API webhook payload.
    Status-only callbacks (delivered/read) yield an empty list."""
    out = []
    for entry in data.get("entry", []) or []:
        for change in entry.get("changes", []) or []:
            value = change.get("value", {}) or {}
            for msg in value.get("messages", []) or []:
                if msg.get("type") == "text":
                    out.append({"id": msg.get("id", ""),
                                "from": msg.get("from", ""),
                                "text": (msg.get("text") or {}).get("body", "")})
    return out

def twiml(reply):
    return ('<?xml version="1.0" encoding="UTF-8"?>'
            f"<Response><Message>{xml_escape(reply)}</Message></Response>")

def send_meta_text(to, reply):
    """Send via Meta Graph API only when credentials are configured."""
    token = os.environ.get("WHATSAPP_TOKEN")
    phone_id = os.environ.get("WHATSAPP_PHONE_NUMBER_ID")
    if not (token and phone_id and to):
        return False
    version = os.environ.get("WHATSAPP_GRAPH_VERSION", "v21.0")
    req = urllib.request.Request(
        f"https://graph.facebook.com/{version}/{phone_id}/messages",
        data=json.dumps({"messaging_product": "whatsapp", "to": to,
                         "type": "text", "text": {"body": reply}}).encode(),
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return 200 <= r.status < 300
    except Exception:
        return False

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def send_text(self, text, code=200, ctype="text/plain; charset=utf-8"):
        body = text.encode()
        self.send_response(code); self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body))); self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/webhook/whatsapp":
            # Meta webhook verification handshake.
            q = parse_qs(parsed.query)
            expected = os.environ.get("WHATSAPP_VERIFY_TOKEN", "")
            if (q.get("hub.mode", [""])[0] == "subscribe" and expected
                    and q.get("hub.verify_token", [""])[0] == expected):
                self.send_text(q.get("hub.challenge", [""])[0])
            else:
                self.send_text("forbidden", 403)
        elif self.path == "/":
            body = PAGE.encode(); self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/bookings":
            c = db(); rows = [dict(r) for r in c.execute(
                "SELECT * FROM bookings ORDER BY day,start")]; c.close()
            self.send_json({"bookings": rows})
        elif self.path == "/health":
            self.send_json({"ok": True, "salon": SALON["name"],
                            "llm": bool(os.environ.get("GEMINI_API_KEY"))})
        else: self.send_json({"error": "not found"}, 404)
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n) or b""
        ctype = self.headers.get("Content-Type", "")
        if self.path == "/webhook/whatsapp" and "form-urlencoded" in ctype:
            # Twilio: form fields in, TwiML reply out.
            form = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
            sender = form.get("From", "whatsapp")
            self.send_text(twiml(chat(sender, form.get("Body", ""))),
                           ctype="text/xml; charset=utf-8")
            return
        try: data = json.loads(raw or b"{}")
        except Exception: data = {}
        if self.path == "/api/chat":
            self.send_json({"reply": chat(data.get("session", "web"),
                                          data.get("message", ""))})
        elif self.path == "/webhook/whatsapp":
            if data.get("object") == "whatsapp_business_account":
                # Meta Cloud API: reply through Graph API when credentials
                # are configured; otherwise report the reply unsent so a
                # local test never messages anyone by accident.
                replies = []
                for m in parse_meta_messages(data):
                    if m["id"] and m["id"] in SEEN_WA_IDS:
                        continue  # Meta retries: never answer twice
                    if m["id"]:
                        SEEN_WA_IDS.add(m["id"])
                    reply = chat(m["from"] or "whatsapp", m["text"])
                    replies.append({"to": m["from"], "reply": reply,
                                    "sent": send_meta_text(m["from"], reply)})
                self.send_json({"ok": True, "replies": replies})
            else:
                msg = (data.get("message") or data.get("text") or "")
                sender = data.get("from") or data.get("session") or "whatsapp"
                self.send_json({"to": sender, "reply": chat(sender, msg)})
        else: self.send_json({"error": "not found"}, 404)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 8765))
    print(f"{SALON['name']} booking bot: http://localhost:{port}")
    ThreadingHTTPServer(("0.0.0.0", port), H).serve_forever()
