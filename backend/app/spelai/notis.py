"""Notiser för facitsidan (designens avsnitt 9) via ntfy.

Ämnet läses ur `SPELAI_NTFY_TOPIC` i gitignorerade `backend/.env`. Saknas det
skickas ingenting — händelsen bokförs ändå i `spelai_event`. Detta återaktiverar
INTE Spelkompisens pausade odds-/signalnotiser (`NTFY_TOPIC`).

* Poolförslag: både 6 h- och 30 min-förslag är tysta när allt går bra
  (Samans order 2026-12-14, ersätter tidigare Topptipset-fönster). Missade
  eller ogiltiga agentförslag aviseras alltid. Frysning, facit och mätning
  är orörda. Regeln gäller i kandidaterna, alltså både ntfy och chattbudet.
* En notis per nytt obesvarat beslut, per genomfört/återställt/misslyckat
  beslut (`ingen_andring` tystas), samt per missat/ogiltigt förslag.
* Tysta timmar 23–07 svensk tid — utom beslut med sista tid. En notis som
  hamnar i tysta timmar skjuts upp (kandidaterna härleds ur tabellerna), den
  försvinner inte; ett förslag vars spelstopp passerat skickas aldrig.
* Rollkörningar (fas F): rutinmässiga `roll_klar` ("allt är ok") aviseras
  inte (Samans order 2026-12-14). Endast `roll_fel` (fel/timeout/avbruten)
  och `kvot_slut` (en gång per dygn) skickar notis. Samma tysta timmar och
  dedup.
* Aldrig rader, insatser eller loggar — bara vad som hänt och en direktlänk.
* Direktlänken (`lank_for`): `SPELAI_NOTIS_LANK` är Spelkompisens BASADRESS
  (port 5175). Beslut och genomförda beslut öppnar `#/beslut/<id>` i
  Spelkompisen; rollfel och kvotslut öppnar `#/agent` i agentens app (5176,
  där hela journalen ligger); missade/ogiltiga poolförslag öppnar `#/pool`
  i agentens app (5176).
* Dedup per händelse-id: `spelai_event.dedup_key = notis:<id>`.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
from typing import Callable, Optional
from urllib.parse import urlsplit

from ..svenskaspel import family_of
from . import nivaer, tillstand
from .tillstand import LOCAL_TZ, iso, utc

TOPIC_ENV = "SPELAI_NTFY_TOPIC"
LINK_ENV = "SPELAI_NOTIS_LANK"
AGENT_APP_PORT = 5176
BESLUT_KINDS = ("beslut", "genomforande")
AGENT_KINDS = ("roll_klar", "roll_fel", "kvot_slut")
POOL_KINDS = ("pool", "missat")
QUIET_FROM, QUIET_TO = 23, 7
LOOKBACK_H = 12
HORISONT_TEXT = {"6h": "förhandsversion 6 h", "30m": "officiellt förslag 30 min"}
ROLL_TEXT = {"motivering": "motivering", "larm": "larmkörning",
             "morgonrunda": "morgonrunda", "forskningspass": "forskningspass",
             "veckogenomgang": "veckogenomgång", "granskning": "granskning",
             "efteranalys": "efteranalys"}
DIGEST_KINDS = ("genomforande", "roll_klar")
DIGEST_MIN = 3          # ≥3 rutin-/genomförandenotiser i samma tick → 1 samlad notis
SAMMANFATTNING_MAX = 360
TYSTA_HORISONTER = ("6h", "30m")    # felfria poolförslag visas bara i appen, aldrig push
TOPPTIPS_FONSTER = (dt.time(12, 0), dt.time(22, 0))   # spelstopp, svensk tid, inklusive
_RAD = re.compile(r"\b[1X2]{8,}\b")

Sender = Callable[[str, str, str, Optional[str]], bool]


def topic() -> Optional[str]:
    from .. import config  # noqa: F401 — laddar backend/.env om den finns
    return os.environ.get(TOPIC_ENV) or None


def tysta_timmar(now: dt.datetime) -> bool:
    hour = now.astimezone(LOCAL_TZ).hour
    return hour >= QUIET_FROM or hour < QUIET_TO


def ntfy_sender(topic_name: str, title: str, message: str,
                link: Optional[str]) -> bool:
    """ntfy:s JSON-publicering — UTF-8 i titeln utan headerkodning."""
    import httpx
    body = {"topic": topic_name, "title": title, "message": message,
            "tags": ["robot"]}
    if link:
        body["click"] = link
    try:
        response = httpx.post("https://ntfy.sh/", json=body, timeout=10)
        return response.status_code < 400
    except Exception:  # noqa: BLE001 — notiser får aldrig fälla tick
        return False


def lank_for(base: Optional[str], item: dict) -> Optional[str]:
    """Notisens direktlänk ur Spelkompisens basadress; None utan giltig bas."""
    if not base:
        return None
    try:
        parts = urlsplit(base.strip())
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not host:
        return None
    kind = item.get("kind")
    if kind in BESLUT_KINDS:
        inbox_id = item.get("inbox_id")
        vy = f"#/beslut/{inbox_id}" if inbox_id is not None else "#/beslut"
        return f"{parts.scheme}://{parts.netloc}/{vy}"
    if kind in AGENT_KINDS:
        return f"{parts.scheme}://{host}:{AGENT_APP_PORT}/#/agent"
    if kind in POOL_KINDS:
        return f"{parts.scheme}://{host}:{AGENT_APP_PORT}/#/pool"
    return f"{parts.scheme}://{host}:{AGENT_APP_PORT}/#/agent"


def _namn(product: str) -> str:
    return nivaer.produktnamn(product)


def aviseras(product: str, horizon: str, close: Optional[dt.datetime]) -> bool:
    """Får ett felfritt poolförslag aviseras? Missade/ogiltiga frågar aldrig här."""
    if horizon in TYSTA_HORISONTER:
        return False
    if family_of(product) == "topptipset":
        if close is None:
            return False                 # okänt spelstopp ligger inte i fönstret
        lokal = close.astimezone(LOCAL_TZ).time().replace(second=0, microsecond=0)
        return TOPPTIPS_FONSTER[0] <= lokal <= TOPPTIPS_FONSTER[1]
    return True


def kandidater(conn, *, now: dt.datetime) -> list[dict]:
    """Notiser som borde finnas, härledda ur tabellerna (dedup sker i skicka)."""
    since = now - dt.timedelta(hours=LOOKBACK_H)
    out: list[dict] = []
    groups: dict[tuple, dict] = {}
    for (product, draw_number, horizon, role, status, frozen_at,
         close_raw) in conn.execute(
            "SELECT product, draw_number, horizon, role, status, frozen_at, "
            "reg_close_time FROM spelai_pool_proposal ORDER BY id DESC LIMIT 2000"):
        frozen = utc(frozen_at)
        if frozen is None or frozen < since:
            continue
        g = groups.setdefault((product, draw_number, horizon), {
            "close": utc(close_raw), "statuses": {"agent": [], "standard": []}})
        g["statuses"][role].append(status)
    for (product, draw_number, horizon), g in groups.items():
        close = g["close"]
        stopp = close.astimezone(LOCAL_TZ).strftime("%H:%M") if close else "?"
        statuses = g["statuses"]
        alla = statuses["agent"] + statuses["standard"]
        namn = f"{_namn(product)} {draw_number}"
        if alla and all(s == "missat" for s in alla):
            out.append({"key": f"missat:{product}:{draw_number}:{horizon}",
                        "kind": "missat", "exempt": False, "close": close,
                        "title": "Poolförslag missat",
                        "message": f"{namn}: {HORISONT_TEXT[horizon]} frystes inte "
                                   f"i tid. Spelstopp {stopp}."})
            continue
        if all(s == "pausad" for s in alla):
            continue
        nivaer = len(statuses["standard"])
        ogiltiga = sum(1 for s in statuses["agent"] if s != "fryst")
        if not ogiltiga and not aviseras(product, horizon, close):
            continue
        extra = (f" Agentens förslag saknas eller är ogiltigt på {ogiltiga} "
                 f"nivå{'er' if ogiltiga != 1 else ''} — standarden visas."
                 if ogiltiga else "")
        out.append({"key": f"pool:{product}:{draw_number}:{horizon}",
                    "kind": "pool", "exempt": False, "close": close,
                    "title": "Poolförslag klart",
                    "message": f"{namn}: {HORISONT_TEXT[horizon]} fryst för "
                               f"{nivaer} nivå{'er' if nivaer != 1 else ''}. "
                               f"Spelstopp {stopp}.{extra}"})
    from . import driftsattning
    for inbox_id, rubrik, varfor, sista, created, alt_json in conn.execute(
            "SELECT id, rubrik, varfor, sista_tid, created_at, alternativ_json "
            "FROM spelai_inbox WHERE typ='beslut' ORDER BY id DESC LIMIT 200"):
        created_at = utc(created)
        if created_at is None or created_at < since:
            continue
        sista_at = utc(sista)
        if sista_at is not None and sista_at < now:
            continue
        if _besvarat(conn, inbox_id):     # redan besvarat i appen: ingen påminnelse
            continue
        try:
            alt = json.loads(alt_json or "[]")
        except ValueError:
            alt = []
        ar_drift = bool(driftsattning.payload_for(alt))
        msg = "Nytt beslut"
        if sista_at is not None:
            msg += f" (svar senast {sista_at.astimezone(LOCAL_TZ).strftime('%d/%m %H:%M')})"
        why = " ".join(_RAD.sub("[rad]", str(varfor or "")).split())
        if len(why) > 220:
            why = why[:219].rstrip() + "…"
        body = f"{msg}: {rubrik[:120]}" + (f"\n{why}" if why else "")
        out.append({"key": f"beslut:{inbox_id}", "kind": "beslut",
                    "inbox_id": inbox_id, "driftsattning": ar_drift,
                    # Driftsättningar väcker aldrig under tysta timmar (23–07).
                    "exempt": (sista_at is not None) and not ar_drift, "close": None,
                    "title": "Nytt beslut", "message": body})
    out.extend(_roll_kandidater(conn, since=since))
    out.extend(_genomforande_kandidater(conn, since=since))
    return out


GENOMFORANDE_TITEL = {"genomfort": "Beslut genomfört", "ingen_andring": "Beslut: ingen ändring",
                      "aterstallt": "Beslut återställt", "misslyckades": "Beslut misslyckades"}


def _besvarat(conn, inbox_id: int) -> bool:
    """Ett beslut med ett giltigt (ej misstänkt, ej bara kommentar) svar."""
    from . import inkorg
    return inkorg._effektivt(conn, inbox_id) is not None


def _genomforande_kandidater(conn, *, since: dt.datetime) -> list[dict]:
    """Automatiskt genomförda beslut (app/spelai/genomforande.py)."""
    out: list[dict] = []
    for at, detail_json, dedup_key in conn.execute(
            "SELECT at, detail_json, dedup_key FROM spelai_event "
            "WHERE kind='genomforande_klar' ORDER BY id DESC LIMIT 100"):
        at_t = utc(at)
        if at_t is None or at_t < since:
            continue
        try:
            detail = json.loads(detail_json or "{}")
        except ValueError:
            detail = {}
        status = str(detail.get("status") or "")
        if detail.get("omforsok") or status == "ingen_andring":
            continue                 # prövas igen eller ingen ändring → tyst
        titel = GENOMFORANDE_TITEL.get(status, "Beslutet kunde inte genomföras")
        rubrik = str(detail.get("rubrik") or detail.get("id") or "")[:120]
        text = " ".join(str(detail.get("sammanfattning") or detail.get("orsak") or "").split())
        commit = str(detail.get("commit") or "")[:7]
        message = f"{rubrik}: {text[:SAMMANFATTNING_MAX]}" if text else rubrik
        if commit:
            message += f" (commit {commit})"
        out.append({"key": "genomforande:" + dedup_key.split(":", 1)[1],
                    "kind": "genomforande", "inbox_id": detail.get("inbox_id"),
                    "exempt": False, "close": None,
                    "title": titel, "message": message})
    return out


def _roll_kandidater(conn, *, since: dt.datetime) -> list[dict]:
    """Rollkörningarnas notiser ur journalen (app/spelai/roller.py).

    Rutinmässiga `roll_klar` ("allt är ok") skickar inga notiser — endast
    faktiska fel (`roll_fel`) och när dagens tak nåtts (`kvot_slut`).
    """
    out: list[dict] = []
    for at, kind, ref, detail_json, dedup_key in conn.execute(
            "SELECT at, kind, ref, detail_json, dedup_key FROM spelai_event "
            "WHERE kind IN ('roll_fel', 'kvot_slut') "
            "ORDER BY id DESC LIMIT 200"):
        at_t = utc(at)
        if at_t is None or at_t < since:
            continue
        try:
            detail = json.loads(detail_json or "{}")
        except ValueError:
            detail = {}
        if kind == "kvot_slut":
            out.append({"key": f"kvot_slut:{ref}", "kind": "kvot_slut",
                        "exempt": False, "close": None,
                        "title": "Agenten: dagens tak nått",
                        "message": f"{detail.get('anvanda')} av {detail.get('tak')} "
                                   "körningar använda i dag. Väntande körningar "
                                   "får vänta till i morgon."})
            continue
        ref = ref or ""
        typ = str(detail.get("typ") or ref.split(":", 1)[0])
        text = ROLL_TEXT.get(typ, typ or "körning")
        vad = ref.split(":", 1)[1] if ":" in ref else ref
        key = "roll:" + (dedup_key.split(":", 1)[1] if dedup_key else ref)
        if detail.get("status") == "timeout":
            hur, titel = "nådde tidsgränsen", "avbröts"
        elif detail.get("avbruten"):
            hur, titel = "avbröts innan den var klar", "avbröts"
        else:
            hur, titel = "misslyckades", "misslyckades"
        out.append({"key": key, "kind": "roll_fel", "exempt": False,
                    "close": None, "title": f"Agenten: {text} {titel}",
                    "message": f"{text.capitalize()} {vad} {hur}. "
                               "Öppnar Agent-fliken (Journal)."})
    return out


def skicka(conn, *, now: dt.datetime, sender: Optional[Sender] = None,
           topic_name: Optional[str] = None, link: Optional[str] = None) -> dict:
    """Skicka nya notiser. `sender` injiceras i testerna; i drift ntfy.

    Om ≥ DIGEST_MIN rutin-/genomförandenotiser (eller ≥ DIGEST_MIN driftsättningsbeslut)
    samlas i samma tick (t.ex. efter tysta timmar) skickas EN samlad notis istället
    för en skur av separata ping, och alla ingående nycklar dedup-bokförs."""
    report = {"skickade": 0, "uppskjutna": 0, "utan_amne": 0, "fel": 0}
    link = link if link is not None else (os.environ.get(LINK_ENV) or None)
    quiet = tysta_timmar(now)
    ready: list[dict] = []
    for item in kandidater(conn, now=now):
        dedup = f"notis:{item['key']}"
        if tillstand.har_handelse(conn, dedup):
            continue
        if item["close"] is not None and item["close"] <= now:
            continue     # spelstoppet har passerat — notisen har inget värde
        if quiet and not item["exempt"]:
            report["uppskjutna"] += 1
            continue
        ready.append(item)

    def _send_one(item: dict) -> None:
        dedup = f"notis:{item['key']}"
        detail = {"kind": item["kind"], "title": item["title"]}
        if not topic_name:
            tillstand.logga(conn, "notis", item["key"],
                            {**detail, "skickad": False, "orsak": "ämne saknas"},
                            now=now, dedup_key=dedup)
            report["utan_amne"] += 1
            return
        ok = (sender or ntfy_sender)(topic_name, item["title"], item["message"],
                                     lank_for(link, item))
        if ok:
            tillstand.logga(conn, "notis", item["key"], {**detail, "skickad": True},
                            now=now, dedup_key=dedup)
            report["skickade"] += 1
        else:
            tillstand.logga(conn, "notis_fel", item["key"], detail, now=now)
            report["fel"] += 1

    def _send_digest(items: list[dict], title: str, kind_for_link: str) -> None:
        if not topic_name:
            for item in items:
                _send_one(item)
            return
        lines = [f"• {it['title']}: {it['message'][:90]}" for it in items[:8]]
        if len(items) > 8:
            lines.append(f"… och {len(items) - 8} till.")
        body = "\n".join(lines)
        ok = (sender or ntfy_sender)(
            topic_name, title, body,
            lank_for(link, {"kind": kind_for_link, "inbox_id": None}))
        for item in items:
            dedup = f"notis:{item['key']}"
            detail = {"kind": item["kind"], "title": item["title"], "samlad": True}
            if ok:
                tillstand.logga(conn, "notis", item["key"],
                                {**detail, "skickad": True},
                                now=now, dedup_key=dedup)
            else:
                tillstand.logga(conn, "notis_fel", item["key"], detail, now=now)
        if ok:
            report["skickade"] += 1
        else:
            report["fel"] += len(items)

    rutin = [it for it in ready if it["kind"] in DIGEST_KINDS]
    drift_beslut = [it for it in ready if it.get("driftsattning")]
    bundled_keys: set[str] = set()
    if len(rutin) >= DIGEST_MIN:
        bundled_keys.update(it["key"] for it in rutin)
    if len(drift_beslut) >= DIGEST_MIN:
        bundled_keys.update(it["key"] for it in drift_beslut)

    for item in ready:
        if item["key"] not in bundled_keys:
            _send_one(item)
    if len(drift_beslut) >= DIGEST_MIN:
        _send_digest(drift_beslut,
                     f"{len(drift_beslut)} driftsättningar väntar", "beslut")
    if len(rutin) >= DIGEST_MIN:
        has_beslut = any(it["kind"] == "genomforande" for it in rutin)
        _send_digest(rutin, f"Agenten: {len(rutin)} händelser",
                     "genomforande" if has_beslut else "roll_klar")
    return report


def testnotis(conn, *, now: dt.datetime, sender: Optional[Sender] = None,
              topic_name: Optional[str] = None, link: Optional[str] = None,
              inbox_id: Optional[int] = None) -> dict:
    """En testnotis med beslutssidans länk (`cli.py spelai-testnotis`).

    Bokförs i journalen som `notis_test` med adressen, så att det syns vilken
    länk som provades och om ntfy tog emot den. Ingen dedup: varje prov räknas."""
    link = link if link is not None else (os.environ.get(LINK_ENV) or None)
    url = lank_for(link, {"kind": "beslut", "inbox_id": inbox_id})
    detail = {"lank": url, "bas": link, "skickad": False}
    if not topic_name:
        detail["orsak"] = "ämne saknas"
    elif not url:
        detail["orsak"] = f"{LINK_ENV} saknas eller är ogiltig"
    else:
        detail["skickad"] = bool((sender or ntfy_sender)(
            topic_name, "Testnotis",
            "Tryck här: länken ska öppna beslutssidan i Spelkompisen "
            "(Tailscale behöver vara på i telefonen).", url))
        if not detail["skickad"]:
            detail["orsak"] = "ntfy svarade inte"
    tillstand.logga(conn, "notis_test", str(inbox_id) if inbox_id else None,
                    detail, now=now)
    return detail
