"""Regressionstester för serverns gemensamma launchd-kontroll."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock


TOOLS = Path(__file__).resolve().parents[2] / "tools"
sys.path.insert(0, str(TOOLS))
import spelkompisen_tjanster as tjanster  # noqa: E402


class FakeRunner:
    def __init__(self, list_output: str = "") -> None:
        self.list_output = list_output
        self.calls: list[list[str]] = []

    def __call__(self, args):
        command = list(args)
        self.calls.append(command)
        if command == ["list"]:
            return 0, self.list_output, ""
        if command[:1] == ["print-disabled"]:
            return 0, 'disabled services = { }', ""
        return 0, "", ""


class ServerAddressTests(unittest.TestCase):
    """Hemnätets adress bytte och bröt fjärrkontrollen (2026-12-22)."""

    def test_fjarrkontrollen_anvander_tailscale_adressen_overallt(self):
        mallar = TOOLS.parent / "backend" / "scripts"
        for path in (TOOLS / "spelkompisen_menubar.py",
                     TOOLS / "Serverkontroll.app/Contents/MacOS/Serverkontroll",
                     mallar / "com.saman.spelkompisen.menubar.plist",
                     mallar / "com.saman.spelkompisen.server-menubar.plist"):
            text = path.read_text(encoding="utf-8")
            self.assertIn("100.106.151.124", text, path.name)
            self.assertNotRegex(text, r"(//|\"|>)192\.168\.", path.name)

    def test_ny_serveradress_godkanns_men_andrad_vardnyckel_nekas(self):
        with mock.patch.object(tjanster.subprocess, "run") as run:
            run.return_value = mock.Mock(returncode=0, stdout="", stderr="")
            tjanster.ssh_runner("server", "saman", "nyckel")(["list"])
        self.assertIn("StrictHostKeyChecking=accept-new", run.call_args.args[0])


class ServiceCatalogTests(unittest.TestCase):
    def test_projects_are_visible_and_server_helpers_are_not_spelkompisen(self):
        projects = {service.key: service.project for service in tjanster.SERVICES}
        self.assertEqual("Spelkompisen", projects["backend"])
        self.assertEqual("Chartervakt", projects["charter"])
        self.assertEqual("Bonusvakt", projects["bonus"])
        for key in ("awake", "kalltest", "backup", "vakt", "mandag", "menubar"):
            self.assertEqual("Server & övervakning", projects[key])

        self.assertEqual(
            ("backend", "frontend", "snapshot", "pool"),
            tjanster.GROUPS["spelkompisen"],
        )
        self.assertEqual(("awake", "kalltest", "backup", "vakt", "mandag", "menubar"),
                         tjanster.GROUPS["server"])

    def test_names_are_human_readable(self):
        self.assertEqual("Oddset-insamling", tjanster.BY_KEY["snapshot"].name)
        self.assertEqual("Pool & live", tjanster.BY_KEY["pool"].name)
        self.assertEqual("Källprov (IP och datakällor)",
                         tjanster.BY_KEY["kalltest"].name)

    def test_every_service_has_hover_help_and_server_helpers_explain_their_role(self):
        self.assertTrue(all(service.help_text for service in tjanster.SERVICES))
        self.assertIn("vaken", tjanster.BY_KEY["awake"].help_text)
        self.assertIn("var sjätte timme", tjanster.BY_KEY["kalltest"].help_text)
        self.assertIn("fortsätter", tjanster.BY_KEY["menubar"].help_text)
        self.assertTrue(all("\n" not in service.menu_help
                            for service in tjanster.SERVICES))
        self.assertIn("fortsätter", tjanster.BY_KEY["menubar"].menu_help)

    def test_state_text_tone_and_health_distinguish_scheduled_services(self):
        waiting = {"loaded": True, "running": False, "last_exit": 0}
        stopped = {"loaded": False, "running": False, "last_exit": None}
        failed = {"loaded": True, "running": False, "last_exit": 1}

        self.assertIn("väntar", tjanster.state_text(waiting, scheduled=True))
        self.assertEqual("green", tjanster.state_tone(waiting, scheduled=True))
        self.assertTrue(tjanster.service_is_healthy(
            tjanster.BY_KEY["snapshot"], waiting,
        ))
        self.assertFalse(tjanster.service_is_healthy(
            tjanster.BY_KEY["backend"], waiting,
        ))
        self.assertEqual("red", tjanster.state_tone(stopped))
        self.assertEqual("red", tjanster.state_tone(failed))


class LaunchdTests(unittest.TestCase):
    def test_state_parses_running_waiting_and_disabled(self):
        runner = FakeRunner(
            "123\t0\tcom.saman.spelkompisen.backend\n"
            "-\t0\tcom.saman.spelkompisen.snapshot\n"
        )

        def with_disabled(args):
            if list(args)[:1] == ["print-disabled"]:
                return 0, ('disabled services = {\n'
                           '  "com.saman.bonusvakt" => true\n}'), ""
            return runner(args)

        states, error = tjanster.Launchd(
            with_disabled, domain="gui/501", local=False,
        ).state()
        self.assertIsNone(error)
        self.assertTrue(states["com.saman.spelkompisen.backend"]["running"])
        self.assertFalse(states["com.saman.spelkompisen.snapshot"]["running"])
        self.assertTrue(states["com.saman.bonusvakt"]["disabled"])

    def test_start_enables_then_bootstraps_an_unloaded_service(self):
        runner = FakeRunner()
        launchd = tjanster.Launchd(runner, domain="gui/501", local=False)
        result = launchd.start(tjanster.BY_KEY["charter"])
        self.assertTrue(result.ok)
        self.assertIn(["enable", "gui/501/com.saman.chartervakt"], runner.calls)
        self.assertIn([
            "bootstrap", "gui/501",
            str(tjanster.BY_KEY["charter"].plist),
        ], runner.calls)

    def test_permanent_stop_boots_out_and_disables(self):
        runner = FakeRunner()
        launchd = tjanster.Launchd(runner, domain="gui/501", local=False)
        result = launchd.stop(tjanster.BY_KEY["bonus"], permanent=True)
        self.assertTrue(result.ok)
        self.assertEqual([
            ["bootout", "gui/501/com.saman.bonusvakt"],
            ["disable", "gui/501/com.saman.bonusvakt"],
        ], runner.calls)

    def test_restart_uses_targeted_kickstart(self):
        runner = FakeRunner("42\t0\tcom.saman.spelkompisen.backend\n")
        launchd = tjanster.Launchd(runner, domain="gui/501", local=False)
        result = launchd.restart(tjanster.BY_KEY["backend"])
        self.assertTrue(result.ok)
        self.assertEqual(
            ["kickstart", "-k", "gui/501/com.saman.spelkompisen.backend"],
            runner.calls[-1],
        )


class ResolveAndStatusTests(unittest.TestCase):
    def test_spelai_is_the_single_service_and_group_has_its_own_name(self):
        picked, error = tjanster._resolve(["spelai"])
        self.assertIsNone(error)
        self.assertEqual([s.key for s in picked], ["spelai"])
        group, error = tjanster._resolve(["spelai-alla"])
        self.assertIsNone(error)
        self.assertEqual(len(group), 6)
        self.assertTrue(all(s.project == "spel-ai-kompisen" for s in group))

    def test_unknown_name_is_an_error(self):
        picked, error = tjanster._resolve(["finnsinte"])
        self.assertEqual(picked, [])
        self.assertIn("finnsinte", error)

    def test_status_exit_code_follows_health_not_only_loaded(self):
        import contextlib
        import io
        runner = FakeRunner(
            "-\t1\tcom.saman.spelkompisen.backup\n"
            "-\t0\tcom.saman.spelkompisen.vakt\n"
        )
        launchd = tjanster.Launchd(runner, domain="gui/501", local=False)
        with contextlib.redirect_stdout(io.StringIO()):
            bad = tjanster._print_status(launchd, [tjanster.BY_KEY["backup"]])
            good = tjanster._print_status(launchd, [tjanster.BY_KEY["vakt"]])
        self.assertEqual(bad, 1)
        self.assertEqual(good, 0)


if __name__ == "__main__":
    unittest.main()
