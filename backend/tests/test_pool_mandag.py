"""Måndagsrundan: lovat mot utfall, omspel och regelstyrda slutsatser."""
import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path

from app import pool_mandag as mandag
from app.storage import Storage

NOW = dt.datetime(2027, 1, 4, 6, 0, tzinfo=dt.timezone.utc)
CLOSE = dt.datetime(2027, 1, 2, 15, 0, tzinfo=dt.timezone.utc)
iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")


class MandagTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "test.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def omgang(self, draw=5000, product="topptipset", n=8, amount=900.0, winners=100):
        c = self.store.conn
        c.execute("INSERT INTO pool_draw_settlement (product,draw_number,draw_state,"
                  "reg_close_time,net_sale,row_price,n_events,source_version,payload_hash,"
                  "fetched_at) VALUES (?,?,'Finalized',?,1000000,1,?,'t','h',?)",
                  (product, draw, iso(CLOSE), n, iso(CLOSE)))
        c.execute("INSERT INTO pool_payout_tier VALUES (?,?,'topp',?,?,?)",
                  (product, draw, n, winners, amount))
        for e in range(1, n + 1):
            c.execute("INSERT INTO pool_event_settlement (product,draw_number,event_number,"
                      "outcome,cancelled,streck_one,streck_x,streck_two) "
                      "VALUES (?,?,?,'1',0,60,25,15)", (product, draw, e))
            for sign, odds, streck in (("1", 1.8, 65), ("X", 3.6, 20), ("2", 4.6, 15)):
                for before in (300, 30):
                    c.execute("INSERT INTO snapshots (product,draw_number,event_number,sign,odds,"
                              "streck,fetched_at) VALUES (?,?,?,?,?,?,?)",
                              (product, draw, e, sign, odds, streck,
                               iso(CLOSE - dt.timedelta(minutes=before))))
        c.commit()

    def frysning(self, draw=5000, key="x5-b256", *, payout=900.0, best=8, p_full=0.3,
                 expected=230.0, timely=1, horizon="m20"):
        c = self.store.conn
        c.execute("INSERT INTO pool_system_ledger (product,draw_number,horizon,config_key,"
                  "frozen_at,lag_min,timely,code_version,budget,strategy,value_weight,n_rows,"
                  "cost_kr,events_order,rows_text,rows_hash,settled_at,correct_max,payout_kr,"
                  "payout_complete) VALUES ('topptipset',?,?,?,?,1,?,'t',256,'medel',0.75,256,"
                  "256,'1','1','h',?,?,?,1)",
                  (draw, horizon, key, iso(CLOSE - dt.timedelta(minutes=20)), timely, iso(CLOSE),
                   best, payout))
        model = {str(e): [[0.55, 0.26, 0.19], [65, 20, 15], [60.0, 25.0, 15.0]]
                 for e in range(1, 9)}
        c.execute("INSERT INTO pool_system_forecast VALUES ('topptipset',?,?,?,'pool-x5-v1',?,20,"
                  "?,500,?,256,?)", (draw, horizon, key, iso(CLOSE), p_full, expected,
                                     json.dumps(model)))
        c.commit()

    def test_lovat_mot_utfall_raknar_bara_tidsriktiga(self):
        for draw, best, payout, timely in ((5000, 8, 900.0, 1), (5001, 6, 0.0, 1), (5002, 8, 9e9, 0)):
            self.omgang(draw)
            self.frysning(draw, best=best, payout=payout, timely=timely)
        row, = mandag.systems(self.store)
        self.assertEqual((2, 1, 0.6), (row["rounds"], row["full"], row["full_expected"]))
        self.assertEqual((175.8, 89.8), (row["per_100"], row["promised_per_100"]))
        advice, = mandag.advice_outcome(self.store)
        self.assertEqual(("avsta", 2, 175.8), (advice["level"], advice["rounds"], advice["per_100"]))

    def test_modellens_delar_mats_mot_slutstreck_och_utfall(self):
        self.omgang()
        self.frysning()
        parts = mandag.model_parts(self.store)
        self.assertEqual((8, 0), (parts["x"]["matches"], parts["x"]["drawn"]))
        self.assertLess(parts["x"]["z"], 0)
        streck, = parts["streck"]
        self.assertGreater(streck["better_pct"], 95)     # prognosen träffade slutstrecket

    def test_omspelet_anvander_bara_det_som_syntes_20_minuter_fore(self):
        self.omgang()
        first = mandag.replay(self.store, NOW)
        self.assertEqual([0.25, 0.5, 0.75, 1.0], [r["k"] for r in first])
        self.assertTrue(all(r["rounds"] == 1 for r in first))
        for e in range(1, 9):          # sena odds får bara röra "värt", aldrig löftet
            self.store.conn.execute(
                "INSERT INTO snapshots (product,draw_number,event_number,sign,odds,streck,"
                "fetched_at) VALUES ('topptipset',5000,?,'1',1.2,90,?)",
                (e, iso(CLOSE - dt.timedelta(minutes=5))))
        second = mandag.replay(self.store, NOW)
        self.assertEqual([r["promised"] for r in first], [r["promised"] for r in second])
        self.assertNotEqual([r["worth"] for r in first], [r["worth"] for r in second])

    def test_justering_foreslas_bara_utanfor_slumpen(self):
        base = {"replay": [], "jackpot": [], "systems": {"all": []}}
        quiet = mandag.findings({**base, "model": {"x": {"matches": 400, "drawn": 110,
                                 "expected": 104.0, "z": 0.7}, "streck": []}})
        loud = mandag.findings({**base, "model": {"x": {"matches": 400, "drawn": 140,
                                "expected": 104.0, "z": 4.1}, "streck": []}})
        self.assertEqual([("ok", None)], [(f["status"], f["suggestion"]) for f in quiet])
        self.assertEqual("justera", loud[0]["status"])
        self.assertIn("för få kryss", loud[0]["suggestion"])

    def test_rapporten_sparas_utanfor_repot_och_lases_tillbaka(self):
        self.assertEqual({"available": False}, mandag.latest(self.store))
        self.omgang()
        self.frysning()
        path = mandag.save(self.store, mandag.build(self.store, NOW))
        self.assertEqual("2027-01-04.md", path.name)
        self.assertIn("# Måndagsrundan 2027-01-04", path.read_text(encoding="utf-8"))
        got = mandag.latest(self.store)
        self.assertTrue(got["available"])
        self.assertIsNone(got["analysis"])
        path.with_name("2027-01-04-analys.md").write_text("Allt bra.", encoding="utf-8")
        self.assertEqual("Allt bra.", mandag.latest(self.store)["analysis"])

    def test_omspel_med_egna_reglage_jamfors_med_dagens_lage(self):
        self.omgang()
        rows = mandag.replay(self.store, NOW, arms=[mandag.arm(0.75, 0.1, 0.0, 128)],
                             families=("8",))
        self.assertEqual([True, False], [r["standard"] for r in rows])
        self.assertEqual([128, 128], [r["rows"] for r in rows])
        self.assertEqual((0.75, 0.1, 0.0), tuple(rows[1][k] for k in ("k", "w", "kryss")))
        self.assertEqual([], mandag.replay(self.store, NOW, families=("13",)))


if __name__ == "__main__":
    unittest.main()
