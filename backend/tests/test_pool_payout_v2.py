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


if __name__ == "__main__":
    unittest.main()
