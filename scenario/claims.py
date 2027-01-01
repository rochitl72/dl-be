"""
What the person says did NOT happen.

"I was not drunk", "they fined me but my helmet was on", "I had nothing to drink", "my friend did it" are
claims against a charge. The extractors look for offence words, so without this layer a denial reads as
an admission. Nothing here adds a charge; it only takes charges away from the person who denied them.

    denials("I wasn't drunk but I jumped the signal")  -> [Denial("drunk", "self", …)]
    apply(scn)                                         -> scn without the denied offences
"""
from __future__ import annotations

import re
from typing import List, NamedTuple, Optional

R = lambda p: re.compile(p, re.I)


class Denial(NamedTuple):
    family: str
    who: str          # "self", or the word used for the other person ("brother", "he")
    clause: str


def _w(alternatives: str) -> str:
    return rf"(?<![\w])(?:{alternatives})(?![\w])"


# family → offence code prefixes it removes, and the words used in a reply
FAMILIES = {
    "drunk": (("IMPAIRED_DRUNK",), "drink and drive"),
    "drugs": (("IMPAIRED_DRUG",), "drive under the influence of drugs"),
    "red_light": (("SIGNAL_RED",), "jump the signal"),
    "speed": (("SPEED_OVER", "SPEED_EXCESSIVE"), "over-speed"),
    "phone": (("DIST_MOBILE",), "use a phone while driving"),
    "wrong_side": (("DIR_WRONG",), "drive on the wrong side"),
    "parking": (("PARK_",), "park illegally"),
    "hit": (("ACC_", "CRIM_"), "hit anyone or leave the scene"),
    "racing": (("DANGER_RACING", "DANGER_STUNT", "DANGER_RASH"), "race, stunt or drive rashly"),
    "helmet": (("SAFETY_NO_HELMET",), "ride without a helmet"),
    "seatbelt": (("SAFETY_NO_SEATBELT",), "drive without a seat belt"),
    "licence": (("DOC_NO_DL",), "drive without a licence"),
    "insurance": (("DOC_NO_INSURANCE",), "drive without insurance"),
}

# The wrongdoing itself. "not <this>" is a denial.
_ACT = {
    "drunk": r"drunk\w*|drinking|drank|drink|alcohol|liquor|daaru|daru|sharab|shraab|nashe|nasha|शराब|नशे|दारू",
    "drugs": r"drugs?|ganja|weed",
    "red_light": r"(?:jump\w*|ran|run|running|cross\w*|br[eo]ak\w*|broke|skip\w*|violat\w*)\W+(?:\w+\W+){0,2}?(?:red|signal|light)\w*|"
                 r"signal\W+(?:jump\w*|tod\w*|break\w*)|signal jumping|सिग्नल",
    "speed": r"speeding|over[- ]?speed\w*|(?:going|driving|riding)\W+(?:too\W+)?fast|too fast|above the (?:speed )?limit",
    "phone": r"(?:using|used|use|talking|talked|speaking|texting|looking at|holding|touch\w*)\W+(?:on\W+|to\W+)?(?:\w+\W+){0,1}?"
             r"(?:phone|mobile)|(?:on|with) (?:my |the )?(?:phone|mobile)|texting",
    "wrong_side": r"(?:on |in |down )?(?:the )?wrong (?:side|way)",
    "parking": r"park(?:ed)?(?=\W+(?:in|on|at|there|near|illegally|wrong))|illegally parked",
    "hit": r"hit(?=\W+(?:any|a |an |the |him|her|them|some|\w*body))|knock\w*|ran over|run over|fled|flee|ran away",
    "racing": r"racing|raced|race|stunts?|wheelie|rash(?:ly)?",
}

