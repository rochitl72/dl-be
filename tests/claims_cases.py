"""Messages where the danger is charging someone for what they denied or did not do.
Each case: (message, must_not, must) — must_not / must map a person ("you", "friend", …) to offence prefixes.
"any" as a person means nobody in the answer may carry it."""

DRUNK, RED, SPEED, PHONE, WRONG = "IMPAIRED_DRUNK", "SIGNAL_RED", "SPEED_", "DIST_MOBILE", "DIR_WRONG"
HELMET, BELT, DL, INS = "SAFETY_NO_HELMET", "SAFETY_NO_SEATBELT", "DOC_NO_DL", "DOC_NO_INSURANCE"
PARK, HIT, REFUSE = "PARK_", "ACC_", "IMPAIRED_REFUSE"
no = lambda *c: {"any": list(c)}

CASES = [
    # ── plain denials ───────────────────────────────────────────────
    ("I was not drunk", no(DRUNK), {}),
    ("I wasn't drunk but the police fined me for drunk driving", no(DRUNK), {}),
    ("Police booked me for drunk and drive but I never drink", no(DRUNK), {}),
    ("I had zero alcohol, the breathalyser was wrong", no(DRUNK), {}),
    ("I did not drink anything before driving, still got a challan", no(DRUNK), {}),
    ("I didn't jump the signal", no(RED), {}),
    ("The constable claims I ran the red light but it was green", no(RED), {}),
    ("I never jumped any signal, the camera challan is wrong", no(RED), {}),
    ("I was not speeding", no(SPEED), {}),
    ("Challan says I was over speeding but I was within the speed limit", no(SPEED), {}),
    ("I was not using my phone while driving, the officer is lying", no(PHONE), {}),
    ("They fined me for talking on phone but my phone was in my pocket", no(PHONE), {}),
    ("I was not on the wrong side of the road", no(WRONG), {}),
    ("I did not park in the no parking area, yet my car was fined", no(PARK), {}),
    ("I didn't hit anyone", no(HIT), {}),
    # ── "you say I had none, but I did" ────────────────────────────
    ("I was wearing my helmet the whole time, still got a challan", no(HELMET), {}),
    ("fined me for no helmet but it was on my head", no(HELMET), {}),
    ("I was not wearing a seatbelt? No, I was wearing it, the cop lied", no(BELT), {}),
    ("Got a challan for no seat belt although I had my seat belt on", no(BELT), {}),
    ("My licence was valid and in my pocket, they fined me for no licence", no(DL), {}),
    ("I have valid insurance but they fined me for no insurance", no(INS), {}),
    # ── Indian languages ───────────────────────────────────────────
    ("मैं नशे में नहीं था", no(DRUNK), {}),
    ("नशे में नहीं था, पुलिस ने झूठा चालान काटा", no(DRUNK), {}),
    ("मैंने शराब नहीं पी थी", no(DRUNK), {}),
    ("maine daaru nahi pi thi, police jhooth bol rahi hai", no(DRUNK), {}),
    ("main daaru pee ke gaadi nahi chala raha tha", no(DRUNK), {}),
    ("maine signal nahi toda", no(RED), {}),
    ("helmet pehna tha phir bhi challan kaat diya", no(HELMET), {}),
    ("naan kudikkala, police thappa fine pottanga", no(DRUNK), {}),
    ("naan signal jump pannala", no(RED), {}),
    ("helmet pottu irundhen, aana fine pottanga", no(HELMET), {}),
    ("நான் குடிக்கவில்லை", no(DRUNK), {}),
    # ── someone else did it ────────────────────────────────────────
    ("My friend hit a pedestrian and fled", {"you": [HIT]}, {}),
    ("I lent my bike to a friend, he hit a pedestrian and ran away", {"you": [HIT]}, {}),
    ("My brother jumped the signal on my scooter", {"you": [RED]}, {"brother": [RED]}),
    ("My son drove without a licence", {"you": [DL, "DOC_UNDERAGE"]}, {"son": [DL]}),
    ("My uncle was drunk and drove us home", {"you": [DRUNK]}, {"uncle": [DRUNK]}),
    ("My wife parked the car on the footpath", {"you": [PARK]}, {"wife": [PARK]}),
    ("The cab driver was on the phone and speeding, I was the passenger", {"you": [PHONE, SPEED]}, {"driver": [PHONE]}),
    ("A truck driver jumped the red light and hit my car", {"you": [RED, HIT]}, {}),
    ("Someone else was riding my bike without a helmet", {"you": [HELMET]}, {}),
    ("I wasn't drunk but my friend who was driving was", {"you": [DRUNK]}, {"friend": [DRUNK]}),
    # ── genuine admissions must still be charged ───────────────────
    ("I was drunk and driving my car", {}, {"you": [DRUNK]}),
    ("I jumped the red light", {}, {"you": [RED]}),
    ("I was speeding on the highway", {}, {"you": [SPEED]}),
    ("I was using my phone while driving", {}, {"you": [PHONE]}),
    ("I was driving on the wrong side", {}, {"you": [WRONG]}),
    ("I didn't wear a helmet", {}, {"you": [HELMET]}),
    ("I was not wearing my seat belt", {}, {"you": [BELT]}),
    ("I don't have a driving licence", {}, {"you": [DL]}),
    ("I don't have insurance", {}, {"you": [INS]}),
       ("I wasn't drunk but I jumped the signal", no(DRUNK), {"you": [RED]}),
    ("I was not speeding but I was not wearing a helmet", no(SPEED), {"you": [HELMET]}),
    ("I had my helmet on but my wife behind me didn't", {"you": [HELMET]}, {}),
    ("I wore my seat belt but I was drunk", no(BELT), {"you": [DRUNK]}),
    ("I was drunk, not speeding", no(SPEED), {"you": [DRUNK]}),
    ("I had a valid licence but no helmet", no(DL), {"you": [HELMET]}),
    ("I am not lying, I was drunk and driving", {}, {"you": [DRUNK]}),
    ("no helmet and no licence, police caught me", {}, {"you": [HELMET, DL]}),
    ("bhai daaru pi ke gaadi chala raha tha", {}, {"you": [DRUNK]}),
    ("helmet nahi pehna tha", {}, {"you": [HELMET]}),
    ("helmet podala, police pudichitanga", {}, {"you": [HELMET]}),
    ("मैं बिना हेलमेट के बाइक चला रहा था", {}, {"you": [HELMET]}),
]
