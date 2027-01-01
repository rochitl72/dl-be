#!/usr/bin/env python3
"""Messages in Indian scripts are read through the translator, and a lost figure is never accepted.
Run: python3 tests/test_incoming_translation.py   (the translator is faked)"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TURN_RATE_LIMIT", "100000")

import bhashini_service as bs  # noqa: E402

HINDI = "मैं बिना हेलमेट के बाइक चला रहा था"


def translator(english):
    return mock.patch.object(bs, "_post_json", return_value={"document": {"l0": english}})


@mock.patch.dict(os.environ, {"DL_TRANSLATOR_USER": "x", "DL_TRANSLATOR_PASSWORD": "y"})
class Incoming(unittest.TestCase):
    def setUp(self):
        bs._down_until = 0.0
        bs._cache.clear()

    def test_script_detection(self):
        self.assertEqual(bs.script_language(HINDI), "hi")
        self.assertEqual(bs.script_language("நான் ஹெல்மெட் இல்லாமல் பைக் ஓட்டினேன்"), "ta")
        for text in ("no helmet fine", "helmet illama bike", "", "500?"):
            self.assertIsNone(bs.script_language(text))

    def test_native_digits_count_as_the_same_figure(self):
        with translator("I was going at 90"):
            self.assertEqual(bs.incoming_to_english("मैं ९० पर चल रहा था")["english"], "I was going at 90")

    def test_lost_figure_is_rejected(self):
        with translator("I was going fast"):
            self.assertIsNone(bs.incoming_to_english("मैं 90 पर चल रहा था"))

    def test_translator_down_is_not_retried_at_once(self):
        with mock.patch.object(bs, "_post_json", side_effect=bs.TranslatorOfflineError("down")) as call:
            self.assertIsNone(bs.incoming_to_english(HINDI))
            self.assertIsNone(bs.incoming_to_english(HINDI))
            self.assertEqual(call.call_count, 1)

    def test_outgoing_line_that_lost_an_amount_stays_in_english(self):
        with mock.patch.object(bs, "_supported_langs", return_value={"en", "hi"}), \
             mock.patch.object(bs, "_post_json", return_value={"document": {"l0": "जुर्माना", "l1": "सावधान रहें"}}):
            res = bs.translate_text_checked("Fine: ₹1,000.\nStay safe.", "hi-IN")
        self.assertEqual(res["text"], "Fine: ₹1,000.\nसावधान रहें")
        self.assertEqual(res["lines_kept_in_source"], 1)

    def test_colon_written_as_a_letter_is_restored(self):
        self.assertEqual(bs._restore_colons("Total: ₹1,000", "कुलः ₹1,000"), "कुल: ₹1,000")
        self.assertEqual(bs._restore_colons("Total: ₹1,000", "மொத்தம்ஃ ₹1,000"), "மொத்தம்: ₹1,000")
        self.assertEqual(bs._restore_colons("So pay it", "अतः भुगतान करें"), "अतः भुगतान करें")

    def test_hindi_message_reaches_the_rules_in_english(self):
        from fastapi.testclient import TestClient
        import api
        with TestClient(api.app) as client, translator("I was riding a bike without a helmet"):
            token = client.post("/auth/device", json={"device_id": "0a1b2c3d-4e5f-4061-8728-394a5b6c7d8e"}).json()
            client.headers["Authorization"] = f"Bearer {token['access_token']}"
            sid = client.post("/api/sessions/new", json={"mode": "dynamic"}).json()["session_id"]
            client.post(f"/api/session/{sid}/geo/manual", json={"state_code": "TN", "city_code": "CHN"})
            env = client.post(f"/api/session/{sid}/turn", json={"message": HINDI, "prefer_rules": True}).json()
        text = env.get("reply") or env.get("question") or ""
        self.assertIn("I read this as", text)
        self.assertRegex(text.lower(), "helmet")
        self.assertEqual(env.get("input_language"), "hi")


if __name__ == "__main__":
    unittest.main()
