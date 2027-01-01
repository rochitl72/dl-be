#!/usr/bin/env python3
"""Score dispute handling against the real model, with and without it.
Run:  OLLAMA_URL=http://<server>:11434 python3 tests/eval_claims_live.py [-v]
Not part of the unit suite: it needs the model server."""
from __future__ import annotations

import os
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE)]
os.environ.setdefault("TURN_RATE_LIMIT", "100000")
os.environ.setdefault("LLM_ASYNC_EXTRACT", "1")

import logging  # noqa: E402

logging.disable(logging.WARNING)

from fastapi.testclient import TestClient  # noqa: E402

import api  # noqa: E402
import claims_cases  # noqa: E402
import claims_unseen  # noqa: E402
from scenario import claim_model  # noqa: E402
from test_false_accusations import problems  # noqa: E402

TIMES = []
_label = claim_model.label


def timed(text, codes):
    t = time.time()
    out = _label(text, codes)
    TIMES.append((time.time() - t, out is None))
    return out


claim_model.label = timed


def run(client, cases, ai):
    os.environ["CLAIM_MODEL"] = "1" if ai else "0"
    wrong, missing, lines = 0, 0, []
    for msg, must_not, must in cases:
        sid = client.post("/api/sessions/new", json={"mode": "dynamic"}).json()["session_id"]
        client.post(f"/api/session/{sid}/geo/manual", json={"state_code": "TN", "city_code": "CHN"})
        env = client.post(f"/api/session/{sid}/turn", json={"message": msg, "prefer_rules": not ai}).json()
        env["_admission"] = not must_not
        bad = problems(env, must_not, must)
        if bad:
            wrong += any("wrongly" in b for b in bad)
            missing += not any("wrongly" in b for b in bad)
            lines.append(f"  FAIL {msg!r}: {bad}")
    return len(cases) - wrong - missing, wrong, missing, lines


with TestClient(api.app) as c:
    tok = c.post("/auth/device", json={"device_id": "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"}).json()["access_token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    for name, cases in (("tuning", claims_cases.CASES), ("seen", claims_unseen.SEEN), ("unseen", claims_unseen.UNSEEN), ("fresh", claims_unseen.FRESH)):
        for ai in (False, True):
            TIMES.clear()
            ok, wrong, missing, lines = run(c, cases, ai)
            extra = ""
            if ai and TIMES:
                t = sorted(x for x, _ in TIMES)
                extra = (f" | model calls {len(t)}, failed {sum(f for _, f in TIMES)}, "
                         f"median {statistics.median(t):.2f}s, slowest {t[-1]:.2f}s")
            print(f"{name:7} {'with model' if ai else 'rules only':10}: {ok}/{len(cases)} right, "
                  f"{wrong} wrongly charged, {missing} missing{extra}", flush=True)
            if "-v" in sys.argv and ai:
                print("\n".join(lines))
