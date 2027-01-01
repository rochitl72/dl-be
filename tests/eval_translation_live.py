#!/usr/bin/env python3
"""Hindi and Tamil messages through the real translator and the app.
Needs DL_TRANSLATOR_URL / USER / PASSWORD in .env or the environment, and the tunnel open.
Run: python3 tests/eval_translation_live.py"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
if (ROOT / ".env").is_file():
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())
os.environ.setdefault("TURN_RATE_LIMIT", "100000")

import logging  # noqa: E402

logging.disable(logging.WARNING)

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import bhashini_service as bs  # noqa: E402

# (message, offence code prefix that should be charged, or None when nothing should be)
CASES = [
    ("मैं बिना हेलमेट के बाइक चला रहा था", "SAFETY_NO_HELMET"),
    ("मैंने लाल बत्ती पार कर दी", "SIGNAL_RED"),
    ("बिना बीमा के कार चलाने का जुर्माना कितना है?", "DOC_NO_INSURANCE"),
    ("मैंने शराब नहीं पी थी फिर भी पुलिस ने चालान काट दिया", None),
    ("நான் ஹெல்மெட் இல்லாமல் பைக் ஓட்டினேன்", "SAFETY_NO_HELMET"),
    ("சிவப்பு விளக்கை மீறினால் எவ்வளவு அபராதம்?", "SIGNAL_RED"),
    ("நான் குடிக்கவில்லை, ஆனாலும் போலீஸ் அபராதம் போட்டார்கள்", None),
    ("நான் 90 வேகத்தில் கார் ஓட்டினேன்", "SPEED_"),
]

if not os.environ.get("DL_TRANSLATOR_USER"):
    sys.exit("DL_TRANSLATOR_USER is not set (put the three DL_TRANSLATOR_ lines in .env)")
if not bs.check_translator_status():
    sys.exit("translator not reachable: is the tunnel open?")

right = 0
with TestClient(api.app) as c:
    token = c.post("/auth/device", json={"device_id": "1a2b3c4d-5e6f-4071-8829-3a4b5c6d7e8f"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {token}"
    for message, want in CASES:
        sid = c.post("/api/sessions/new", json={"mode": "dynamic"}).json()["session_id"]
        c.post(f"/api/session/{sid}/geo/manual", json={"state_code": "TN", "city_code": "CHN"})
        start = time.time()
        env = c.post(f"/api/session/{sid}/turn", json={"message": message, "prefer_rules": True}).json()
        took = time.time() - start
        cards = env.get("fine_cards") or ([env["fine_card"]] if env.get("fine_card") else [])
        codes = [card.get("violation_code") for card in cards]
        ok = any(str(x).startswith(want) for x in codes) if want else not codes
        right += ok
        reply = (env.get("reply") or env.get("question") or "")
        print(f"{'ok  ' if ok else 'FAIL'} {took:4.1f}s {message}\n      {reply.splitlines()[0][:110] if reply else ''}\n      charged: {codes}")
    print(f"{right}/{len(CASES)}")
    answer = "Total: ₹1,000 for not wearing a helmet (MV Act §194D).\nSecond offence: ₹2,000."
    for lang in ("hi-IN", "ta-IN"):
        res = bs.translate_text_checked(answer, lang)
        print(f"\n{lang} ({res.get('lines_kept_in_source', 0)} line(s) kept in English):\n{res['text']}")
