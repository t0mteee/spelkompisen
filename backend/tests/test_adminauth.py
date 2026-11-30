"""Skrivande endpoints kräver token + rätt ursprung (nattpasset 2026-11-30, WP-B)."""
import os
import re
import unittest
from pathlib import Path
from unittest import mock

from fastapi import HTTPException

from app import adminauth, main

ROOT = Path(__file__).resolve().parents[2]


class _Req:
    def __init__(self, headers):
        self.headers = {k.lower(): v for k, v in headers.items()}


class AdminAuthTests(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(os.environ, {adminauth.ENV_KEY: "hemlig"})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_utan_eller_fel_token_nekas(self):
        for headers in ({}, {"X-Spelkompisen-Token": "fel"},
                        {"Origin": "http://127.0.0.1:5175", "User-Agent": "Mozilla/5.0"}):
            with self.subTest(headers=headers), self.assertRaises(HTTPException):
                adminauth.require_admin(_Req(headers))

    def test_ratt_token_men_agentens_ursprung_nekas(self):
        with self.assertRaises(HTTPException):
            adminauth.require_admin(_Req({"X-Spelkompisen-Token": "hemlig",
                                          "Origin": "http://192.168.50.100:5176"}))

    def test_ratt_token_fran_spelkompisen_godkanns(self):
        adminauth.require_admin(_Req({"X-Spelkompisen-Token": "hemlig",
                                      "Origin": "http://100.1.2.3:5175"}))
        adminauth.require_admin(_Req({"X-Spelkompisen-Token": "hemlig"}))

    def test_utan_konfigurerad_token_stangt(self):
        with mock.patch.dict(os.environ, {adminauth.ENV_KEY: ""}):
            self.assertFalse(adminauth.token_ok("x"))

    def test_alla_skrivande_routes_ar_skyddade_utom_paus(self):
        unprotected = []
        for route in main.app.routes:
            methods = getattr(route, "methods", set()) or set()
            if not methods & {"POST", "PUT", "DELETE", "PATCH"}:
                continue
            deps = [d.call for d in getattr(route, "dependant").dependencies]
            if adminauth.require_admin not in deps:
                unprotected.append(route.path)
        self.assertEqual(["/api/spelai/paus"], unprotected)


class SandboxTests(unittest.TestCase):
    def test_env_ar_spärrad_i_agentens_sandlador(self):
        for name in ("tjanst.sb", "agent.sb"):
            text = (ROOT / "backend" / "app" / "spelai" / name).read_text()
            self.assertIn('(regex #"/\\.env$")', text, name)

    def test_frontendproxyn_lagger_pa_token_server_side(self):
        text = (ROOT / "frontend" / "vite.config.js").read_text()
        self.assertIn("X-Spelkompisen-Token", text)
        self.assertTrue(re.search(r"preview:[\s\S]*proxy: apiProxy", text))


if __name__ == "__main__":
    unittest.main()
