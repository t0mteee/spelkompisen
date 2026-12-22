"""Måndagsrundans analys: en Claude-session läser rapporten och prövar justeringar.

Körs av `cli.py mandag` efter rapporten (app/pool_mandag.py). Sessionen kan bara
läsa: filer i repot, databasen via `cli.py mandag-sql` och omspelet via
`cli.py mandag-omspel`. Svaret sparas som `<datum>-analys.md` bredvid rapporten.
Ingen kod och inga inställningar ändras. Förslagen väntar på Samans ja.
"""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Callable, Optional

from .spelai.genomforande import claude_runner
from .spelai.roller import CLAUDE_BIN, miljo

BACKEND = Path(__file__).resolve().parents[1]
MODELL = "opus"
EFFORT = "high"
MAX_TURNS = 80
TIMEOUT_S = 45 * 60
PYTHON = ".venv/bin/python -B cli.py"
TILLATNA = (f"Bash({PYTHON} mandag-sql *)", f"Bash({PYTHON} mandag-omspel *)",
            "Read", "Grep", "Glob")
FORBJUDNA = ("Read(./.env)", "Read(./.env.*)", "Edit", "Write", "NotebookEdit",
             "WebFetch", "WebSearch", "Task", "Agent")
SQL_MAX_ROWS = 200
SQL_MAX_S = 60


def prompt(rapport: Path) -> str:
    return f"""Du gör måndagsrundans analys för Spelkompisen, Samans verktyg för Stryktipset, Europatipset och Topptipset.

Läs först:
- {rapport} (veckans rapport)
- ../docs/poolmodell-x5.md (hur modellen fungerar och vad som redan är prövat)
- app/pool_v5.py (inställningarna: CALIBRATION, SHRINK, STRECK_WEIGHTS, DEFAULT_VALUE_WEIGHT)
- tidigare analyser i samma mapp (*-analys.md), så att du följer upp dina egna förslag

Uppgiften:
1. Jämför vad testsystemen lovade med vad det blev, och Samans spelade kuponger med standardsystemet på samma omgångar.
2. Leta aktivt efter justeringar. Välj de två eller tre frågor som rapporten pekar på och pröva dem med verktygen nedan.
3. Föreslå högst tre justeringar. Noll är ett bra svar när inget håller.

Verktyg (allt annat är spärrat, och du kan inte ändra något):
- {PYTHON} mandag-sql "SELECT ..."   läser databasen, högst {SQL_MAX_ROWS} rader. Tabeller: pool_system_ledger (testsystem), pool_system_forecast (löften), pool_draw_settlement, pool_payout_tier, pool_event_settlement (facit), snapshots (odds och streck över tid), pool_played_coupon (spelade kuponger). Kolumner: SELECT sql FROM sqlite_master WHERE name='...'
- {PYTHON} mandag-omspel --spel 8 --k 0.5,0.75 --krympning 0.1,0.2 --kryss 0.03,0.1 --rader 256 --dagar 120 --minuter 20   spelar om gamla omgångar med andra inställningar. --spel är 8 (Topptipset) eller 13. Utelämnade reglage behåller dagens värde. Ta en körning i taget; 120 dagar tar någon minut.

Så bedömer du:
- Utfallet i kronor är nästan bara tur på några veckor. Titta i första hand på "värt" (kupongens värde med slutodds och slutstreck) och på fulla potter mot väntat antal.
- En justering kräver minst 100 omgångar, en skillnad med t minst 2,5, och att utfallet inte pekar åt andra hållet. Prövar du många lägen ökar risken att ett ser bra ut av en slump. Säg hur många du prövade.
- Lägre k och lägre krympning ser alltid bättre ut i "värt" men lovar mer än de ger. Föreslå dem bara som testsystem, aldrig som ny standard.
- Ändra aldrig en befintlig inställning eller config_key. En justering blir en ny modellversion eller ett nytt testsystem.

Skriv svaret på enkel svenska för en läsare som inte är statistiker. Korta meningar, inga interna namn på tabeller eller filer utom under "Så görs det". Använd exakt den här uppställningen i Markdown:

## Kort sagt
Två till fyra meningar: gick veckan som väntat, och bör något ändras?

## Vad vi lovade och vad det blev
Högst fem punkter med siffror.

## Dina kuponger
Högst tre punkter. Skriv att inga spelades om det är så.

## Justeringar
Numrerad lista med högst tre. För varje: vad som ändras, vad provet visade (antal omgångar, skillnad per 100 kr), vad som talar emot, och en rad "Så görs det:" med exakt inställning. Inget att ändra: skriv "Inget att ändra den här veckan." och vad du prövade.

## Håll ögonen på
Högst tre punkter till nästa måndag.

Svara bara med rapporten. Avsluta med raden JUSTERINGAR: <antal>"""


