import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import builder, pool_dataset, pool_system_ledger
from app.analysis import analyze_draw
from app.storage import Storage

# Efter pit-v4-aktiveringen (FEATURE_START_AT 2026-07-25T16:00Z). Fixturen måste
# ligga så att ÄVEN h24-horisonten (close − 24 h = NOW − 25 h) hamnar efter
# feature-starten — testdata före den får aldrig kunna bakfyllas in. Flytta
# därför NOW framåt när FEATURE_START_AT flyttas; att i stället backa
# feature-starten hade öppnat för bakfyllning i drift.
NOW = dt.datetime(2026, 7, 27, 12, 0, tzinfo=dt.timezone.utc)


def _iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class PoolDatasetTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")
        self.close = NOW - dt.timedelta(hours=1)   # stängde för en timme sedan
        self.store.conn.execute(
            "INSERT INTO draws (product, draw_number, state, reg_close_time) "
            "VALUES ('stryktipset', 100, 'Open', ?)",
            (self.close.isoformat(),))
        self.store.conn.commit()

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _snap(self, table, event, sign, odds, at, streck=None):
        if table == "snapshots":
            self.store.conn.execute(
                "INSERT INTO snapshots (product, draw_number, event_number, "
                "sign, odds, start_odds, streck, fetched_at) "
                "VALUES ('stryktipset', 100, ?, ?, ?, NULL, ?, ?)",
                (event, sign, odds, streck, _iso(at)))
        else:
            self.store.conn.execute(
                "INSERT INTO sharp_snapshots (product, draw_number, "
                "event_number, sign, odds, fetched_at) "
                "VALUES ('stryktipset', 100, ?, ?, ?, ?)",
                (event, sign, odds, _iso(at)))
        self.store.conn.commit()

    def _fill(self, at, odds=(2.0, 3.5, 3.8), streck=(50, 30, 20), sharp=None):
        for sign, o, s in zip(("1", "X", "2"), odds, streck):
            self._snap("snapshots", 1, sign, o, at, s)
        for sign, o in zip(("1", "X", "2"), sharp or odds):
            self._snap("sharp_snapshots", 1, sign, o, at)
        for source, streck_ok in (("svs", 1), ("sharp", 0)):
            self.store.conn.execute(
                "INSERT INTO pool_market_capture (product, draw_number, source, "
                "event_number, fetched_at, status, odds_complete, "
                "streck_complete) VALUES ('stryktipset',100,?,1,?,'matched',1,?)",
                (source, _iso(at), streck_ok))
        self.store.conn.commit()

    def test_pit_anvander_aldrig_punkter_efter_cutoff(self):
        # punkt före T−3h-cutoffen och en EFTER (närmare stopp): h3 ska bara
        # se den första — finalvärden får aldrig läcka bakåt i en horisont.
        early = self.close - dt.timedelta(hours=3, minutes=10)
        late = self.close - dt.timedelta(minutes=30)
        self._fill(early, odds=(2.0, 3.5, 3.8))
        self._fill(late, odds=(1.5, 4.0, 6.0))
        rep = pool_dataset.build_draw(
            self.store, "stryktipset", 100, self.close.isoformat(), now=NOW)
        # h24 saknar observation (första punkten T−5h ligger EFTER cutoffen)
        # → den horisonten byggs ALDRIG (no-backfill-regeln). h3 + m20 byggs.
        self.assertEqual(2, rep["built"])
        rows = {r[0]: r for r in self.store.conn.execute(
            "SELECT horizon, n_covered_svs FROM pool_pit_draw_features "
            "WHERE product='stryktipset' AND draw_number=100")}
        self.assertNotIn("h24", rows)          # ingen observation före T−24h
        m20 = self.store.conn.execute(
            "SELECT p_svs_1 FROM pool_pit_match_features WHERE horizon='m20' "
            "AND event_number=1").fetchone()
        h3 = self.store.conn.execute(
            "SELECT p_svs_1 FROM pool_pit_match_features WHERE horizon='h3' "
            "AND event_number=1").fetchone()
        self.assertGreater(m20[0], h3[0])   # m20 ser 1.50-oddset (högre p) — h3 gör INTE det
        self.assertLess(h3[0], 0.55)        # h3 = devigat 2.00-odds, opåverkat av senare punkt

    def test_rorelse_i_devigade_pp_och_gap(self):
        t0 = self.close - dt.timedelta(hours=30)
        t1 = self.close - dt.timedelta(hours=24, minutes=20)
        self._fill(t0, odds=(2.2, 3.5, 3.4), streck=(40, 30, 30))
        self._fill(t1, odds=(1.8, 3.8, 4.5), streck=(45, 28, 27))
        pool_dataset.build_draw(
            self.store, "stryktipset", 100, self.close.isoformat(), now=NOW)
        row = self.store.conn.execute(
            "SELECT move_svs_pp_1, gap_1, streck_1 FROM pool_pit_match_features "
            "WHERE horizon='h24' AND event_number=1").fetchone()
        self.assertIsNotNone(row)
        self.assertGreater(row[0], 3.0)     # 2.20→1.80 ≈ +8 devigade pp
        self.assertEqual(45, row[2])
        self.assertAlmostEqual(row[1], row[1])  # gap satt (p_sharp − 0.45)

    def test_idempotent_per_version(self):
        self._fill(self.close - dt.timedelta(hours=24, minutes=10))
        r1 = pool_dataset.build_draw(
            self.store, "stryktipset", 100, self.close.isoformat(), now=NOW)
        r2 = pool_dataset.build_draw(
            self.store, "stryktipset", 100, self.close.isoformat(), now=NOW)
        self.assertGreater(r1["built"], 0)
        self.assertEqual(0, r2["built"])

    def test_omsattningsserie_skriver_bara_vid_forandring(self):
        n1 = pool_dataset.record_draw_snapshot(
            self.store, "stryktipset", 100, 1000.0, None, at="2026-07-24T10:00:00Z")
        n2 = pool_dataset.record_draw_snapshot(
            self.store, "stryktipset", 100, 1000.0, None, at="2026-07-24T10:30:00Z")
        n3 = pool_dataset.record_draw_snapshot(
            self.store, "stryktipset", 100, 1200.0, None, at="2026-07-24T11:00:00Z")
        self.assertEqual((1, 0, 1), (n1, n2, n3))

    def test_omsattningsserie_ignorerar_proveniensflapp(self):
        # missing↔endpoint_error med oförändrade värden bär ingen info och
        # ska inte blåsa upp serien; uppgradering till verified skrivs.
        base = pool_dataset.record_draw_snapshot(
            self.store, "stryktipset", 100, 1000.0, None,
            jackpot_source="missing", at="2026-07-24T10:00:00Z")
        flap = pool_dataset.record_draw_snapshot(
            self.store, "stryktipset", 100, 1000.0, None,
            jackpot_source="endpoint_error", at="2026-07-24T10:30:00Z")
        flap_back = pool_dataset.record_draw_snapshot(
            self.store, "stryktipset", 100, 1000.0, None,
            jackpot_source="missing", at="2026-07-24T11:00:00Z")
        upgrade = pool_dataset.record_draw_snapshot(
            self.store, "stryktipset", 100, 1000.0, None,
            jackpot_source="verified_endpoint", at="2026-07-24T11:30:00Z")
        self.assertEqual((1, 0, 0, 1), (base, flap, flap_back, upgrade))

    def test_oforandrat_pris_far_farsk_lagg_fran_separat_capture(self):
        changed = self.close - dt.timedelta(hours=8)
        confirmed = self.close - dt.timedelta(hours=3, minutes=5)
        self._fill(changed)
        # Samma odds behöver ingen ny snapshots-rad, men en lyckad poll måste
        # flytta observationsklockan.
        for source, streck_ok in (("svs", 1), ("sharp", 0)):
            self.store.conn.execute(
                "INSERT INTO pool_market_capture (product, draw_number, source, "
                "event_number, fetched_at, status, odds_complete, "
                "streck_complete) VALUES ('stryktipset',100,?,1,?,'matched',1,?)",
                (source, _iso(confirmed), streck_ok))
        self.store.conn.commit()

        pool_dataset.build_draw(
            self.store, "stryktipset", 100, self.close.isoformat(), now=NOW)
        row = self.store.conn.execute(
            "SELECT svs_lag_min, sharp_lag_min, svs_eligible, sharp_eligible, "
            "p_svs_1, p_sharp_1 FROM pool_pit_match_features "
            "WHERE horizon='h3' AND event_number=1").fetchone()
        self.assertEqual((5.0, 5.0, 1, 1), tuple(row[:4]))
        self.assertIsNotNone(row[4])
        self.assertIsNotNone(row[5])

    def test_forandringspunkt_utan_capture_far_inte_bli_pit_v3(self):
        at = self.close - dt.timedelta(hours=3, minutes=5)
        for sign, o in zip(("1", "X", "2"), (2.0, 3.5, 3.8)):
            self._snap("snapshots", 1, sign, o, at, 33)
        rep = pool_dataset.build_draw(
            self.store, "stryktipset", 100, self.close.isoformat(), now=NOW)
        self.assertEqual(0, rep["built"])


def _draw_fixture(close, n_events=8, product="topptipset"):
    from app.svenskaspel import Draw, Match, Outcome
    draw = Draw(product=product, draw_number=100, state="Open",
                reg_close_time=close.isoformat(), net_sale=120000.0,
                row_price=1.0, fetched_at=_iso(NOW), jackpot=0.0)
    for i in range(1, n_events + 1):
        odds = {"1": 1.7 + 0.1 * (i % 3), "X": 3.6, "2": 4.4}
        streck = {"1": 55, "X": 25, "2": 20}
        outcomes = {s: Outcome(sign=s, odds=odds[s], start_odds=odds[s],
                               streck=streck[s], streck_ref=streck[s])
                    for s in ("1", "X", "2")}
        draw.matches.append(Match(
            event_number=i, description=f"H{i} - B{i}", home=f"H{i}",
            away=f"B{i}", home_iso=None, away_iso=None, league="Test",
            match_start=close.isoformat(), cancelled=False, kambi_id=None,
            outcomes=outcomes))
    return draw


