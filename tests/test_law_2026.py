"""The law data must reflect the Jan Vishwas Act 2026 changes and Tamil Nadu's G.O. 758."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from graph_engine import get_graph_engine   # noqa: E402


class Law2026Test(unittest.TestCase):
    def card(self, code, state="TN", city="CHN", veh=None):
        return get_graph_engine().quick_fine(code, state, city, veh)

    def amounts(self, code, **kw):
        c = self.card(code, **kw)
        return c["fine_first"], c["fine_repeat"]

    def test_insurance(self):
        for state, city in (("TN", "CHN"), ("GJ", None), ("KA", "BLR")):
            self.assertEqual(self.amounts("DOC_NO_INSURANCE", state=state, city=city), (5000, 10000))
        self.assertIn("base premium", self.card("DOC_NO_INSURANCE")["amount_note"])

    def test_first_offence_warning(self):
        self.assertEqual(self.amounts("PARK_NO_PARKING"), (0, 1500))
        self.assertEqual(self.amounts("DIR_NO_ENTRY"), (0, 1000))
        self.assertEqual(self.amounts("NOISE_HORN_SILENT_ZONE"), (0, 2000))

    def test_tamil_nadu_compounding(self):
        self.assertEqual(self.amounts("DIST_MOBILE_USE"), (1000, 10000))
        self.assertEqual(self.card("SPEED_OVER_LMV", veh="LMV")["fine_first"], 1000)
        self.assertEqual(self.card("DOC_NO_DL", veh="2W")["fine_first"], 5000)
        self.assertEqual(self.card("DOC_NO_DL", veh="LMV")["fine_first"], 5000)

    def test_no_spot_fine_uses_the_act(self):
        c = self.card("SIGNAL_RED_LIGHT_JUMPING")
        self.assertFalse(c["compoundable"])
        self.assertEqual((c["fine_source"], c["fine_first"]), ("central", 5000))
        self.assertIn("1,000", c["verify_note"])

    def test_triple_riding(self):
        c = self.card("SAFETY_MORE_THAN_2_ON_2W", veh="2W")
        self.assertEqual(c["fine_first"], 1000)
        self.assertIn("194C", c["mv_section"])
        self.assertFalse(c["compoundable"])

    def test_chat_reply_says_warning(self):
        import nlu
        self.assertEqual(nlu._fmt(0), "a warning (no fine)")


if __name__ == "__main__":
    unittest.main()
