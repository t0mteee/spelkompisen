import unittest
from unittest import mock

from app import smarkets


def _fake_get(path, params=None):
    """Minimal spegling av Smarkets v3-svar (verifierad struktur 2026-07-24)."""
    if path == "/events/":
        return {"events": [
            {"id": "1", "name": "Degerfors IF vs Djurgardens", "bettable": True,
             "full_slug": "/sport/football/sweden-allsvenskan/2026/07/25/x",
             "start_datetime": "2026-07-25T13:00:00Z"},
            {"id": "2", "name": "Annan vs Match", "bettable": True,
             "full_slug": "/sport/football/england-premier-league/2026/08/21/y",
             "start_datetime": "2026-08-21T19:00:00Z"},
            {"id": "3", "name": "Ospelbar vs Match", "bettable": False,
             "full_slug": "/sport/football/sweden-allsvenskan/2026/07/26/z",
             "start_datetime": "2026-07-26T13:00:00Z"},
        ]}
    if path.startswith("/events/") and path.endswith("/markets/"):
        return {"markets": [
            {"id": "m1", "event_id": "1", "name": "Full-time result",
             "state": "open"},
            {"id": "m9", "event_id": "1", "name": "Total goals", "state": "open"},
            {"id": "m8", "event_id": "1", "name": "Full-time result",
             "state": "suspended"},
        ]}
    if path.endswith("/contracts/"):
        return {"contracts": [
            {"id": "c1", "market_id": "m1", "slug": "home"},
            {"id": "c2", "market_id": "m1", "slug": "draw"},
            {"id": "c3", "market_id": "m1", "slug": "away"},
        ]}
    if path.endswith("/quotes/"):
        return {
            "c1": {"bids": [{"price": 2000}, {"price": 1900}],
                   "offers": [{"price": 2100}, {"price": 2200}]},
            "c2": {"bids": [{"price": 2400}], "offers": [{"price": 2600}]},
            "c3": {"bids": [{"price": 5400}], "offers": [{"price": 5600}]},
        }
    raise AssertionError(f"oväntad path: {path}")


# Ligafasens och landslagens full_slug är ordagranna ur Smarkets sidbläddrade
# upcoming-lista 2026-10-03. Kvalets rader har samma form; kvalsegmenten
# observerades 2026-07-28 men listar inga event förrän nästa kval.
SLUG_FIXTURES = {
    "cl": "/sport/football/uefa-champions-league/2026/10/14/19-00/"
          "shakhtar-donetsk-vs-aek-athens",
    "cl-kval": "/sport/football/uefa-champions-league-qualification/"
               "2026/07/29/18-00/a-vs-b",
    "el": "/sport/football/uefa-europa-league/2026/10/15/16-45/"
          "sc-uniao-torreense-vs-sunderland",
    "el-kval": "/sport/football/uefa-europa-league-qualification/"
               "2026/07/31/17-00/c-vs-d",
    "ecl": "/sport/football/uefa-europa-conference-league/2026/10/15/16-45/"
           "kaa-gent-vs-agf-aarhus",
    "ecl-kval": "/sport/football/uefa-europa-conference-league-qualification/"
                "2026/07/30/16-00/e-vs-f",
    "nl-a": "/sport/football/uefa-nations-league-a/2026/10/03/16-00/"
            "croatia-vs-england",
    "nl-b": "/sport/football/uefa-nations-league-b/2026/10/03/18-45/"
            "north-macedonia-vs-scotland",
    "nl-c": "/sport/football/uefa-nations-league-c/2026/10/03/13-00/"
            "finland-vs-albania",
    "nl-d": "/sport/football/uefa-nations-league-d/2026/10/04/16-00/"
            "malta-vs-andorra",
    "vanskap": "/sport/football/international-friendlies/2026/10/03/14-00/"
               "india-vs-brazil",
}


def _orderbok_for_alla(path, params=None):
    """Komplett 1X2-orderbok för varje id i ett batchat anrop."""
    ids = path.split("/")[2].split(",")
    if path.startswith("/events/") and path.endswith("/markets/"):
        return {"markets": [{"id": f"m-{i}", "event_id": i,
                             "name": "Full-time result", "state": "open"}
                            for i in ids]}
    if path.endswith("/contracts/"):
        return {"contracts": [{"id": f"{m}-{s}", "market_id": m, "slug": s}
                              for m in ids for s in ("home", "draw", "away")]}
    if path.endswith("/quotes/"):
        return {f"{m}-{s}": {"bids": [{"price": 3000}],
                             "offers": [{"price": 3400}]}
                for m in ids for s in ("home", "draw", "away")}
    raise AssertionError(f"oväntad path: {path}")


