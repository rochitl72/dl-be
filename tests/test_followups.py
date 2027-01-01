#!/usr/bin/env python3
"""A follow-up is answered about the offence just discussed, never about a new one matched from its wording.
Run: python3 tests/test_followups.py   (rules only)"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TURN_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402

HELMET, PILLION, DRUNK = "SAFETY_NO_HELMET_RIDER", "SAFETY_NO_HELMET_PILLION", "IMPAIRED_DRUNK"
INS, TRIPLE, RED = "DOC_NO_INSURANCE", "SAFETY_MORE_THAN_2_ON_2W", "SIGNAL_RED_LIGHT_JUMPING"

# (first message, follow-up, offence the answer must be about, text it must contain)
CASES = [
    ("I was riding without a helmet", "what if it was the second time?", HELMET, "Repeat"),
    ("what is the fine for not wearing a helmet?", "what if it was the second time?", HELMET, "Repeat"),
    ("helmet fine in chennai", "and the second time?", HELMET, "Repeat"),
    ("what is the fine for drunk driving", "what about repeat offence?", DRUNK, "15,000"),
    ("what is the fine for drunk driving", "can I go to jail?", DRUNK, "Imprisonment"),
    ("what is the fine for drunk driving", "can it be paid on the spot?", DRUNK, "compoundable"),
    ("fine for no insurance", "second offence?", INS, "4,000"),
    ("fine for triple riding", "what about the 2nd time", TRIPLE, "Repeat|repeat"),
    ("I jumped a red light on my bike", "what if it's my second time?", RED, "2,000"),
    ("helmet fine", "dusri baar kitna?", HELMET, "Repeat"),
    ("I was riding without a helmet", "and for the pillion?", PILLION, "Pillion"),
    ("what is the fine for not wearing a helmet?", "and in a car without seatbelt?",
     "SAFETY_NO_SEATBELT_DRIVER", "Driver not wearing"),
    ("fine for no helmet", "and if caught twice?", HELMET, "Repeat"),
    ("fine for no helmet", "what about the person sitting behind", PILLION, "Pillion"),
    ("fine for seat belt", "can I pay it online?", "SAFETY_NO_SEATBELT_DRIVER", "echallan"),
    ("I was not drunk", "what if it was the second time?", None, "Which offence"),
    ("fine for no helmet", "and for jumping a signal?", RED, "2,000|1,000"),
    ("I was riding without a helmet", "and for jumping a signal?", RED, "2,000|1,000"),
    ("I was riding without a helmet", "what about drunk driving", DRUNK, "10,000"),
]


class FollowUps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(api.app)
        cls.client.__enter__()
        tok = cls.client.post("/auth/device", json={"device_id": "f0e1d2c3-b4a5-4968-8776-655443322110"}).json()
        cls.client.headers["Authorization"] = f"Bearer {tok['access_token']}"

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_follow_ups(self):
        import re
        for first, follow, code, expected in CASES:
            with self.subTest(follow=follow, after=first):
                sid = self.client.post("/api/sessions/new", json={"mode": "dynamic"}).json()["session_id"]
                self.client.post(f"/api/session/{sid}/geo/manual", json={"state_code": "TN", "city_code": "CHN"})
                for message in (first, follow):
                    env = self.client.post(f"/api/session/{sid}/turn",
                                           json={"message": message, "prefer_rules": True}).json()
                self.assertRegex(env.get("reply") or "", re.compile(expected, re.I))
                self.assertEqual((env.get("fine_card") or {}).get("violation_code"), code)


if __name__ == "__main__":
    unittest.main()