# Saying they did the right thing. Negating one of these ("was not wearing") is an admission, not a denial.
_COMPLY = {
    "drunk": [r"sober", r"tee ?total\w*", r"(?:zero|no) (?:alcohol|drinks?)\b", r"(?:not|never) (?:\w+ )?(?:touched|had|taken?) a (?:single )?drop",
              r"never (?:drink|drank|consume\w*)"],
    "red_light": [r"(?:it|light|signal) (?:was|turned) (?:still )?(?:green|amber|yellow)", r"stopped (?:at|for) (?:the |a )?(?:red|signal)"],
    "speed": [r"(?:within|under|below) (?:the )?(?:speed )?limit"],
    "phone": [r"(?:phone|mobile) (?:was|is) (?:in|inside) (?:my |the )?(?:pocket|bag|dashboard|glove\w*|holder)"],
    "helmet": [r"(?:was |am |i'?m )?(?:wearing|wore) (?:a |an |my |the |his |her )?(?:isi |full[- ]face )?helmet",
               r"had (?:a |my |the |his |her )?helmet on(?! (?:the |my )?(?:handle|seat|tank|mirror|bike|scooter))",
               r"helmet (?:was|is) on(?! (?:the |my )?(?:handle|seat|tank|mirror|bike|scooter))",
               r"helmet (?:was|is)? ?(?:on|strapped on) my head|it was on my head",
               r"helmet (?:pehna|pahna|pehana|lagaya|pehen ke) (?:tha|hua tha)|(?:pehna|lagaya) tha helmet",
               r"helmet (?:pottu ?)?(?:irundhen|irundhaen|irunthen|pottirundhen|pottirunthen|pottrundhen)"],
    "seatbelt": [r"(?:was |am |i'?m )?(?:wearing|wore) (?:a |my |the )?seat ?belt", r"had (?:a |my |the )?seat ?belt (?:on|fastened)",
                 r"seat ?belt (?:was|is) (?:on|fastened|buckled|worn)", r"(?:was )?(?:buckled up|belted up)",
                 r"seat ?belt (?:pehna|lagaya|lagayi) (?:tha|thi)"],
    "licence": [r"licen[cs]e (?:was|is) (?:still )?(?:valid|current|genuine)", r"(?:had|have|has|hold) (?:a |my |the )?valid (?:driving )?licen[cs]e",
                r"(?:i )?(?:do |did )?(?:have|had) (?:a |my |the )?(?:driving )?licen[cs]e(?! (?:expired|suspended))"],
    "insurance": [r"insurance (?:was|is) (?:still )?(?:valid|active|current|in force)", r"(?:had|have|has) (?:a |my )?valid insurance",
                  r"(?:vehicle|bike|car|scooter|it) (?:was|is) insured"],
}

_NEG_EN = r"(?:not|never|no way|\w+n't|dint|didnt|wasnt|werent|isnt|arent|dont|doesnt|havent|hadnt|couldnt|wouldnt|cant|wont)"
# words that, between the negator and the act, mean it is not a denial ("didn't mean to jump", "not only drunk")
_NOT_DENIAL = r"(?:only|just|notice\w*|see|saw|know|knew|realis\w*|realiz\w*|mean|meant|intend\w*|want\w*|stop\w*|wear\w*|have|had a|liable|responsible|helmet|belt|licen[cs]e|insur\w*)"
_NEG_BEFORE = {f: R(rf"(?<![\w]){_NEG_EN}(?![\w])(?P<gap>(?:\W+[\w']+){{0,3}}?)\W+{_w(a)}") for f, a in _ACT.items()}
_FALSE_THAT = {f: R(rf"\b(?:false|not true|a lie|lie|wrong\w*|fake) that\b[^.]{{0,25}}?{_w(a)}") for f, a in _ACT.items()}
# Hindi / Tamil (script or romanised): the negator follows the act
_NEG_AFTER = r"(?:nahi|nahin|nahee|nai|illa|illai|pannala|pannalai|pannale|नहीं|இல்லை|பண்ணல|பண்ணவில்லை)"
_AFTER = {f: R(rf"{_w(a)}(?P<gap>(?:\W+[^\s,.]+){{0,5}}?)\W+{_NEG_AFTER}(?![\w])") for f, a in _ACT.items()}
_AFTER_GAP_STOP = R(r"helmet|belt|licen|insur|हेलमेट")
_FUSED = {  # verbs that carry the negation inside them
    "drunk": R(r"kudi(?:kk?a(?:la|lai|le|villai)|kkavillai)|குடிக்க(?:ல|வில்லை)|குடிக்கல"),
    "red_light": R(r"signal (?:jump )?pannal\w*|சிக்னல்.{0,20}(?:இல்லை|பண்ணல)"),
}
_HINDI_BEFORE = {"red_light": R(r"(?:signal|सिग्नल)\W+(?:nahi|nahin|नहीं)\W+(?:tod\w*|तोड़\w*)")}
_COMPLY_RX = {f: R("|".join(rf"(?<![\w])(?:{p})" for p in ps)) for f, ps in _COMPLY.items()}
_NEG_TAIL = R(rf"(?<![\w]){_NEG_EN}(?![\w])(?:\W+\w+){{0,2}}\W*$")