def kommando(text: str, claude_bin: Path = CLAUDE_BIN) -> list[str]:
    return [str(claude_bin), "-p", "--model", MODELL, "--effort", EFFORT,
            "--permission-mode", "dontAsk", "--strict-mcp-config",
            "--tools", "Read,Grep,Glob,Bash",
            "--allowedTools", ",".join(TILLATNA),
            "--disallowedTools", ",".join(FORBJUDNA),
            "--output-format", "json", "--max-turns", str(MAX_TURNS), "--", text]


def kor(rapport: Path, *, runner: Optional[Callable] = None) -> dict:
    """Kör sessionen och spara svaret. Ett fel ger en rad om felet, aldrig ett undantag."""
    try:
        svar = (runner or claude_runner())(kommando(prompt(rapport)), BACKEND, miljo(), TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001 — rapporten finns redan, analysen är ett tillägg
        svar = {"stdout": "", "stderr": f"{type(exc).__name__}: {exc}"}
    text, fel = tolka(svar)
    if fel:
        return {"status": "fel", "orsak": fel}
    mal = rapport.with_name(f"{rapport.stem}-analys.md")
    mal.write_text(text + "\n", encoding="utf-8")
    return {"status": "klar", "fil": str(mal), "minuter": round((svar.get("sekunder") or 0) / 60, 1)}


def tolka(svar: dict) -> tuple[str, Optional[str]]:
    """(analysen, None) eller ("", felet)."""
    if svar.get("timed_out"):
        return "", f"tidsgränsen {TIMEOUT_S // 60} min nåddes"
    try:
        data = json.loads(svar.get("stdout") or "")
    except ValueError:
        return "", "inget svar: " + " ".join(str(svar.get("stderr") or "").split())[-300:]
    text = data.get("result") if isinstance(data, dict) else None
    if not isinstance(text, str) or data.get("is_error") or "## Kort sagt" not in text:
        return "", f"ofullständigt svar: {' '.join(str(text or '').split())[:300]}"
    return text[text.index("## Kort sagt"):].strip(), None


# ── sessionens läsverktyg ────────────────────────────────────────────────

_LASER = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
          getattr(sqlite3, "SQLITE_RECURSIVE", 33)}


def sql(conn: sqlite3.Connection, fraga: str, *, max_s: float = SQL_MAX_S) -> str:
    """En SELECT som tabbseparerad text. Allt utom läsning nekas av SQLite."""
    conn.set_authorizer(lambda action, *_: sqlite3.SQLITE_OK if action in _LASER
                        else sqlite3.SQLITE_DENY)
    stopp = time.monotonic() + max_s
    conn.set_progress_handler(lambda: int(time.monotonic() > stopp), 100_000)
    cur = conn.execute(fraga)
    rows = cur.fetchmany(SQL_MAX_ROWS + 1)
    out = ["\t".join(c[0] for c in cur.description or [])]
    out += ["\t".join("" if v is None else str(v)[:400] for v in row) for row in rows[:SQL_MAX_ROWS]]
    if len(rows) > SQL_MAX_ROWS:
        out.append(f"(fler än {SQL_MAX_ROWS} rader, begränsa frågan)")
    return "\n".join(out)