class SmarketsTests(unittest.TestCase):
    def setUp(self):
        self.client = smarkets.Smarkets()
        self.addCleanup(self.client.close)
        self.client._get = _fake_get   # noqa: SLF001

    def test_pris_till_decimalodds(self):
        # Smarkets-pris = sannolikhet × 100 ⇒ 2000 = 20 % = odds 5,00
        self.assertAlmostEqual(5.0, smarkets._decimal(2000))
        self.assertAlmostEqual(1.8182, smarkets._decimal(5500), places=3)
        self.assertIsNone(smarkets._decimal(0))
        self.assertIsNone(smarkets._decimal(None))

    def test_mid_ligger_mellan_back_och_lay(self):
        rows = self.client.league_events("allsvenskan", strict=True)
        self.assertEqual(1, len(rows))
        row = rows[0]
        for sign in ("1", "X", "2"):
            back, lay, mid = row["back"][sign], row["lay"][sign], row["odds"][sign]
            self.assertLessEqual(back, mid)   # back = lägsta offer ⇒ lägst odds
            self.assertGreaterEqual(lay, mid)
        # 2000/2100 ⇒ mid 2050 ⇒ 4,878
        self.assertAlmostEqual(4.878, row["odds"]["1"], places=2)

    def test_lagnamn_och_starttid_normaliseras(self):
        row = self.client.league_events("allsvenskan", strict=True)[0]
        self.assertEqual("Degerfors IF", row["home"])
        self.assertEqual("Djurgardens", row["away"])
        self.assertEqual("2026-07-25T13:00:00Z", row["start"])

    def test_ospelbara_event_och_stangda_marknader_hoppas(self):
        rows = self.client.league_events("allsvenskan", strict=True)
        # event 3 är bettable=False, marknad m8 är suspended, m9 är fel typ
        self.assertEqual(["1"], [r["id"] for r in rows])

    def test_okand_liga_ger_tom_lista(self):
        self.assertEqual([], self.client.league_events("bomben", strict=True))

    def test_alla_vara_ligor_ar_mappade(self):
        from app.oddset import LEAGUES
        for league in LEAGUES:
            self.assertIn(league["key"], smarkets.LEAGUE_SLUGS,
                          msg=f"{league['key']} saknar Smarkets-slug")

    def test_fel_ger_tom_lista_utan_strict(self):
        def boom(path, params=None):
            raise RuntimeError("nätverksfel")
        self.client._get = boom   # noqa: SLF001
        self.assertEqual([], self.client.league_events("allsvenskan"))
        with self.assertRaises(RuntimeError):
            self.client.league_events("allsvenskan", strict=True)

    def _ids_per_liga(self, leagues):
        events = [{"id": key, "name": "Hemma vs Borta", "bettable": True,
                   "full_slug": slug, "start_datetime": "2026-10-15T19:00:00Z"}
                  for key, slug in SLUG_FIXTURES.items()]
        self.client._get = _orderbok_for_alla   # noqa: SLF001
        return {league: {r["id"] for r in self.client.league_events(
                    league, strict=True, events=events)}
                for league in leagues}

    def test_cupernas_slugs_avlasta_2026_10_03(self):
        # Ligafas + kval per cup; "uefa-europa-league" får inte ta
        # Conference-raderna eller kvalets och tvärtom.
        self.assertEqual({
            "champions_league": {"cl", "cl-kval"},
            "europa_league": {"el", "el-kval"},
            "conference_league": {"ecl", "ecl-kval"},
        }, self._ids_per_liga(
            ("champions_league", "europa_league", "conference_league")))

    def test_landslagens_slugs_avlasta_2026_10_03(self):
        self.assertEqual({
            "nations_league": {"nl-a", "nl-b", "nl-c", "nl-d"},
            "landskamper": {"vanskap"},
        }, self._ids_per_liga(("nations_league", "landskamper")))

    def test_upcoming_foljer_sidorna_till_slutet(self):
        # Sedan 2026-09-19 ger Smarkets högst 50 event per svar och pekar
        # vidare med next_page; första sidan ensam är inte hela listan.
        fragor = []

        def sidor(path, params=None):
            fragor.append(dict(params))
            if "pagination_last_id" not in fragor[-1]:
                return {"events": [{"id": "1"}, {"id": "2"}],
                        "pagination": {"next_page": (
                            "?state=upcoming&type=football_match&limit=50"
                            "&sort=id&pagination_last_id=2")}}
            return {"events": [{"id": "3"}], "pagination": {"next_page": None}}

        self.client._get = sidor   # noqa: SLF001
        self.assertEqual(["1", "2", "3"],
                         [e["id"] for e in self.client.upcoming_events()])
        # nästa sida är Smarkets egen fråga, ordagrant
        self.assertEqual({"state": "upcoming", "type": "football_match",
                          "limit": "50", "sort": "id",
                          "pagination_last_id": "2"}, fragor[1])
        self.assertEqual(2, len(fragor))

    def test_ofullstandig_bladdring_ar_ett_fel_inte_en_kortare_lista(self):
        # En oläst sida får aldrig bli "matchen saknas hos Smarkets".
        def utan_slut(path, params=None):
            sista = int(dict(params).get("pagination_last_id", 0)) + 1
            return {"events": [{"id": str(sista)}],
                    "pagination": {"next_page": f"?pagination_last_id={sista}"}}

        self.client._get = utan_slut   # noqa: SLF001
        with mock.patch.object(smarkets, "MAX_PAGES", 3):
            with self.assertRaises(RuntimeError):
                self.client.upcoming_events()


