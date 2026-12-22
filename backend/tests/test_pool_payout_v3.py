"""pool-payout-v3: payout-v2:s utdelningsmodell på x4:s kandidater och X-kvot
(beslut forskaren-2026-12-09-payout-v2-krysskollaps, val 0)."""
import random
import unittest

from app import analysis, builder, pool_payout_v2, pool_payout_v3, pool_system_ledger
from app.svenskaspel import Draw, Match, Outcome

PLAN = {"ratio": 0.65, "splits": {13: 0.40, 12: 0.15, 11: 0.12, 10: 0.25}}


def _analysis(n=13, product="stryktipset", seed=3):
    rng = random.Random(seed)
    events = []
    for i in range(1, n + 1):
        o1 = rng.uniform(1.3, 4.0)
        ox = rng.uniform(3.0, 4.5)
        o2 = 1 / max(0.05, 1.06 - 1 / o1 - 1 / ox)
        odds = {"1": round(o1, 2), "X": round(ox, 2), "2": round(o2, 2)}
        imp = {s: 1 / v for s, v in odds.items()}
        total = sum(imp.values())
        # Folket överspelar ettor och underspelar kryss — krysskollapsens miljö.
        streck = {s: round(100 * imp[s] / total * (1.2 if s == "1" else 0.8))
                  for s in odds}
        events.append(Match(
            event_number=i, description=f"H{i} - B{i}", home=f"H{i}",
            away=f"B{i}", home_iso="", away_iso="", league="Premier League",
            match_start="2026-12-12T15:00:00Z", cancelled=False, kambi_id=None,
            outcomes={s: Outcome(sign=s, odds=odds[s], start_odds=odds[s],
                                 streck=streck[s], streck_ref=None)
                      for s in odds}))
    draw = Draw(product=product, draw_number=4983, state="Open",
                reg_close_time="2026-12-12T14:59:00Z", net_sale=15_000_000.0,
                row_price=1.0, fetched_at="2026-12-12T12:00:00Z", matches=events)
    return analysis.analyze_draw(draw)


class PayoutV3Tests(unittest.TestCase):
    def test_x4_kvoten_galler_och_bara_x4_kandidater(self):
        a = _analysis()
        rows, n_rows, cost, note = pool_payout_v3.build_payout_v3_rows(a, 256.0, PLAN)
        self.assertEqual(256, n_rows)
        self.assertEqual(256.0, cost)
        self.assertEqual(256, len(set(rows)))
        self.assertIn(pool_payout_v3.VERSION, note)
        ranked = builder._rank_ev_rows(
            a, 256.0, 1.0, 0.5, PLAN, 0.0, full_universe=True, draw_risk=True,
            model_v3=True, x_quota=True)
        candidates = {row for _s, _ev, row in ranked.rows}
        self.assertTrue(set(rows) <= candidates, "bara x4:s kandidater")
        capacities = {}
        for row in candidates:
            capacities[row.count("X")] = capacities.get(row.count("X"), 0) + 1
        quotas = builder._largest_remainder_quotas(
            builder._x_quota_weights_13(a), 256, capacities)
        got = {}
        for row in rows:
            got[row.count("X")] = got.get(row.count("X"), 0) + 1
        self.assertEqual({x: q for x, q in quotas.items() if q}, got)
        self.assertNotIn(0, got, "ingen rad med 0 X")
        # Samma kryssprofil som championen x4 (samma kvoter).
        x4 = builder.build_ev_system(a, "medel", 256.0, value_weight=0.5,
                                     plan=PLAN, full_universe=True)
        self.assertAlmostEqual(
            sum(r.count("X") for r in x4.rows) / 256,
            sum(r.count("X") for r in rows) / 256, places=6)

    def test_deterministisk(self):
        a = _analysis()
        first = pool_payout_v3.build_payout_v3_rows(a, 256.0, PLAN)
        second = pool_payout_v3.build_payout_v3_rows(a, 256.0, PLAN)
        self.assertEqual(first, second)

    def test_bara_13_matcher_och_kraver_vinstplan(self):
        self.assertEqual([], pool_payout_v3.build_payout_v3_rows(
            _analysis(n=8, product="topptipset"), 256.0, None)[0])
        self.assertEqual([], pool_payout_v3.build_payout_v3_rows(
            _analysis(), 256.0, None)[0])

    def test_payout_v2_lazy_greedy_utan_kvot_ar_oforandrad(self):
        """Den delade Lazy Greedy-hjälparen utan kvoter = payout-v2:s 13-matchsväg."""
        a = _analysis(seed=5)
        rows, n_rows, _cost, note = pool_payout_v2.build_payout_v2_rows(a, 256.0, PLAN)
        self.assertEqual(256, n_rows)
        self.assertIn("payout-v2 Lazy Greedy", note)

    def test_frysningen_bygger_v3_via_ledgern(self):
        a = _analysis()
        # Pensionerad 2026-12-22, men gamla frysningar ska gå att bygga om.
        bench = next(b for b in pool_system_ledger.PAYOUT_V3_CHALLENGERS
                     if b["key"] == "payout-v3-b512-medel")
        rows, n_rows, cost, note = pool_system_ledger.build_config_rows(
            a, bench, "m20", PLAN, 0.0)
        self.assertEqual(512, n_rows)
        self.assertIn(pool_payout_v3.VERSION, note)
        for product in ("stryktipset", "europatipset", "topptipsetstryk"):
            self.assertFalse(any(b["key"].startswith("payout-") for b in
                                 pool_system_ledger.benchmarks_for(product)))


if __name__ == "__main__":
    unittest.main()
