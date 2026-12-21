# AI Salon Booking Bot

A real, working autonomous booking assistant for salons. It answers price and timing questions in Roman Urdu and English, takes bookings through chat, prevents double-booking, and hands off to a human whenever a question falls outside its data — it never invents a price or a promise.

Built by **Sami Ullah Khan** as part of a Generative AI Engineer project week (Days 38–41, December 2026).

## Run it (no installation — Python 3 standard library only)

```bash
python3 app.py
# Open http://localhost:8765 in your browser
```

Run the tests:

```bash
python3 tests/test_bot.py        # booking engine: price, booking, double-booking block,
                                 # Friday hours, human handoff, cancel, slot release
python3 tests/test_whatsapp.py   # WhatsApp adapters: Meta verification, message parsing,
                                 # retry de-duplication, Twilio TwiML
```

## What it does

- **Chat UI** — mobile-friendly web chat with quick-reply chips
- **Booking flow** — name, service and day/time are all required; the bot asks only for what is missing
- **Slot engine** — overlap checks based on service duration make double-booking impossible; bookings outside opening hours (for example, before 2 PM on Friday) are refused
- **Bookings database** — SQLite (`bookings.db`), every booking gets an ID (`SS-XXXXXX`)
- **Cancel / reschedule** — by booking ID
- **Human handoff** — discount, home-service and unknown questions are passed to the owner; the bot never makes up a price
- **WhatsApp-ready** — `POST /webhook/whatsapp` with adapters for both Meta Cloud API (verification handshake, message parsing, retry de-duplication) and Twilio (form payload in, TwiML reply out)
- **API** — `POST /api/chat`, `GET /api/bookings`, `GET /health`

## Architecture

```
data/salon.json         All salon data (services, prices, timings) — a new client means editing only this file
app.py                  Booking engine + chat + web server (standard library only)
tests/test_bot.py       End-to-end booking tests
tests/test_whatsapp.py  WhatsApp adapter tests
bookings.db             SQLite database, created automatically on the first booking
```

**Design decision:** bookings, prices and slots are handled by a deterministic engine, so the bot can never quote a wrong price or double-book a chair. The LLM is used only for general questions.

## Optional: Gemini layer

```bash
GEMINI_API_KEY=your_key_here python3 app.py
```

When a key is present, general questions are answered by Gemini using the salon data. Without a key, the rule-based engine handles everything on its own. Never hardcode a key in the code — environment variables only.

## WhatsApp (Meta Cloud API)

Replies are sent through the Graph API only when credentials are configured in the environment; without them, nothing is sent externally.

```bash
WHATSAPP_VERIFY_TOKEN=your_verify_token \
WHATSAPP_TOKEN=your_access_token \
WHATSAPP_PHONE_NUMBER_ID=your_phone_number_id \
python3 app.py
```

Point your Meta app's webhook at `https://your-host/webhook/whatsapp`. Twilio needs no extra configuration: point the Twilio webhook at the same URL and replies return as TwiML.

## Setting up a new salon

1. Edit `data/salon.json` — name, location, timings, services and prices
2. Run `python3 app.py`
3. To go live on WhatsApp, connect `/webhook/whatsapp` to your provider (Meta Cloud API or Twilio)
