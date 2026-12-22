"""Måndagsanalysen: sessionen får bara läsa och ett fel fäller aldrig rapporten."""
import json
import tempfile
import unittest
from pathlib import Path

from app import mandag_analys as analys
from app.storage import Storage

SVAR = "Här är den.\n## Kort sagt\nVeckan gick som väntat.\n\nJUSTERINGAR: 0"


class MandagAnalysTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rapport = Path(self.tmp.name) / "2026-12-28.md"
        self.rapport.write_text("# Måndagsrundan", encoding="utf-8")

    def kor(self, **svar):
        return analys.kor(self.rapport, runner=lambda *a: svar)

    def test_sessionen_far_bara_lasverktyg(self):
        argv = analys.kommando(analys.prompt(self.rapport))
        verktyg = argv[argv.index("--tools") + 1].split(",")
        self.assertEqual({"Read", "Grep", "Glob", "Bash"}, set(verktyg))
        self.assertEqual("dontAsk", argv[argv.index("--permission-mode") + 1])
        bash = [t for t in analys.TILLATNA if t.startswith("Bash")]
        self.assertTrue(all("mandag-sql" in t or "mandag-omspel" in t for t in bash))
        self.assertIn("Read(./.env)", analys.FORBJUDNA)

    def test_svaret_sparas_utan_inledning(self):
        svar = self.kor(stdout=json.dumps({"result": SVAR}), sekunder=60)
        self.assertEqual("klar", svar["status"])
        text = (Path(self.tmp.name) / "2026-12-28-analys.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("## Kort sagt"))

    def test_fel_ger_ingen_fil(self):
        for svar in ({"stdout": ""}, {"stdout": json.dumps({"result": "Tak nått"})},
                     {"timed_out": True},
                     {"stdout": json.dumps({"result": SVAR, "is_error": True})}):
            self.assertEqual("fel", self.kor(**svar)["status"])
        self.assertEqual([], list(Path(self.tmp.name).glob("*-analys.md")))

    def test_sql_nekar_allt_utom_lasning(self):
        store = Storage(Path(self.tmp.name) / "t.db")
        self.addCleanup(store.close)
        self.assertEqual("n\n1", analys.sql(store.conn, "SELECT 1 AS n"))
        for fraga in ("DELETE FROM snapshots", "DROP TABLE snapshots",
                      "ATTACH DATABASE ':memory:' AS x"):
            with self.assertRaises(Exception):
                analys.sql(store.conn, fraga)
        self.assertIn("fler än", analys.sql(
            store.conn, "WITH RECURSIVE t(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM t "
                        "WHERE i<500) SELECT i FROM t"))


if __name__ == "__main__":
    unittest.main()
