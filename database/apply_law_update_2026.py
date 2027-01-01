"""Bring the law database up to date (safe to run again).

1. Motor Vehicles Act as amended by the Jan Vishwas (Amendment of Provisions) Act, 2026
   (Act 8 of 2026, Schedule entry 51), in force 15 August 2026 by S.O. 4100(E).
2. Tamil Nadu compounding fees in G.O. Ms. No. 758, Home (Transport-VII), 19 October 2022,
   in force 20 October 2022.

    python3 database/apply_law_update_2026.py

Writes database/law_graph/drivelegal.db and rebuilds drivelegal_graph.json from it.
A first offence that only draws a recorded warning is stored as first_offence = 0.
"""
import json
import re
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB = HERE / "law_graph" / "drivelegal.db"
GRAPH = HERE / "law_graph" / "drivelegal_graph.json"
sys.path.insert(0, str(HERE.parent))

CHECKED = "2027-01-01"
JV = ("jv2026", "Jan Vishwas (Amendment of Provisions) Act, 2026 — Motor Vehicles Act changes, in force 15 Aug 2026",
      "https://egazette.gov.in/WriteReadData/2026/274798.pdf",
      "Commencement S.O. 4100(E). Act text (Act 8 of 2026): "
      "https://dgma.gov.in/download/1781608996_6a31322419bf4_jan-vishwash-amendment-of-provisions-act-2026-1.pdf")
TN = ("tn_go758", "Tamil Nadu G.O. Ms. No. 758, Home (Transport-VII), 19 Oct 2022 — compounding fees",
      "https://www.stationeryprinting.tn.gov.in/extraordinary/2022/491_Ex_II_2.pdf",
      "Tamil Nadu Government Gazette Extraordinary, Part II Section 2, issue 491; in force 20 Oct 2022.")

NEW = "Since 15 Aug 2026"

# code: (first, repeat, imprisonment, note)
CENTRAL = {}
for c in ("COMM_METER_TAMPERING", "MISC_GENERAL", "PARK_NO_PARKING", "LIGHT_NO_HEADLIGHTS_NIGHT",
          "SAFETY_FOOTBOARD_TRAVEL"):
    CENTRAL[c] = (0, 1500, None, f"{NEW} a first offence under s.177 gets a recorded warning; "
                                 "later ones carry a penalty of ₹500 to ₹1,500.")
for c in ("PARK_FOOTPATH", "DIR_FAIL_TO_YIELD", "DIR_BUS_TAXI_LANE", "DIR_NO_ENTRY", "DIR_NO_UTURN",
          "DIR_ONE_WAY_VIOLATION", "PED_ZEBRA_VIOLATION", "PARK_ZEBRA_CROSSING", "SIGNAL_DISOBEY_SIGN",
          "DIST_HEADPHONES", "DIR_LANE_DISCIPLINE", "HWY_LANE_INDICATOR", "PARK_EV_SPOT_MISUSE"):
    CENTRAL[c] = (0, 1000, None, f"{NEW} a first offence under s.177A gets a recorded warning; "
                                 "later ones carry a penalty of ₹500 to ₹1,000.")
for c in ("NOISE_CONTINUOUS_HORN", "NOISE_HORN_SILENT_ZONE"):
    CENTRAL[c] = (0, 2000, None, f"{NEW} a first offence under s.194F gets a recorded warning; "
                                 "later ones carry a penalty of ₹1,000 to ₹2,000.")
CENTRAL["DOC_NO_INSURANCE"] = (5000, 10000, None,
    f"{NEW} the penalty is ₹5,000 or three times the base premium, whichever is higher "
    "(later offences: ₹10,000 or five times).")
CENTRAL["COMM_NO_PERMIT"] = (10000, 20000, None, f"{NEW} s.192A sets ₹10,000, then ₹20,000 for later offences.")
CENTRAL["COMM_PERMIT_ROUTE_VIOLATION"] = (10000, 20000, None, CENTRAL["COMM_NO_PERMIT"][3])
CENTRAL["SAFETY_MORE_THAN_2_ON_2W"] = (1000, None, None,
    "s.194C: ₹1,000 and licence disqualification for three months.")
CENTRAL["DOC_UNAUTHORIZED_INTERFERENCE"] = (10000, None, None,
    f"{NEW} tampering with brakes or mechanism is ₹10,000 (s.198(b)); only entering or climbing onto "
    "a parked vehicle is ₹1,000 (s.198(a)).")

# s.200(1) as substituted: the only offences a State may still compound.
COMPOUNDABLE = {
    "DOC_UNAUTHORIZED_USE_VEHICLE", "DOC_NO_DL", "DOC_DISQUALIFIED_DRIVING",            # 180, 181, 182(1)
    "SPEED_OVER_LMV", "SPEED_OVER_MMV_HMV", "SPEED_IN_RESIDENTIAL_SCHOOL_ZONE",         # 183(1)
    "DIST_MOBILE_USE",                                                                  # 184 Expl. (c)
    "DANGER_RACING", "DANGER_STUNT_WHEELIE",                                            # 189
    "DOC_UNAUTHORIZED_INTERFERENCE",                                                    # 198(b)
}
SECTIONS = {
    "SIGNAL_RED_LIGHT_JUMPING": "184 Explanation (a) (dangerous driving)",
    "DIST_MOBILE_USE": "184 Explanation (c)",
    "DIR_WRONG_WAY": "184 Explanation (e) (dangerous driving)",
    "SAFETY_MORE_THAN_2_ON_2W": "128 r/w 194C",
}

