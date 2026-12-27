"""Poolmodell x5: kalibrering, slutstreck, exakt radval och ärliga löften."""
import datetime as dt
import itertools
import math
import unittest
from types import SimpleNamespace
from unittest import mock

from app import pool_rad, pool_v5
from app.analysis import analyze_draw
from app.builder import _prize_pools, kappa_for
from tests.test_pool_pit import _draw_fixture

NOW = dt.datetime(2026, 12, 22, 12, 0, tzinfo=dt.timezone.utc)
PLAN8 = {"ratio": 0.70, "splits": {8: 1.0}}
PLAN13 = {"ratio": 0.65, "splits": {13: 0.40, 12: 0.15, 11: 0.12, 10: 0.25}}


def analysis(n=8, minutes=20, streck=None, odds=None):
    draw = _draw_fixture(NOW + dt.timedelta(minutes=minutes), n_events=n,
                         product="topptipset" if n == 8 else "stryktipset")
    for i, match in enumerate(draw.matches):
        for sign, price, share in zip("1X2", (odds or [(1.8, 3.6, 4.6), (2.5, 3.3, 2.9)])[i % 2],
                                      (streck or [(70, 18, 12), (35, 25, 40)])[i % 2]):
            match.outcomes[sign].odds = price
            match.outcomes[sign].streck = share
    draw.net_sale = 1_000_000.0
    return analyze_draw(draw, {}, {})


class ModelTests(unittest.TestCase):
    def test_kalibreringen_hojer_krysset_en_dryg_procentenhet(self):
        p = pool_v5.calibrate((0.45, 0.25, 0.30))
        self.assertAlmostEqual(1.0, sum(p))
        self.assertTrue(0.008 < p[1] - 0.25 < 0.016)

    def test_slutstrecket_gar_fran_strecket_nu_till_oddsen(self):
        p, q = (0.50, 0.27, 0.23), (0.75, 0.15, 0.10)
        self.assertEqual([round(v, 9) for v in q],
                         [round(v, 9) for v in pool_v5.forecast_streck(p, q, 0, "8")])
        late, early = (pool_v5.forecast_streck(p, q, m, "8")[0] for m in (10, 1440))
        self.assertTrue(p[0] < early < late < q[0])
        # Vikterna är kontinuerliga: ingen hoppande prognos mellan knutarna.
        for minutes in range(1, 1500, 7):
            a, b = (pool_v5.forecast_streck(p, q, m, "13")[0] for m in (minutes, minutes + 1))
            self.assertLess(abs(a - b), 0.02)

    def test_prepare_ror_aldrig_originalet_och_nollar_sharp(self):
        a = analysis()
        before = [(o.fair_prob, o.streck) for m in a.matches for o in m.outcomes.values()]
        b = pool_v5.prepare(a, 20)
        self.assertEqual(before, [(o.fair_prob, o.streck) for m in a.matches
                                  for o in m.outcomes.values()])
        for match in b.matches:
            self.assertAlmostEqual(1.0, sum(o.fair_prob for o in match.outcomes.values()))
            self.assertAlmostEqual(100.0, sum(o.streck for o in match.outcomes.values()))
            self.assertTrue(all(o.sharp_prob is None for o in match.outcomes.values()))

    def test_match_utan_odds_far_folkets_streck_och_inget_varde(self):
        outcomes = {s: SimpleNamespace(streck=v, sharp_prob=None, fair_prob=None)
                    for s, v in zip("1X2", (60, 25, 15))}
        m = pool_v5.match_model(SimpleNamespace(outcomes=outcomes, prob_source="streck"), 30, "8")
        for p, q in zip(m["p"], m["q_final"]):
            self.assertAlmostEqual(p, q)
        empty = {s: SimpleNamespace(streck=None, sharp_prob=None, fair_prob=None) for s in "1X2"}
        self.assertIsNone(pool_v5.match_model(
            SimpleNamespace(outcomes=empty, prob_source="none"), 30, "8"))

    def test_radvalet_ar_exakt_det_basta_av_alla_rader(self):
        ps, qs = pool_v5.tables(pool_v5.prepare(analysis(), 20))
        field, pot, kappa, k = 1_000_000.0, 700_000.0, 1.038, 0.5
        brute = []
        for row in itertools.product(range(3), repeat=8):
            p = math.prod(ps[i][j] for i, j in enumerate(row))
            lam = field * kappa * math.prod(qs[i][j] for i, j in enumerate(row))
            brute.append(p ** (1 + k) * pot * -math.expm1(-lam) / lam)
        got = pool_v5.rank_rows(ps, qs, field, pot, kappa, k, 256)
        self.assertEqual(256, len({row for *_, row in got}))
        # Lika bra rader kan byta plats, så poängen jämförs, inte tecknen.
        for want, (score, *_rest) in zip(sorted(brute, reverse=True), got):
            self.assertAlmostEqual(1.0, score / want, places=9)
        self.assertEqual(sorted((s for s, *_ in got), reverse=True), [s for s, *_ in got])