def _fake_ou(path, params=None):
    """1X2 + fulltidens Ö/U 1.5/2.5/3.5 och en hörnmarknad (2026-11-06)."""
    if path.startswith("/events/") and path.endswith("/markets/") and path != "/events/":
        return {"markets": [
            {"id": "m1", "event_id": "1", "name": "Full-time result", "state": "open"},
            {"id": "o15", "event_id": "1", "name": "Over/under 1.5", "state": "open"},
            {"id": "o25", "event_id": "1", "name": "Over/under 2.5", "state": "open"},
            {"id": "o35", "event_id": "1", "name": "Over/under 3.5", "state": "open"},
            {"id": "k85", "event_id": "1", "name": "Over/under 8.5 corners", "state": "open"},
            {"id": "h15", "event_id": "1", "name": "First half over/under 1.5", "state": "open"},
        ]}
    if path.endswith("/contracts/"):
        ids = path.split("/")[2].split(",")
        if "m1" in ids:
            return _fake_get(path)
        return {"contracts": [{"id": f"{m}-{s}", "market_id": m, "slug": s}
                              for m in ids for s in ("over", "under")]}
    if path.endswith("/quotes/"):
        ids = path.split("/")[2].split(",")
        ettx2 = _fake_get(path) if "m1" in ids else {}
        book = {  # (bid, offer) i baspunkter sannolikhet
            "o15-over": (7400, 7600), "o15-under": (2400, 2600),
            "o25-over": (5000, 5200), "o25-under": (4800, 5000),   # balanserad
            "o35-over": (2000, 3000), "o35-under": (7000, 8000),   # för bred
            "k85-over": (5000, 5100), "k85-under": (4900, 5000),
            "h15-over": (5000, 5100), "h15-under": (4900, 5000),
        }
        return {**ettx2,
                **{c: {"bids": [{"price": b}], "offers": [{"price": o}]}
                   for c, (b, o) in book.items() if c.split("-")[0] in ids}}
    return _fake_get(path, params)


class SmarketsOuTests(unittest.TestCase):
    def setUp(self):
        self.client = smarkets.Smarkets()
        self.addCleanup(self.client.close)
        self.client._get = _fake_ou   # noqa: SLF001

    def test_mest_balanserade_fulltidslinan_med_smal_bok(self):
        row = self.client.league_events("allsvenskan", strict=True)[0]
        self.assertEqual(2.5, row["ou"]["line"])
        self.assertAlmostEqual(10000 / 5100, row["ou"]["O"], places=3)
        self.assertAlmostEqual(10000 / 4900, row["ou"]["U"], places=3)
        self.assertFalse(row["ou_error"])

    def test_bred_bok_ger_ingen_lina(self):
        with mock.patch.object(smarkets, "OU_MAX_SPREAD_BP", 100):
            row = self.client.league_events("allsvenskan", strict=True)[0]
        self.assertIsNone(row["ou"])
        self.assertFalse(row["ou_error"])

    def test_ou_fel_faller_inte_1x2(self):
        def boom(path, params=None):
            if path.endswith("/contracts/") and "m1" not in path:
                raise RuntimeError("nät")
            return _fake_ou(path, params)
        self.client._get = boom   # noqa: SLF001
        row = self.client.league_events("allsvenskan", strict=True)[0]
        self.assertEqual({"1", "X", "2"}, set(row["odds"]))
        self.assertIsNone(row["ou"])
        self.assertTrue(row["ou_error"])


class _Svar:
    def __init__(self, status, headers=None, data=None):
        self.status_code, self.headers, self._data = status, headers or {}, data or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")

    def json(self):
        return self._data


