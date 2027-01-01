"""Say in the answer text when an amount in it has not been checked against an official source."""
from __future__ import annotations

from typing import Dict, List


def _names(env: dict, session: dict, reply: str) -> List[str]:
    found: Dict[str, str] = {}           # lower-case name -> name as shown

    def add(name, status):
        if name and status == "unverified":
            found.setdefault(name.lower(), name)

    shown = list(env.get("fine_cards") or []) + ([env["fine_card"]] if env.get("fine_card") else [])
    for card in shown:
        add(card.get("violation_name"), card.get("verify_status"))
    story = env.get("scenario") or {}
    for person in story.get("people") or []:
        for o in person.get("offences") or []:
            add(o.get("name"), o.get("verify_status"))
    for row in story.get("may_apply") or []:
        if row.get("fine_first") is not None:
            from graph_engine import get_graph_engine
            card = get_graph_engine().quick_fine(row["code"], session.get("state_code"), session.get("city_code")) or {}
            add(row.get("name"), card.get("verify_status"))
    if not shown and not story:          # totals and comparisons: only what the text names
        low = reply.lower()
        for card in list(session.get("answer_cards") or []) + [session.get("last_fine_card") or {}]:
            if str(card.get("violation_name") or "").lower() in low:
                add(card.get("violation_name"), card.get("verify_status"))
    return list(found.values())


def note(env: dict, session: dict) -> dict:
    key = "reply" if env.get("reply") else "question"
    reply = env.get(key) or ""
    if "₹" not in reply or "yet to be verified" in reply.lower():
        return env
    names = _names(env, session, reply)
    if not names:
        return env
    line = ("⚠️ **Yet to be verified:** " + "; ".join(names)
            + " — not yet checked against an official notification. Confirm on your e-challan.")
    env[key] = f"{reply}\n\n{line}"
    story = env.get("scenario")
    if story and "tail" in story:        # the card view shows head, people, tail
        story["tail"] = f"{story['tail']}\n\n{line}".strip()
    return env