# someone else was driving / did it: none of the conduct is the narrator's
_NOT_ME = R(r"\b(?:some(?:one|body) else|another (?:person|guy|man))\b.{0,20}\b(?:was )?(?:riding|driving|rode|drove|using)\b|"
            r"\b(?:i|we) (?:saw|watched|noticed) (?:a |an |some |one |another )?(?:some)?(?:man|woman|guy|person|rider|driver|boy|girl|one|body)\b"
            r"(?: who (?:was|is))? (?:riding|driving|jumping|speeding|without|using|doing)\b")

_THIRD = R(r"^\W*(?:and |but |also )?(?:(?:my|our|the|a|an) )?(?P<who>he|she|they|friend|brother|sister|father|dad|mother|mom|wife|"
           r"husband|son|daughter|uncle|aunt|cousin|neighbou?r|driver|colleague|boss|kid|child|bhai|dost)\b")
_SPLIT = R(r"[.!?;,\n]+|\b(?:but|though|although|yet|because|whereas|however)\b|\band\b(?= (?:i|my|he|she|they|we|the)\b)")


# how each act is named to the model ("did it happen?")
ACT_NAMES = {"drunk": "drunk driving", "drugs": "driving under the influence of drugs", "red_light": "jumping a red light",
             "speed": "speeding", "phone": "using a phone while driving", "wrong_side": "driving on the wrong side",
             "parking": "parking illegally", "hit": "leaving the scene after hitting someone",
             "racing": "racing, stunts or rash driving", "helmet": "not wearing a helmet",
             "seatbelt": "not wearing a seat belt", "licence": "driving without a licence",
             "insurance": "driving without insurance"}


def family_of(code: str) -> Optional[str]:
    return next((f for f, (prefixes, _) in FAMILIES.items() if code.startswith(prefixes)), None)


def denials(text: str) -> List[Denial]:
    out: List[Denial] = []
    text = text or ""
    for raw in _SPLIT.split(text):
        clause = (raw or "").strip()
        if len(clause) < 3:
            continue
        third = _THIRD.match(clause)
        who = third.group("who").lower() if third else "self"
        found = set()
        for fam, rx in _COMPLY_RX.items():
            for m in rx.finditer(clause):
                # "never drink" carries its own negator; "was not wearing" does not count
                if not _NEG_TAIL.search(clause[:m.start()]):
                    found.add(fam)
        for fam, rx in _NEG_BEFORE.items():
            m = rx.search(clause)
            if m and not re.search(_w(_NOT_DENIAL), m.group("gap"), re.I):
                found.add(fam)
        for fam, rx in _AFTER.items():
            m = rx.search(clause)
            if m and not _AFTER_GAP_STOP.search(m.group("gap")):
                found.add(fam)
        for table in (_FALSE_THAT, _FUSED, _HINDI_BEFORE):
            found.update(f for f, rx in table.items() if rx.search(clause))
        if re.search(r"\b(?:strap|buckle|fasten)\w*", text, re.I) and "helmet" in found:
            found.discard("helmet")          # "helmet on but the strap wasn't buckled" is still an offence
        # "I was wearing it" — the gear named earlier
        if re.search(r"\b(?:was wearing|wore|had) (?:it|one)\b(?! off)", clause, re.I) and not _NEG_TAIL.search(clause):
            if re.search(r"helmet", text, re.I):
                found.add("helmet")
            if re.search(r"seat ?belt", text, re.I):
                found.add("seatbelt")
        out.extend(Denial(f, who, clause) for f in sorted(found))
    if _NOT_ME.search(text):
        out.extend(Denial(f, "self", "someone else") for f in FAMILIES)
    return out


