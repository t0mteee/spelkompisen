"""Pinnacle avstängd (nattpasset 2026-11-30, WP-A).

Pinnacle spärrar Sverige sedan 2026-11-05 09:30Z. `pinnacle.ENABLED` är
avstängd som standard: inga anrop, inga falska hälso-/frånvarorader, inga gula
varningar, och vaktens livstecken för Oddset mäts på aktiva källor.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

from app import oddset, pinnacle, pool_health, pool_input_health, sharp_service, vakt
from app.oddset_value import ANCHOR_BY_MARKET

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "kalltest_ip.py"
SPEC = importlib.util.spec_from_file_location("kalltest_ip_pin", SCRIPT)
kalltest = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(kalltest)


def _t(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00"))


class FlaggaTests(unittest.TestCase):
    def test_avstangd_som_standard(self):
        self.assertFalse(pinnacle.ENABLED)
        self.assertFalse(pinnacle.enabled())

    def test_aktiva_kallor_utan_pinnacle_och_ankaret_ar_aldrig_passivt(self):
        with mock.patch.object(pinnacle, "ENABLED", False):
            self.assertNotIn("pinnacle", oddset.active_sources())
        with mock.patch.object(pinnacle, "ENABLED", True):
            self.assertIn("pinnacle", oddset.active_sources())
        passive = oddset.passive_sources()
        for anchor in ANCHOR_BY_MARKET.values():
            self.assertNotIn(anchor, passive)
        self.assertNotIn("smarkets", passive)
        self.assertIn("bet365", passive)


class SharpServiceTests(unittest.TestCase):
    def test_inget_anrop_och_overhoppad_capture(self):
        draw = NS(matches=[NS(event_number=1)])
        with mock.patch.object(pinnacle, "ENABLED", False), \
                mock.patch.object(sharp_service, "Pinnacle") as client:
            result = sharp_service.collect_pinnacle("stryktipset", draw=draw)
        client.assert_not_called()
        self.assertEqual("pinnacle_disabled", result["skipped"])
        self.assertEqual({}, result["status"])

    def test_poolens_capture_bokfor_inte_overhoppad_som_frånvaro(self):
        from app import pool_dataset
        draw = NS(matches=[NS(event_number=1)])
        result = {"draw": draw, "hits": {}, "status": {}, "skipped": "pinnacle_disabled"}
        store = mock.Mock()
        self.assertEqual(0, pool_dataset.record_sharp_capture(
            store, "stryktipset", draw, result))
        store.conn.executemany.assert_not_called()


class KalltestTests(unittest.TestCase):
    def test_pinnacle_ar_ur_kallprovet_och_i_eget_veckoprov(self):
        self.assertNotIn("pinnacle", {name for name, *_ in kalltest.CHECKS})
        self.assertEqual(["pinnacle"], [n for n, *_ in kalltest.PINNACLE_VECKOPROV])
        self.assertNotEqual(kalltest.VECKOPROV_LOG, kalltest.PINNACLE_VECKOPROV_LOG)
        self.assertEqual(kalltest.PINNACLE_VECKOPROV_LOG, vakt.PINNACLE_VECKOPROV_LOG)

    def test_veckoprovet_skriver_egen_logg(self):
        checks = (("pinnacle", lambda: (False, "status 403"), ""),)
        with tempfile.TemporaryDirectory() as temp:
            log = Path(temp) / kalltest.PINNACLE_VECKOPROV_LOG
            now = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
            self.assertTrue(kalltest.run_veckoprov(log, True, checks, now))
            row = json.loads(log.read_text(encoding="utf-8"))
            self.assertEqual(("pinnacle", "source_error"), (row["source"], row["outcome"]))


class VaktTests(unittest.TestCase):
    NOW = _t("2026-12-01T00:00:00Z")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def ctx(self):
        return vakt.Ctx(now=self.NOW, data_dir=self.data,
                        db_path=self.data / "stryktips.db", repo=self.data,
                        status_dir=self.data / "vakt", prev={}, run=None, state={})

    def prov(self, at: str, ok: bool):
        row = {"schema_version": 2, "run_id": f"{at}-x", "at": at, "source": "pinnacle",
               "ok": ok, "transport_ok": ok, "outcome": "ok" if ok else "source_error",
               "infrastructure_error": None, "note": "200" if ok else "status 403"}
        with (self.data / vakt.PINNACLE_VECKOPROV_LOG).open("a") as handle:
            handle.write(json.dumps(row) + "\n")

    def test_ingen_kvittering_kvar_for_pinnacle(self):
        self.assertNotIn("pinnacle", {k.get("key") for k in vakt.KANDA_FEL})

    def test_veckoprovet_ar_tyst_tills_pinnacle_svarar(self):
        self.assertEqual([], vakt.check_pinnacle_veckoprov(self.ctx()))
        self.prov("2026-11-30T06:00:00Z", False)
        self.assertEqual([], vakt.check_pinnacle_veckoprov(self.ctx()))
        self.prov("2026-11-30T18:00:00Z", True)
        (finding,) = vakt.check_pinnacle_veckoprov(self.ctx())
        self.assertEqual(("warning", "pinnacle_svarar"), (finding["level"], finding["kind"]))

    def test_gammalt_veckoprov_ar_en_notering(self):
        self.prov("2026-11-20T06:00:00Z", False)
        (finding,) = vakt.check_pinnacle_veckoprov(self.ctx())
        self.assertEqual("info", finding["level"])

    def test_poolpinnacle_tyst_nar_avstangd(self):
        with mock.patch.object(pinnacle, "ENABLED", False):
            self.assertEqual([], vakt.check_poolpinnacle(self.ctx()))

    def test_kontrollen_ingar_i_vakten(self):
        self.assertIn(("pinnacle_veckoprov", "kallor", vakt.check_pinnacle_veckoprov),
                      vakt.CHECKS)


def _match(number=1, total=True):
    return NS(event_number=number, description=f"Lag {number} – Borta", prob_source="odds",
              outcomes={s: NS(odds=2.5, sharp_odds=None) for s in ("1", "X", "2")},
              total_line=2.5 if total else None,
              total_over_odds=1.9 if total else None, total_under_odds=1.9 if total else None)


class UnderlagTests(unittest.TestCase):
    def test_avstangd_pinnacle_ger_aldrig_gul_varning(self):
        analysis = NS(product="test", draw_number=1, fetched_at="2026-12-01T10:00:00Z",
                      matches=[_match(1), _match(2, total=False)], turnover=1, row_price=1)
        with mock.patch.object(pinnacle, "ENABLED", False):
            rep = pool_input_health.report(analysis)
        self.assertEqual("info", rep["level"])
        self.assertFalse(rep["pinnacle_enabled"])
        self.assertIn("Kambis Ö/U-reserv", rep["basis"])
        self.assertEqual(2, rep["missing_sharp"])
        self.assertEqual([["Ö/U"]], [issue["missing"] for issue in rep["issues"]])

    def test_komplett_svs_underlag_ar_ok(self):
        analysis = NS(product="test", draw_number=1, fetched_at="2026-12-01T10:00:00Z",
                      matches=[_match(1)], turnover=1, row_price=1)
        with mock.patch.object(pinnacle, "ENABLED", False):
            self.assertEqual("ok", pool_input_health.report(analysis)["level"])


class BackupLarmTests(unittest.TestCase):
    NOW = _t("2026-12-01T12:00:00Z")

    def kinds(self, last_push: str):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "status.json"
            path.write_text(json.dumps({"last_ok_at": "2026-12-01T03:15:00Z",
                                        "last_pushed_at": last_push}))
            issues = []
            pool_health._backup_issues(issues, path, self.NOW)
        return [(i["kind"], i["level"]) for i in issues]

    def test_opublicerad_over_48h_ar_fel(self):
        self.assertEqual([("backup_not_pushed", "warning")], self.kinds("2026-11-29T23:00:00Z"))
        self.assertEqual([("backup_not_pushed", "error")], self.kinds("2026-11-29T03:15:00Z"))


if __name__ == "__main__":
    unittest.main()
