#!/usr/bin/env python3
"""No person may be charged for something they denied or did not do — and admissions must still be charged.
Run: python3 tests/test_false_accusations.py        (rules only, no model needed)
     python3 tests/test_false_accusations.py -v     (list every failure)"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
for p in (str(_BACKEND), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.insert(0, p)
os.environ.setdefault("TURN_RATE_LIMIT", "100000")

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
from claims_cases import CASES  # noqa: E402


def charged(env: dict) -> dict:
    """person label (lower case) → offence codes. "card" holds single-answer cards (no named person);
    "pending" the offence the bot is still asking about."""
    out: dict = {}
    for p in (env.get("scenario") or {}).get("people") or []:
        out.setdefault((p.get("label") or "").lower(), set()).update(o.get("code") for o in p.get("offences") or [])
    if not out:
        cards = (env.get("fine_cards") or []) + ([env["fine_card"]] if env.get("fine_card") else [])
        out["card"] = {c.get("violation_code") for c in cards}
    if env.get("intent") == "ask_slot":
        out["pending"] = {(env.get("session_state") or {}).get("violation_code")} - {None}
    return out


def problems(env: dict, must_not: dict, must: dict) -> list:
    have, bad = charged(env), []
    every = set().union(*have.values() or [set()])
    if env.get("disputed"):
        must_not = {}                       # shown only as an allegation ("if upheld"), not as something done

    def mine(who):
        if who == "you":
            return have.get("you", set())
        return set().union(*[v for k, v in have.items() if who in k] or [set()])

    for who, prefixes in must_not.items():
        bad += [f"{who} wrongly charged {c}" for c in sorted(every if who == "any" else mine(who))
                if c.startswith(tuple(prefixes))]
    for who, prefixes in must.items():
        got = mine(who) | have.get("card", set()) | have.get("pending", set())
        bad += [f"{who} missing {p}" for p in prefixes if not any(c.startswith(p) for c in got)]
    if env.get("disputed") and must and not any("wrongly" in b for b in bad) and env.get("_admission"):
        bad.append("admission worded as a dispute")
    return bad


def run(cases) -> list:
    failures = []
    with TestClient(api.app) as c:
        tok = c.post("/auth/device", json={"device_id": "e5f6a7b8-c9d0-4123-a456-7890abcdef01"}).json()["access_token"]
        c.headers["Authorization"] = f"Bearer {tok}"
        for msg, must_not, must in cases:
            sid = c.post("/api/sessions/new", json={"mode": "dynamic"}).json()["session_id"]
            c.post(f"/api/session/{sid}/geo/manual", json={"state_code": "TN", "city_code": "CHN"})
            env = c.post(f"/api/session/{sid}/turn", json={"message": msg, "prefer_rules": True}).json()
            env["_admission"] = not must_not
            bad = problems(env, must_not, must)
            if bad:
                failures.append((msg, bad, (env.get("reply") or env.get("question") or "")[:90].replace("\n", " ")))
    return failures


class FalseAccusations(unittest.TestCase):
    def test_claims(self):
        failures = run(CASES)
        self.assertEqual(failures, [], "\n" + "\n".join(f"{m!r}: {b}" for m, b, _ in failures))


if __name__ == "__main__":
    failures = run(CASES)
    for msg, bad, reply in failures:
        print(f"FAIL {msg!r}: {bad}" + (f"  | {reply}" if "-v" in sys.argv else ""))
    print(f"{len(CASES) - len(failures)}/{len(CASES)} pass")
    sys.exit(1 if failures else 0)
