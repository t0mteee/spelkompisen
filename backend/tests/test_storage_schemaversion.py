"""Storage.__init__ (nattpasset 2026-11-30, WP-B): schemat körs bara vid ny
schemaversion, och en testkörning stoppas mot produktionsdatabasen."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import storage
from app.storage import SCHEMA_VERSION, Storage


class SchemaVersionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "t.db"

    def tearDown(self):
        self.tmp.cleanup()

    def test_stamplas_och_ddl_hoppas_over_nasta_gang(self):
        Storage(self.path).close()
        conn = sqlite3.connect(self.path)
        self.assertEqual(SCHEMA_VERSION, conn.execute("PRAGMA user_version").fetchone()[0])
        conn.close()
        statements = []
        real_connect = sqlite3.connect

        def tracing(*args, **kwargs):
            c = real_connect(*args, **kwargs)
            c.set_trace_callback(statements.append)
            return c

        with mock.patch.object(storage.sqlite3, "connect", side_effect=tracing):
            Storage(self.path).close()
        self.assertFalse([s for s in statements if s.startswith(("ALTER", "UPDATE", "CREATE"))])

    def test_annan_version_kor_schemat_igen(self):
        Storage(self.path).close()
        conn = sqlite3.connect(self.path)
        conn.execute("DROP TABLE meta")
        conn.commit()
        conn.close()
        Storage(self.path).close()           # samma version: inget återskapas
        conn = sqlite3.connect(self.path)
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
        self.assertNotIn("meta", names)
        conn.execute("PRAGMA user_version=1")
        conn.commit()
        conn.close()
        store = Storage(self.path)            # ny version: schemat körs igen
        try:
            names = {r[0] for r in store.conn.execute("SELECT name FROM sqlite_master")}
            self.assertIn("meta", names)
            self.assertEqual(SCHEMA_VERSION,
                             store.conn.execute("PRAGMA user_version").fetchone()[0])
        finally:
            store.close()

class ProdGuardTests(unittest.TestCase):
    def test_testkorning_mot_prod_stoppas(self):
        with self.assertRaises(RuntimeError):
            storage._guard_tests_against_prod(storage.PROD_DB, read_only=False)

    def test_skrivskyddat_och_annan_fil_ar_tillatet(self):
        storage._guard_tests_against_prod(storage.PROD_DB, read_only=True)
        storage._guard_tests_against_prod(Path("/tmp/annan.db"), read_only=False)


if __name__ == "__main__":
    unittest.main()
