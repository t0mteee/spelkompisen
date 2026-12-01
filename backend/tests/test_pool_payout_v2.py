"""pool-payout-v2: byggstenar för en ny förregistrerad PH3-utmanare (ingen körande byggare)."""
import math
import random
import unittest

from app import pool_payout_v2 as v2


class PayoutV2Tests(unittest.TestCase):
    def test_exakt_poisson_mot_simulering(self):
        rng = random.Random(7)
        lam, n = 2.0, 200_000

        def poisson():
            limit, k, prod = math.exp(-lam), 0, rng.random()
            while prod > limit:
                k += 1
                prod *= rng.random()
            return k
        sim = sum(1.0 / (poisson() + 1) for _ in range(n)) / n
        self.assertAlmostEqual(v2.share_exact(1.0, lam), sim, delta=0.003)
        self.assertAlmostEqual((1 - math.exp(-2)) / 2, v2.share_exact(1.0, 2.0))

    def test_jensen_felet_ar_stort_i_det_vanliga_spannet(self):
        # Plug-in P/(λ+1) UNDERskattar E[P/(W+1)] med ~21–23 % vid λ ∈ [1, 3].
        for lam in (1.0, 2.0, 3.0):
            self.assertLess(v2.relative_bias(lam), -0.20)
            self.assertGreater(v2.relative_bias(lam), -0.25)
        self.assertEqual(1.0, v2.share_exact(1.0, 0.0))

    def test_q_miss(self):
        p = {"1": 0.6, "X": 0.25, "2": 0.15}
        q = {"1": 0.7, "X": 0.2, "2": 0.1}
        # Vi spelade 2 och missade: fältets träff = (0,6·0,7 + 0,25·0,2)/0,85.
        self.assertAlmostEqual((0.6 * 0.7 + 0.25 * 0.2) / 0.85, v2.q_miss(p, q, "2"))
        self.assertGreater(v2.q_miss(p, q, "2"), q["2"])     # den gamla vägen var 0,1
        self.assertEqual(0.0, v2.q_miss({"1": 1.0}, q, "1"))

    def test_golvet(self):
        # Pott 100 kr, golv 15 kr: bara W ≤ 5 betalas.
        lam = 4.0
        manual = sum(math.exp(-lam) * lam ** w / math.factorial(w) * 100 / (w + 1)
                     for w in range(6))
        self.assertAlmostEqual(manual, v2.share_with_floor(100.0, lam))
        self.assertLess(v2.share_with_floor(100.0, lam), v2.share_exact(100.0, lam))
        self.assertEqual(0.0, v2.share_with_floor(10.0, 0.5))
        # Stor pott: golvet spelar ingen roll.
        self.assertAlmostEqual(v2.share_exact(1e6, 2.0), v2.share_with_floor(1e6, 2.0), places=4)

    def test_krympning(self):
        q = v2.shrink_streck({"1": 0.99, "X": 0.01, "2": 0.0}, {"1": 0.6, "X": 0.25, "2": 0.15})
        self.assertAlmostEqual(1.0, sum(q.values()))
        self.assertGreater(q["2"], 0.01)
        self.assertLess(q["1"], 0.99)

    def test_faltets_traffar(self):
        dist = v2.field_hits_given_misses([0.5, 0.5], [0.8])
        self.assertAlmostEqual(1.0, sum(dist))
        self.assertAlmostEqual(0.5 * 0.5 * 0.8, dist[3])
        self.assertAlmostEqual(1000 * dist[2], v2.expected_winners(1000, dist, 2))
        self.assertEqual(0.0, v2.expected_winners(1000, dist, 9))

    def test_draw_risk_v3_implicerad_maltotal(self):
        from app import builder
        # Kambi 2.5 med låg Under (1.60 / 2.35) implicerar μ̂ < 2.30 ⇒ X-skyddad vid P(X)=0.30!
        v3 = builder.draw_risk_values_v3(0.30, 2.5, over_odds=2.35, under_odds=1.60)
        self.assertTrue(v3["low_total"])
        self.assertTrue(v3["protected"])
        self.assertLess(v3["implied_mu"], 2.30)
        # Hög Over (1.60 / 2.35) implicerar hög total ⇒ inte lågtotal, inte skyddad vid 0.30
        v3_hi = builder.draw_risk_values_v3(0.30, 2.5, over_odds=1.60, under_odds=2.35)
        self.assertFalse(v3_hi["low_total"])
        self.assertFalse(v3_hi["protected"])

    def test_big9_dc_rho_hojer_xu_mot_oberoende_poisson(self):
        from app import big9_builder as b9
        odds = {"home": 2.4, "tie": 3.2, "away": 3.1, "over": 2.1, "under": 1.75}
        p0 = b9.cell_probabilities(odds, rho=0.0)
        pdc = b9.cell_probabilities_dc(odds)
        self.assertAlmostEqual(1.0, sum(pdc.values()))
        # Med negativt ρ får (0,0) och (1,1) högre startvikt ⇒ XU > oberoende Poisson
        self.assertGreater(pdc["XU"], p0["XU"])


if __name__ == "__main__":
    unittest.main()
