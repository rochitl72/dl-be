#!/usr/bin/env python3
"""An amount that has not been checked is labelled in the answer; a verified one is not.
Run: python3 tests/test_unverified_label.py"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TURN_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402


class Label(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = TestClient(api.app)
        cls.client.__enter__()
        tok = cls.client.post("/auth/device", json={"device_id": "9f8e7d6c-5b4a-4938-8271-605948372615"}).json()
        cls.client.headers["Authorization"] = f"Bearer {tok['access_token']}"

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)

    def ask(self, *messages):
        sid = self.client.post("/api/sessions/new", json={"mode": "dynamic"}).json()["session_id"]
        self.client.post(f"/api/session/{sid}/geo/manual", json={"state_code": "TN", "city_code": "CHN"})
        for m in messages:
            env = self.client.post(f"/api/session/{sid}/turn", json={"message": m, "prefer_rules": True}).json()
        return env.get("reply") or env.get("question") or ""

    def test_unverified_amount_is_labelled(self):
        for turns in (["fine for jumping a red light"], ["fine for using phone while driving"],
                      ["fine for jumping a red light", "what about repeat offence?"],
                      ["I jumped a red light on my bike", "what is my total?"]):
            with self.subTest(turns=turns):
                self.assertIn("Yet to be verified", self.ask(*turns))

    def test_verified_amount_is_not(self):
        self.assertNotIn("Yet to be verified", self.ask("fine for no helmet"))

    def test_only_the_unchecked_offence_is_named(self):
        line = self.ask("I was riding without a helmet and jumped a red light").split("Yet to be verified:")[1]
        self.assertIn("red traffic light", line)
        self.assertNotIn("helmet", line)


if __name__ == "__main__":
    unittest.main()