class SystemTests(unittest.TestCase):
    def test_jackpotten_ar_hela_toppotten_i_byggaren(self):
        prepared = pool_v5.prepare(analysis(13), 20)
        ordinary = _prize_pools(1_000_000, PLAN13)[13]
        base, small, big = (pool_v5.build_system(prepared, "medel", 64, PLAN13, jp).prognos
                            for jp in (0.0, ordinary, 10 * ordinary))
        self.assertEqual(base, small)
        self.assertGreater(big["top_return"], 5 * base["top_return"])

    def test_loftet_stammer_med_full_uppraknig_pa_atta_matcher(self):
        prepared = pool_v5.prepare(analysis(), 20)
        system = pool_v5.build_system(prepared, "medel", 256, PLAN8)
        self.assertEqual((256, 256.0, 256), (system.num_rows, system.cost,
                                             len({tuple(r) for r in system.rows})))
        ps, qs = pool_v5.tables(prepared)
        chance = value = 0.0
        for row in system.rows:
            js = ["1X2".index(s) for s in row]
            p = math.prod(ps[i][j] for i, j in enumerate(js))
            lam = 1e6 * kappa_for("topptipset", 8) * math.prod(qs[i][j] for i, j in enumerate(js))
            chance += p
            value += p * 700_000 * -math.expm1(-lam) / lam
        self.assertAlmostEqual(chance, system.prognos["p_full"], places=5)
        self.assertAlmostEqual(value, system.prognos["expected_return"], places=1)
        self.assertEqual({}, system.prognos["lower_return"])

    def test_samma_underlag_ger_samma_kupong_och_samma_lofte(self):
        a, b = (pool_v5.build_system(pool_v5.prepare(analysis(13), 20), "medel", 128, PLAN13)
                for _ in range(2))
        self.assertEqual(a.rows, b.rows)
        self.assertEqual(a.prognos, b.prognos)
        self.assertEqual({"10", "11", "12"}, set(a.prognos["lower_return"]))

    def test_spridda_rader_skiljer_sig_i_minst_tre_matcher(self):
        prepared = pool_v5.prepare(analysis(13), 20)
        tight, spread = (pool_v5.build_system(prepared, "medel", 256, PLAN13, min_distance=d)
                         for d in (1, 3))
        self.assertEqual(256, spread.num_rows)
        self.assertEqual("reducerat", spread.system_type)
        self.assertTrue(all(sum(x != y for x, y in zip(a, b)) >= 3
                            for a, b in itertools.combinations(spread.rows, 2)))
        # Bästa raden är alltid med, men färre matcher låses på ett enda tecken.
        self.assertEqual(tight.rows[0], spread.rows[0])
        locked = lambda s: sum(len({r[i] for r in s.rows}) == 1 for i in range(13))
        self.assertLess(locked(spread), max(1, locked(tight)))
        self.assertGreater(spread.prognos["at_least"]["10"], tight.prognos["at_least"]["10"])
        self.assertLess(spread.prognos["p_full"], tight.prognos["p_full"])

    def test_spridningen_foljer_rangordningen_exakt(self):
        ps, qs = pool_v5.tables(pool_v5.prepare(analysis(), 20))
        args = (ps, qs, 1e6, 7e5, 1.038, 0.5)
        got = [r[3] for r in pool_v5.select_rows(*args, 40, 3)]
        want = []
        for *_rest, row in pool_v5.rank_rows(*args, 3 ** 8):
            if len(want) < 40 and all(sum(a != b for a, b in zip(row, w)) >= 3 for w in want):
                want.append(row)
        self.assertEqual(want, got)
        # Fler rader än avståndet tillåter ger de som finns, inte en evig slinga.
        self.assertLess(len(pool_v5.select_rows(*args, 3000, 3)), 3000)
        self.assertEqual([r[3] for r in pool_v5.rank_rows(*args, 40)],
                         [r[3] for r in pool_v5.select_rows(*args, 40)])

    def test_utan_omsattning_eller_plan_byggs_inget(self):
        prepared = pool_v5.prepare(analysis(), 20)
        with self.assertRaises(ValueError):
            pool_v5.build_system(prepared, "medel", 64, None)
        prepared.turnover = 0
        with self.assertRaises(ValueError):
            pool_v5.build_system(prepared, "medel", 64, PLAN8)


