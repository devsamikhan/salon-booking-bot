import os, sys, tempfile
os.environ["SALON_DB"] = tempfile.mktemp(suffix=".db")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app import chat

def check(name, cond, out):
    print(("PASS" if cond else "FAIL"), name, "->", out[:110].replace("\n", " "))
    assert cond, name

check("price", "500" in chat("t1", "Assalam o alaikum, haircut kitne ka hai?"), chat("x","hi"))
r = chat("t2", "Kal shaam 6 baje facial book kar do, naam Ali hai")
check("booking", "confirm" in r and "SS-" in r, r)
bid = r.split("Booking ID: ")[1].split(".")[0]
r2 = chat("t3", "Kal shaam 6 baje haircut book kar do, naam Ahmed hai")
check("double-booking blocked", "booked" in r2, r2)
check("jumma", "2:00" in chat("t4", "Jumma ko subha 11 baje aa jaun?"), "jumma")
check("keratin", "6,000" in chat("t5", "Keratin mein kitna time lagta hai?"), "keratin")
check("handoff", "confirm karke" in chat("t6", "Ghar par aa kar haircut kar doge?"), "handoff")
check("combo price held", "700" in chat("t7", "Haircut + beard kitne ka hai?"), "combo")
check("asks missing", "naam" in chat("t8", "Booking karni hai"), "missing")
check("english timings", "10 AM" in chat("t9", "What are your timings?"), "timings")
r3 = chat("t2", f"Cancel {bid}")
check("cancel", "cancel" in r3, r3)
r4 = chat("t3", "Kal shaam 6 baje haircut book kar do, naam Ahmed hai")
check("slot freed after cancel", "confirm" in r4, r4)
print("ALL TESTS PASSED")