_ELLIPSIS = R(r"\b(?:i|we) (?:was|were|did) ?(?:not|n't)\b ?(?P<act>drunk|drinking|speeding|jump(?:ing)? (?:the |a )?(?:signal|red light)|"
              r"on (?:my |the )?phone)\b[^,.;]{0,20}?,?\s*\bbut\s+(?P<other>(?:my|the|our) \w+(?: who was (?:driving|riding))?|he|she)\s+"
              r"(?P<aux>was|did|were)\b(?=\s*(?:$|[.,;!?]))")


def expand(text: str) -> str:
    """"I wasn't drunk but my friend was" → the friend's clause says what the friend was."""
    def full(m):
        act = m.group("act")
        tail = f"was {act}" if m.group("aux").lower() != "did" else re.sub(r"^jump(ing)?", "jumped", act)
        return f"I was not {act}. {m.group('other')} {tail}".replace("I was not jump", "I did not jump")
    text = _ELLIPSIS.sub(full, text or "")
    # the actor finder knows "my friend" / "my driver"; these mean the same person
    text = re.sub(r"\ba (friend|colleague|cousin|neighbou?r) of mine\b", r"my \1", text, flags=re.I)
    text = re.sub(r"\ba friend(?!'s| of\b)", "my friend", text, flags=re.I)
    return re.sub(r"\bour (driver|friend)\b", r"my \1", text, flags=re.I)


def _targets(d: Denial, actors: list) -> set:
    me = {a["id"] for a in actors if a.get("relation") == "self"}
    if d.who == "self":
        return me
    others = [a for a in actors if a.get("relation") != "self"]
    named = {a["id"] for a in others if d.who in (a.get("label") or "").lower() or d.who == a.get("relation")}
    return named or ({a["id"] for a in others} if d.who in ("he", "she", "they") else set())


def allowed(scn: dict, actor_id: str, code: str) -> bool:
    return not code.startswith(tuple((scn.get("denied") or {}).get(actor_id) or ("\0",)))


def withdraw(scn: dict, codes: list) -> dict:
    """Remove offences the model found the speaker is disputing."""
    for e in scn.get("events") or []:
        e["offences"] = [c for c in e["offences"] if c not in codes]
    scn["events"] = [e for e in scn.get("events") or [] if e["offences"]]
    denied = scn.setdefault("denied", {})
    for a in scn.get("actors") or []:
        denied[a["id"]] = sorted(set(denied.get(a["id"]) or []) | set(codes))
    if any(family_of(c) == "hit" for c in codes):
        scn.get("facts", {})["fled"] = None
    return scn


def apply(scn: dict, text: Optional[str] = None) -> dict:
    """Record who denied what and remove those offences from the events."""
    text = text if text is not None else scn.get("text") or ""
    found = denials(text)
    if not found:
        return scn
    denied: dict = {}
    for d in found:
        for aid in _targets(d, scn.get("actors") or []):
            denied.setdefault(aid, set()).update(FAMILIES[d.family][0])
    scn["denied"] = {k: sorted(v) for k, v in denied.items()}
    for e in scn.get("events") or []:
        e["offences"] = [c for c in e["offences"] if allowed(scn, e["actor"], c)]
    scn["events"] = [e for e in scn.get("events") or [] if e["offences"]]
    if any(d.family == "hit" and d.who == "self" for d in found):
        scn.get("facts", {})["fled"] = None
    return scn


_PROOF = {
    "drunk": "ask for the breath-analyser printout or blood test report, with the time and the reading",
    "red_light": "ask for the camera photo or video showing your vehicle, the signal colour and the time",
    "speed": "ask for the speed-camera record and the speed limit posted on that stretch",
    "phone": "ask for the photo that shows the phone in use; your call log for that time helps",
    "parking": "photos of where the vehicle stood and of the signs there help",
    "helmet": "check the challan photo; it should clearly show your vehicle number and the rider",
    "seatbelt": "check the challan photo; it should clearly show your vehicle number and the driver",
    "licence": "keep your licence (DigiLocker / mParivahan copies count) and the date it was issued",
    "insurance": "keep the policy certificate showing it was in force on that date",
}