# G.O. 758 Table II: code -> (first, repeat)
TN_FEES = {
    "DOC_NO_DL": (5000, None), "SPEED_OVER_LMV": (1000, None), "SPEED_OVER_MMV_HMV": (2000, None),
    "DIST_MOBILE_USE": (1000, 10000), "SIGNAL_RED_LIGHT_JUMPING": (1000, 10000),
    "SAFETY_NO_HELMET_RIDER": (1000, None), "SAFETY_NO_SEATBELT_DRIVER": (1000, None),
    "SAFETY_MORE_THAN_2_ON_2W": (1000, None), "DANGER_RACING": (5000, 10000),
}
PROVISIONS = {
    "177": ("General penalty: where no other fine or penalty applies, a first offence gets a recorded warning; "
            "later ones carry ₹500 to ₹1,500 (since 15 Aug 2026).", 1500, None),
    "196": ("Uninsured vehicle: ₹5,000 or 3× the base premium, whichever is higher; later offences ₹10,000 or "
            "5× (since 15 Aug 2026).", None, None),
}


def _source(c, row):
    key, title, url, note = row
    c.execute("DELETE FROM source WHERE key=? AND id NOT IN (SELECT min(id) FROM source WHERE key=?)", (key, key))
    got = c.execute("SELECT id FROM source WHERE key=?", (key,)).fetchone()
    if got:
        c.execute("UPDATE source SET title=?,url=?,retrieved=?,note=? WHERE id=?", (title, url, CHECKED, note, got[0]))
        return got[0]
    return c.execute("INSERT INTO source(key,title,url,retrieved,note) VALUES(?,?,?,?,?)",
                     (key, title, url, CHECKED, note)).lastrowid


def apply(c: sqlite3.Connection) -> None:
    jv, tn = _source(c, JV), _source(c, TN)

    for code, (first, repeat, jail, note) in CENTRAL.items():
        n = c.execute("""UPDATE penalty SET first_offence=?, repeat_offence=?, imprisonment=?, note=?,
                         source_id=?, verify_status='verified', verify_note=? WHERE violation_code=? AND scope='central'""",
                      (first, repeat, jail, note, jv, note, code)).rowcount
        if not n:
            raise SystemExit(f"no central row for {code}")

    # s.184 is a range: the stored figure is its ceiling, so say so.
    for code in ("SIGNAL_RED_LIGHT_JUMPING", "DIST_MOBILE_USE", "DIR_WRONG_WAY", "DIR_ILLEGAL_OVERTAKING",
                 "DANGER_RASH_DRIVING"):
        c.execute("UPDATE penalty SET note=? WHERE violation_code=? AND scope='central'",
                  ("s.184 allows ₹1,000 to ₹5,000 for a first offence (jail is also possible); "
                   "₹5,000 is the maximum.", code))

    for code, mv in c.execute("SELECT code, mv_section FROM violation").fetchall():
        if re.search(r"\b1[789]\d", mv or ""):          # punished under an MV Act offence section
            c.execute("UPDATE violation SET compoundable=? WHERE code=?", (int(code in COMPOUNDABLE), code))
    for code, mv in SECTIONS.items():
        c.execute("UPDATE violation SET mv_section=? WHERE code=?", (mv, code))
    for section, (summary, fine, jail) in PROVISIONS.items():
        c.execute("UPDATE provision SET summary=?, max_fine=?, max_jail=?, source_id=? WHERE act='MV Act 1988' AND section=?",
                  (summary, fine, jail, jv, section))

    for code, (first, repeat) in TN_FEES.items():
        note = "Tamil Nadu compounding fee listed in G.O. Ms. No. 758 (19 Oct 2022)."
        c.execute("""UPDATE penalty SET first_offence=?, repeat_offence=?, source_id=?, verify_status='verified',
                     verify_note=? WHERE violation_code=? AND (state_code='TN' OR city_code='CHN')""",
                  (first, repeat, tn, note, code))


def main() -> None:
    c = sqlite3.connect(DB)
    with c:
        apply(c)
    import legal_db
    c.row_factory = sqlite3.Row
    graph = legal_db.export_graph(c)
    old = json.loads(GRAPH.read_text(encoding="utf-8"))
    graph["law"] = graph.get("law") or old.get("law")
    text = json.dumps(graph, ensure_ascii=False, separators=(",", ":"))
    GRAPH.write_text(text, encoding="utf-8")
    c.close()
    print("database and graph updated")


if __name__ == "__main__":
    main()
