"""anchor-v2 (förregistrerat, inte aktivt): regler och insamling av underlaget."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import anchor_v2, oddset, oddset_value
from app.storage import Storage


def _book(spread=0.01, qty=(100, 100), p=(0.50, 0.28, 0.22)):
    return {s: {"bid": v - spread / 2, "offer": v + spread / 2,
                "bid_qty": qty[0], "offer_qty": qty[1]} for s, v in zip("1X2", p)}


class ReglerTests(unittest.TestCase):
    def test_aktivt(self):
        self.assertEqual({"1x2": "smarkets", "ah": "sbobet", "ou": "smarkets"},
                         oddset_value.ANCHOR_BY_MARKET)
        self.assertEqual("anchor-v2", anchor_v2.VERSION)

    def test_microprice_drar_mot_tunna_sidan(self):
        self.assertAlmostEqual(0.5, anchor_v2.microprice(0.49, 0.51, 100, 100))
        # Mycket köp (bid-volym) → priset närmar sig offer.
        self.assertGreater(anchor_v2.microprice(0.49, 0.51, 900, 100), 0.5)
        self.assertAlmostEqual(0.5, anchor_v2.microprice(0.49, 0.51, None, 100))

    def test_spreadtak(self):
        self.assertIsNotNone(anchor_v2.smarkets_1x2(_book(spread=0.02)))
        self.assertIsNone(anchor_v2.smarkets_1x2(_book(spread=0.0201)))
        trasig = _book()
        trasig["X"]["offer"] = None
        self.assertIsNone(anchor_v2.smarkets_1x2(trasig))
        p = anchor_v2.smarkets_1x2(_book())
        self.assertAlmostEqual(1.0, sum(p.values()))

    def test_konsensus_och_avstaende(self):
        bra = {"1": 1 / 0.505, "X": 1 / 0.28, "2": 1 / 0.215}
        res = anchor_v2.anchor_1x2(_book(), bra)
        self.assertEqual("konsensus", res["basis"])
        oense = {"1": 1 / 0.55, "X": 1 / 0.25, "2": 1 / 0.20}
        res = anchor_v2.anchor_1x2(_book(), oense)
        self.assertEqual((None, "borserna_oense"), (res["probs"], res["reason"]))
        self.assertEqual("smarkets", anchor_v2.anchor_1x2(_book())["basis"])
        self.assertIsNone(anchor_v2.anchor_1x2(_book(spread=0.05))["probs"])

    def test_betinasia_utesluten(self):
        self.assertIn("betinasia", anchor_v2.EXCLUDED_BOOKS)

    def test_smarkets_depth(self):
        book = {"bids": [{"price": 4900, "quantity": 120}, {"price": 4800, "quantity": 5}],
                "offers": [{"price": 5100, "quantity": 30}]}
        self.assertEqual({"bid": 0.49, "offer": 0.51, "bid_qty": 120, "offer_qty": 30},
                         anchor_v2.smarkets_depth(book))
        self.assertIsNone(anchor_v2.smarkets_depth({}))


class InsamlingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Storage(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def rows(self):
        return [dict(r) for r in self.store.conn.execute(
            "SELECT * FROM oddset_anchor_v2_quote ORDER BY id")]

    def test_andringspunkter(self):
        depth = {"1": {"bid": 0.49, "offer": 0.51, "bid_qty": 100.2, "offer_qty": 50}}
        self.assertEqual(1, oddset._anchor_v2_smarkets(self.store, "m1", depth, "2026-12-01T10:00:00Z"))
        depth["1"]["bid_qty"] = 99.9     # rundas till samma värde → ingen ny rad
        self.assertEqual(0, oddset._anchor_v2_smarkets(self.store, "m1", depth, "2026-12-01T10:15:00Z"))
        (row,) = self.rows()
        self.assertEqual(("2026-12-01T10:00:00Z", "2026-12-01T10:15:00Z"),
                         (row["observed_at"], row["last_seen_at"]))
        depth["1"]["offer"] = 0.52
        self.assertEqual(1, oddset._anchor_v2_smarkets(self.store, "m1", depth, "2026-12-01T10:30:00Z"))
        self.assertEqual(2, len(self.rows()))

    def test_sbobet_alla_linor_med_maxinsats(self):
        ah = [{"line": -0.5, "H": 1.95, "A": 1.95, "max_bet": 5000},
              {"line": -0.75, "H": 2.2, "A": 1.7, "max_bet": 3000}]
        self.assertEqual(4, oddset._anchor_v2_sbobet(self.store, "m1", ah, "2026-12-01T10:00:00Z"))
        self.assertEqual({(-0.5, "H", 5000.0), (-0.75, "A", 3000.0), (-0.5, "A", 5000.0),
                          (-0.75, "H", 3000.0)},
                         {(r["line"], r["sign"], r["max_bet"]) for r in self.rows()})

    def test_fel_fäller_aldrig_insamlingen(self):
        report = {"errors": []}
        with mock.patch.object(self.store, "anchor_v2_save_quotes", side_effect=RuntimeError("x")):
            self.assertEqual(0, oddset._anchor_v2_smarkets(
                self.store, "m1", {"1": {"bid": 0.5}}, "t", report))
            self.assertEqual(0, oddset._anchor_v2_sbobet(
                self.store, "m1", [{"line": 0, "H": 2, "A": 2}], "t"))
        self.assertEqual(1, len(report["errors"]))


if __name__ == "__main__":
    unittest.main()