# Second net. The rules above only catch denials they can parse; these are the broader signs that the
# person contests what they are describing. They never remove a charge, they stop it being stated as fact.
_CONTEST = R(r"\b(?:wrong(?!\s+(?:side|way|lane|direction))(?:ly)?|fake|untrue|not true|false(?:ly)?|mistaken?|"
             r"unfair(?:ly)?|incorrect(?:ly)?|(?<!not )lying|lied|dispute\w*|contest\w*|challenge (?:it|this|the)|galat|jh?oot?h\w*|"
             r"thapp\w*|fraud|not my (?:vehicle|bike|car|fault))\b|गलत|झूठ|தவறு|தப்பா|பொய்")
_ALLEGED = R(r"\b(?:challan|fined?|booked|charged|ticket|claims?|alleg\w*|says? (?:i|that)|saying)\b")
_PUSHBACK = R(r"\b(?:but|yet|although|though|still (?:got|gave|fined|booked|received))\b")

CAUTION = ("**It sounds like you may be disputing this, so I'm not treating it as something you did.** "
           "What follows applies only if the allegation is upheld. If it is wrong, don't pay it first — raise a "
           "grievance on echallan.parivahan.gov.in or contest it in court.")


def contested(text: str) -> bool:
    """The message reads like a complaint about an allegation, not an account of what happened."""
    text = text or ""
    if _CONTEST.search(text):
        return True
    return bool(_ALLEGED.search(text) and _PUSHBACK.search(text))


def accused(text: str) -> bool:
    return bool(_ALLEGED.search(text or "") or _CONTEST.search(text or ""))


def doubtful(text: str) -> bool:
    text = text or ""
    return bool(_ALLEGED.search(text) or _CONTEST.search(text) or _PUSHBACK.search(text)
                or re.search(rf"(?<![\w]){_NEG_EN}(?![\w])|{_NEG_AFTER}", text, re.I))


def mark(env: dict, text: str) -> dict:
    """Put the caution in front of an answer that names a charge for a contested message."""
    if not env or env.get("intent") == "dispute":
        return env
    charged = env.get("fine_card") or env.get("fine_cards") or (env.get("scenario") or {}).get("people")
    if charged and contested(text) and env.get("reply") and not env["reply"].startswith(CAUTION):
        env["reply"] = CAUTION + "\n\n" + env["reply"]
        env["disputed"] = True
    return env


def dispute_reply(text: str, codes: Optional[list] = None, names: Optional[dict] = None) -> str:
    """Nothing is left to charge: say so, and say how to contest. No amounts."""
    found = denials(text)
    everything = any(d.clause == "someone else" for d in found)
    fams = [] if everything else list(dict.fromkeys(
        [d.family for d in found] + [f for f in (family_of(c) for c in codes or []) if f]))
    if everything:
        head = ("From what you've described, someone else was driving or riding, so I haven't counted any offence "
                "against you. If the challan is for your vehicle, the police can ask you, as the owner, who was using it.")
    else:
        said = " or ".join([FAMILIES[f][1] for f in fams[:3]]
                           or [f"commit “{(names or {}).get(c, c)}”" for c in (codes or [])[:3]])
        head = f"You've said you did not {said}, so I haven't counted it against you."
    lines = [head, "", "**If a challan says otherwise, you can contest it**",
             "• Don't pay it first if you dispute it — paying usually closes the case as accepted.",
             "• Raise a grievance on **echallan.parivahan.gov.in** (or your state traffic police portal), or put your "
             "case before the court handling it, often the virtual court."]
    lines += [f"• {_PROOF[f][0].upper()}{_PROOF[f][1:]}." for f in fams[:3] if f in _PROOF]
    lines.append("\nFor a template, say \"write a letter to contest my challan\". To see an amount, ask for the fine by the offence name.")
    return "\n".join(lines)
