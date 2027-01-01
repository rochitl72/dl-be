#!/usr/bin/env python3
"""Two places, two offences and "and in <city>?" are priced side by side.
Run: python3 tests/test_compare.py"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TURN_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402

# (messages, text the last answer must contain, text it must not)
CASES = [
    (["fine for no helmet", "and in Bangalore?"], ["Chennai", "Bengaluru", "₹500", "₹1,000"], []),
    (["fine for jumping a red light", "what about Delhi?"], ["Delhi", "red traffic light", "Yet to be verified"], []),
    (["Is the helmet fine higher in Delhi or Chennai?"], ["| Delhi | Chennai |", "helmet"], []),
    (["compare drunk driving fine in Mumbai and Pune"], ["| Mumbai | Pune |", "₹10,000"], []),
    (["fine for no helmet vs triple riding"], ["helmet", "triple riding"], []),
    (["which is costlier, speeding or signal jumping?"], ["Over-speeding", "red traffic light"], []),
    (["fine for no helmet", "and for a car without insurance in Delhi?"], ["insurance", "Delhi"], ["helmet"]),
    (["I was riding without a helmet and jumped a red light", "and in Bangalore?"], ["Bengaluru", "helmet", "red traffic light"], []),
    (["is drunk driving fine more in Kerala than Tamil Nadu"], ["| Kerala | Tamil Nadu |"], []),
    (["what is the difference between parking and speeding fines"], ["no-parking", "Over-speeding"], []),
    (["I was riding without a helmet and without insurance"], ["What to do now|Total"], ["Side by side"]),
]


class Compare(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(api.app)
        cls.client.__enter__()
        tok = cls.client.post("/auth/device", json={"device_id": "2b3c4d5e-6f70-4182-9a3b-4c5d6e7f8091"}).json()
        cls.client.headers["Authorization"] = f"Bearer {tok['access_token']}"

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def test_comparisons(self):
        import re
        for turns, needed, banned in CASES:
            with self.subTest(turns=turns):
                sid = self.client.post("/api/sessions/new", json={"mode": "dynamic"}).json()["session_id"]
                self.client.post(f"/api/session/{sid}/geo/manual", json={"state_code": "TN", "city_code": "CHN"})
                for m in turns:
                    env = self.client.post(f"/api/session/{sid}/turn", json={"message": m, "prefer_rules": True}).json()
                text = env.get("reply") or env.get("question") or ""
                for s in needed:
                    self.assertRegex(text, "|".join(re.escape(p) for p in s.split("|")) if not s.startswith("|") else re.escape(s))
                for s in banned:
                    self.assertNotIn(s, text)


if __name__ == "__main__":
    unittest.main()
