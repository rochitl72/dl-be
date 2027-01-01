#!/usr/bin/env python3
"""The model step may only take charges away, and the rules answer stands when it is unavailable.
Run: python3 tests/test_claim_model.py   (the model is faked)"""
from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import llm_provider  # noqa: E402
from scenario import claim_model, claims, extract_rules  # noqa: E402

SPEEDING = "I received a speeding challan although my speedometer showed 38"


def answer(*rows):
    return mock.patch.object(llm_provider, "ollama_chat", return_value=json.dumps(
        {"claims": [{"n": i, "status": s, "who": w} for i, (s, w) in enumerate(rows, 1)]}))


class ClaimModel(unittest.TestCase):
    def test_denied_act_is_reported(self):
        with answer(("denied", "self")):
            self.assertTrue(claim_model.check({}, SPEEDING))

    def test_admission_removes_nothing_and_is_recorded(self):
        session = {}
        with answer(("stated", "self")):
            self.assertEqual(claim_model.check(session, "I didn't wear a seat belt and got a ticket"), [])
        self.assertTrue(session.get("_claim_confirmed"))

    def test_offline_model_changes_nothing(self):
        with mock.patch.object(llm_provider, "ollama_chat", side_effect=llm_provider.LLMOfflineError("down")):
            self.assertEqual(claim_model.check({}, SPEEDING), [])

    def test_unknown_act_number_is_ignored(self):
        with mock.patch.object(llm_provider, "ollama_chat",
                               return_value='{"claims":[{"n":9,"status":"denied","who":"self"}]}'):
            self.assertEqual(claim_model.check({}, SPEEDING), [])

    def test_plain_statements_and_questions_cost_no_call(self):
        with mock.patch.object(llm_provider, "ollama_chat") as call:
            for text in ("I jumped a red light on my bike", "what is the fine for not wearing a helmet?"):
                claim_model.check({}, text)
            call.assert_not_called()

    def test_withdraw_only_removes(self):
        scn = extract_rules.extract("I was riding without a helmet and without insurance")
        before = {c for e in scn["events"] for c in e["offences"]}
        after = {c for e in claims.withdraw(scn, ["DOC_NO_INSURANCE"])["events"] for c in e["offences"]}
        self.assertEqual(after, before - {"DOC_NO_INSURANCE"})


if __name__ == "__main__":
    unittest.main()
