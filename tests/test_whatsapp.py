"""Day 41 WhatsApp adapter tests. Local only: no provider is contacted,
because no WHATSAPP_TOKEN / WHATSAPP_PHONE_NUMBER_ID is set here."""
import json, os, sys, tempfile, threading, urllib.request, urllib.error
os.environ["SALON_DB"] = tempfile.mktemp(suffix=".db")
os.environ["WHATSAPP_VERIFY_TOKEN"] = "test-verify-token"
os.environ.pop("WHATSAPP_TOKEN", None)
os.environ.pop("WHATSAPP_PHONE_NUMBER_ID", None)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from http.server import ThreadingHTTPServer
import app

srv = ThreadingHTTPServer(("127.0.0.1", 0), app.H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_address[1]}"

def check(name, cond, out=""):
    print(("PASS" if cond else "FAIL"), name, "->", str(out)[:110].replace("\n", " "))
    assert cond, name

# 1. Meta verification handshake: correct token echoes the challenge.
url = (base + "/webhook/whatsapp?hub.mode=subscribe"
       "&hub.verify_token=test-verify-token&hub.challenge=12345")
check("meta verify ok", urllib.request.urlopen(url).read() == b"12345")

# 2. Wrong token is refused.
try:
    urllib.request.urlopen(base + "/webhook/whatsapp?hub.mode=subscribe"
                           "&hub.verify_token=wrong&hub.challenge=12345")
    check("meta verify rejects wrong token", False)
except urllib.error.HTTPError as e:
    check("meta verify rejects wrong token", e.code == 403, e.code)

def post(path, body, ctype):
    req = urllib.request.Request(base + path, data=body,
                                 headers={"Content-Type": ctype})
    return urllib.request.urlopen(req).read().decode()

meta_payload = {"object": "whatsapp_business_account", "entry": [{
    "changes": [{"value": {"messages": [{
        "id": "wamid.TEST1", "from": "923260000000", "type": "text",
        "text": {"body": "Haircut kitne ka hai?"}}]}}]}]}

# 3. Meta inbound text -> correct reply, explicitly unsent without credentials.
r = json.loads(post("/webhook/whatsapp", json.dumps(meta_payload).encode(),
                    "application/json"))
check("meta reply price", "500" in r["replies"][0]["reply"], r)
check("meta reply unsent locally", r["replies"][0]["sent"] is False, r)

# 4. Meta retry of the same message id is not answered twice.
r = json.loads(post("/webhook/whatsapp", json.dumps(meta_payload).encode(),
                    "application/json"))
check("meta dedupe retry", r["replies"] == [], r)

# 5. Status-only callback is acknowledged with no reply.
status = {"object": "whatsapp_business_account", "entry": [{
    "changes": [{"value": {"statuses": [{"id": "wamid.TEST1",
                                         "status": "delivered"}]}}]}]}
r = json.loads(post("/webhook/whatsapp", json.dumps(status).encode(),
                    "application/json"))
check("meta status ignored", r == {"ok": True, "replies": []}, r)

# 6. Twilio form payload -> TwiML reply.
r = post("/webhook/whatsapp",
         b"From=whatsapp%3A%2B923260000000&Body=Price+list+bhejein",
         "application/x-www-form-urlencoded")
check("twilio twiml price list", "<Message>" in r and "Haircut" in r, r)

# 7. Generic JSON shape still works (backwards compatible).
r = json.loads(post("/webhook/whatsapp",
                    json.dumps({"from": "t", "message": "Timings?"}).encode(),
                    "application/json"))
check("generic json reply", "10:00" in r["reply"], r)

srv.shutdown()
print("ALL WHATSAPP TESTS PASSED")