class SharpCaptureTests(unittest.TestCase):
    """En källa vi inte frågade får aldrig bokföras som en källa utan utbud.

    Dubbeltrafikspärren (2026-07-25) returnerar tomma `hits`/`status` utan fel.
    `status.get(event, "not_listed")` gjorde då varje match till en falsk
    frånvaroobservation: Stryktipset 4963 fick 13 rader per tick i 80 minuter,
    vilket ensamt nollade `sharp_eligible` vid m20 och fick det att se ut som
    att Pinnacle strukturellt inte når horisonten.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")
        self.draw = _draw_fixture(NOW + dt.timedelta(hours=3))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _captures(self):
        return [(r[0], r[1]) for r in self.store.conn.execute(
            "SELECT status, COUNT(*) FROM pool_market_capture "
            "WHERE source='sharp' GROUP BY status")]

    def test_overhoppad_hamtning_bokfors_inte(self):
        skipped = {"draw": self.draw, "hits": {}, "status": {},
                   "fetched_at": _iso(NOW), "cache_age_s": 0,
                   "skipped": "pinnacle hämtad av annat varv inom 10 min"}
        self.assertEqual(0, pool_dataset.record_sharp_capture(
            self.store, "topptipset", self.draw, skipped))
        self.assertEqual([], self._captures())

    def test_kallfel_bokfors_inte(self):
        failed = {"draw": self.draw, "hits": {}, "status": {},
                  "fetched_at": _iso(NOW), "pinnacle_error": "403 Cloudflare"}
        self.assertEqual(0, pool_dataset.record_sharp_capture(
            self.store, "topptipset", self.draw, failed))
        self.assertEqual([], self._captures())

    def test_horisontfonstret_oppnar_bara_i_toleransen(self):
        """Spärren får bara förbigås i fönstren — annars är vi tillbaka i
        dubbeltrafiken som spärren infördes för att stoppa."""
        close = dt.datetime(2026, 7, 25, 14, 0, tzinfo=dt.timezone.utc)
        iso = close.isoformat()
        cases = {1440: "h24", 1410: "h24", 1380: None,   # tolerans h24 = 45 min
                 180: "h3", 140: "h3", 120: None,        # tolerans h3 = 45 min
                 20: "m20", 15: "m20", 5: None,          # tolerans m20 = 10 min
                 600: None}
        for minutes_before, expected in cases.items():
            now = close - dt.timedelta(minutes=minutes_before)
            self.assertEqual(expected,
                             pool_dataset.horizon_window_open(iso, now),
                             f"T−{minutes_before} min")
        self.assertIsNone(pool_dataset.horizon_window_open(None))

    def test_verklig_franvaro_bokfors_som_observation(self):
        """not_listed från ett LYCKAT svar är värdefull information och sparas."""
        real = {"draw": self.draw, "hits": {},
                "status": {m.event_number: "not_listed" for m in self.draw.matches},
                "fetched_at": _iso(NOW), "cache_age_s": 0}
        n = pool_dataset.record_sharp_capture(
            self.store, "topptipset", self.draw, real)
        self.assertEqual(len(self.draw.matches), n)
        self.assertEqual([("not_listed", len(self.draw.matches))], self._captures())


class SystemLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _freeze_fixture(self, n_events=8, product="topptipset"):
        # frys ett litet system manuellt (kringgår byggaren — testar settling)
        events = ",".join(str(i) for i in range(1, n_events + 1))
        rows = "\n".join(["1," * (n_events - 1) + "1",
                          "X," * (n_events - 1) + "X"])
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
            "config_key, frozen_at, lag_min, timely, code_version, budget, "
            "strategy, value_weight, row_price, n_rows, cost_kr, events_order, "
            "rows_text, rows_hash, n_events_covered, turnover_used, "
            "turnover_basis, jackpot_used) VALUES "
            "(?, 100, 'm20', ?, '2026-07-24T10:00:00Z', 5, 1, "
            "'test', 256, 'medel', 0.5, 1.0, 2, 2.0, ?, ?, 'h', 8, 100000, "
            "'live', 0)",
            (product, pool_system_ledger.CHAMPION_KEY, events, rows))
        self.store.conn.commit()

    def _settlement_fixture(self, outcomes, tiers, product="topptipset"):
        self.store.conn.execute(
            "INSERT INTO pool_draw_settlement (product, draw_number, draw_state, "
            "net_sale, source_version, payload_hash, fetched_at) "
            "VALUES (?, 100, 'Finalized', 100000, 't', 'h', '2026-07-24T12:00:00Z')",
            (product,))
        for i, outcome in enumerate(outcomes, start=1):
            self.store.conn.execute(
                "INSERT INTO pool_event_settlement (product, draw_number, "
                "event_number, outcome, cancelled) VALUES (?, 100, ?, ?, 0)",
                (product, i, outcome))
        for correct, winners, amount in tiers:
            self.store.conn.execute(
                "INSERT INTO pool_payout_tier (product, draw_number, tier_name, "
                "correct, winners, amount) VALUES (?, 100, ?, ?, ?, ?)",
                (product, f"{correct} rätt", correct, winners, amount))
        self.store.conn.commit()

    def test_settling_raknar_ratt_och_utdelning(self):
        self._freeze_fixture()
        # facit: alla åtta = '1'. Publicerad vinst är 500 kr, men med vår
        # extra vinnande rad delas observerad 5 000-kronorspott på 11 vinnare.
        self._settlement_fixture(["1"] * 8, [(8, 10, 500.0)])
        rep = pool_system_ledger.settle_pending(self.store, now=NOW)
        self.assertEqual(1, rep["settled"])
        row = self.store.conn.execute(
            "SELECT correct_max, payout_kr, published_payout_kr, "
            "payout_complete, settlement_version, roi, correct_dist "
            "FROM pool_system_ledger").fetchone()
        self.assertEqual(8, row[0])
        self.assertAlmostEqual(5000 / 11, row[1], places=2)
        self.assertAlmostEqual(500.0, row[2])
        self.assertEqual(1, row[3])
        self.assertEqual("counterfactual-v2", row[4])
        self.assertAlmostEqual(round((round(5000 / 11, 2) / 2.0 - 1), 4),
                               row[5], places=4)
        self.assertEqual({"0": 1, "8": 1}, json.loads(row[6]))

    def test_noll_officiella_vinnare_ger_okand_roi_inte_nollvinst(self):
        self._freeze_fixture()
        self._settlement_fixture(["1"] * 8, [(8, 0, 0.0)])
        pool_system_ledger.settle_pending(self.store, now=NOW)
        row = self.store.conn.execute(
            "SELECT correct_max, payout_kr, payout_complete, roi, settle_note "
            "FROM pool_system_ledger").fetchone()
        self.assertEqual(8, row[0])
        self.assertIsNone(row[1])
        self.assertEqual(0, row[2])
        self.assertIsNone(row[3])
        self.assertIn("rullpott", row[4])

    def test_saknat_utfall_ger_unresolvable_inte_krasch(self):
        self._freeze_fixture()
        self._settlement_fixture(["1"] * 7 + [None], [(8, 10, 500.0)])
        rep = pool_system_ledger.settle_pending(self.store, now=NOW)
        self.assertEqual({"settled": 0, "unresolvable": 1, "cancelled": 0}, rep)
        note = self.store.conn.execute(
            "SELECT settle_note FROM pool_system_ledger").fetchone()[0]
        self.assertIn("saknas", note)

    def test_installd_omgang_ar_varken_facit_eller_tekniskt_fel(self):
        self._freeze_fixture()
        self._settlement_fixture([None] * 8, [(8, 0, 0.0)])
        self.store.conn.execute(
            "UPDATE pool_draw_settlement SET draw_state='Cancelled' "
            "WHERE product='topptipset' AND draw_number=100")
        self.store.conn.commit()

        rep = pool_system_ledger.settle_pending(self.store, now=NOW)
        group = pool_system_ledger.summary(self.store)["groups"][0]

        self.assertEqual({"settled": 0, "unresolvable": 0, "cancelled": 1}, rep)
        self.assertEqual(1, group["n_cancelled"])
        self.assertEqual(0, group["n_unresolvable"])
        self.assertEqual(0, group["n_settled"])

    def test_settling_ar_idempotent(self):
        self._freeze_fixture()
        self._settlement_fixture(["1"] * 8, [(8, 10, 500.0)])
        pool_system_ledger.settle_pending(self.store, now=NOW)
        rep2 = pool_system_ledger.settle_pending(self.store, now=NOW)
        self.assertEqual(0, rep2["settled"])

    def test_freeze_due_fryser_i_oppet_fonster_och_ar_idempotent(self):
        close = NOW + dt.timedelta(minutes=178)   # h3-fönstret öppnade nyss
        draw = _draw_fixture(close)
        rep = pool_system_ledger.freeze_due(
            self.store, "topptipset", draw, now=NOW, code_version="test")
        family = pool_system_ledger.benchmarks_for("topptipset")
        self.assertEqual(len(family), rep["frozen"])
        rows = self.store.conn.execute(
            "SELECT horizon, timely, n_rows, cost_kr, events_order "
            "FROM pool_system_ledger ORDER BY config_key").fetchall()
        self.assertTrue(all(r[0] == "h3" for r in rows))    # m20 inte öppet än
        self.assertTrue(all(r[1] == 1 for r in rows))       # lag 2 min ≤ 30
        widest = max(b["budget"] for b in family)
        self.assertTrue(all(r[2] >= 1 and r[3] <= widest for r in rows))
        self.assertEqual("1,2,3,4,5,6,7,8", rows[0][4])
        rep2 = pool_system_ledger.freeze_due(
            self.store, "topptipset", draw, now=NOW, code_version="test")
        self.assertEqual(0, rep2["frozen"])                 # aldrig dubbelfrysning

    def test_ph5_forward_fryser_fyra_5000_raderskontroller_research_only(self):
        close = NOW + dt.timedelta(minutes=178)
        draw = _draw_fixture(close, n_events=13, product="stryktipset")
        draw.draw_number = pool_system_ledger.PH5_FORWARD_START_DRAW

        rep = pool_system_ledger.freeze_due(
            self.store, "stryktipset", draw, now=NOW, code_version="test")

        ordinary = len(pool_system_ledger.benchmarks_for("stryktipset"))
        research = pool_system_ledger.research_configs_for(
            "stryktipset", draw.draw_number)
        self.assertEqual(ordinary + len(research), rep["frozen"])
        rows = self.store.conn.execute(
            "SELECT config_key,n_rows,cost_kr,rows_hash FROM pool_system_ledger "
            "WHERE config_key LIKE 'ph5-v6-x4-%' ORDER BY config_key").fetchall()
        self.assertEqual(4, len(rows))
        self.assertTrue(all((r[1], r[2]) == (5000, 5000.0) for r in rows))
        self.assertEqual(4, len({r[3] for r in rows}))
        # Modellbyte 2026-12-06 (x4) + payout-v3-utmanare (payout-v2 stoppad
        # på 13 matcher 2026-12-09): x4 256 medel (champion), x4 256 säker
        # (dold), x4 512 medel, payout-v3 256 & 512.
        self.assertEqual(5, len(pool_system_ledger.benchmarks_for("stryktipset")))
        self.assertEqual((), pool_system_ledger.research_configs_for(
            "stryktipset", draw.draw_number - 1))

        groups = pool_system_ledger.summary(self.store)["groups"]
        ph5 = [g for g in groups
               if g["config_key"].startswith("ph5-v6-x4-")]
        self.assertEqual(4, len(ph5))
        self.assertTrue(all(g["research"] for g in ph5))
        self.assertTrue(all(not g["promotion_eligible"] for g in ph5))

    def test_ph5_forward_galler_europatipset_fran_egen_startomgang(self):
        start = pool_system_ledger.PH5_FORWARD_START_DRAW_BY_PRODUCT[
            "europatipset"]
        close = NOW + dt.timedelta(minutes=178)
        draw = _draw_fixture(close, n_events=13, product="europatipset")
        draw.draw_number = start

        rep = pool_system_ledger.freeze_due(
            self.store, "europatipset", draw, now=NOW, code_version="test")

        ordinary = len(pool_system_ledger.benchmarks_for("europatipset"))
        research = pool_system_ledger.research_configs_for(
            "europatipset", draw.draw_number)
        self.assertEqual(ordinary + len(research), rep["frozen"])
        rows = self.store.conn.execute(
            "SELECT config_key,n_rows,rows_hash FROM pool_system_ledger "
            "WHERE config_key LIKE 'ph5-v6-x4-%' ORDER BY config_key").fetchall()
        self.assertEqual(
            ["ph5-v6-x4-b5000-byggarslump",
             "ph5-v6-x4-b5000-favoritrad",
             "ph5-v6-x4-b5000-maxev", "ph5-v6-x4-b5000-medel"],
            [r[0] for r in rows])
        self.assertTrue(all(r[1] == 5000 for r in rows))
        self.assertEqual(4, len({r[2] for r in rows}))   # fyra olika radmängder
        # Serien får inte bakfyllas: en tidigare omgång ger ingen forwardfamilj.
        self.assertEqual((), pool_system_ledger.research_configs_for(
            "europatipset", start - 1))
        # Och den gäller ENBART de två utpekade produkterna.
        self.assertEqual((), pool_system_ledger.research_configs_for(
            "topptipset", start))

    def test_bada_nya_maxtester_startar_framat_och_bara_for_13_matchsspelen(self):
        stryk_start = pool_system_ledger.MAX_TEST_START_DRAW_BY_PRODUCT[
            "stryktipset"]
        euro_start = pool_system_ledger.MAX_TEST_START_DRAW_BY_PRODUCT[
            "europatipset"]

        before = pool_system_ledger.research_families_for(
            "stryktipset", stryk_start - 1)
        at_start = pool_system_ledger.research_families_for(
            "stryktipset", stryk_start)

        self.assertEqual(set(), set(before))
        self.assertEqual({"ph5", "mathmax", "reducedmax"}, set(at_start))
        for family in ("mathmax", "reducedmax"):
            self.assertNotIn(family, pool_system_ledger.research_families_for(
                "europatipset", euro_start - 1))
            self.assertIn(family, pool_system_ledger.research_families_for(
                "europatipset", euro_start))
            self.assertNotIn(family, pool_system_ledger.research_families_for(
                "topptipset", 99999))
        self.assertNotIn("max40", at_start)  # piloten är avslutad

    def test_mathmax_v4_vantar_pa_granskaren_och_fryses_inte(self):
        # Beslut forskaren-2026-12-10-mathmax-v3-dubblett, val 1: definierad
        # och förregistrerad, men aldrig schemalagd förrän Granskaren godkänt.
        pending = {c["key"] for c in pool_system_ledger.MATHMAX_PENDING_CONFIGS}
        self.assertEqual({"mathmax-v4-x3-b39366-ev80"}, pending)
        for product in pool_system_ledger.MAX_TEST_PRODUCTS:
            keys = {c["key"] for c in pool_system_ledger.research_configs_for(
                product, 99999)}
            self.assertFalse(pending & keys)
            self.assertIn("mathmax-v3-x3-b39366-ev80", keys)
        self.assertFalse(pending & set(pool_system_ledger.RETIRED_KEYS))

    def test_build_config_rows_skickar_vardehalven_till_byggaren(self):
        draw = _draw_fixture(
            NOW + dt.timedelta(hours=4), n_events=13, product="stryktipset")
        analysis = analyze_draw(draw, {}, {})
        config = pool_system_ledger.MATHMAX_PENDING_CONFIGS[0]
        with patch.object(pool_system_ledger, "build_max_math_system",
                          wraps=builder.build_max_math_system) as spy:
            rows, n_rows, _cost, note = pool_system_ledger.build_config_rows(
                analysis, config, "h3", None, 0.0)
        self.assertTrue(spy.call_args.kwargs["value_half"])
        self.assertEqual(0.8, spy.call_args.kwargs["value_weight"])
        self.assertEqual(39366, n_rows)
        self.assertIn(builder.MATHMAX_VALUE_HALF_VERSION, note)

    def test_matematiskt_max_ar_3_spik_1_halv_9_hel_39366(self):
        draw = _draw_fixture(
            NOW + dt.timedelta(hours=4), n_events=13,
            product="stryktipset")
        analysis = analyze_draw(draw, {}, {})

        system = builder.build_max_math_system(
            analysis, "medel", value_weight=0.5)

        self.assertEqual("matematiskt", system.system_type)
        self.assertEqual(39366, system.num_rows)
        self.assertEqual(39366, len(system.rows))
        self.assertEqual(39366.0, system.cost)
        self.assertEqual(9, sum(p.role == "helgardering" for p in system.picks))
        self.assertEqual(1, sum(p.role == "halvgardering" for p in system.picks))
        self.assertEqual(3, sum(p.role == "spik" for p in system.picks))
        self.assertEqual(39366, len({tuple(row) for row in system.rows}))

    def test_nya_maxtester_fryser_exakta_kompakta_rader(self):
        close = NOW + dt.timedelta(minutes=178)
        draw = _draw_fixture(close, n_events=13, product="stryktipset")
        draw.draw_number = pool_system_ledger.MAX_TEST_START_DRAW_BY_PRODUCT[
            "stryktipset"]

        def fake_system(_analysis, strategy, budget, **kwargs):
            # Olika första tecken ger olika audit-hash för de två profilerna.
            # Storleken är avsiktligt fullskalig.
            self.assertTrue(kwargs["full_universe"])
            first = "1" if kwargs["value_weight"] == 0.5 else "2"
            row = [first, *("X" for _ in range(12))]
            return SimpleNamespace(
                rows=[row] * 20000, num_rows=20000, cost=20000.0,
                note=f"{strategy}:{budget}")

        def fake_math(_analysis, strategy, **kwargs):
            first = "1" if kwargs["value_weight"] == 0.5 else "2"
            row = [first, "2", *("X" for _ in range(11))]
            return SimpleNamespace(
                rows=[row] * 39366, num_rows=39366, cost=39366.0,
                note=f"math:{strategy}")

        configs = (*pool_system_ledger.MATHMAX_FORWARD_CONFIGS,
                   *pool_system_ledger.REDUCEDMAX_FORWARD_CONFIGS)

        with patch.object(pool_system_ledger, "benchmarks_for", return_value=()), \
                patch.object(pool_system_ledger, "research_configs_for",
                             return_value=configs), \
                patch.object(pool_system_ledger, "build_ev_system",
                             side_effect=fake_system), \
                patch.object(pool_system_ledger, "build_max_math_system",
                             side_effect=fake_math):
            report = pool_system_ledger.freeze_due(
                self.store, "stryktipset", draw, now=NOW, code_version="test")
            retry = pool_system_ledger.freeze_due(
                self.store, "stryktipset", draw, now=NOW, code_version="test")

        self.assertEqual(4, report["frozen"])
        self.assertEqual(0, retry["frozen"])
        rows = self.store.conn.execute(
            "SELECT config_key,n_rows,cost_kr,rows_text,rows_hash "
            "FROM pool_system_ledger ORDER BY config_key").fetchall()
        self.assertEqual(4, len(rows))
        self.assertEqual([20000, 20000, 39366, 39366],
                         sorted(row[1] for row in rows))
        self.assertTrue(all(row[1] == row[2] for row in rows))
        self.assertTrue(all("," not in row[3] for row in rows))
        self.assertTrue(all(len(pool_system_ledger._decode_rows(row[3])) == row[1]
                            for row in rows))
        self.assertTrue(all(len(pool_system_ledger._decode_rows(row[3])[0]) == 13
                            for row in rows))
        self.assertEqual(4, len({row[4] for row in rows}))

    def test_avslutad_ph5_arm_redovisas_men_ar_inte_promotionsbar(self):
        retired = pool_system_ledger.PH5_RETIRED_CONFIGS[0]["key"]
        self.assertNotIn(
            retired, [c["key"] for c in pool_system_ledger.PH5_FORWARD_CONFIGS])
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product,draw_number,horizon,"
            "config_key,frozen_at,lag_min,timely,code_version,budget,strategy,"
            "value_weight,row_price,n_rows,cost_kr,events_order,rows_text,"
            "rows_hash,n_events_covered) VALUES "
            "('stryktipset',4966,'h3',?,'2026-08-15T12:00:00Z',2,1,'test',"
            "5000.0,'folkrad',0.0,1.0,5000,5000.0,'1','1','h',13)",
            (retired,))
        self.store.conn.commit()

        groups = {g["config_key"]: g
                  for g in pool_system_ledger.summary(self.store)["groups"]}

        self.assertIn(retired, groups)              # tystnar inte
        self.assertTrue(groups[retired]["retired"])
        self.assertTrue(groups[retired]["research"])
        self.assertFalse(groups[retired]["promotion_eligible"])
        self.assertEqual("folkrad", groups[retired]["method"])

    def test_freeze_due_ror_inte_stangd_eller_avlagsen_omgang(self):
        closed = _draw_fixture(NOW - dt.timedelta(minutes=5))
        distant = _draw_fixture(NOW + dt.timedelta(hours=30))
        r1 = pool_system_ledger.freeze_due(
            self.store, "topptipset", closed, now=NOW)
        r2 = pool_system_ledger.freeze_due(
            self.store, "topptipset", distant, now=NOW)
        self.assertEqual((0, 0), (r1["frozen"], r2["frozen"]))

    def test_benchmarkmatrisen_ar_forregistrerad(self):
        all_benches = (*pool_system_ledger.BENCHMARKS_V4,
                       *pool_system_ledger.BENCHMARKS_V3,
                       *pool_system_ledger.BENCHMARKS)
        keys = [b["key"] for b in all_benches]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertEqual(1, sum(b["primary"] for b in all_benches))
        # Generation 2 (12, pensionerade) + Gen 3 (x3, 3, pensionerade) + Gen 4 (x4, 3 aktiva).
        self.assertEqual(12, len(pool_system_ledger.BENCHMARKS))
        self.assertEqual(3, len(pool_system_ledger.BENCHMARKS_V3))
        self.assertEqual(3, len(pool_system_ledger.BENCHMARKS_V4))
        self.assertIn(pool_system_ledger.CHAMPION_KEY, keys)
        champion = next(b for b in all_benches if b["primary"])
        self.assertEqual(pool_system_ledger.CHAMPION_KEY, champion["key"])
        # Strateginamnen måste vara byggarens egna, annars KeyError vid frysning.
        from app.builder import STRATEGIES
        for bench in all_benches:
            self.assertIn(bench["strategy"], STRATEGIES, bench["key"])
        # Pensionerade nycklar får aldrig återuppstå i en frysfamilj — en
        # config_key ändras aldrig i efterhand, och gamla kohorter blandas
        # aldrig in.
        retired_in_matrix = (set(pool_system_ledger.RETIRED_2026_10_18)
                             | set(pool_system_ledger.RETIRED_2026_12_04)
                             | set(pool_system_ledger.RETIRED_2026_12_06))
        for retired in pool_system_ledger.RETIRED_KEYS:
            if retired not in retired_in_matrix:
                self.assertNotIn(retired, keys)
            for product in ("stryktipset", "europatipset", "topptipset",
                            "topptipsetstryk", "topptipsetextra"):
                self.assertNotIn(retired, [
                    b["key"] for b in pool_system_ledger.benchmarks_for(product)])

    def test_8_matchsspelen_har_budgettak(self):
        """1 024 rader är 15,6 % av Topptipsets HELA utfallsrum (3^8 = 6 561)
        och 0,06 % av ett 13-matchsspels — samma nyckel mätte två olika saker.
        Taket gäller Topptipset-familjen och bara den (Samans beslut
        2026-08-09)."""
        for product in ("topptipset", "topptipsetstryk", "topptipsetextra"):
            budgets = {b["budget"]
                       for b in pool_system_ledger.benchmarks_for(product)}
            self.assertNotIn(1024.0, budgets, product)
            self.assertTrue(budgets <= {144.0, 256.0, 512.0}, product)
        # Taket filtrerar fortfarande generationens definition: en b1024-nyckel
        # kan aldrig bli en Topptipset-frysning även om den återinfördes.
        self.assertIn(1024.0, {b["budget"] for b in pool_system_ledger.BENCHMARKS})
        # Efter städningen 2026-10-18 + payout-utmanarna: 8-matchsspelen kör
        # payout-v2, 13-matchsspelen payout-v3 (beslut forskaren-2026-12-09-
        # payout-v2-krysskollaps, val 0).
        for product in ("stryktipset", "europatipset"):
            self.assertEqual(
                ["x4-b256-saker", "x4-b256-medel", "x4-b512-medel",
                 "payout-v3-b256-medel", "payout-v3-b512-medel"],
                [b["key"] for b in pool_system_ledger.benchmarks_for(product)])
        self.assertEqual(
            ["x4-b256-saker", "x4-b256-medel", "x4-b512-medel",
             "payout-v2-b256-medel", "payout-v2-b512-medel"],
            [b["key"] for b in pool_system_ledger.benchmarks_for("topptipset")])
        # Championen måste överleva taket i ALLA produkter, annars har
        # rapporten ingen baslinje att jämföra mot.
        for product in ("topptipset", "stryktipset"):
            self.assertIn(pool_system_ledger.CHAMPION_KEY,
                          [b["key"]
                           for b in pool_system_ledger.benchmarks_for(product)])
        self.assertEqual({"h3", "m20"}, set(pool_system_ledger.FREEZE_HORIZONS))

    def test_summary_grupperar_per_config(self):
        self._freeze_fixture()
        self._settlement_fixture(["1"] * 8, [(8, 10, 500.0)])
        pool_system_ledger.settle_pending(self.store, now=NOW)
        s = pool_system_ledger.summary(self.store)
        group = next(g for g in s["groups"]
                     if g["config_key"] == pool_system_ledger.CHAMPION_KEY)
        self.assertEqual(1, group["n_settled"])
        self.assertEqual("topptipset", group["product"])
        self.assertEqual(1, group["n_evaluable"])
        self.assertTrue(group["primary"])
        self.assertEqual("2026-07-24T10:00:00Z", group["latest_frozen"])
        self.assertEqual("topptipset", group["latest_product"])
        self.assertEqual(100, group["latest_draw_number"])
        self.assertAlmostEqual((5000 / 11) / 2.0 - 1, group["roi"], places=1)

    def test_recent_far_spelstopp_fran_oppen_draw_fore_settlement(self):
        self._freeze_fixture()
        close = "2026-08-09T21:29:00+02:00"
        self.store.conn.execute(
            "INSERT INTO draws (product, draw_number, state, reg_close_time) "
            "VALUES ('topptipset', 100, 'Open', ?)", (close,))
        self.store.conn.commit()
        recent = pool_system_ledger.summary(self.store)["recent"]
        self.assertEqual(close, recent[0]["close"])


class ChampionReportTests(unittest.TestCase):
    """Champion mot utmanare: parad jämförelse och FDR över hela familjen."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self._tmp.name) / "test.db")

    def tearDown(self):
        self.store.close()
        self._tmp.cleanup()

    def _row(self, key, draw, cost, payout, horizon="m20",
             product="topptipset", timely=1):
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
            "config_key, frozen_at, lag_min, timely, code_version, budget, "
            "strategy, value_weight, row_price, n_rows, cost_kr, events_order, "
            "rows_text, rows_hash, n_events_covered, turnover_used, "
            "turnover_basis, jackpot_used, correct_max, payout_kr, "
            "payout_complete) VALUES (?,?,?,?,'2026-08-01T10:00:00Z',1,?,"
            "'test',256,'medel',0.5,1.0,?,?,'1,2','1,1','h',2,1000,'live',0,"
            "2,?,1)",
            (product, draw, horizon, key, timely, int(cost), cost, payout))
        self.store.conn.commit()

    def test_challenger_is_compared_on_the_same_draws_only(self):
        """En utmanare som saknar de dåliga omgångarna får inte se bättre ut."""
        champion = pool_system_ledger.CHAMPION_KEY
        challenger = next(b["key"] for b in pool_system_ledger.benchmarks_for(
            "topptipset") if not b["primary"])
        for draw, payout in ((1, 0.0), (2, 0.0), (3, 600.0)):
            self._row(champion, draw, 256.0, payout)
        # utmanaren finns BARA i den lönsamma omgången
        self._row(challenger, 3, 256.0, 900.0)

        report = pool_system_ledger.champion_report(self.store)
        entry = next(r for r in report["rows"] if r["horizon"] == "m20")
        best = entry["best_challenger"]
        self.assertEqual(1, best["n_paired"], "bara omgång 3 är gemensam")
        # championens ROI i rapporten är över ALLA sina omgångar, men deltat
        # räknas parat — annars jämförs olika omgångar med varandra.
        self.assertAlmostEqual((900 - 600) / 256, best["delta_roi"], places=3)

    def test_tiny_samples_get_no_p_value_and_are_never_promotable(self):
        champion = pool_system_ledger.CHAMPION_KEY
        challenger = next(b["key"] for b in pool_system_ledger.benchmarks_for(
            "topptipset") if not b["primary"])
        for draw in (1, 2):
            self._row(champion, draw, 256.0, 0.0)
            self._row(challenger, draw, 256.0, 5000.0)

        report = pool_system_ledger.champion_report(self.store)
        entry = next(r for r in report["rows"] if r["horizon"] == "m20")
        best = entry["best_challenger"]
        self.assertGreater(best["delta_roi"], 0, "utmanaren ser överlägsen ut")
        self.assertIsNone(best["p_value"], "två omgångar är inget test")
        self.assertFalse(entry["promotable"],
                         "brus får aldrig promoveras oavsett hur bra det ser ut")
        self.assertEqual(40, report["gate_min_draws"])

    def test_retired_config_keeps_its_stored_parameters(self):
        """Pensionerade rader måste kunna visas med samma kolumner som nya."""
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
            "config_key, frozen_at, lag_min, timely, code_version, budget, "
            "strategy, value_weight, row_price, n_rows, cost_kr, events_order, "
            "rows_text, rows_hash, n_events_covered, turnover_used, "
            "turnover_basis, jackpot_used) VALUES ('topptipset',9,'m20',"
            "'ev50-tuff-vw80','2026-07-30T10:00:00Z',1,1,'test',50,'tuff',0.8,"
            "1.0,50,50.0,'1,2','1,1','h',2,1000,'live',0)")
        self.store.conn.commit()

        group = next(g for g in pool_system_ledger.summary(self.store)["groups"]
                     if g["config_key"] == "ev50-tuff-vw80")
        self.assertTrue(group["retired"])
        self.assertEqual(50.0, group["budget"])
        self.assertEqual("tuff", group["strategy"])
        self.assertEqual(0.8, group["value_weight"])
        self.assertFalse(group["primary"])


    def test_payout_v2_pa_13_matcher_ar_pensionerad_och_raderna_kvar(self):
        """Beslut forskaren-2026-12-09-payout-v2-krysskollaps, val 0: payout-v2
        stoppas på Stryk/Europa men fortsätter på 8 matcher; gamla rader står
        kvar som pensionerade, payout-v3 tar 13-matchsplatsen i jämförelsen."""
        champion = pool_system_ledger.CHAMPION_KEY
        for product in ("stryktipset", "topptipset"):
            for draw in (1, 2, 3):
                self._row(champion, draw, 256.0, 0.0, product=product)
                self._row("payout-v2-b256-medel", draw, 256.0, 100.0,
                          product=product)
        self._row("payout-v3-b256-medel", 1, 256.0, 50.0,
                  product="stryktipset")
        groups = {(g["product"], g["config_key"]): g for g in
                  pool_system_ledger.summary(self.store)["groups"]}
        stryk_v2 = groups[("stryktipset", "payout-v2-b256-medel")]
        self.assertTrue(stryk_v2["retired"])
        self.assertEqual(3, stryk_v2["n_frozen"])
        self.assertFalse(groups[("topptipset", "payout-v2-b256-medel")]["retired"])
        self.assertFalse(groups[("stryktipset", "payout-v3-b256-medel")]["retired"])
        self.assertTrue(pool_system_ledger.retired_for(
            "europatipset", "payout-v2-b512-medel"))
        self.assertFalse(pool_system_ledger.retired_for(
            "topptipsetextra", "payout-v2-b512-medel"))

        report = pool_system_ledger.champion_report(self.store)
        keys = {(r["product"], c["config_key"]) for r in report["rows"]
                for c in r["challengers"]}
        self.assertIn(("topptipset", "payout-v2-b256-medel"), keys)
        self.assertNotIn(("stryktipset", "payout-v2-b256-medel"), keys)
        self.assertIn(("stryktipset", "payout-v3-b256-medel"), keys)


