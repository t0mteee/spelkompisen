"""Kambis event_markets (nattpasset 2026-11-30, WP-B B3/B4).

B3: handikapp grupperades på abs(line) och blandade "Hemma −0,5" med "Hemma
+0,5". B4: suspenderade erbjudanden/icke-OPEN utfall sparades som priser, och
`_side` lät hemmalagets prefix vinna över bortalagets exakta namn.
"""
import unittest
from unittest import mock

from app import kambi, oddset


class _Resp:
    def __init__(self, data):
        self._data = data
        self.headers = {}

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


def _ah(label, line, odds, status="OPEN"):
    return {"label": label, "line": line, "odds": odds, "status": status}


def _offer(label, outcomes, suspended=False):
    return {"criterion": {"label": label}, "suspended": suspended, "outcomes": outcomes}


def _markets(offers, home="AIK", away="Hammarby"):
    with mock.patch.object(kambi.httpx, "get", return_value=_Resp({"betOffers": offers})):
        return kambi.event_markets("1", home, away)


class SideTests(unittest.TestCase):
    def test_exakt_bortalag_vinner_over_hemmalagets_prefix(self):
        self.assertEqual("A", kambi._side("Inter Turku", "Inter", "Inter Turku"))
        self.assertEqual("H", kambi._side("Inter", "Inter", "Inter Turku"))

    def test_prefix_fungerar_och_tvetydighet_avvisas(self):
        self.assertEqual("H", kambi._side("Hammarby", "Hammarby IF", "AIK"))
        self.assertIsNone(kambi._side("Inter", "Inter Turku", "Inter Milan"))
        self.assertIsNone(kambi._side(None, "AIK", "Hammarby"))


class AsianHandicapTests(unittest.TestCase):
    def test_signerade_linor_blandas_inte(self):
        offers = [_offer("Asian handicap", [
            _ah("AIK", -500, 1900), _ah("Hammarby", 500, 1950),
            _ah("AIK", 500, 1400), _ah("Hammarby", -500, 2900)])]
        res = _markets(offers)
        self.assertEqual(-0.5, res["ah"]["line"])
        self.assertEqual((1.9, 1.95), (res["ah"]["H"], res["ah"]["A"]))

    def test_suspenderat_erbjudande_och_stangt_utfall_sparas_inte(self):
        offers = [_offer("Asian handicap", [_ah("AIK", -250, 1900),
                                            _ah("Hammarby", 250, 1950)], suspended=True)]
        self.assertNotIn("ah", _markets(offers))
        offers = [_offer("Asian handicap", [_ah("AIK", -250, 1900, status="SUSPENDED"),
                                            _ah("Hammarby", 250, 1950)])]
        self.assertNotIn("ah", _markets(offers))


class PinnacleAltPairsTests(unittest.TestCase):
    def test_spread_grupperas_pa_hemmalagets_signerade_lina(self):
        prices = [{"designation": "home", "points": -0.5, "price": -110},
                  {"designation": "away", "points": 0.5, "price": -105},
                  {"designation": "home", "points": 0.5, "price": -250},
                  {"designation": "away", "points": -0.5, "price": 200}]
        pairs = oddset._alt_pairs(prices, "home", "away")
        self.assertEqual([-0.5, 0.5], [p["line"] for p in pairs])
        self.assertEqual(1.91, pairs[0]["a"])
        self.assertEqual(1.4, pairs[1]["a"])

    def test_totaler_oforandrade(self):
        prices = [{"designation": "over", "points": 2.5, "price": 100},
                  {"designation": "under", "points": 2.5, "price": -120}]
        self.assertEqual([2.5], [p["line"] for p in oddset._alt_pairs(prices, "over", "under")])


if __name__ == "__main__":
    unittest.main()
