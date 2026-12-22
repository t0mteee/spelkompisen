"""Driftvakten (app/vakt.py): varje kontroll med fixturer och injicerad klocka.

Inga riktiga launchctl-, git- eller ps-anrop: kommandokörningen är en fake.
Fallet som motiverade vakten — Sofascore 403 i varje källprov sedan
2026-09-25T10:43Z utan att något syntes — är låst ordagrant i KallorTests.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path
from unittest import mock

from app import pool_health, vakt
from app.storage import Storage

UTC = dt.timezone.utc
LAUNCHCTL = "/bin/launchctl"
Usage = namedtuple("Usage", "total used free")
GB = 1024 ** 3


def t(text: str) -> dt.datetime:
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def kalltest_row(run_id: str, at: str, source: str, ok: bool, note: str,
                 infra: str | None = None) -> dict:
    return {"schema_version": 2, "run_id": run_id, "at": at, "source": source,
            "ok": ok, "transport_ok": ok, "coverage_ok": None,
            "outcome": "infrastructure_error" if infra else ("ok" if ok else "source_error"),
            "infrastructure_error": infra, "ms": 40, "note": note}


SOFA_MODEL_403 = ("0/8 modell-endpoints OK · säsonger status 403; avslutade matcher "
                  "status 403")


def sofascore_runs() -> list[dict]:
    """Källprovets riktiga rader runt 2026-09-25: grönt 04:43, 403 från 10:43."""
    rows = []
    for run_at, sofa_ok in (("2026-09-24T22:43:03Z", True), ("2026-09-25T04:43:15Z", True),
                            ("2026-09-25T10:43:17Z", False), ("2026-09-25T16:43:19Z", False),
                            ("2026-09-25T22:43:21Z", False)):
        run_id = f"{run_at}-abcd1234"
        row_at = run_at[:-3] + f"{int(run_at[-3:-1]) + 1:02d}Z"
        rows.append(kalltest_row(run_id, run_at, "svenskaspel", True, "'draws' ok (1)"))
        rows.append(kalltest_row(run_id, run_at, "pinnacle", True, "lista, 4867 objekt"))
        rows.append(kalltest_row(run_id, row_at, "sofa_model", sofa_ok,
                                 "8/8 modell-endpoints OK" if sofa_ok else SOFA_MODEL_403))
        rows.append(kalltest_row(run_id, row_at, "sofa_live", sofa_ok,
                                 "'events' ok (3)" if sofa_ok else "status 403"))
    return rows


class FakeRunner:
    """Svarar på launchctl/ps/git utan att köra något."""

    def __init__(self, *, launchctl_list: str = "", disabled: str = "",
                 git: dict | None = None, ps: str | None = None,
                 kontroll: tuple[int, str, str] = (0, "== kontroll ==\nALLT GRÖNT\n", "")):
        self.launchctl_list = launchctl_list
        self.disabled = disabled
        self.git = git or {}
        self.ps = ps
        self.kontroll = kontroll
        self.calls: list[list[str]] = []

    def __call__(self, args, *, timeout=30, cwd=None, env=None):
        args = [str(a) for a in args]
        self.calls.append(args)
        if args[0] == LAUNCHCTL:
            if args[1] == "list":
                return 0, self.launchctl_list, ""
            if args[1] == "print-disabled":
                return 0, f"disabled services = {{\n{self.disabled}}}", ""
            return 0, "", ""
        if args[0] == "ps":
            return (0, self.ps, "") if self.ps is not None else (1, "", "no such process")
        if args[0] == "git":
            sub = tuple(args[4:])
            for prefix, response in self.git.items():
                if sub[:len(prefix)] == prefix:
                    return response
            return 0, "", ""
        if args[0] == "/bin/bash" and args[1].endswith("kontroll.sh"):
            return self.kontroll
        return 127, "", "okänt kommando i testet"

    def git_calls(self, *prefix: str) -> list[list[str]]:
        return [call for call in self.calls
                if call[0] == "git" and tuple(call[4:4 + len(prefix)]) == prefix]


def launchctl_rows(**rows: tuple[str, str]) -> str:
    """launchctl list: PID \\t senaste exit \\t label."""
    lines = ["PID\tStatus\tLabel"]
    for key, (pid, status) in rows.items():
        # spel-ai-kompisens jobb har eget prefix (docs/spelai-facit.md);
        # spelai_api/spelai_app/spelai_roller = tjänsterna spelai-api/-app/-roller
        label = {"spelai": "com.saman.spelai.schema",
                 "spelai_roller": "com.saman.spelai.roller",
                 "spelai_genomfor": "com.saman.spelai.genomfor",
                 "spelai_chatt": "com.saman.spelai.chatt",
                 "spelai_api": "com.saman.spelai.backend",
                 "spelai_app": "com.saman.spelai.frontend"}.get(
                     key, f"com.saman.spelkompisen.{key}")
        lines.append(f"{pid}\t{status}\t{label}")
    return "\n".join(lines) + "\n"


HEALTHY = dict(backend=("123", "-15"), frontend=("124", "0"), snapshot=("-", "0"),
               pool=("-", "0"), backup=("-", "0"), kalltest=("-", "0"), vakt=("125", "0"),
               mandag=("-", "0"),
               spelai=("-", "0"), spelai_roller=("-", "0"), spelai_genomfor=("-", "0"),
               spelai_chatt=("128", "0"), spelai_api=("126", "0"),
               spelai_app=("127", "0"))


class Base(unittest.TestCase):
    NOW = t("2026-09-26T00:00:00Z")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "data"
        self.data.mkdir()
        self.status_dir = self.data / "vakt"
        self.repo = self.root / "repo"
        self.repo.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def ctx(self, now=None, runner=None, prev=None, **kwargs) -> vakt.Ctx:
        prev = prev or {}
        return vakt.Ctx(now=now or self.NOW, data_dir=self.data,
                        db_path=self.data / "stryktips.db", repo=self.repo,
                        status_dir=self.status_dir, prev=prev,
                        run=runner or FakeRunner(), state=json.loads(json.dumps(
                            prev.get("state") or {})), **kwargs)

    def run_vakt(self, checks, now=None, runner=None, **kwargs) -> dict:
        status = vakt.run(now=now or self.NOW, data_dir=self.data, repo=self.repo,
                          status_dir=self.status_dir, runner=runner or FakeRunner(),
                          checks=checks, **kwargs)
        vakt.write_status(status, self.status_dir)
        return status

    @staticmethod
    def by_kind(findings: list[dict], kind: str) -> list[dict]:
        return [f for f in findings if f["kind"] == kind]


class KallorTests(Base):
    def write(self, rows):
        with (self.data / vakt.KALLTEST_LOG).open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            handle.write("{trasig rad\n")  # en avbruten skrivning får inte fälla kontrollen

    def test_sofascore_403_sedan_2026_09_25_ger_kalla_nere_per_kalla(self):
        self.write(sofascore_runs())
        findings = vakt.check_kallor(self.ctx())
        down = {f["key"]: f for f in self.by_kind(findings, "kalla_nere")}
        self.assertEqual({"sofa_model", "sofa_live"}, set(down))
        for finding in down.values():
            self.assertEqual("error", finding["level"])
            self.assertEqual("kallor", finding["area"])
            self.assertEqual("2026-09-25T10:43:18Z", finding["since"])
            self.assertEqual(3, finding["runs"])
        self.assertIn("status 403", down["sofa_live"]["message"])
        self.assertIn("säsonger status 403", down["sofa_model"]["message"])
        self.assertEqual([], self.by_kind(findings, "kalltest_stale"))

    def test_ett_enstaka_fel_ar_inget_larm(self):
        rows = [r for r in sofascore_runs() if not r["run_id"].startswith(
            ("2026-09-25T16", "2026-09-25T22"))]
        self.write(rows)
        self.assertEqual([], self.by_kind(vakt.check_kallor(self.ctx()), "kalla_nere"))

    def test_eget_natfel_ar_natverk_nere_och_bryter_inte_kallserien(self):
        rows = sofascore_runs()
        for run_at in ("2026-09-26T04:43:00Z", "2026-09-26T10:43:00Z"):
            run_id = f"{run_at}-dns00000"
            for source in ("svenskaspel", "pinnacle", "sofa_model", "sofa_live"):
                rows.append(kalltest_row(
                    run_id, run_at, source, False,
                    "ConnectError: [Errno 8] nodename nor servname provided, or not known",
                    infra="dns"))
        self.write(rows)
        findings = vakt.check_kallor(self.ctx(now=t("2026-09-26T11:00:00Z")))
        network = self.by_kind(findings, "natverk_nere")
        self.assertEqual(1, len(network))
        self.assertEqual("error", network[0]["level"])  # två körningar i rad
        self.assertEqual("2026-09-26T04:43:00Z", network[0]["since"])
        # DNS-raderna är ingen observation av källan: Sofascores serie står kvar
        # och svenskaspel/pinnacle blir inte "nere" av vårt eget nät.
        self.assertEqual({"sofa_model", "sofa_live"},
                         {f["key"] for f in self.by_kind(findings, "kalla_nere")})

    def test_kalla_som_inte_langre_provas_larmar_inte(self):
        rows = [r for r in sofascore_runs() if not (
            r["source"] == "sofa_live" and r["run_id"].startswith("2026-09-25T22"))]
        self.write(rows)
        down = {f["key"] for f in self.by_kind(vakt.check_kallor(self.ctx()), "kalla_nere")}
        self.assertEqual({"sofa_model"}, down)

    def test_gammal_eller_saknad_logg_ar_kalltest_stale(self):
        self.assertEqual(["kalltest_stale"],
                         [f["kind"] for f in vakt.check_kallor(self.ctx())])
        self.write(sofascore_runs())
        late = vakt.check_kallor(self.ctx(now=t("2026-09-26T11:00:00Z")))
        self.assertEqual(1, len(self.by_kind(late, "kalltest_stale")))
        self.assertIn("gräns 12 h", self.by_kind(late, "kalltest_stale")[0]["message"])


class SinceAndCrashTests(Base):
    def test_since_bars_over_och_last_seen_flyttas(self):
        low = lambda _path: Usage(100 * GB, 92 * GB, 8 * GB)  # noqa: E731
        first = self.run_vakt((("server", "server", vakt.check_server),), disk_usage=low)
        later = self.run_vakt((("server", "server", vakt.check_server),),
                              now=self.NOW + dt.timedelta(minutes=30), disk_usage=low)
        f1, f2 = first["findings"][0], later["findings"][0]
        self.assertEqual(("disk_lag", "warning"), (f2["kind"], f2["level"]))
        self.assertEqual(f1["since"], f2["since"])
        self.assertEqual("2026-09-26T00:30:00Z", f2["last_seen"])
        tiny = self.run_vakt((("server", "server", vakt.check_server),),
                             disk_usage=lambda _p: Usage(100 * GB, 98 * GB, 2 * GB))
        self.assertEqual("error", tiny["findings"][0]["level"])
        healthy = self.run_vakt((("server", "server", vakt.check_server),),
                                disk_usage=lambda _p: Usage(100 * GB, 10 * GB, 90 * GB))
        self.assertEqual([], healthy["findings"])

    def test_kraschad_kontroll_faller_inte_de_andra_och_behaller_senaste_fynd(self):
        low = lambda _path: Usage(100 * GB, 92 * GB, 8 * GB)  # noqa: E731
        self.run_vakt((("server", "server", vakt.check_server),), disk_usage=low)

        def boom(_ctx):
            raise KeyError("trasig")

        calls = []

        def other(ctx):
            calls.append(ctx.now)
            return [vakt._finding("warning", "drift", "opushade_commits", "origin", "x")]

        status = self.run_vakt((("server", "server", boom), ("drift", "drift", other)),
                               now=self.NOW + dt.timedelta(minutes=30))
        self.assertEqual(1, len(calls))
        failed = self.by_kind(status["findings"], "vakt_check_failed")
        self.assertEqual(["server"], [f["key"] for f in failed])
        self.assertIn("KeyError", failed[0]["message"])
        self.assertFalse(status["checks"]["server"]["ok"])
        self.assertTrue(status["checks"]["drift"]["ok"])
        carried = self.by_kind(status["findings"], "disk_lag")
        self.assertEqual(1, len(carried))
        self.assertTrue(carried[0]["carried"])
        self.assertEqual(1, len(self.by_kind(status["findings"], "opushade_commits")))
        log = (self.status_dir / vakt.LOG_FILE).read_text().splitlines()
        self.assertEqual(2, len(log))  # EN rad per körning
        self.assertEqual(["server"], json.loads(log[-1])["failed_checks"])


class BackendLogTests(Base):
    CHECKS = (("backend", "backend", vakt.check_backend),)

    def access(self, path: str, status: int) -> str:
        reason = "Internal Server Error" if status >= 500 else "OK"
        return f'INFO:     127.0.0.1:5{status} - "GET {path} HTTP/1.1" {status} {reason}\n'

    def append(self, name: str, text: str):
        with (self.data / name).open("a", encoding="utf-8") as handle:
            handle.write(text)

    def test_offset_laser_bara_nytt_over_tva_korningar_och_rotation(self):
        self.append(vakt.BACKEND_OUT_LOG, self.access("/api/draws?product=x&_t=1", 500) * 2
                    + self.access("/api/health", 200) * 3)
        first = self.run_vakt(self.CHECKS)
        self.assertEqual([], first["findings"])  # 2 < 5 totalt, 2 < 3 per endpoint
        size = (self.data / vakt.BACKEND_OUT_LOG).stat().st_size
        self.assertEqual(size, first["state"]["backend_log"]["out"]["offset"])

        self.append(vakt.BACKEND_OUT_LOG,
                    self.access("/api/draws?product=y&_t=2", 500) * 3
                    + self.access("/api/payouts?draw=1", 502))
        second = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(minutes=30))
        found = self.by_kind(second["findings"], "backend_5xx")
        self.assertEqual(1, len(found))
        # Bara de NYA raderna: 4, inte 6 — och querysträngen är borta.
        self.assertEqual(4, found[0]["n"])
        self.assertEqual({"GET /api/draws": 3, "GET /api/payouts": 1}, found[0]["endpoints"])
        self.assertIn("sedan förra kontrollen", found[0]["message"])
        self.assertEqual("2026-09-26T00:30:00Z", found[0]["since"])

        third = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(hours=1))
        held = self.by_kind(third["findings"], "backend_5xx")
        self.assertTrue(held[0]["held"])
        self.assertEqual("2026-09-26T00:30:00Z", held[0]["since"])
        gone = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(hours=26))
        self.assertEqual([], self.by_kind(gone["findings"], "backend_5xx"))

        # Roterad (krympt) fil läses från början.
        (self.data / vakt.BACKEND_OUT_LOG).write_text(
            self.access("/api/system", 500) * 5, encoding="utf-8")
        rotated = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(hours=27))
        found = self.by_kind(rotated["findings"], "backend_5xx")
        self.assertEqual(5, found[0]["n"])
        self.assertIn("roterades", found[0]["message"])

    def test_forsta_lasningen_tar_bara_slutet_och_halls_inte_kvar(self):
        self.append(vakt.BACKEND_OUT_LOG, self.access("/api/gammal", 500) * 50
                    + self.access("/api/ny", 500) * 6)
        # 6 nya rader à 76 byte + 14 byte av en gammal rad som ska kapas bort.
        with mock.patch.object(vakt, "FIRST_READ_MAX_BYTES", 6 * 76 + 14):
            status = self.run_vakt(self.CHECKS)
        found = self.by_kind(status["findings"], "backend_5xx")[0]
        self.assertNotIn("GET /api/gammal", found["endpoints"])
        self.assertEqual({"GET /api/ny": 6}, found["endpoints"])
        self.assertIn("första läsning", found["message"])
        self.assertNotIn("hold_h", found)
        later = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(minutes=30))
        self.assertEqual([], later["findings"])

    def test_traceback_kedja_raknas_en_gang_och_natfel_blir_natverk_nere(self):
        chain = (
            "INFO:     Started server process [1]\n"
            "Traceback (most recent call last):\n"
            '  File "x.py", line 1, in f\n'
            "    raise X\n"
            "httpcore.ConnectError: [Errno 8] nodename nor servname provided, or not known\n"
            "\n"
            "The above exception was the direct cause of the following exception:\n"
            "\n"
            "Traceback (most recent call last):\n"
            '  File "y.py", line 2, in g\n'
            "    ~~~~^^\n"
            "httpx.ConnectError: [Errno 8] nodename nor servname provided, or not known\n")
        bug = ("ERROR:    Exception in ASGI application\n"
               "Traceback (most recent call last):\n"
               '  File "app/main.py", line 9, in h\n'
               "NameError: name 'pool_system_ledger' is not defined\n")
        self.append(vakt.BACKEND_ERR_LOG, chain)
        first = self.run_vakt(self.CHECKS)
        network = self.by_kind(first["findings"], "natverk_nere")
        self.assertEqual(1, network[0]["n"])  # kedjan är EN händelse
        self.assertEqual([], self.by_kind(first["findings"], "backend_traceback"))
        self.append(vakt.BACKEND_ERR_LOG, bug)
        second = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(minutes=30))
        tracebacks = self.by_kind(second["findings"], "backend_traceback")
        self.assertEqual(1, tracebacks[0]["n"])
        self.assertIn("NameError", tracebacks[0]["message"])
        self.assertEqual(24, tracebacks[0]["hold_h"])


    def test_halvskrivet_undantag_raknas_nar_det_ar_klart(self):
        self.append(vakt.BACKEND_ERR_LOG, "INFO:     Application startup complete.\n")
        self.run_vakt(self.CHECKS)
        self.append(vakt.BACKEND_ERR_LOG, "Traceback (most recent call last):\n"
                                          '  File "app/main.py", line 9, in h\n')
        half = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(minutes=30))
        self.assertEqual([], half["findings"])
        self.append(vakt.BACKEND_ERR_LOG, "KeyError: 'draw'\n")
        done = self.run_vakt(self.CHECKS, now=self.NOW + dt.timedelta(hours=1))
        found = self.by_kind(done["findings"], "backend_traceback")
        self.assertEqual((1, "KeyError: 'draw'"), (found[0]["n"], found[0]["last"]))
        size = (self.data / vakt.BACKEND_ERR_LOG).stat().st_size
        self.assertEqual(size, done["state"]["backend_log"]["err"]["offset"])


class JobbTests(Base):
    def test_ej_laddat_nere_och_exit(self):
        rows = dict(HEALTHY, backend=("-", "-15"), kalltest=("-", "1"))
        rows.pop("vakt")
        runner = FakeRunner(launchctl_list=launchctl_rows(**rows),
                            disabled='\t"com.saman.spelkompisen.backup" => enabled\n')
        findings = {f["kind"] + ":" + f["key"]: f for f in vakt.check_jobb(self.ctx(runner=runner))}
        self.assertEqual({"jobb_nere:backend", "jobb_exit:kalltest", "jobb_ej_laddat:vakt"},
                         set(findings))
        self.assertEqual("error", findings["jobb_nere:backend"]["level"])
        self.assertEqual("error", findings["jobb_ej_laddat:vakt"]["level"])
        self.assertEqual("warning", findings["jobb_exit:kalltest"]["level"])
        self.assertIn("källa nere", findings["jobb_exit:kalltest"]["message"])

    def test_avstangd_tjanst_ar_varning_och_friskt_lage_ar_tyst(self):
        rows = dict(HEALTHY)
        rows.pop("backup")
        runner = FakeRunner(launchctl_list=launchctl_rows(**rows),
                            disabled='\t"com.saman.spelkompisen.backup" => disabled\n')
        findings = vakt.check_jobb(self.ctx(runner=runner))
        self.assertEqual([("jobb_ej_laddat", "backup", "warning")],
                         [(f["kind"], f["key"], f["level"]) for f in findings])
        runner = FakeRunner(launchctl_list=launchctl_rows(**HEALTHY))
        self.assertEqual([], vakt.check_jobb(self.ctx(runner=runner)))


class InsamlingTests(Base):
    def db(self, capture_at: str, health_at: str, close: str = "2026-09-27T12:00:00Z"):
        store = Storage(self.data / "stryktips.db")
        try:
            store.conn.execute("INSERT OR REPLACE INTO draws VALUES ('stryktipset', 1, 'Open', ?)",
                               (close,))
            store.conn.execute(
                "INSERT INTO pool_market_capture VALUES ('stryktipset', 1, 'sharp', 1, ?, "
                "'matched', 1, 0)", (capture_at,))
            for scope, at in (("1x2", health_at), ("live", "2026-09-25T23:59:00Z")):
                store.conn.execute(
                    "INSERT OR IGNORE INTO oddset_source_health_log "
                    "VALUES ('svenskaspel', 'x', ?, ?, 1, 3, NULL)",
                    (scope, at))
                # Pinnacle är avstängd (2026-11-30): en färsk Pinnacle-rad får
                # inte längre bevisa att Oddset-varvet lever.
                store.conn.execute(
                    "INSERT OR IGNORE INTO oddset_source_health_log "
                    "VALUES ('pinnacle', 'x', 'markets', '2026-09-25T23:59:00Z', 1, 3, NULL)")
            store.conn.commit()
        finally:
            store.close()

    def test_append_only_tabeller_bevisar_liv(self):
        # +02:00 och mikrosekunder: tider jämförs som tider, aldrig som text.
        self.db("2026-09-26T01:30:00.123456+02:00", "2026-09-25T23:40:00Z")
        self.assertEqual([], vakt.check_insamling(self.ctx()))
        self.db("2026-09-25T21:00:00Z", "2026-09-25T22:00:00Z")  # äldre rader till
        self.assertEqual([], vakt.check_insamling(self.ctx()))

    def test_tyst_insamling_ger_insamling_star_still(self):
        self.db("2026-09-25T22:00:00Z", "2026-09-25T22:10:00Z")
        findings = vakt.check_insamling(self.ctx())
        self.assertEqual({"pool", "oddset"}, {f["key"] for f in findings})
        self.assertTrue(all(f["level"] == "error" for f in findings))
        self.assertIn("120 min", next(f for f in findings if f["key"] == "pool")["message"])

    def test_atg_varnar_forst_efter_13_h_och_bara_med_tabellen(self):
        from app import atg
        self.db("2026-09-25T23:30:00Z", "2026-09-25T23:40:00Z")
        self.assertEqual([], vakt.check_insamling(self.ctx()))   # tabellen saknas
        store = Storage(self.data / "stryktips.db")
        try:
            atg.apply_schema(store.conn)
            self.assertEqual(["atg"], [f["key"] for f in vakt.check_insamling(self.ctx())])
            for at, ok in (("2026-09-25T12:00:00Z", 1), ("2026-09-25T23:00:00Z", 0)):
                store.conn.execute("INSERT INTO atg_offering_capture (fetched_at, ok) "
                                   "VALUES (?, ?)", (at, ok))
            store.conn.commit()
        finally:
            store.close()
        self.assertEqual([], vakt.check_insamling(self.ctx()))   # 12 h sedan lyckad
        findings = vakt.check_insamling(self.ctx(now=t("2026-09-26T01:30:00Z")))
        self.assertEqual([("atg", "warning")], [(f["key"], f["level"]) for f in findings
                                                 if f["key"] == "atg"])

    def test_utan_oppen_omgang_larmar_inte_poolen(self):
        self.db("2026-09-25T22:00:00Z", "2026-09-25T23:50:00Z", close="2026-09-25T12:00:00Z")
        self.assertEqual([], vakt.check_insamling(self.ctx()))

    def test_databasen_oppnas_skrivskyddad(self):
        self.db("2026-09-25T23:30:00Z", "2026-09-25T23:40:00Z")
        store = Storage(self.data / "stryktips.db", read_only=True)
        try:
            self.assertEqual(1, store.conn.execute("SELECT COUNT(*) FROM draws").fetchone()[0])
            with self.assertRaises(sqlite3.OperationalError):
                store.conn.execute("DELETE FROM draws")
        finally:
            store.close()
        with self.assertRaises(sqlite3.OperationalError):
            Storage(self.root / "finns-inte" / "x.db", read_only=True)
        self.assertFalse((self.root / "finns-inte").exists())


class IdentitetTests(Base):
    """H. Oddsets matchidentitet: en match i två rader (2026-10-04)."""

    def rows(self, *matches: tuple) -> None:
        store = Storage(self.data / "stryktips.db")
        try:
            for mid, league, home, away, start in matches:
                source = {"pinnacle_id": mid[4:]} if mid.startswith("pin:") \
                    else {"kambi_id": mid[4:]}
                store.oddset_upsert_match({"id": mid, "league": league, "home": home,
                                           "away": away, "start": start, **source})
        finally:
            store.close()

    def test_samma_match_i_tva_rader_larmar(self):
        self.rows(
            # Namnmiss: PSG ↔ Paris Saint-Germain, ett gemensamt lag räcker.
            ("pin:1", "ligue_1", "Paris Saint-Germain", "Le Mans", "2026-10-10T18:45:00Z"),
            ("svs:2", "ligue_1", "PSG", "Le Mans", "2026-10-10T18:45:00Z"),
            # Listfönsterfelet: exakt samma namn, en rad per källa.
            ("pin:3", "premier_league", "Arsenal", "Leeds United", "2026-10-10T11:30:00Z"),
            ("svs:4", "premier_league", "Arsenal", "Leeds", "2026-10-10T11:30:00Z"),
            # Landslag på landskod.
            ("pin:5", "nations_league", "Ireland", "Northern Ireland", "2026-10-06T18:45:00Z"),
            ("svs:6", "nations_league", "Irland", "Nordirland", "2026-10-06T18:45:00Z"))

        findings = vakt.check_identitet(self.ctx())

        self.assertEqual(1, len(findings))
        finding = findings[0]
        self.assertEqual(("warning", "jobb", "oddset_delad_identitet", "oddset"), (
            finding["level"], finding["area"], finding["kind"], finding["key"]))
        self.assertEqual({("pin:1", "svs:2"), ("pin:3", "svs:4"), ("pin:5", "svs:6")},
                         {(pair["pin"], pair["svs"]) for pair in finding["pairs"]})
        self.assertIn("3 kommande", finding["message"])

    def test_skilda_matcher_trupper_och_lankade_rader_larmar_inte(self):
        self.rows(
            # Olika landskamper vid samma avspark: inget gemensamt lag.
            ("pin:1", "nations_league", "Moldova", "Slovakia", "2026-10-06T18:45:00Z"),
            ("svs:2", "nations_league", "Kroatien", "Spanien", "2026-10-06T18:45:00Z"),
            # A-laget och U21-laget är olika lag.
            ("pin:3", "friendlies", "Arsenal", "Brentford", "2026-10-07T12:00:00Z"),
            ("svs:4", "friendlies", "Arsenal U21", "Brentford U21", "2026-10-07T12:00:00Z"),
            # Mer än 2 h isär: en annan match.
            ("pin:5", "la_liga", "Getafe", "Elche", "2026-10-08T12:00:00Z"),
            ("svs:6", "la_liga", "Getafe", "Elche", "2026-10-08T15:00:00Z"),
            # Spelad match: inte längre ett driftfel att åtgärda.
            ("pin:7", "serie_a", "Inter", "Parma", "2026-09-20T12:00:00Z"),
            ("svs:8", "serie_a", "Inter", "Parma", "2026-09-20T12:00:00Z"))
        store = Storage(self.data / "stryktips.db")
        try:
            # En rad med båda id:na är rätt läge.
            store.oddset_upsert_match({
                "id": "pin:9", "league": "bundesliga", "home": "Mainz 05",
                "away": "Freiburg", "start": "2026-10-09T13:30:00Z",
                "pinnacle_id": "9", "kambi_id": "10"})
        finally:
            store.close()

        ctx = self.ctx()
        self.assertEqual([], vakt.check_identitet(ctx))
        self.assertEqual(0, ctx.summary["identitet"]["delade"])

    def test_kontrollen_ingar_i_vakten(self):
        self.assertIn(("identitet", "jobb", vakt.check_identitet), vakt.CHECKS)


@mock.patch("app.pinnacle.ENABLED", True)
class PoolPinnacleTests(Base):
    """I. Poolmatch utan Pinnacle 6 h före stopp trots kandidat (vakt-v4).

    Fallet Topptipset 4383 2026-10-13: match 4 Bucaramanga–Aguilas not_listed,
    medan diagnostiken visade Atletico Bucaramanga–Aguilas Doradas vid samma avspark.
    """
    NOW = t("2026-10-13T19:00:00Z")

    def db(self, close="2026-10-13T22:29:00Z", status="not_listed",
           cand_start="2026-10-13T23:30:00Z", seen="2026-10-13T18:56:29Z"):
        store = Storage(self.data / "stryktips.db")
        try:
            store.conn.execute("INSERT OR REPLACE INTO draws VALUES ('topptipset', 4383, 'Open', ?)",
                               (close,))
            for event, st in ((3, "matched"), (4, status)):
                store.conn.execute(
                    "INSERT INTO pool_market_capture VALUES ('topptipset', 4383, 'sharp', ?, "
                    "?, ?, 1, 0)", (event, "2026-10-13T18:56:29Z", st))
            # En äldre capture som var matchad: senaste observationen gäller.
            store.conn.execute(
                "INSERT INTO pool_market_capture VALUES ('topptipset', 4383, 'sharp', 4, "
                "'2026-10-13T12:00:00Z', 'matched', 1, 0)")
            store.conn.execute(
                "INSERT INTO pool_match_diagnostic (product, draw_number, event_number, svs_home, "
                "svs_away, match_start, cand_home, cand_away, cand_start, side_home, side_away, "
                "score, swapped, first_seen_at, last_seen_at, n_seen) VALUES ('topptipset', 4383, "
                "4, 'Bucaramanga', 'Aguilas', '2026-10-14T01:30:00+02:00', 'Atletico Bucaramanga', "
                "'Aguilas Doradas', ?, 1, 0, 0.5, 0, ?, ?, 1)", (cand_start, seen, seen))
            store.conn.commit()
        finally:
            store.close()

    def test_kandidat_vid_samma_avspark_larmar_rott(self):
        self.db()
        findings = vakt.check_poolpinnacle(self.ctx())
        self.assertEqual(1, len(findings))
        finding = findings[0]
        self.assertEqual(("error", "jobb", "pool_pinnacle_saknas", "topptipset:4383"), (
            finding["level"], finding["area"], finding["kind"], finding["key"]))
        self.assertEqual([4], [e["event"] for e in finding["events"]])
        self.assertIn("Atletico Bucaramanga–Aguilas Doradas", finding["message"])

    def test_tyst_utanfor_sex_timmar_och_efter_stopp(self):
        self.db(close="2026-10-14T01:30:00Z")          # 6,5 h kvar
        self.assertEqual([], vakt.check_poolpinnacle(self.ctx()))
        self.assertEqual([], vakt.check_poolpinnacle(self.ctx(now=t("2026-10-14T01:31:00Z"))))

    def test_tyst_nar_matchad_kandidat_annan_avspark_eller_gammal_diagnostik(self):
        self.db(status="matched")
        self.assertEqual([], vakt.check_poolpinnacle(self.ctx()))
        self.tearDown(); self.setUp()
        self.db(cand_start="2026-10-14T00:00:00Z")     # 30 min isär: annan match
        self.assertEqual([], vakt.check_poolpinnacle(self.ctx()))
        self.tearDown(); self.setUp()
        self.db(seen="2026-10-13T12:00:00Z")           # inte från senaste varvet
        self.assertEqual([], vakt.check_poolpinnacle(self.ctx()))

    def test_kontrollen_ingar_i_vakten(self):
        self.assertIn(("poolpinnacle", "jobb", vakt.check_poolpinnacle), vakt.CHECKS)


class RollerTests(Base):
    """J. Två misslyckade rollkörningar i rad larmar rött (vakt-v4).

    Fallet 7–8/10: forskningspass och morgonrunda föll med "OAuth session expired".
    """
    NOW = t("2026-10-08T10:00:00Z")

    def setUp(self):
        super().setUp()
        paus = mock.patch("app.spelai.AKTIV", True)
        paus.start()
        self.addCleanup(paus.stop)

    def runs(self, *rows):
        from app.spelai.schema import apply_schema
        store = Storage(self.data / "stryktips.db")
        try:
            apply_schema(store.conn)
            for role, status, started, note in rows:
                store.conn.execute(
                    "INSERT INTO spelai_run (role, task, started_at, status, note, recorded_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (role, f"{role}:x", started, status, note, started))
            store.conn.commit()
        finally:
            store.close()

    OAUTH = "success: Failed to authenticate: OAuth session expired and could not be refreshed"

    def test_pausad_agent_larmar_varken_om_roller_eller_jobb(self):
        self.runs(("driften", "fel", "2026-10-08T06:00:00Z", "trasig"),
                  ("driften", "fel", "2026-10-08T07:00:00Z", "trasig"))
        with mock.patch("app.spelai.AKTIV", False):
            self.assertEqual([], vakt.check_roller(self.ctx()))
            seen = vakt.check_jobb(self.ctx())
        self.assertFalse([f for f in seen if str(f["key"]).startswith("spelai")])
        self.assertTrue(all(k.startswith("spelai") for k in vakt.AGENT_JOBS))

    def test_tva_fel_i_rad_for_samma_roll_larmar_med_orsak(self):
        self.runs(("forskaren", "klar", "2026-10-06T08:00:00Z", "ok"),
                  ("forskaren", "fel", "2026-10-07T08:00:00Z", self.OAUTH),
                  ("driften", "fel", "2026-10-08T05:00:00Z", self.OAUTH),
                  ("forskaren", "timeout", "2026-10-08T08:00:00Z", "timeout"))
        findings = vakt.check_roller(self.ctx())
        self.assertEqual(["forskaren"], [f["key"] for f in findings])
        finding = findings[0]
        self.assertEqual(("error", "roll_fel_i_rad"), (finding["level"], finding["kind"]))
        self.assertEqual("2026-10-07T08:00:00Z", finding["since"])
        self.assertEqual(2, finding["antal"])
        self.assertIn("timeout", finding["message"])

    def test_lyckad_korning_slacker(self):
        self.runs(("driften", "fel", "2026-10-07T05:00:00Z", self.OAUTH),
                  ("driften", "fel", "2026-10-08T05:00:00Z", self.OAUTH),
                  ("driften", "klar", "2026-10-08T09:00:00Z", "ok"))
        self.assertEqual([], vakt.check_roller(self.ctx()))

    def test_utan_spelai_tabeller_ar_kontrollen_tyst(self):
        Storage(self.data / "stryktips.db").close()
        self.assertEqual([], vakt.check_roller(self.ctx()))

    def test_kontrollen_ingar_i_vakten(self):
        self.assertIn(("roller", "jobb", vakt.check_roller), vakt.CHECKS)


class LivespelTests(Base):
    """K. Livespel orättat 3 h efter förväntat slut (vakt-v4)."""
    NOW = t("2026-10-12T10:00:00Z")

    def setUp(self):
        super().setUp()
        paus = mock.patch("app.spelai.AKTIV", True)
        paus.start()
        self.addCleanup(paus.stop)

    def spel(self, *, start="2026-10-11T13:00:00Z", settled=False):
        from app.spelai.schema import apply_schema
        store = Storage(self.data / "stryktips.db")
        try:
            apply_schema(store.conn)
            store.oddset_upsert_match({"id": "pin:1", "league": "premier_league",
                                       "home": "Crystal Palace", "away": "Nottingham",
                                       "start": start, "kambi_id": "1028072779"})
            cur = store.conn.execute(
                "INSERT INTO spelai_live_bet (match_ref, minute, market, line, sign, odds, "
                "price_observed_at, stake_kr, placed_at) VALUES ('1028072779', 54, 'ou', "
                "3.5, 'U', 3.8, '2026-10-11T14:17:30Z', 50, '2026-10-11T14:17:41Z')")
            if settled:
                store.conn.execute(
                    "INSERT INTO spelai_live_result (bet_id, outcome, net_kr, settled_at) "
                    "VALUES (?, 'forlust', -50, '2026-10-11T15:00:00Z')", (cur.lastrowid,))
            store.conn.commit()
        finally:
            store.close()

    def test_oppet_spel_efter_tre_timmar_larmar(self):
        self.spel()
        findings = vakt.check_livespel(self.ctx())
        self.assertEqual(["livekassa"], [f["key"] for f in findings])
        self.assertEqual(("error", "livespel_orattat"), (findings[0]["level"], findings[0]["kind"]))
        self.assertIn("Crystal Palace–Nottingham", findings[0]["message"])
        self.assertEqual("2026-10-11T14:50:00Z", findings[0]["since"])

    def test_tyst_fore_gransen_och_nar_rattat(self):
        self.spel()
        # Avspark 13:00 + 110 min = 14:50; gränsen 17:50.
        self.assertEqual([], vakt.check_livespel(self.ctx(now=t("2026-10-11T17:49:00Z"))))
        self.tearDown(); self.setUp()
        self.spel(settled=True)
        self.assertEqual([], vakt.check_livespel(self.ctx()))

    def test_kontrollen_ingar_i_vakten(self):
        self.assertIn(("livespel", "jobb", vakt.check_livespel), vakt.CHECKS)


class SofascoreVeckoprovTests(Base):
    """L. Tyst veckoprov: säger bara till när Sofascore svarar igen (vakt-v5)."""
    NOW = t("2026-10-14T12:00:00Z")

    def prov(self, at: str, live_ok: bool, model_ok: bool = False):
        run = f"{at}-x"
        rows = [kalltest_row(run, at, "sofa_model", model_ok, SOFA_MODEL_403),
                kalltest_row(run, at, "sofa_live", live_ok, "status 403")]
        with (self.data / vakt.VECKOPROV_LOG).open("a") as handle:
            handle.writelines(json.dumps(row) + "\n" for row in rows)

    def test_tyst_utan_logg_och_nar_sofascore_fortfarande_nekar(self):
        self.assertEqual([], vakt.check_sofascore(self.ctx()))
        self.prov("2026-10-14T06:00:00Z", False)
        self.assertEqual([], vakt.check_sofascore(self.ctx()))

    def test_sager_till_nar_sofascore_svarar_igen(self):
        self.prov("2026-10-07T06:00:00Z", False)
        self.prov("2026-10-14T06:00:00Z", True)
        (f,) = vakt.check_sofascore(self.ctx())
        self.assertEqual(("warning", "sofascore_svarar", "sofascore"),
                         (f["level"], f["kind"], f["key"]))
        self.assertIn("sofa_live", f["message"])
        self.assertNotIn("sofa_model", f["message"])
        self.assertEqual("2026-10-14T06:00:00Z", f["since"])

    def test_gammalt_prov_blir_en_notering(self):
        self.prov("2026-10-05T06:00:00Z", False)
        (f,) = vakt.check_sofascore(self.ctx())
        self.assertEqual(("info", "sofascore_veckoprov_gammalt"), (f["level"], f["kind"]))

    def test_kontrollen_ingar_i_vakten_och_sofascore_ar_inte_kand(self):
        self.assertIn(("sofascore", "kallor", vakt.check_sofascore), vakt.CHECKS)
        self.assertNotIn("sofascore", {r["key"] for r in vakt.KANDA_FEL})

    def test_pinnacle_ar_inte_langre_kand_utan_avstangd(self):
        # 2026-11-30: kvitteringen (till 2026-12-06) är borttagen; Pinnacle är
        # avstängd i insamlingen och ligger i ett eget tyst veckoprov.
        now = dt.datetime(2026, 12, 7, 2, 0, tzinfo=dt.timezone.utc)
        fynd = [{"level": "error", "kind": "kalla_nere", "key": "pinnacle",
                 "message": "pinnacle har fallerat i 3 källprov i rad: status 403"}]
        vakt.markera_kanda(fynd, now)
        self.assertNotIn("kand", fynd[0])
        self.assertNotIn("pinnacle", {k.get("key") for k in vakt.KANDA_FEL})

class OddskallorTests(Base):
    """M. En oddskälla som nekar enskilda ligor (Smarkets 429, 2026-12-22)."""
    CHECKS = (("oddskallor", "kallor", vakt.check_oddskallor),)

    def kontroller(self, source, league, utfall, scope="1x2", slut=None) -> None:
        """En kontroll per halvtimme bakåt från `slut`; sista utfallet är nyast."""
        slut = slut or self.NOW
        store = Storage(self.data / "stryktips.db")
        try:
            for i, ok in enumerate(reversed(utfall)):
                at = (slut - dt.timedelta(minutes=30 * i)).strftime("%Y-%m-%dT%H:%M:%SZ")
                store.conn.execute(
                    "INSERT OR IGNORE INTO oddset_source_health_log "
                    "(source, league, scope, checked_at, ok, event_count, error) "
                    "VALUES (?,?,?,?,?,?,?)",
                    (source, league, scope, at, int(ok), 9 if ok else 0,
                     None if ok else "Client error '429 Too Many Requests'"))
            store.conn.commit()
        finally:
            store.close()

    def fynd(self):
        return self.run_vakt(self.CHECKS)["findings"]

    def test_ligan_som_alltid_nekas_larmar_fast_kallan_svarar(self):
        self.kontroller("smarkets", "premier_league", [True] * 12)
        self.kontroller("smarkets", "ligue_1", [False] * 12)
        self.kontroller("smarkets", "serie_a", [True, False] * 6)
        fynd = self.fynd()
        self.assertEqual([("oddskalla_nekar", "smarkets", "warning")],
                         [(f["kind"], f["key"], f["level"]) for f in fynd])
        self.assertEqual(["ligue_1", "serie_a"], [x["liga"] for x in fynd[0]["ligor"]])
        self.assertIn("Smarkets nekar", fynd[0]["message"])
        self.assertIn("429", fynd[0]["message"])
        self.assertNotIn("ligue_1", fynd[0]["message"])   # liganamn, inte nyckel

    def test_enstaka_fel_ar_tysta(self):
        self.kontroller("smarkets", "ligue_1", [True] * 8 + [False] * 4)
        self.kontroller("svenskaspel", "ligue_1", [False] * 3)   # för få kontroller
        self.assertEqual([], self.fynd())

    def test_larmet_slocknar_nar_kallan_svarar_igen(self):
        self.kontroller("smarkets", "ligue_1", [False] * 12,
                        slut=self.NOW - dt.timedelta(hours=4))
        self.kontroller("smarkets", "ligue_1", [True] * 8)
        self.assertEqual([], self.fynd())

    def test_livekallor_och_referensbocker_raknas_inte(self):
        self.kontroller("smarkets", "ligue_1", [False] * 12, scope="live")
        self.kontroller("betfair_ex", "eliteserien", [False] * 12)
        self.assertEqual([], self.fynd())

    def test_kontrollen_ar_inkopplad(self):
        self.assertIn(("oddskallor", "kallor", vakt.check_oddskallor), vakt.CHECKS)


class DriftTests(Base):
    def runner(self, extra: dict | None = None) -> FakeRunner:
        base = {
            ("log", "-1", "--format=%ct %h %s", "--", "backend/app"):
                (0, f"{int(t('2026-09-25T23:00:00Z').timestamp())} abc1234 Rätta krasch\n", ""),
            ("log", "-1", "--format=%ct %h %s", "--", "frontend/src"):
                (0, f"{int(t('2026-09-25T20:00:00Z').timestamp())} def5678 Ny vy\n", ""),
            ("fetch",): (128, "", "fatal: unable to access"),
            ("rev-list",): (0, "0\t2\n", ""),
            ("rev-parse",): (0, "main\n", ""),
            ("status",): (0, " M backend/app/main.py\n", ""),
        }
        base.update(extra or {})
        return FakeRunner(launchctl_list=launchctl_rows(**HEALTHY), git=base,
                          ps="   1-02:00:00\n")  # startad 2026-09-24T22:00Z

    def test_gammal_kod_obyggd_app_efter_github_och_ocommittat(self):
        dist = self.repo / "frontend" / "dist"
        dist.mkdir(parents=True)
        (dist / "index.html").write_text("<html>")
        built = t("2026-09-25T19:00:00Z").timestamp()
        os.utime(dist / "index.html", (built, built))
        ctx = self.ctx(runner=self.runner())
        findings = {f["kind"]: f for f in vakt.check_drift(ctx)}
        self.assertEqual({"backend_kor_gammal_kod", "appen_ej_byggd", "main_ej_utcheckad",
                          "ocommittat_i_driftkopian"}, set(findings))
        self.assertIn("2026-09-24T22:00:00Z", findings["backend_kor_gammal_kod"]["message"])
        self.assertIn("2 commit", findings["main_ej_utcheckad"]["message"])
        self.assertIn("backend/app/main.py", findings["ocommittat_i_driftkopian"]["message"])
        self.assertTrue(ctx.summary["drift"]["fetch"].startswith("misslyckades"))
        status_call = ctx.run.git_calls("status")[0]
        self.assertIn("--no-optional-locks", status_call)
        self.assertIn("--untracked-files=no", status_call)

    def test_omstart_strax_fore_commit_och_ingen_fetch(self):
        # Startad 23:00:01Z, commit 23:00:00Z: inom marginalen, inget larm.
        runner = self.runner({("rev-list",): (0, "1\t0\n", ""), ("status",): (0, "", "")})
        runner.ps = "59:59"  # startad 2026-09-25T23:00:01Z
        ctx = self.ctx(runner=runner, fetch=False)
        findings = {f["kind"] for f in vakt.check_drift(ctx)}
        self.assertEqual({"opushade_commits", "appen_ej_byggd"}, findings)
        self.assertEqual([], runner.git_calls("fetch"))
        self.assertEqual("avstängd", ctx.summary["drift"]["fetch"])

    def test_etime(self):
        self.assertEqual(59, vakt._etime_seconds("00:59"))
        self.assertEqual(3600 + 61, vakt._etime_seconds("01:01:01"))
        self.assertEqual(86400 + 14 * 3600 + 24 * 60 + 22, vakt._etime_seconds(" 01-14:24:22\n"))


class TesterTests(Base):
    def test_dygnsgrans_ar_03_svensk_tid(self):
        # 02:30 svensk sommartid hör till föregående testdygn, 03:30 till dagens.
        self.assertEqual(t("2026-09-30T01:00:00Z"), vakt.test_day_start(t("2026-10-01T00:30:00Z")))
        self.assertEqual(t("2026-10-01T01:00:00Z"), vakt.test_day_start(t("2026-10-01T01:30:00Z")))
        self.assertEqual(t("2026-12-01T02:00:00Z"), vakt.test_day_start(t("2026-12-01T02:30:00Z")))

    def test_rod_svit_ger_tester_roda_och_worktreen_tas_alltid_bort(self):
        red = (1, "→ backendtester\nFAIL: test_x (tests.test_a.T)\n\n== kontroll ==\n"
                  "✗ backendtester\n✓ frontendlint\nSTOPP — rätta innan push\n", "")
        runner = FakeRunner(kontroll=red, git={("rev-parse",): (0, "72f9ebf\n", "")})
        now = t("2026-10-01T01:30:00Z")
        status = self.run_vakt((("tester", "tester", vakt.check_tester),), now=now,
                               runner=runner)
        finding = self.by_kind(status["findings"], "tester_roda")[0]
        self.assertEqual("error", finding["level"])
        self.assertIn("FAIL: test_x", finding["message"])
        self.assertEqual("2026-10-01T01:30:00Z", finding["since"])
        self.assertIn("✗ backendtester", status["state"]["tests"]["summary"])
        self.assertEqual(1, len(runner.git_calls("worktree", "add")))
        self.assertEqual(1, len(runner.git_calls("worktree", "remove")))
        kontroll = [c for c in runner.calls if c[0] == "/bin/bash"]
        self.assertEqual(1, len(kontroll))
        self.assertNotEqual(str(self.repo / "tools" / "kontroll.sh"), kontroll[0][1])

        # Samma testdygn: inte igen. Fyndet och dess since står kvar.
        again = self.run_vakt((("tester", "tester", vakt.check_tester),),
                              now=now + dt.timedelta(hours=5), runner=runner)
        self.assertEqual(1, len([c for c in runner.calls if c[0] == "/bin/bash"]))
        self.assertEqual("2026-10-01T01:30:00Z",
                         self.by_kind(again["findings"], "tester_roda")[0]["since"])
        # Nästa natt, fortfarande röd: serien behåller sin första röda körning.
        night = self.run_vakt((("tester", "tester", vakt.check_tester),),
                              now=now + dt.timedelta(days=1), runner=runner)
        self.assertEqual("2026-10-01T01:30:00Z",
                         self.by_kind(night["findings"], "tester_roda")[0]["since"])
        # Grön natt: fyndet försvinner.
        runner.kontroll = (0, "== kontroll ==\n✓ backendtester\nALLT GRÖNT\n", "")
        green = self.run_vakt((("tester", "tester", vakt.check_tester),),
                              now=now + dt.timedelta(days=2), runner=runner)
        self.assertEqual([], green["findings"])
        self.assertTrue(green["checks"]["tester"]["green"])

    def test_misslyckad_worktree_ar_rod_och_stadas(self):
        runner = FakeRunner(git={("worktree", "add"): (128, "", "fatal: låst")})
        status = self.run_vakt((("tester", "tester", vakt.check_tester),),
                               now=t("2026-10-01T01:30:00Z"), runner=runner, tests=True)
        finding = self.by_kind(status["findings"], "tester_roda")[0]
        self.assertIn("git worktree add", finding["message"])
        self.assertEqual(1, len(runner.git_calls("worktree", "remove")))
        self.assertEqual([], [c for c in runner.calls if c[0] == "/bin/bash"])

    def test_fore_0300_och_utan_tester_kors_inget(self):
        runner = FakeRunner()
        self.run_vakt((("tester", "tester", vakt.check_tester),),
                      now=t("2026-10-01T01:30:00Z"), runner=runner, tests=False)
        self.assertEqual([], runner.calls)


class ExperimentTests(Base):
    def catalog(self, status: str, n: int, krav: int = 40):
        def load(_ctx):
            return {"tests": [{"id": "total", "title": "Ö/U-totalen", "status": status,
                               "progress": {"n": n, "krav": krav, "namn": "total · m20"}},
                              {"id": "poolopt", "title": "Optimerare 256", "status": "samlar",
                               "progress": {"n": 62, "krav": 40, "namn": "balans"}}]}
        return load

    def check(self, status, n, now):
        return lambda ctx: vakt.check_experiment(ctx, catalog=self.catalog(status, n))

    def test_statusbyte_och_avlasningspunkt_ar_info_i_sju_dygn(self):
        first = self.run_vakt((("experiment", "experiment", self.check("samlar", 39, None)),))
        self.assertEqual([], first["findings"])  # baslinje; poolopt 62/40 noteras inte
        crossed = self.run_vakt((("experiment", "experiment", self.check("samlar", 40, None)),),
                                now=self.NOW + dt.timedelta(minutes=30))
        self.assertEqual([("info", "avlasningspunkt_nadd", "total")],
                         [(f["level"], f["kind"], f["key"]) for f in crossed["findings"]])
        changed = self.run_vakt(
            (("experiment", "experiment", self.check("underlag klart", 41, None)),),
            now=self.NOW + dt.timedelta(hours=1))
        kinds = {f["kind"]: f for f in changed["findings"]}
        self.assertEqual({"avlasningspunkt_nadd", "test_status_andrad"}, set(kinds))
        self.assertTrue(kinds["avlasningspunkt_nadd"]["held"])
        self.assertIn("samlar → underlag klart", kinds["test_status_andrad"]["message"])
        week = self.run_vakt(
            (("experiment", "experiment", self.check("underlag klart", 41, None)),),
            now=self.NOW + dt.timedelta(days=7, hours=2))
        self.assertEqual([], week["findings"])

    def test_katalogen_lases_skrivskyddat_och_main_aterstalls(self):
        from app import main as main_mod
        Storage(self.data / "stryktips.db").close()
        original = main_mod.Storage
        with vakt._main_storage_read_only(self.data / "stryktips.db"):
            store = main_mod.Storage()
            try:
                self.assertTrue(store.read_only)
            finally:
                store.close()
        self.assertIs(original, main_mod.Storage)


class PoolHealthVaktTests(Base):
    def health(self, status=None, now=None):
        path = self.status_dir / vakt.STATUS_FILE
        if status is not None:
            self.status_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(status), encoding="utf-8")
        store = Storage(self.data / "t.db")
        try:
            return pool_health.report(store, now=now or self.NOW, products=(),
                                      vakt_status_path=path)
        finally:
            store.close()

    def status(self, checked_at: str) -> dict:
        return {"version": "vakt-v1", "checked_at": checked_at, "findings": [
            {"level": "error", "area": "kallor", "kind": "kalla_nere", "key": "sofa_model",
             "message": "sofa_model har fallerat i 3 källprov i rad: status 403",
             "since": "2026-09-25T10:43:18Z"},
            {"level": "warning", "area": "backend", "kind": "backend_5xx", "key": "access",
             "message": "6 serverfel", "since": "2026-09-25T23:30:00Z", "held": True},
            {"level": "info", "area": "experiment", "kind": "test_status_andrad",
             "key": "total:samlar->underlag klart", "message": "Ö/U-totalen: samlar → underlag klart",
             "since": "2026-09-25T23:00:00Z"}]}

    def test_fel_och_varningar_blir_server_issues_men_info_blir_notes(self):
        payload = self.health(self.status("2026-09-25T23:45:00Z"))
        issues = {i["kind"]: i for i in payload["issues"]}
        self.assertEqual({"kalla_nere", "backend_5xx"}, set(issues))
        self.assertEqual("server", issues["kalla_nere"]["product"])
        self.assertEqual("error", issues["kalla_nere"]["level"])
        self.assertEqual("2026-09-25T10:43:18Z", issues["kalla_nere"]["since"])
        self.assertTrue(issues["backend_5xx"]["held"])
        self.assertEqual("error", payload["status"])
        self.assertNotIn("test_status_andrad", issues)
        self.assertEqual(["test_status_andrad"], [n["kind"] for n in payload["vakt"]["notes"]])
        self.assertEqual("2026-09-25T23:45:00Z", payload["vakt"]["checked_at"])

    def test_kanda_fel_blir_inga_issues_men_listas_med_beslut(self):
        status = self.status("2026-09-25T23:45:00Z")
        status["findings"][0]["kand"] = {"varfor": "antibot", "beslut": "Beslut 20",
                                         "kvitterad": "2026-10-02", "till": "2026-10-31"}
        payload = self.health(status)
        self.assertEqual({"backend_5xx"}, {i["kind"] for i in payload["issues"]})
        self.assertEqual("ok", payload["status"])          # bara en varning kvar
        kand = payload["vakt"]["kanda"]
        self.assertEqual(["kalla_nere"], [k["kind"] for k in kand])
        self.assertEqual(("error", "sofa_model", "Beslut 20", "2026-10-31", "antibot"),
                         (kand[0]["level"], kand[0]["key"], kand[0]["beslut"],
                          kand[0]["till"], kand[0]["varfor"]))

    def test_gammal_saknad_och_trasig_status_varnar(self):
        missing = self.health()
        self.assertEqual(["vakt_missing"], [i["kind"] for i in missing["issues"]])
        self.assertIsNone(missing["vakt"])
        stale = self.health(self.status("2026-09-25T22:00:00Z"))
        kinds = [i["kind"] for i in stale["issues"]]
        self.assertIn("vakt_stale", kinds)
        self.assertIn("kalla_nere", kinds)  # senaste kända fynd visas ändå
        (self.status_dir / vakt.STATUS_FILE).write_text("{trasig")
        self.assertEqual(["vakt_unreadable"], [i["kind"] for i in self.health()["issues"]])

    def test_utan_sokvag_ingen_vakt(self):
        store = Storage(self.data / "t.db")
        try:
            payload = pool_health.report(store, now=self.NOW, products=())
        finally:
            store.close()
        self.assertNotIn("vakt", payload)
        self.assertEqual([], payload["issues"])

    def test_samma_sokvag_som_vakten_skriver(self):
        self.assertEqual(vakt.default_status_path(), pool_health.VAKT_STATUS_PATH)
        with mock.patch.dict(os.environ, {vakt.STATUS_DIR_ENV: str(self.status_dir)}):
            self.assertEqual(self.status_dir / "vakt.json", vakt.default_status_path())


# Sofascores kvitteringar 2026-10-02–2026-10-14 (beslut 20). Listan i vakten är
# tom sedan Sofascore lyftes ur källprovet; mekanismen prövas med de riktiga raderna.
SOFASCORE_KANDA = (
    {"kind": "kalla_nere", "key": "sofa_live", "text": "status 403",
     "kvitterad": "2026-10-02", "till": "2026-10-31", "varfor": "antibot",
     "beslut": "Beslut 20: Flashscore ersätter Sofascore som resultatkälla"},
    {"kind": "kalla_nere", "key": "sofa_model", "text": "status 403",
     "kvitterad": "2026-10-02", "till": "2026-10-31", "varfor": "antibot",
     "beslut": "Beslut 20: Flashscore ersätter Sofascore som resultatkälla"},
    {"kind": "jobb_exit", "key": "kalltest", "foljd_av": "kalla_nere",
     "kvitterad": "2026-10-02", "till": "2026-10-31", "varfor": "följd",
     "beslut": "Följer Sofascore-beslutet (beslut 20)"},
)


class KandaFelTests(Base):
    """Vakten v2: kända fel larmar inte men syns med beslut (docs/vakt.md)."""
    NU = t("2026-10-02T12:00:00Z")

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(vakt, "KANDA_FEL", SOFASCORE_KANDA)
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def fynd(*extra):
        return [
            vakt._finding("error", "kallor", "kalla_nere", "sofa_live",
                          "sofa_live har fallerat i 30 källprov i rad: status 403"),
            vakt._finding("error", "kallor", "kalla_nere", "sofa_model",
                          "sofa_model har fallerat i 30 källprov i rad: 0/8 OK · "
                          "säsonger status 403"),
            vakt._finding("warning", "jobb", "jobb_exit", "kalltest",
                          "Källprov avslutades senast med kod 1"),
            *extra]

    def test_sofascore_403_och_kalltestet_ar_kanda(self):
        out = {f["key"]: f for f in vakt.markera_kanda(self.fynd(), self.NU)}
        for key in ("sofa_live", "sofa_model", "kalltest"):
            self.assertIn("eslut 20", out[key]["kand"]["beslut"], key)
            self.assertEqual("2026-10-31", out[key]["kand"]["till"])
        self.assertEqual("error", out["sofa_live"]["level"])       # nivån rörs inte

    def test_ny_kalla_nere_gor_kalltestet_okant_igen(self):
        ny = vakt._finding("error", "kallor", "kalla_nere", "pinnacle",
                           "pinnacle har fallerat i 2 källprov i rad: status 500")
        out = {f["key"]: f for f in vakt.markera_kanda(self.fynd(ny), self.NU)}
        self.assertNotIn("kand", out["pinnacle"])
        self.assertNotIn("kand", out["kalltest"])
        self.assertIn("kand", out["sofa_live"])

    def test_annat_fel_hos_sofascore_ar_ett_nytt_fel(self):
        findings = self.fynd()
        findings[0]["message"] = "sofa_live har fallerat i 2 källprov i rad: timeout"
        out = {f["key"]: f for f in vakt.markera_kanda(findings, self.NU)}
        self.assertNotIn("kand", out["sofa_live"])
        self.assertNotIn("kand", out["kalltest"])
        self.assertIn("kand", out["sofa_model"])

    def test_kvitteringen_galler_fran_kvitterad_till_och_med_till(self):
        fore = t("2026-10-01T21:59:00Z")        # 23:59 svensk tid 1/10
        sista = t("2026-10-31T22:59:00Z")       # 23:59 svensk tid 31/10 (vintertid)
        efter = t("2026-10-31T23:00:00Z")       # 00:00 svensk tid 1/11
        for now, kant in ((fore, False), (sista, True), (efter, False)):
            out = vakt.markera_kanda(self.fynd(), now)
            self.assertEqual(kant, all("kand" in f for f in out), now)
            self.assertEqual(kant, any("kand" in f for f in out), now)

    def test_kand_raknas_for_sig_och_bars_aldrig_over(self):
        def kallor(_ctx):
            return self.fynd()[:2]
        status = self.run_vakt((("kallor", "kallor", kallor),), now=self.NU)
        self.assertEqual({"kanda": 2}, status["counts"])
        self.assertEqual(vakt.VERSION, status["version"])
        text = vakt.format_status(status)
        self.assertIn("· 2 kända ·", text)
        self.assertIn("(känt, larmar inte till och med 2026-10-31)", text)
        later = self.run_vakt((("kallor", "kallor", kallor),), now=t("2026-11-02T12:00:00Z"))
        self.assertEqual({"error": 2}, later["counts"])
        self.assertTrue(all("kand" not in f for f in later["findings"]))


class WriteStatusTests(Base):
    def test_atomisk_skrivning_och_en_loggrad_per_korning(self):
        status = self.run_vakt(())
        self.assertEqual(vakt.VERSION, status["version"])
        on_disk = json.loads((self.status_dir / vakt.STATUS_FILE).read_text())
        self.assertEqual(status["checked_at"], on_disk["checked_at"])
        self.assertEqual([], [p.name for p in self.status_dir.iterdir()
                              if p.name.endswith(".tmp")])
        self.run_vakt((), now=self.NOW + dt.timedelta(minutes=30))
        self.assertEqual(2, len((self.status_dir / vakt.LOG_FILE).read_text().splitlines()))


class TjansterTests(unittest.TestCase):
    def test_vakten_ar_registrerad_som_schemalagd_servertjanst(self):
        tools = Path(__file__).resolve().parents[2] / "tools"
        sys.path.insert(0, str(tools))
        import spelkompisen_tjanster as tjanster
        service = tjanster.BY_KEY["vakt"]
        self.assertEqual("com.saman.spelkompisen.vakt", service.label)
        self.assertEqual("Server & övervakning", service.project)
        self.assertTrue(service.scheduled)
        plist = (Path(__file__).resolve().parents[1] / "scripts"
                 / "com.saman.spelkompisen.vakt.plist").read_text()
        self.assertIn("<integer>1800</integer>", plist)
        self.assertIn("<string>vakt</string>", plist)
        for key, _keep_alive in vakt.JOBS:
            self.assertIn(key, tjanster.BY_KEY)


if __name__ == "__main__":
    unittest.main()