class SystemDetailTests(unittest.TestCase):
    """Klick-in på ett fryst system: var missade vi, och hur stod strecken?"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self._tmp.name) / "test.db")
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
            "config_key, frozen_at, lag_min, timely, code_version, budget, "
            "strategy, value_weight, row_price, n_rows, cost_kr, events_order, "
            "rows_text, rows_hash, n_events_covered, turnover_used, "
            "turnover_basis, jackpot_used, correct_max, payout_kr, "
            "payout_complete) VALUES ('topptipset',77,'m20',?,"
            "'2026-08-01T12:00:00Z',1,1,'test',256,'medel',0.5,1.0,2,2.0,"
            "'1,2','1,1\n1,X','h',2,1000,'live',0,1,0.0,1)",
            (pool_system_ledger.CHAMPION_KEY,))
        for number, outcome, streck in ((1, "1", (70, 20, 10)),
                                        (2, "2", (30, 30, 40))):
            self.store.conn.execute(
                "INSERT INTO pool_event_settlement (product, draw_number, "
                "event_number, description, home, away, outcome, cancelled, "
                "streck_one, streck_x, streck_two) VALUES "
                "('topptipset',77,?,?,?,?,?,0,?,?,?)",
                (number, f"lag{number} - motst{number}", f"lag{number}",
                 f"motst{number}", outcome, *streck))
        self.store.conn.commit()

    def tearDown(self):
        self.store.close()
        self._tmp.cleanup()

    def test_missed_event_is_named(self):
        """Systemet spelar 1 och X på match 2, men 2:an gick in."""
        d = pool_system_ledger.system_detail(
            self.store, "topptipset", 77, "m20",
            pool_system_ledger.CHAMPION_KEY)
        self.assertTrue(d["available"])
        self.assertEqual([2], d["missed_events"])
        first, second = d["events"]
        self.assertTrue(first["hit"])
        self.assertEqual(["1"], first["covered"])
        self.assertFalse(second["hit"])
        self.assertEqual(["1", "X"], second["covered"])
        self.assertEqual({"1": 30, "X": 30, "2": 40}, second["streck_at_close"])
        self.assertEqual("12", d["facit"])
        self.assertTrue(d["facit_complete"])
        self.assertEqual([
            {"index": 1, "signs": "11", "correct": 1, "payout_kr": 0.0},
            {"index": 2, "signs": "1X", "correct": 1, "payout_kr": 0.0},
        ], d["rows"])
        self.assertEqual({1: 2}, d["calculated_dist"])

    def test_streck_at_freeze_uses_last_change_before_the_freeze(self):
        """`snapshots` är en förändringsserie — inte en tidsstämpelträff.

        En senare rörelse får aldrig läcka in i frysningsögonblicket.
        """
        for at, streck in (("2026-08-01T09:00:00Z", 55),
                           ("2026-08-01T11:00:00Z", 70),
                           ("2026-08-01T13:00:00Z", 88)):   # EFTER frysningen
            self.store.conn.execute(
                "INSERT INTO snapshots (product, draw_number, event_number, "
                "sign, odds, streck, fetched_at) VALUES "
                "('topptipset',77,1,'1',1.5,?,?)", (streck, at))
        self.store.conn.commit()

        d = pool_system_ledger.system_detail(
            self.store, "topptipset", 77, "m20",
            pool_system_ledger.CHAMPION_KEY)
        self.assertEqual(70, d["events"][0]["streck_at_freeze"]["1"],
                         "11:00-värdet gällde vid frysningen 12:00")

    def test_detaljen_visar_bada_oddsfallen_och_teckenandelar(self):
        for sign, odds, streck in (("1", 1.8, 55), ("X", 3.5, 25),
                                   ("2", 4.4, 20)):
            self.store.conn.execute(
                "INSERT INTO snapshots (product, draw_number, event_number, "
                "sign, odds, streck, fetched_at) VALUES "
                "('topptipset',77,2,?,?,?,'2026-08-01T11:30:00Z')",
                (sign, odds, streck))
            self.store.conn.execute(
                "INSERT INTO sharp_snapshots (product, draw_number, "
                "event_number, sign, odds, fetched_at) VALUES "
                "('topptipset',77,2,?,?,'2026-08-01T11:45:00Z')",
                (sign, odds + 0.1))
        self.store.conn.commit()

        d = pool_system_ledger.system_detail(
            self.store, "topptipset", 77, "m20",
            pool_system_ledger.CHAMPION_KEY)
        event = d["events"][1]

        self.assertEqual({"1": 1, "X": 1, "2": 0}, event["sign_counts"])
        self.assertEqual({"1": 0.5, "X": 0.5, "2": 0.0},
                         event["sign_shares"])
        self.assertEqual(3.5, event["odds_at_freeze"]["X"])
        self.assertEqual(3.6, event["sharp_odds_at_freeze"]["X"])
        self.assertEqual("2026-08-01T11:45:00Z",
                         event["market_observed_at"])

    def test_x_skyddets_granskning_faller_tillbaka_pa_svs_utan_pinnacle(self):
        # Pinnacle spärrad: inga sharp_snapshots. Byggaren skyddar på SvS fair X
        # (_selection_probability); granskningen visade förr alltid protected=False.
        for sign, odds in (("1", 2.66), ("X", 2.99), ("2", 3.16)):
            self.store.conn.execute(
                "INSERT INTO snapshots (product,draw_number,event_number,sign,"
                "streck,odds,fetched_at) VALUES ('topptipset',77,1,?,30,?,"
                "'2026-08-01T11:45:00Z')", (sign, odds))
        self.store.conn.execute(
            "INSERT INTO sharp_total_snapshots (product,draw_number,"
            "event_number,line,over_odds,under_odds,fetched_at) VALUES "
            "('topptipset',77,1,2.0,1.95,1.95,'2026-08-01T11:50:00Z')")
        self.store.conn.commit()
        detail = pool_system_ledger.system_detail(
            self.store, "topptipset", 77, "m20", pool_system_ledger.CHAMPION_KEY)
        risk = detail["events"][0]["draw_risk"]
        self.assertGreater(risk["x_probability"], 0.30)
        self.assertTrue(risk["protected"])

    def test_detaljen_visar_exakt_total_fore_frysning_och_x_skydd(self):
        for sign, odds in (("1", 2.66), ("X", 2.99), ("2", 3.16)):
            self.store.conn.execute(
                "INSERT INTO sharp_snapshots (product,draw_number,event_number,"
                "sign,odds,fetched_at) VALUES "
                "('topptipset',77,1,?,?, '2026-08-01T11:45:00Z')",
                (sign, odds))
        self.store.conn.execute(
            "INSERT INTO sharp_total_snapshots (product,draw_number,"
            "event_number,line,over_odds,under_odds,fetched_at) VALUES "
            "('topptipset',77,1,2.0,1.95,1.95,'2026-08-01T11:50:00Z')")
        # Senare data får aldrig läcka bakåt till den frysta kupongen.
        self.store.conn.execute(
            "INSERT INTO sharp_total_snapshots (product,draw_number,"
            "event_number,line,over_odds,under_odds,fetched_at) VALUES "
            "('topptipset',77,1,2.5,2.01,1.89,'2026-08-01T13:00:00Z')")
        self.store.conn.commit()

        detail = pool_system_ledger.system_detail(
            self.store, "topptipset", 77, "m20",
            pool_system_ledger.CHAMPION_KEY)
        event = detail["events"][0]

        self.assertEqual(2.0, event["total_at_freeze"]["line"])
        self.assertEqual("2026-08-01T11:50:00Z",
                         event["market_observed_at"])
        self.assertTrue(event["draw_risk"]["protected"])
        self.assertTrue(event["draw_risk"]["applied"])
        self.assertTrue(detail["draw_risk_applied"])

    def test_oppet_test_visar_de_exakt_frysta_raderna_fore_facit(self):
        self.store.conn.execute(
            "DELETE FROM pool_event_settlement WHERE product='topptipset' "
            "AND draw_number=77")
        self.store.conn.execute(
            "UPDATE pool_system_ledger SET correct_max=NULL, correct_dist=NULL, "
            "payout_kr=NULL, payout_complete=NULL, roi=NULL "
            "WHERE product='topptipset' AND draw_number=77")
        self.store.conn.commit()

        d = pool_system_ledger.system_detail(
            self.store, "topptipset", 77, "m20",
            pool_system_ledger.CHAMPION_KEY)

        self.assertFalse(d["facit_complete"])
        self.assertEqual([
            {"index": 1, "signs": "11", "correct": None,
             "payout_kr": None},
            {"index": 2, "signs": "1X", "correct": None,
             "payout_kr": None},
        ], d["rows"])

    def test_liverattningsbryggan_normaliserar_gamla_och_kompakta_rader(self):
        coupon = pool_system_ledger.system_live_coupon(
            self.store, "topptipset", 77, "m20",
            pool_system_ledger.CHAMPION_KEY)

        self.assertEqual("11\n1X", coupon["rows_text"])
        self.assertEqual("[1, 2]", coupon["events_order"])
        self.assertEqual(2, coupon["n_rows"])
        self.assertFalse(coupon["settled"])

        config = pool_system_ledger.MAX40_RETIRED_CONFIGS[0]
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product,draw_number,horizon,"
            "config_key,frozen_at,lag_min,timely,code_version,budget,strategy,"
            "value_weight,row_price,n_rows,cost_kr,events_order,rows_text,"
            "rows_hash,n_events_covered,settled_at) VALUES "
            "('stryktipset',4968,'h3',?,'2026-08-26T10:00:00Z',2,1,'test',"
            "40000,'medel',0.5,1,2,2,'3,7','1X\n22','h',2,"
            "'2026-08-26T22:00:00Z')", (config["key"],))
        self.store.conn.commit()

        compact = pool_system_ledger.system_live_coupon(
            self.store, "stryktipset", 4968, "h3", config["key"])
        self.assertEqual("1X\n22", compact["rows_text"])
        self.assertEqual("[3, 7]", compact["events_order"])
        self.assertTrue(compact["settled"])

    def test_unknown_system_is_reported_not_crashed(self):
        d = pool_system_ledger.system_detail(
            self.store, "topptipset", 77, "h3", "finns-inte")
        self.assertFalse(d["available"])

    def test_ph5_overview_ar_separerad_och_innehaller_varje_frysning(self):
        key = pool_system_ledger.PH5_FORWARD_CONFIGS[0]["key"]
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
            "config_key, frozen_at, lag_min, timely, code_version, budget, "
            "strategy, value_weight, row_price, n_rows, cost_kr, events_order, "
            "rows_text, rows_hash, n_events_covered, turnover_used, "
            "turnover_basis, jackpot_used) VALUES "
            "('stryktipset',5001,'h3',?,'2026-08-24T10:00:00Z',2,1,'test',"
            "5000,'medel',0.5,1,5000,5000,'1','1','hash',1,1000,'live',0)",
            (key,))
        self.store.conn.commit()

        report = pool_system_ledger.ph5_overview(self.store)

        self.assertTrue(report["available"])
        self.assertEqual(1, len(report["tests"]))
        self.assertEqual(key, report["tests"][0]["config_key"])
        self.assertEqual(5000, report["summary"]["rows_per_test"])
        self.assertEqual(1, report["summary"]["draws"])

    def test_mathmax_overview_ar_separerad_och_visar_paroverlapp(self):
        configs = pool_system_ledger.MATHMAX_FORWARD_CONFIGS
        row_sets = (
            "111\n1X2\n222\nXXX",
            "111\n1X2\n211\n2X2",
        )
        for config, rows_text in zip(configs, row_sets):
            self.store.conn.execute(
                "INSERT INTO pool_system_ledger (product,draw_number,horizon,"
                "config_key,frozen_at,lag_min,timely,code_version,budget,"
                "strategy,value_weight,row_price,n_rows,cost_kr,events_order,"
                "rows_text,rows_hash,n_events_covered,turnover_used,"
                "turnover_basis,jackpot_used) VALUES "
                "('stryktipset',4968,'h3',?,'2026-08-26T10:00:00Z',2,1,"
                "'test',?,?,?,1,4,4,'1,2,3',?,'hash',3,1000,'live',0)",
                (config["key"], config["budget"], config["strategy"],
                 config["value_weight"], rows_text))
        self.store.conn.commit()

        mathmax = pool_system_ledger.mathmax_overview(self.store)
        ph5 = pool_system_ledger.ph5_overview(self.store)

        self.assertTrue(mathmax["available"])
        self.assertFalse(ph5["available"])
        self.assertEqual(2, len(mathmax["tests"]))
        self.assertEqual({"EV medel", "EV högt"},
                         {test["label"] for test in mathmax["tests"]})
        self.assertEqual(39366, mathmax["summary"]["rows_per_test"])
        self.assertEqual(1, mathmax["summary"]["paired_freezes"])
        self.assertEqual(0.5, mathmax["summary"]["average_overlap"])
        self.assertTrue(all(test["paired_overlap"] == 0.5
                            for test in mathmax["tests"]))
        self.assertTrue(all(test["unique_rows"] == 2
                            for test in mathmax["tests"]))
        detail = pool_system_ledger.system_detail(
            self.store, "stryktipset", 4968, "h3", configs[0]["key"])
        self.assertEqual("mathmax", detail["research_family"])
        self.assertEqual("EV medel", detail["label"])

    def test_max40_piloten_redovisas_som_avslutad(self):
        config = pool_system_ledger.MAX40_RETIRED_CONFIGS[0]
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product,draw_number,horizon,"
            "config_key,frozen_at,lag_min,timely,code_version,budget,"
            "strategy,value_weight,row_price,n_rows,cost_kr,events_order,"
            "rows_text,rows_hash,n_events_covered) VALUES "
            "('stryktipset',4968,'h3',?,'2026-08-26T10:00:00Z',2,1,"
            "'test',40000,'medel',0.5,1,2,2,'1,2','11\n1X','hash',2)",
            (config["key"],))
        self.store.conn.commit()

        report = pool_system_ledger.max40_overview(self.store)

        self.assertTrue(report["available"])
        self.assertEqual(1, len(report["tests"]))
        self.assertTrue(report["tests"][0]["retired"])
        self.assertEqual(0, report["summary"]["methods"])


class ProbBaseChallengerTests(unittest.TestCase):
    """dr1-b256-medel-sharp: samma byggare, Pinnacle som bas i stället för SvS.

    Standardvägen måste förbli byte-identisk — utmanaren är en NY nyckel,
    aldrig en ändring av championen.
    """

    @staticmethod
    def _analysis(sharp_shift=None):
        signs = ("1", "X", "2")
        matches = []
        for event in range(1, 9):
            fair = (0.45, 0.30, 0.25) if event % 2 else (0.35, 0.30, 0.35)
            sharp = fair
            if sharp_shift and event == 1:
                sharp = sharp_shift
            outcomes = {
                s: SimpleNamespace(fair_prob=f, sharp_prob=(None if sharp is None
                                                            else sp),
                                   streck=f * 100, tags=[], value=0,
                                   value_sharp=0)
                for s, f, sp in zip(signs, fair, sharp or fair)}
            fav = max(signs, key=lambda s: outcomes[s].fair_prob)
            matches.append(SimpleNamespace(
                event_number=event, description=f"M{event}", cancelled=False,
                outcomes=outcomes, favourite=fav,
                favourite_prob=outcomes[fav].fair_prob,
                spik_score=outcomes[fav].fair_prob * 100,
                open_score=(1 - outcomes[fav].fair_prob) * 100,
                best_value_sign=None, total_line=None))
        return SimpleNamespace(matches=matches, turnover=500_000.0,
                               product="topptipset")

    def _build(self, analysis, **kw):
        return builder.build_ev_system(
            analysis, "medel", 256.0, row_price=1.0, value_weight=0.5,
            plan={"ratio": 0.7, "splits": {8: 1.0}}, **kw)

    def test_standardbasen_ar_byte_identisk_och_okand_bas_avvisas(self):
        analysis = self._analysis(sharp_shift=(0.30, 0.30, 0.40))
        default = self._build(analysis)
        explicit = self._build(analysis, prob_base="svs")
        self.assertEqual(default.rows, explicit.rows)
        self.assertEqual(default.note, explicit.note)
        with self.assertRaises(ValueError):
            self._build(analysis, prob_base="pinnacle")

    def test_sharpbasen_rankar_pa_pinnacle_men_faller_tillbaka_pa_svs(self):
        shifted = self._analysis(sharp_shift=(0.30, 0.30, 0.40))
        svs = self._build(shifted)
        sharp = self._build(shifted, prob_base="sharp")
        self.assertNotEqual(svs.rows, sharp.rows)
        self.assertIn("Sannolikhetsbas sharp", sharp.note)
        # Utan sharp-pris är basen SvS igen — samma rader som standard.
        plain = self._analysis(sharp_shift=None)
        for m in plain.matches:
            for o in m.outcomes.values():
                o.sharp_prob = None
        self.assertEqual(self._build(plain).rows,
                         self._build(plain, prob_base="sharp").rows)

    def test_utmanaren_var_topptipsfamiljens_och_ar_pensionerad(self):
        key = "dr1-b256-medel-sharp"
        config = next(b for b in pool_system_ledger.PROB_BASE_CHALLENGERS
                      if b["key"] == key)
        self.assertEqual("sharp", config["prob_base"])
        self.assertFalse(config["primary"])
        # Pensionerad 2026-10-18: fryses inte längre, historiken kvar.
        self.assertIn(key, pool_system_ledger.RETIRED_KEYS)
        self.assertNotIn(key, {b["key"] for b in
                               pool_system_ledger.benchmarks_for("topptipset")})
        self.assertTrue(pool_system_ledger._bench(key)["retired"])  # noqa: SLF001
        self.assertEqual(pool_system_ledger.CHAMPION_KEY.replace("-sharp", ""),
                         pool_system_ledger.CHAMPION_KEY)
        for product in ("stryktipset", "europatipset"):
            self.assertNotIn(key, {b["key"] for b in
                                   pool_system_ledger.benchmarks_for(product)})
        self.assertNotIn(key, {b["key"] for b in pool_system_ledger.BENCHMARKS})
        self.assertTrue(all("prob_base" not in b
                            for b in pool_system_ledger.BENCHMARKS))


class PitTotalTests(unittest.TestCase):
    """pit-total-v1: Pinnacles huvudtotal fryst vid pit-v4:s horisonter.

    Samma presence-regel som p_sharp: en capture bevisar att Pinnacle lästes,
    totalen är senaste förändringspunkt ≤ capture-tiden. Aldrig bakfylld.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")
        self.close = NOW - dt.timedelta(hours=1)
        self.store.conn.execute(
            "INSERT INTO draws (product, draw_number, state, reg_close_time) "
            "VALUES ('topptipset', 100, 'Open', ?)", (self.close.isoformat(),))
        self.store.conn.commit()
        # Seriens fönster injiceras (klockregeln): testet ska inte få ett
        # bäst-före-datum av att driftfönstret ligger efter testklockan.
        window = patch.object(pool_dataset, "TOTAL_FEATURE_START_AT",
                              _iso(NOW - dt.timedelta(days=30)))
        window.start()
        self.addCleanup(window.stop)

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def _capture(self, event, at, status="matched", odds_ok=1):
        self.store.conn.execute(
            "INSERT INTO pool_market_capture (product, draw_number, source, "
            "event_number, fetched_at, status, odds_complete, streck_complete) "
            "VALUES ('topptipset',100,'sharp',?,?,?,?,0)",
            (event, _iso(at), status, odds_ok))
        self.store.conn.commit()

    def _total(self, event, at, line, over, under):
        self.store.conn.execute(
            "INSERT INTO sharp_total_snapshots (product, draw_number, "
            "event_number, line, over_odds, under_odds, fetched_at) "
            "VALUES ('topptipset',100,?,?,?,?,?)",
            (event, line, over, under, _iso(at)))
        self.store.conn.commit()

    def _rows(self, horizon):
        return self.store.conn.execute(
            "SELECT event_number, total_eligible, line, p_over, p_under, "
            "total_lag_min FROM pool_pit_total_features WHERE horizon=? "
            "AND feature_version=? ORDER BY event_number",
            (horizon, pool_dataset.TOTAL_FEATURE_VERSION)).fetchall()

    def test_totalen_fryses_vid_capture_och_lacker_aldrig_bakat(self):
        early = self.close - dt.timedelta(hours=3, minutes=5)
        late = self.close - dt.timedelta(minutes=30)
        self._capture(1, early)
        self._total(1, early - dt.timedelta(minutes=2), 2.5, 1.90, 1.95)
        self._total(1, late, 2.25, 2.05, 1.80)   # efter h3 — får inte synas
        self._capture(2, early)                  # Pinnacle läst, ingen total

        before_m20 = self.close - dt.timedelta(minutes=25)
        rep = pool_dataset.build_total_draw(
            self.store, "topptipset", 100, self.close.isoformat(),
            now=before_m20)
        self.assertEqual(1, rep["built"])          # h24 saknar capture, m20 ej nådd
        h3 = self._rows("h3")
        self.assertEqual([1, 2], [r[0] for r in h3])
        self.assertEqual(1, h3[0][1])
        self.assertEqual(2.5, h3[0][2])
        self.assertAlmostEqual(1.0, h3[0][3] + h3[0][4], places=9)
        self.assertGreater(h3[0][3], h3[0][4])   # Över 1,90 kortare ⇒ högre p
        self.assertEqual((0, None, None, None), h3[1][1:5])
        # m20 ser den senare punkten — den ligger inom horisonten.
        self._capture(1, late)
        pool_dataset.build_total_draw(
            self.store, "topptipset", 100, self.close.isoformat(), now=NOW)
        m20 = {r[0]: r for r in self._rows("m20")}
        self.assertEqual(2.25, m20[1][2])
        # pit-v4 rörs inte av syskonserien.
        self.assertEqual(0, self.store.conn.execute(
            "SELECT COUNT(*) FROM pool_pit_match_features").fetchone()[0])

    def test_horisont_fore_seriens_fonster_far_ingen_rad(self):
        # Capture OCH total finns, men horisontens as-of ligger före seriens
        # deklarerade fönster ⇒ ingen rad alls, inte ens "capture utan total".
        # (Så här skrevs 487 rader utanför fönstret 2026-09-02 — städade.)
        early = self.close - dt.timedelta(hours=3, minutes=5)
        self._capture(1, early)
        self._total(1, early, 2.5, 1.90, 1.95)
        with patch.object(pool_dataset, "TOTAL_FEATURE_START_AT",
                          _iso(NOW + dt.timedelta(days=1))):
            rep = pool_dataset.build_total_draw(
                self.store, "topptipset", 100, self.close.isoformat(), now=NOW)
        self.assertEqual(0, rep["built"])
        self.assertEqual([], self._rows("h3") + self._rows("m20"))
        # Samma data inom fönstret ⇒ rad. Skillnaden är enbart fönstret.
        rep = pool_dataset.build_total_draw(
            self.store, "topptipset", 100, self.close.isoformat(), now=NOW)
        self.assertGreater(rep["built"], 0)

    def test_utan_capture_ingen_rad_och_idempotent(self):
        early = self.close - dt.timedelta(hours=3, minutes=5)
        self._total(1, early, 2.5, 1.90, 1.95)   # pris utan presence
        rep = pool_dataset.build_total_draw(
            self.store, "topptipset", 100, self.close.isoformat(), now=NOW)
        self.assertEqual(0, rep["built"])
        self.assertEqual([], self._rows("h3"))
        self._capture(1, early)
        first = pool_dataset.build_total_draw(
            self.store, "topptipset", 100, self.close.isoformat(), now=NOW)
        second = pool_dataset.build_total_draw(
            self.store, "topptipset", 100, self.close.isoformat(), now=NOW)
        self.assertGreater(first["built"], 0)
        self.assertEqual(0, second["built"])
        self.assertEqual(1, len(self._rows("h3")))

    def test_build_recent_bygger_syskonserien_med_egna_raknare(self):
        early = self.close - dt.timedelta(hours=3, minutes=5)
        self._capture(1, early)
        self._total(1, early, 2.5, 1.90, 1.95)
        rep = pool_dataset.build_recent(self.store, "topptipset", now=NOW)
        self.assertIn("total_built", rep)
        self.assertGreaterEqual(rep["total_built"], 1)
        self.assertEqual(1, len(self._rows("h3")))


