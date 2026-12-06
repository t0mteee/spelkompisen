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

    def test_pool_x3_v1_slapper_4_helgarderingslas_och_fixar_mathmax_spik(self):
        from app import analysis, builder
        from app.svenskaspel import Draw, Match, Outcome
        # 13 matcher: 3 tydliga favoriter (1.35) + 10 jämna matcher där legacy
        # ev_candidate_signs låser 4 helgarderingar och skapar 12-halvor
        events = []
        for i in range(1, 14):
            if i <= 3:
                odds = {"1": 1.35, "X": 5.20, "2": 8.50}
                streck = {"1": 74, "X": 16, "2": 10}
            else:
                odds = {"1": 2.45, "X": 3.25, "2": 2.95}
                streck = {"1": 40, "X": 25, "2": 35}
            events.append(Match(
                event_number=i, description=f"Lag H{i} - Lag B{i}",
                home=f"Lag H{i}", away=f"Lag B{i}",
                home_iso="", away_iso="",
                league="Premier League", match_start="2026-12-05T15:00:00Z",
                cancelled=False, kambi_id=None,
                outcomes={s: Outcome(sign=s, odds=odds[s], start_odds=odds[s],
                                     streck=streck[s], streck_ref=None)
                          for s in ("1", "X", "2")}))
        draw = Draw(product="stryktipset", draw_number=4982, state="Open",
                    reg_close_time="2026-12-05T14:59:00Z", net_sale=15_000_000.0,
                    row_price=1.0, fetched_at="2026-12-05T12:00:00Z",
                    matches=events)
        a = analysis.analyze_draw(draw)
        plan = {"ratio": 0.65, "splits": {13: 0.40, 12: 0.15, 11: 0.12, 10: 0.25}}
        s_v3 = builder.build_ev_system(a, "medel", 256.0, value_weight=0.5, plan=plan, model_v3=True)
        s_old = builder.build_ev_system(a, "medel", 256.0, value_weight=0.5, plan=plan, model_v3=False)
        self.assertEqual(256, len(s_v3.rows))
        self.assertIn(builder.BUILDER_MODEL_VERSION, s_v3.rule)
        # v3/v2 har marknadskalibrerad X-kvotering (1–6 X): 0 rader med 0 X, tydligt högre X/rad
        x_v3 = sum(r.count("X") for r in s_v3.rows) / len(s_v3.rows)
        x_old = sum(r.count("X") for r in s_old.rows) / len(s_old.rows)
        self.assertGreater(x_v3, x_old)
        self.assertGreater(x_v3, 2.5)
        self.assertEqual(0, sum(1 for r in s_v3.rows if r.count("X") == 0))
        # Mathmax v3: spikar match 1-3 (starkaste sannolikhet) och halvgarderingen täcker X
        mm = builder.build_max_math_system(a, "tuff", value_weight=0.8, model_v3=True)
        self.assertEqual(39366, mm.num_rows)
        spikes = [p.event_number for p in mm.picks if p.role == "spik"]
        self.assertEqual([1, 2, 3], spikes)
        halves = [p for p in mm.picks if p.role == "halvgardering"]
        self.assertEqual(1, len(halves))
        self.assertIn("X", halves[0].signs)
        # Matematiskt (EV): respekterar budget, undviker 5-helgarderingsstapling på 256 kr
        em = builder.build_ev_math_system(a, "medel", 256.0, value_weight=0.5)
        self.assertLessEqual(em.num_rows, 256)
        self.assertGreater(em.num_rows, 0)
        self.assertLessEqual(sum(1 for p in em.picks if p.role == "helgardering"), 3)
        self.assertIn(builder.BUILDER_MODEL_VERSION, em.rule)


if __name__ == "__main__":
    unittest.main()
