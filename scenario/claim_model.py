"""
Ask the model whether the person is saying an act happened, or disputing it.

The phrase rules in claims.py only catch wordings they know. This step reads the whole sentence, and it can
only take a charge away: a "denied" (or "someone else did it") label removes an offence the rules found,
nothing the model says ever adds one. If the model is slow or down, the rules answer stands.
"""
from __future__ import annotations

import json
import logging
import os
import re
from typing import Dict, List, Optional

from . import claims

log = logging.getLogger("drivelegal.claims")

_SYSTEM = """You read one message sent to an Indian traffic-law helper. For EACH numbered act, say what the message claims.
status:
 stated = the message says as fact that someone did it (an admission, or a plain account of what happened)
 denied = the speaker says it did not happen, or gives a reason why the accusation or challan is wrong
 asked  = the speaker only asks about the rule, fine or law; nobody is said to have done it
who did it or is accused of it: self, other, nobody.
Being fined, caught or booked is NOT a denial unless the speaker also says or shows that it is wrong.
Use "denied" whenever the speaker gives any fact that would make the accusation false, even without saying "no" or "wrong":
the real reading was below the limit, they were somewhere else, they had the document, the item was being worn.
Reply with JSON only.

Examples:
Message: I am not a drinker, the constable is making it up. Acts: 1. drunk driving
{"claims":[{"n":1,"status":"denied","who":"self"}]}
Message: A belt fine came though my strap was across me all the way. Acts: 1. not wearing a seat belt
{"claims":[{"n":1,"status":"denied","who":"self"}]}
Message: My cousin took my car and sped past the camera. Acts: 1. speeding
{"claims":[{"n":1,"status":"stated","who":"other"}]}
Message: I had no helmet and no papers, and they fined me. Acts: 1. not wearing a helmet 2. not having insurance
{"claims":[{"n":1,"status":"stated","who":"self"},{"n":2,"status":"stated","who":"self"}]}
Message: Yes I was on a call but I never crossed any red. Acts: 1. using a phone while driving 2. jumping a red light
{"claims":[{"n":1,"status":"stated","who":"self"},{"n":2,"status":"denied","who":"self"}]}
Message: gaadi khadi thi, phir bhi speed ka challan aaya. Acts: 1. speeding
{"claims":[{"n":1,"status":"denied","who":"self"}]}
Message: Overloading penalty for a lorry in Punjab. Acts: 1. overloading
{"claims":[{"n":1,"status":"asked","who":"nobody"}]}
Message: Challan says 90 but I never go above 50 on that stretch. Acts: 1. speeding
{"claims":[{"n":1,"status":"denied","who":"self"}]}
Message: Fined for no PUC paper and it was sitting in my glovebox. Acts: 1. driving without a pollution certificate
{"claims":[{"n":1,"status":"denied","who":"self"}]}
Message: Seat strap on, cop still wrote me up. Acts: 1. not wearing a seat belt
{"claims":[{"n":1,"status":"denied","who":"self"}]}"""

_SCHEMA = {"type": "object", "required": ["claims"], "properties": {"claims": {"type": "array", "items": {
    "type": "object", "required": ["n", "status", "who"], "properties": {
        "n": {"type": "integer"},
        "status": {"type": "string", "enum": ["stated", "denied", "asked"]},
        "who": {"type": "string", "enum": ["self", "other", "nobody"]}}}}}}

_ASKING = re.compile(r"^\W*(?:what|how|is|are|can|could|does|do|which|when|why|will|would|should|fine|penalty)\b", re.I)
_MAX_ACTS = 4


def enabled() -> bool:
    return os.environ.get("CLAIM_MODEL", "1").strip().lower() not in ("0", "false", "no")


def act_name(code: str) -> str:
    family = claims.family_of(code)
    if family:
        return claims.ACT_NAMES[family]
    from .kb import get_kb
    return get_kb().name(code).lower()


def worth_asking(text: str) -> bool:
    """Only when something in the message could turn an account into a dispute."""
    if len((text or "").split()) < 4:
        return False
    if claims.denials(text):              # the phrase rules already read what is denied; leave the rest to them
        return False
    if _ASKING.match(text) and not re.search(r"\b(?:fined|booked|charged|challan|ticket|wrong|fake)\b", text, re.I):
        return False
    return claims.doubtful(text)


def candidates(text: str) -> List[str]:
    """Offences the rules pipeline would put on screen for this message."""
    from . import extract_rules
    codes = [c for e in extract_rules.extract(text)["events"] for c in e["offences"]]
    if not codes and not claims.denials(text):
        from dynamic_chatbot import resolve_violation_from_text
        from graph_engine import get_graph_engine
        match = resolve_violation_from_text(text, None, None, get_graph_engine()).get("match")
        if match:
            codes = [match["code"]]
    return list(dict.fromkeys(codes))[:_MAX_ACTS]


def label(text: str, codes: List[str]) -> Optional[Dict[str, dict]]:
    """code → {"status", "who"}; None when the model can't answer."""
    import llm_provider
    acts = " ".join(f"{i}. {act_name(c)}" for i, c in enumerate(codes, 1))
    try:
        raw = llm_provider.ollama_chat(
            [{"role": "system", "content": _SYSTEM}, {"role": "user", "content": f"Message: {text[:600]} Acts: {acts}"}],
            max_tokens=40 + 30 * len(codes), temperature=0, schema=_SCHEMA, purpose="extract",
            timeout=float(os.environ.get("CLAIM_TIMEOUT", "8") or 8))
        rows = json.loads(raw)["claims"]
        return {codes[r["n"] - 1]: {"status": r["status"], "who": r["who"]}
                for r in rows if isinstance(r.get("n"), int) and 1 <= r["n"] <= len(codes)}
    except Exception as exc:              # offline, slow or malformed: rules answer stands
        log.info("claim labelling skipped: %s", exc)
        return None


def check(session: dict, text: str) -> List[str]:
    """Offence codes the speaker is not saying happened. Also records when everything was admitted."""
    session.pop("_claim_confirmed", None)
    if not enabled() or not worth_asking(text):
        return []
    try:
        codes = candidates(text)
    except Exception:
        log.exception("could not list the acts to check")
        return []
    if not codes:
        return []
    labels = label(text, codes)
    if labels is None:
        return []
    denied = [c for c in codes if (labels.get(c) or {}).get("status") == "denied"]
    if not denied and all(labels.get(c) == {"status": "stated", "who": "self"} for c in codes):
        session["_claim_confirmed"] = True
    log.info("claims: %s", labels)
    return denied