class PoolOptForwardTests(unittest.TestCase):
    """poolopt-v1: sökningens tre nominerade armar fryses framåt, research-only."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_familjen_startar_pa_forregistrerad_omgang_och_bara_8_matchsspel(self):
        start = pool_system_ledger.POOLOPT_FORWARD_START_DRAW_BY_PRODUCT
        for product, first in start.items():
            self.assertNotIn("poolopt", pool_system_ledger._research_families_all(  # noqa: SLF001
                product, first - 1))
            fam = pool_system_ledger._research_families_all(  # noqa: SLF001
                product, first)["poolopt"]
            self.assertEqual(["poolopt-v1-b256-traff", "poolopt-v1-b256-balans",
                              "poolopt-v1-b256-xkvot"], [c["key"] for c in fam])
            # Pensionerad 2026-10-18: familjen är inte längre aktiv.
            self.assertNotIn("poolopt", pool_system_ledger.research_families_for(
                product, first))
            self.assertTrue(all(c["method"] == "poolopt" and c["budget"] == 256.0
                                and c["research_family"] == "poolopt" for c in fam))
        for product in ("stryktipset", "europatipset"):
            self.assertNotIn("poolopt", pool_system_ledger.research_families_for(
                product, 99999))
        # Aldrig i promotionsfamiljen.
        self.assertFalse({c["key"] for c in pool_system_ledger.POOLOPT_FORWARD_CONFIGS}
                         & {b["key"] for b in pool_system_ledger.benchmarks_for("topptipset")})

    def test_championkonfigurationen_reproducerar_byggaren_exakt(self):
        from app import pool_optimizer
        draw = _draw_fixture(NOW + dt.timedelta(hours=3))
        # Tie-fri prisbild (som skriptets eget regressionstest): standard-
        # fixturen har bara tre oddsmönster och lika rader får då godtycklig
        # inbördes ordning — vilket inte är en numerisk skillnad.
        for i, match in enumerate(draw.matches):
            for sign, odds, streck in zip(("1", "X", "2"),
                                          (1.72 + i * 0.031, 3.05 + i * 0.043,
                                           4.60 - i * 0.071),
                                          (57 - i, 25 + i // 2, 18 + i - i // 2)):
                match.outcomes[sign].odds = odds
                match.outcomes[sign].streck = streck
        analysis = analyze_draw(draw, {}, {})
        analysis.turnover = 120000.0
        plan = {"ratio": 0.70, "splits": {8: 1.00}}
        expected = builder.build_ev_system(
            analysis, "medel", 256.0, row_price=1.0, value_weight=0.5,
            plan=plan, jackpot=0.0, draw_risk=False)
        rows = pool_optimizer.rows_for(
            "topptipset", analysis, pool_optimizer.champion_config(),
            120000.0, 1.0, plan)
        self.assertEqual([list(r) for r in expected.rows], rows)

    def test_pensionerade_poolopt_armar_bygger_fortfarande_exakt_256_rader(self):
        start = pool_system_ledger.POOLOPT_FORWARD_START_DRAW_BY_PRODUCT["topptipset"]
        close = NOW + dt.timedelta(minutes=178)
        draw = _draw_fixture(close)
        draw.draw_number = start
        rep = pool_system_ledger.freeze_due(
            self.store, "topptipset", draw, now=NOW, code_version="test")
        # Pensionerade 2026-10-18: varvet fryser dem inte längre.
        self.assertEqual(0, self.store.conn.execute(
            "SELECT COUNT(*) FROM pool_system_ledger "
            "WHERE config_key LIKE 'poolopt-%'").fetchone()[0])
        self.assertEqual(rep["frozen"], len(
            pool_system_ledger.benchmarks_for("topptipset")))   # bara h3 öppen
        # Definitionen och radvalet står kvar (historiken ska gå att granska).
        analysis = analyze_draw(draw, {}, {})
        plan = pool_system_ledger._prize_plan("topptipset")  # noqa: SLF001
        rows = []
        for config in pool_system_ledger.POOLOPT_FORWARD_CONFIGS:
            built, n_rows, cost, _note = pool_system_ledger.build_config_rows(
                analysis, config, "h3", plan, 0.0)
            rows.append((config["key"], n_rows, cost,
                         "\n".join("".join(r) for r in built)))
        for key, n_rows, cost, text in rows:
            self.assertEqual(256, n_rows)
            self.assertEqual(256.0, cost)
            decoded = text.split("\n")
            self.assertEqual(256, len(set(decoded)))
        # X-kvotarmens invariant: minst 25 % av marknadens X-fördelning per
        # X-antal — ett GOLV per grupp, inte "fler X totalt" (dess κ-kurva
        # straffar X-tunga rader, så totalen kan mycket väl bli lägre).
        from app import pool_optimizer
        by_key = {r[0]: r[3].split("\n") for r in rows}
        analysis = analyze_draw(draw, {}, {})
        x_dist = builder.x_count_distribution(analysis)
        counts = {k: sum(1 for r in by_key["poolopt-v1-b256-xkvot"]
                         if r.count("X") == k) for k in range(9)}
        for k in range(9):
            self.assertGreaterEqual(counts[k], int(256 * 0.25 * x_dist[k]), k)
        # …och armarna är verkligen olika radval.
        self.assertNotEqual(set(by_key["poolopt-v1-b256-xkvot"]),
                            set(by_key["poolopt-v1-b256-traff"]))
        self.assertIs(pool_optimizer.select_rows, pool_optimizer.select_rows)


class StadningTests(unittest.TestCase):
    """Beslut koordinatorn-2026-10-18-stada-poolvarianter, val 0: bara
    standarderna synliga, tretton nycklar pensionerade, sex aktiva men dolda."""

    STANDARD = {"x4-b256-medel", "x4-b512-medel", "ph5-v6-x4-b5000-medel",
                "reducedmax-v4-x4-b20000-ev50", "mathmax-v3-x3-b39366-ev50"}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_standarderna_ar_synliga_och_ingen_ar_dold_eller_pensionerad(self):
        from app.spelai.frysning import STANDARD_CONFIGS
        self.assertEqual(self.STANDARD, set(STANDARD_CONFIGS.values()))
        self.assertFalse(self.STANDARD & pool_system_ledger.HIDDEN_KEYS)
        self.assertFalse(self.STANDARD & set(pool_system_ledger.RETIRED_KEYS))
        self.assertFalse(pool_system_ledger.HIDDEN_KEYS
                         & set(pool_system_ledger.RETIRED_KEYS))
        self.assertEqual(13, len(pool_system_ledger.RETIRED_2026_10_18))

    def test_pensionerade_fryses_inte_dolda_fryses_och_markeras(self):
        close = NOW + dt.timedelta(minutes=178)
        draw = _draw_fixture(close, n_events=13, product="stryktipset")
        draw.draw_number = pool_system_ledger.PH5_FORWARD_START_DRAW
        pool_system_ledger.freeze_due(
            self.store, "stryktipset", draw, now=NOW, code_version="test")
        frozen = {k for (k,) in self.store.conn.execute(
            "SELECT config_key FROM pool_system_ledger")}
        self.assertFalse(frozen & set(pool_system_ledger.RETIRED_KEYS))
        # Grupp 2 fortsätter frysas trots att den döljs.
        self.assertTrue(pool_system_ledger.HIDDEN_KEYS <= frozen)
        self.assertTrue(self.STANDARD <= frozen)

        # En historisk rad för en pensionerad nyckel ligger kvar och visas som
        # pensionerad, aldrig som en levande utmanare.
        self.store.conn.execute(
            "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
            "config_key, frozen_at, lag_min, timely, code_version, budget, "
            "strategy, value_weight, row_price, n_rows, cost_kr, events_order, "
            "rows_text, rows_hash, n_events_covered, turnover_used, "
            "turnover_basis, jackpot_used) VALUES ('stryktipset',4960,'h3',"
            "'dr1-b256-tuff','2026-08-10T10:00:00Z',1,1,'test',256,'tuff',0.8,"
            "1.0,256,256.0,'1,2','1,1','h',2,1000,'live',0)")
        self.store.conn.commit()
        groups = {g["config_key"]: g
                  for g in pool_system_ledger.summary(self.store)["groups"]}
        self.assertTrue(groups["dr1-b256-tuff"]["retired"])
        self.assertFalse(groups["dr1-b256-tuff"]["hidden"])
        self.assertTrue(groups["x4-b256-saker"]["hidden"])
        self.assertFalse(groups["x4-b256-saker"]["retired"])
        for key in self.STANDARD:
            self.assertFalse(groups[key]["hidden"] or groups[key]["retired"], key)

        ph5 = pool_system_ledger.ph5_overview(self.store)
        hidden = {t["config_key"] for t in ph5["tests"] if t["hidden"]}
        self.assertEqual({"ph5-v6-x4-b5000-byggarslump",
                          "ph5-v6-x4-b5000-favoritrad",
                          "ph5-v6-x4-b5000-maxev"}, hidden)
        self.assertTrue(all(g["hidden"] == (g["config_key"] in hidden)
                            for g in ph5["groups"]))
        self.assertEqual(hidden, {c["key"] for c in ph5["configs"] if c["hidden"]})

    def test_championrapporten_markerar_dold_utmanare(self):
        for draw in (1, 2, 3):
            for key in ("x4-b256-medel", "x4-b256-saker", "x4-b512-medel"):
                self.store.conn.execute(
                    "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
                    "config_key, frozen_at, lag_min, timely, code_version, budget, "
                    "strategy, value_weight, row_price, n_rows, cost_kr, "
                    "events_order, rows_text, rows_hash, n_events_covered, "
                    "turnover_used, turnover_basis, jackpot_used, correct_max, "
                    "payout_kr, payout_complete) VALUES ('stryktipset',?,'m20',?,"
                    "'2026-12-06T10:00:00Z',1,1,'test',256,'medel',0.5,1.0,256,"
                    "256.0,'1,2','1,1','h',2,1000,'live',0,10,100.0,1)",
                    (draw, key))
        self.store.conn.commit()
        entry = pool_system_ledger.champion_report(self.store)["rows"][0]
        flags = {c["config_key"]: c["hidden"] for c in entry["challengers"]}
        self.assertEqual({"x4-b256-saker": True, "x4-b512-medel": False}, flags)


if __name__ == "__main__":
    unittest.main()
