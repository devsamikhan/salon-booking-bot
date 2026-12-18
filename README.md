# ✂️ AI Salon Booking Bot

Ek real, working autonomous booking assistant salons ke liye — Roman Urdu + English chat mein price/timing batata hai, booking leta hai, double-booking rokta hai, aur jo baat data mein na ho us par insaan ko handoff karta hai (andaza kabhi nahi lagata).

Built by **Sami Ullah Khan** — Generative AI Engineer project week, Day 38 (18 Dec 2026).

## Chalao (koi install nahi, Python 3 stdlib only)

```bash
python3 app.py
# browser mein kholo: http://localhost:8765
```

Test: `python3 tests/test_bot.py` (11 tests: price, booking, double-booking block, Jumma timing, handoff, cancel, slot-free)

## Kya karta hai

- **Chat UI** — mobile-friendly web chat, quick-reply chips ke saath
- **Booking flow** — naam + service + din/time, teeno lazmi; jo missing ho wohi poochhta hai
- **Slot engine** — service duration ke hisaab se overlap check, double-booking impossible; band hours (Jumma 2 PM se pehle) par booking nahi
- **Bookings database** — SQLite (`bookings.db`), har booking ki ID (SS-XXXXXX)
- **Cancel / reschedule** — Booking ID se
- **Human handoff** — discount/home-service/unknown sawal owner ko bhejne ka jawab, price khud se kabhi nahi banata
- **WhatsApp-ready** — `POST /webhook/whatsapp` skeleton (provider payload → reply); live karne ke liye apne WhatsApp provider ka send API jodo
- **API** — `POST /api/chat`, `GET /api/bookings`, `GET /health`

## Architecture

```
data/salon.json   ← salon ka saara data (services, prices, timings) — naya client = sirf ye file badlo
app.py            ← booking engine + chat + web server (stdlib only)
tests/test_bot.py ← end-to-end tests
bookings.db       ← SQLite, pehli booking par khud banta hai
```

**Design faisla:** booking, price aur slot ka kaam deterministic engine karta hai taake bot kabhi ghalat price ya double booking na de. LLM sirf aam sawalon ke liye hai.

## Optional: Gemini layer

```bash
GEMINI_API_KEY=<apni key> python3 app.py
```

Key ho to aam sawalon ke jawab Gemini salon data se deta hai; key na ho to rule-based engine poora kaam karta hai. Key kabhi code mein hardcode mat karo — sirf environment variable.

## Naye salon ke liye

1. `data/salon.json` mein naam, location, timings aur services/prices badlo
2. `python3 app.py` chalao
3. WhatsApp live karna ho to `/webhook/whatsapp` ko provider (Meta Cloud API / Twilio) se jodo
