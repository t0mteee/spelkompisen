"""power-devig-v2: underround hanteras; körande `_power_probs` oförändrad."""
import unittest

from app.analysis import _power_probs, power_probs_v2


class PowerV2Tests(unittest.TestCase):
    def test_overround_identisk(self):
        inv = {"1": 1 / 1.9, "X": 1 / 3.4, "2": 1 / 4.2}
        self.assertEqual(_power_probs(inv), power_probs_v2(inv))

    def test_underround_loses_pa_riktigt(self):
        inv = {"1": 1 / 2.05, "X": 1 / 3.6, "2": 1 / 4.4}       # sum < 1 (börsens mid)
        self.assertLess(sum(inv.values()), 1.0)
        v2 = power_probs_v2(inv)
        self.assertAlmostEqual(1.0, sum(v2.values()))
        old = _power_probs(inv)
        prop = {s: v / sum(inv.values()) for s, v in inv.items()}
        for s in inv:      # den körande vägen = proportionell normering, orörd
            self.assertAlmostEqual(prop[s], old[s], places=9)
        # k < 1 lyfter longshoten relativt proportionell normering.
        self.assertGreater(v2["2"], prop["2"])
        self.assertLess(v2["1"], prop["1"])


if __name__ == "__main__":
    unittest.main()