class _Kvotserver:
    """Smarkets kvot som den mättes 2026-12-22: `limit` anrop per minut."""

    def __init__(self, limit=20):
        self.limit, self.nu, self.start, self.antal = limit, 0.0, 0.0, 0
        self.sov, self.vagar = [], []

    def clock(self):
        return self.nu

    def sleep(self, seconds):
        self.sov.append(seconds)
        self.nu += seconds

    def get(self, url, params=None):
        path = url.removeprefix(smarkets.BASE)
        self.vagar.append(path)
        if self.nu - self.start >= 60:
            self.start, self.antal = self.nu, 0
        self.antal += 1
        kvot = {"x-ratelimit-limit": str(self.limit),
                "x-ratelimit-remaining": str(max(0, self.limit - self.antal)),
                "x-ratelimit-reset": str(int(60 - (self.nu - self.start)))}
        if self.antal > self.limit:
            return _Svar(429, kvot)
        return _Svar(200, kvot, {i: {} for i in path.split("/")[2].split(",")})

    def close(self):
        pass


class SmarketsKvotTests(unittest.TestCase):
    """429-felet 2026-12-22: sista ligorna i varvet nekades i varje varv."""

    def _klient(self, server):
        klient = smarkets.Smarkets(sleep=server.sleep, clock=server.clock)
        klient._client.close()   # noqa: SLF001
        klient._client = server   # noqa: SLF001
        return klient

    def test_slut_kvot_vantas_in_i_stallet_for_att_nekas(self):
        server = _Kvotserver(limit=3)
        klient = self._klient(server)
        for i in range(7):
            self.assertEqual({f"m{i}": {}}, klient._get(f"/markets/m{i}/quotes/"))   # noqa: SLF001
        self.assertEqual(7, len(server.vagar))   # inget anrop nekades eller upprepades
        self.assertEqual(2, len(server.sov))

    def test_nekat_anrop_forsoks_igen_en_gang(self):
        # En annan process kan ha tömt kvoten: då vet vi det först av 429-svaret.
        server = _Kvotserver(limit=2)
        server.antal = 2
        klient = self._klient(server)
        self.assertEqual({"m1": {}}, klient._get("/markets/m1/quotes/"))   # noqa: SLF001
        self.assertEqual([61.0], server.sov)

    def test_vantan_har_ett_tak_per_varv(self):
        server = _Kvotserver(limit=0)
        klient = self._klient(server)
        for _ in range(6):
            with self.assertRaises(RuntimeError):
                klient._get("/markets/m1/quotes/")   # noqa: SLF001
        self.assertLessEqual(sum(server.sov), smarkets.MAX_WAIT_S)
        self.assertEqual(klient.waited_s, sum(server.sov))

    def test_kvoten_raknas_per_anropstyp(self):
        server = _Kvotserver(limit=1)
        klient = self._klient(server)
        klient._get("/markets/m1/quotes/")   # noqa: SLF001
        self.assertEqual(0, klient._kvot["quotes"][0])   # noqa: SLF001
        klient._reservera("contracts", 1)   # noqa: SLF001
        self.assertEqual([], server.sov)

    def test_1x2_och_ou_delar_satser_och_vantar_bara_fore_den_forsta(self):
        server = _Kvotserver(limit=4)
        klient = self._klient(server)
        for i in range(3):
            klient._get(f"/markets/x{i}/quotes/")   # noqa: SLF001
        ettx2 = [f"m{i}" for i in range(20)]
        ou = [f"o{i}" for i in range(180)]
        bocker, ou_ok = klient._quotes(ettx2, ou)   # noqa: SLF001
        self.assertTrue(ou_ok)
        self.assertEqual(200, len(bocker))
        self.assertEqual(5, len(server.vagar))   # två satser à högst 150
        self.assertEqual(1, len(server.sov))
        self.assertTrue(server.vagar[3].startswith("/markets/m0,m1,"))

    def test_nekad_ou_sats_faller_inte_1x2(self):
        server = _Kvotserver()
        klient = self._klient(server)
        riktig = server.get

        def neka_andra(url, params=None):
            return riktig(url) if "/m0," in url else _Svar(429)
        server.get = neka_andra
        bocker, ou_ok = klient._quotes(   # noqa: SLF001
            [f"m{i}" for i in range(20)], [f"o{i}" for i in range(180)])
        self.assertFalse(ou_ok)
        self.assertIn("m0", bocker)
        self.assertEqual([], server.sov)   # väntar aldrig med ett läst 1X2-pris i handen

    def test_nekad_1x2_sats_ar_ett_fel(self):
        server = _Kvotserver()
        server.get = lambda url, params=None: _Svar(500)
        with self.assertRaises(RuntimeError):
            self._klient(server)._quotes(["m1"], ["o1"])   # noqa: SLF001


if __name__ == "__main__":
    unittest.main()
