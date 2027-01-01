"""
Two places, two offences, or "and in <city>?": priced side by side from the same fine tables.

Deterministic. It answers only questions; a story ("I was riding without a helmet and ...") is left to
the scenario engine.
"""
from __future__ import annotations

import re
from typing import List, Optional

from graph_engine import get_graph_engine

_CUE = re.compile(r"\b(compar\w+|vs\.?|versus|differen\w+|differ|higher|lower|costlier|cheaper|more expensive|"
                  r"more than|less than|which is more|(?:more|less)\b.{0,30}?\bthan)(?!\w)", re.I)
_FOLLOW = re.compile(r"^\W*(?:and|what about|how about|same (?:for|in))\b", re.I)
_STORY = re.compile(r"\b(?:i|he|she|we|they)\s+(?:was|were|am|got|had|drove|rode|jumped|hit|did|didn'?t|have been)\b", re.I)
_SPLIT = re.compile(r"\bvs\.?(?!\w)|\bversus\b|\bor\b|\band\b|\bthan\b|\bbetween\b|[,;/?]", re.I)
_SHORT_PLACES = {"goa", "diu"}


def places(text: str) -> List[dict]:
    """Cities and states named in the text, in order."""
    eng = get_graph_engine()
    cities, states = eng.city_by_alias(), eng.state_by_alias()
    words = [(m.group(0).lower(), m.start()) for m in re.finditer(r"[A-Za-z]+", text)]
    found, i = [], 0
    while i < len(words):
        for n in (3, 2, 1):
            phrase = " ".join(w for w, _ in words[i:i + n])
            if i + n > len(words) or (len(phrase) < 4 and phrase not in _SHORT_PLACES):
                continue
            if phrase in cities:
                code, state = cities[phrase][0]
                name = (eng.get_city(code) or {}).get("name", phrase.title())
                found.append({"city": code, "state": state, "name": re.split(r"\s*[(/]", name)[0]})
            elif phrase in states:
                code = states[phrase]
                found.append({"city": None, "state": code, "name": (eng.get_state(code) or {}).get("name", phrase.title())})
            else:
                continue
            found[-1]["words"] = phrase
            i += n - 1
            break
        i += 1
    unique = {(p["state"], p["city"]): p for p in found}
    return list(unique.values())


def offences(text: str, named_places: List[dict], session: dict) -> List[str]:
    from dynamic_chatbot import resolve_violation_from_text
    for p in named_places:
        text = re.sub(rf"\b(?:in\s+)?{re.escape(p['words'])}\b", " ", text, flags=re.I)
    codes = []
    for part in _SPLIT.split(text):
        if len(part.strip()) < 4:
            continue
        match = resolve_violation_from_text(part, session.get("road_bucket"), None, get_graph_engine()).get("match")
        if match:
            codes.append(match["code"])
        elif re.search(r"\bparking\b", part, re.I):     # the bare word is a fine to compare, not a story
            codes.append("PARK_NO_PARKING")
    return list(dict.fromkeys(codes))[:4]


def _card(code: str, place: dict, session: dict) -> Optional[dict]:
    return get_graph_engine().quick_fine(code, place["state"], place["city"], session.get("vehicle_fine_class"))


def _amount(card: Optional[dict]) -> str:
    if not card or card.get("fine_first") is None:
        return "not listed"
    star = " \\*" if card.get("verify_status") == "unverified" else ""
    repeat = f" (repeat ₹{card['fine_repeat']:,})" if card.get("fine_repeat") else ""
    first = f"₹{card['fine_first']:,}" if card["fine_first"] else "warning"
    return f"{first}{repeat}{star}"


def _here(session: dict) -> dict:
    return {"city": session.get("city_code"), "state": session.get("state_code"),
            "name": re.split(r"\s*[(/]", session.get("city_name") or session.get("state_code") or "India")[0]}


def answer(session: dict, text: str, current: List[dict]) -> Optional[dict]:
    """{"reply", "codes"} for a comparison or a place follow-up; None when the message is neither."""
    if _STORY.search(text) or len(text.split()) > 25:
        return None
    follow = bool(_FOLLOW.match(text))
    cue = bool(_CUE.search(text))
    where = places(text)
    if not (cue or follow):
        return None
    codes = offences(text, where, session)
    current_codes = [c["violation_code"] for c in current if c and c.get("violation_code")]
    here = _here(session)

    if len(where) >= 2:                                   # two places named
        codes = codes or current_codes
    elif cue and len(codes) >= 2:                         # two offences named
        where = where or [here]
    elif follow and len(where) == 1 and (codes or current_codes):
        codes = codes or current_codes                    # "and in Bangalore?"
        if (where[0]["state"], where[0]["city"]) != (here["state"], here["city"]):
            where = [here, where[0]] if codes == current_codes else where
    else:
        return None
    if not codes or (len(codes) < 2 and len(where) < 2 and not follow):
        return None

    rows, starred = [], False
    for code in codes:
        cells = [_amount(_card(code, p, session)) for p in where]
        starred = starred or any(c.endswith("*") for c in cells)
        name = (get_graph_engine().get_violation(code) or {}).get("name", code)
        rows.append(f"| {name} | " + " | ".join(cells) + " |")
    head = "| Offence | " + " | ".join(p["name"] for p in where) + " |\n|" + "---|" * (len(where) + 1)
    reply = "**Side by side** (first offence):\n\n" + head + "\n" + "\n".join(rows)
    if starred:
        reply += "\n\n\\* Yet to be verified against an official notification."
    return {"reply": reply, "codes": codes}


def takes_over(session: dict, text: str, current: List[dict]) -> bool:
    """A place name alone means "price it there"; this says when the message asks for more than that."""
    side = answer(session, text, current)
    if not side:
        return False
    first = [c.get("violation_code") for c in current[:1]]
    return len(places(text)) >= 2 or side["codes"] != first
