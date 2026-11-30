"""Kors-repo-kontrakt: agentens riktiga kod mot facitsidans riktiga schema (WP-C).

Granskningen 2026-11-30: agentens egna tester läste tabeller med påhittade
(svenska) kolumnnamn medan produktionsschemat har engelska, så ett schemabyte här
hade tyst gett tomma kort i agentens app. Här skapas databasen med Spelkompisens
`Storage` + `spelai.schema`, raderna skrivs med produktionens kolumnnamn och
agentens egen python (`~/spel-ai-kompisen/backend/.venv`) läser dem:

- `agent.forslag` på ett riktigt indatapaket → facitsidans `_agent_rows` godkänner
  svaret, och strategin `standard-v1` ger exakt standardens rader.
- `agent_api.db` → körningar, paus, livehistorik (med huvudlina) och kommande stopp.

Hoppas över när agentrepot saknas (t.ex. i GitHubs CI).
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from spelai_fixtur import draw_fixture, lagg_till_omgang, ny_store  # noqa: E402
from app.spelai import frysning, indata  # noqa: E402
from app.spelai.sandbox import AGENT_DIR_DEFAULT, AgentSvar  # noqa: E402

AGENT_PY = AGENT_DIR_DEFAULT / ".venv" / "bin" / "python"
UTC = dt.timezone.utc
CLOSE = dt.datetime(2026, 10, 3, 13, 59, tzinfo=UTC)


def _agent(args: list[str], stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([str(AGENT_PY), "-B", *args], cwd=AGENT_DIR_DEFAULT, input=stdin,
                          capture_output=True, text=True, timeout=170)


@unittest.skipUnless(AGENT_PY.exists(), "agentrepot (spel-ai-kompisen) finns inte här")
class AgentKontraktTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = ny_store(self.tmp)
        self.conn = self.store.conn

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_forslag_pa_riktigt_paket_godkanns_och_ar_standarden(self):
        start, _end = indata.window(CLOSE, "30m")
        observed = start + dt.timedelta(minutes=2)
        draw = draw_fixture(CLOSE, observed, product="topptipset", number=4400, n_events=8)
        lagg_till_omgang(self.store, "topptipset", 4400, CLOSE)
        indata.capture_due(self.store, "topptipset", draw, {}, {}, jackpot=None, now=observed)
        (text,) = self.conn.execute(
            "SELECT payload_json FROM spelai_input WHERE product='topptipset'").fetchone()
        payload = json.loads(text)
        path = Path(self.tmp.name) / "indata.json"
        path.write_text(text, encoding="utf-8")
        proc = _agent(["-m", "agent.forslag", "--indata", str(path), "--nivaer", "256"])
        self.assertEqual(0, proc.returncode, proc.stderr[-2000:])
        svar = AgentSvar("ok", json.loads(proc.stdout))
        rad = frysning._agent_rows(payload, svar)[256]  # noqa: SLF001
        self.assertEqual("fryst", rad.status, rad.reason)
        standard = frysning.build_standard(payload, 256)
        self.assertEqual(standard["rows_hash"], rad.form["rows_hash"])

    def test_agentens_api_laser_produktionens_kolumner(self):
        c = self.conn
        c.execute("INSERT INTO spelai_run (role, task, started_at, ended_at, status, model, "
                  "cost_usd, recorded_at) VALUES ('driften', 'morgonrunda', "
                  "'2026-11-30T06:00:00Z', '2026-11-30T06:04:00Z', 'ok', 'opus', 0.42, "
                  "'2026-11-30T06:04:00Z')")
        c.execute("INSERT INTO spelai_state (key, value, set_at, source) "
                  "VALUES ('paus', '1', '2026-11-30T07:00:00Z', 'webb')")
        prices = [(2.5, "O", 1.95), (2.5, "U", 1.90), (3.5, "O", 3.2), (3.5, "U", 1.3)]
        ids = []
        for line, sign, odds in prices:
            cur = c.execute(
                "INSERT INTO spelai_live_price (match_ref, market, line, sign, odds, market_open, "
                "observed_at, fetched_at, http_age_s, source) VALUES ('1001', 'ou', ?, ?, ?, 1, "
                "'2026-11-30T19:30:00Z', '2026-11-30T19:30:01Z', 1.0, 'kambi')",
                (line, sign, odds))
            ids.append(cur.lastrowid)
        cur = c.execute(
            "INSERT INTO spelai_live_bet (match_ref, minute, score, market, line, sign, odds, "
            "price_id, price_observed_at, stake_kr, model_version, motivation, placed_at) "
            "VALUES ('1001', 60, '1-0', 'ou', 3.5, 'U', 1.3, ?, '2026-11-30T19:30:00Z', 50, "
            "'live-ou-v0.2', 'test', '2026-11-30T19:30:05Z')", (ids[3],))
        c.execute("INSERT INTO spelai_live_result (bet_id, outcome, net_kr, settled_at) "
                  "VALUES (?, 'vinst', 15, '2026-11-30T21:00:00Z')", (cur.lastrowid,))
        c.commit()
        db_path = Path(self.tmp.name) / "spelai.db"
        self.assertTrue(db_path.exists())
        script = (
            "import json, sys\n"
            "from datetime import datetime, timezone\n"
            "from pathlib import Path\n"
            "from agent_api import db\n"
            "conn = db.connect_ro(Path(sys.argv[1]))\n"
            "runs = db.recent_runs(conn)\n"
            "hist = db.live_history(conn)\n"
            "print(json.dumps({'runs': runs, 'paus': db.pause_state(conn),\n"
            "  'kalla': hist['kalla'], 'spel': hist['spel'], 'totalt': hist['totalt'],\n"
            "  'kommande': db.upcoming_draws(conn, datetime(2026, 11, 30, tzinfo=timezone.utc))}))\n")
        proc = _agent(["-c", script, str(db_path)])
        self.assertEqual(0, proc.returncode, proc.stderr[-2000:])
        out = json.loads(proc.stdout)
        (run,) = out["runs"]
        self.assertEqual(("driften", "morgonrunda", "2026-11-30T06:00:00Z", "ok", "opus", 0.42),
                         (run["roll"], run["uppgift"], run["start"], run["status"],
                          run["modell"], run["kostnad_usd"]))
        self.assertIs(True, out["paus"])
        self.assertEqual("ok", out["kalla"])
        (spel,) = out["spel"]
        self.assertEqual(("vinst", 15.0, 50.0, 2.5), (spel["utfall"], spel["netto"],
                                                       spel["insats"], spel["huvudlina"]))
        self.assertIsInstance(out["kommande"], list)


if __name__ == "__main__":
    unittest.main()