class AdviceTests(unittest.TestCase):
    def test_trosklarna_och_taket_for_tretton_matcher(self):
        got = [pool_rad.level_for(v, fam) for fam in ("8", "13") for v in (80, 95, 110)]
        self.assertEqual(["avsta", "litet", "spela", "avsta", "avsta", "litet"], got)
        self.assertEqual("saknas", pool_rad.level_for(None, "8"))

    def test_ratt_streckad_omgang_hoppas_over(self):
        fair = [(55, 27, 21), (39, 30, 33)]
        out = pool_rad.advise(analysis(streck=fair), PLAN8, 1e6, now=NOW)
        self.assertEqual(("avsta", "Hoppa över", False),
                         (out["level"], out["label"], out["preliminary"]))
        self.assertLess(out["prognos"]["per_100"], 90)

    def test_felstreckad_omgang_spelas(self):
        wrong = [(90, 6, 4), (10, 10, 80)]
        out = pool_rad.advise(analysis(streck=wrong), PLAN8, 1e6, now=NOW)
        self.assertEqual("spela", out["level"])
        self.assertTrue(out["build_now"])

    def test_mer_an_ett_dygn_kvar_ger_vanta(self):
        out = pool_rad.advise(analysis(minutes=3000), PLAN8, 1e6, now=NOW)
        self.assertEqual(("vanta", True), (out["level"], out["preliminary"]))
        self.assertIn(out["leaning"], ("spela", "litet", "avsta"))

    def test_stor_jackpot_ger_for_nojes_skull_i_stallet_for_hoppa_over(self):
        fair = [(55, 27, 21), (39, 30, 33)]
        plain = pool_rad.advise(analysis(13, streck=fair), PLAN13, 30e6, now=NOW)
        self.assertEqual(("avsta", False), (plain["level"], plain["jackpot_lift"]))
        self.assertEqual((59.8, 59.8), (plain["round_value"], plain["normal_value"]))
        # 26 Mkr av 51 Mkr omsättning: 51 + 33,8 kr per 100 kr till hela fältet.
        out = pool_rad.advise(analysis(13, streck=fair), PLAN13, 51e6, 26e6, now=NOW)
        self.assertEqual(("noje", "För nöjes skull"), (out["level"], out["label"]))
        self.assertAlmostEqual(84.8, out["round_value"], places=1)
        self.assertIn("85 kr tillbaka per 100 kr, mot 60 en vanlig vecka", out["text"])
        self.assertIn("förlora i längden", out["text"])
        # En liten jackpot lyfter inte omgången tillräckligt för att nämnas.
        small = pool_rad.advise(analysis(13, streck=fair), PLAN13, 30e6, 12e6, now=NOW)
        self.assertEqual("avsta", small["level"])
        early = pool_rad.advise(analysis(13, minutes=3000, streck=fair), PLAN13, 51e6, 26e6, now=NOW)
        self.assertEqual(("vanta", "noje"), (early["level"], early["leaning"]))
        self.assertIn("vanlig vecka", early["text"])

    def test_djarvare_kupong_har_lagre_chans_och_hogre_vantat(self):
        from app import pool_system_ledger as psl
        bold = next(c for c in psl.X5_CONFIGS_13 if c["key"] == "x5-b512-djarvare")
        base = next(c for c in psl.X5_CONFIGS_13 if c["key"] == "x5-b512")
        self.assertEqual((512.0, 0.85), (bold["budget"], bold["value_weight"]))
        prepared = pool_v5.prepare(analysis(13), 20)
        prepared.turnover = 51e6
        a, b = (pool_v5.build_system(prepared, "medel", c["budget"], PLAN13, 26e6,
                                     value_weight=c["value_weight"]).prognos for c in (base, bold))
        self.assertLess(b["p_full"], a["p_full"])
        self.assertGreater(b["per_100"], a["per_100"])

    def test_for_manga_matcher_utan_odds_bedoms_inte(self):
        a = analysis()
        for match in a.matches[:3]:
            match.prob_source = "streck"
        self.assertEqual("saknas", pool_rad.advise(a, PLAN8, 1e6, now=NOW)["level"])

    def test_radet_pa_13_matcher_raknas_pa_den_spridda_kupongen(self):
        fair = [(56, 26, 18), (38, 30, 32)]
        out = pool_rad.advise(analysis(13, streck=fair), PLAN13, 30e6, now=NOW)
        prepared = pool_v5.prepare(analysis(13, streck=fair), 20)
        prepared.turnover = 30e6
        spread = pool_v5.build_system(prepared, "medel", 512, PLAN13, min_distance=3)
        self.assertEqual(spread.prognos, out["prognos"])
        self.assertIn("minst 10 rätt", out["text"])
        self.assertEqual(1, pool_rad.distance_for(8))

    def test_spridd_historik_bara_for_provade_vikter_och_storlekar(self):
        self.assertEqual({"10": 71, "11": 43, "12": 12},
                         pool_rad.spread_history_for(0.75, 512)["at_least"])
        self.assertEqual(384, pool_rad.spread_history_for(0.5, 400)["rows"])
        for weight, rows in ((0.8, 512), (0.75, 16), (0.75, 5000), (0.75, 0)):
            self.assertIsNone(pool_rad.spread_history_for(weight, rows))

    def test_det_spridda_testsystemet_ar_en_egen_nyckel(self):
        from app import pool_system_ledger as psl
        with_distance = {c["key"]: c["min_distance"] for c in psl.X5_CONFIGS if "min_distance" in c}
        self.assertEqual({psl.SPREAD_KEY_13: 3}, with_distance)

    def test_historiken_valjer_narmaste_storlek(self):
        self.assertEqual(256, pool_rad.history_for(8, 243)["rows"])
        self.assertEqual(5000, pool_rad.history_for(13, 4096)["rows"])
        self.assertIsNone(pool_rad.history_for(8, 0))


if __name__ == "__main__":
    unittest.main()
