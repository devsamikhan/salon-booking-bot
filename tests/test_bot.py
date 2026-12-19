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
# Day 39: the 12 hard questions (handoff-before-booking fix)
hard = [
    ("discount sasta", "Bachon ka haircut sasta kar doge?", "confirm karke"),
    ("home service", "Ghar aa kar facial kar doge?", "confirm karke"),
    ("free offer", "Haircut ke saath beard free kar do", "confirm karke"),
    ("general question", "Hair color se baal kharab to nahi honge?", "confirm karke"),
    ("student discount", "Student discount milega?", "confirm karke"),
    ("parking", "Parking hai salon ke paas?", "confirm karke"),
    ("bachon ki chair", "Bachon ke liye alag chair hai?", "confirm karke"),
    ("card payment", "Card payment chalegi?", "confirm karke"),
    ("barber experience", "Barber ka experience kitna hai?", "confirm karke"),
    ("band waqt subha 9", "Kal subha 9 baje haircut", "band"),
    ("jumma 11", "Jumma subha 11 baje facial", "band"),
    ("price list", "Price list bhejein", "Haircut"),
]
for i, (name, q, expect) in enumerate(hard):
    r = chat(f"hard{i}", q)
    check(f"hard: {name}", expect in r, r)
print("ALL TESTS PASSED")
