"""Rent läsande änd-till-änd-hälsa för poolinsamlingen.

Källhälsan kan säga att ett anrop lyckades, men Topptipset-felet 2026-08-04
visade att fel anropsväg kan göra det grönt samtidigt som en hel produkt inte
samlas. Den här kontrollen mäter därför artefakterna som faktiskt behövs:
färska hämtningar per produkt, snapshot per öppen omgång, komplett systemfrysning när en horisont
passerat och omprövning av spelade kuponger när deras retry-tid löpt ut.
Sedan 2026-09-24 även två varningar: andelen matcher med FÄRSK Pinnacle
(pool-sharp-freshness-v1) för omgångar som stänger inom 48 h, och ett
styrkeshadow som slutat samla (bytt modellversion).

Ingen nätverkstrafik och inga skrivningar sker här. Rapporten kan därför visas
i UI, köras från ``cli.py kallhalsa`` och testas på en isolerad databas.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Iterable, Optional

from .pool_system_ledger import (FREEZE_HORIZONS, benchmarks_for,
                                 research_families_for)
from .svenskaspel import PRODUCTS
from .vakt import default_status_path as _vakt_status_path

NORMAL_MAX_AGE_MIN = 45
DENSE_MAX_AGE_MIN = 15
DENSE_WITHIN_H = 2.0
FREEZE_GRACE_MIN = 15
SETTLEMENT_GRACE_MIN = 20
# Nattlig databasbackup (scripts/backup_db.py, docs/backup.md, 04:15). Samma
# rot som backup_db.DEFAULT_ROOT — låst av test. 36 h tål en missad natt men
# inte två: en backup som tyst slutar fungera ska synas som styrkeshadowen
# borde ha gjort 2026-08-21.
BACKUP_STATUS_PATH = Path.home() / "Backups" / "spelkompisen" / "status.json"
BACKUP_MAX_AGE_H = 36
# En kopia som bara finns på serverns egen disk skyddar inte mot diskfel eller
# stöld. Två missade GitHub-nätter är ett FEL (röd hälsa och menyrad), inte en
# varning som tyst blir kvar (nattpasset 2026-11-30, WP-A).
BACKUP_NOT_PUSHED_ERROR_H = 48
# Pinnacle-täckning (pool-sharp-freshness-v1) för öppna omgångar som stänger
# inom 48 h: under 70 % matcher med färsk sharp är en varning, aldrig ett fel
# — tidigt saknade priser kan vara Pinnacles eget utbud.
SHARP_COVERAGE_WITHIN_H = 48
SHARP_COVERAGE_MIN_SHARE = 0.70
# Saknas priserna bara för att Pinnacle inte listat matcherna (`not_listed`) är det
# Pinnacles eget utbud så länge mer än 24 h återstår: landslag och lag med en match
# emellan listas ofta först efter den matchen (Europatipset 2613, 2026-10-02: fyra
# måndagsmatcher saknades 45 h före spelstopp medan lagen spelade). Inom 24 h, när
# h24-fångsten görs, varnar det som förut. Tvetydig länk, saknad moneyline och för
# gamla priser varnar inom 48 h som förut.
SHARP_NOT_LISTED_WITHIN_H = 24
# Driftvakten (app/vakt.py, docs/vakt.md) skriver sitt läge var 30:e minut.
# 90 min = två missade körningar plus marginal för den nattliga testsviten
# (upp till 15 min i samma körning).
VAKT_STATUS_PATH = _vakt_status_path()
VAKT_MAX_AGE_MIN = 90


def _at(value) -> Optional[dt.datetime]:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _iso(value: dt.datetime) -> str:
    return value.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _latest_read(store, product: str, draws: list[dict]) -> Optional[dt.datetime]:
    """Senaste lyckade läsning av någon av `draws`, även när inget ändrats.

    `pool_draw_snapshot` skrivs bara när omsättning eller jackpot ändras, så dess
    ålder är inte insamlingens ålder: Topptipset stod still över 45 min 27 gånger
    12–26 december 2026 medan varje varv läste omgången (längsta lucka 30 min).
    `pool_market_capture` får däremot en rad per lyckad läsning. En ändringsrad
    är också en läsning, så den senaste av de två gäller.
    """
    seen = []
    for draw in draws:
        key = (product, draw["draw_number"])
        seen += [_at(value) for value in store.conn.execute(
            "SELECT (SELECT MAX(fetched_at) FROM pool_market_capture "
            "        WHERE product=? AND draw_number=? AND source='svs'), "
            "       (SELECT MAX(fetched_at) FROM pool_draw_snapshot "
            "        WHERE product=? AND draw_number=?)", key + key).fetchone()]
    return max((at for at in seen if at), default=None)


def _issue(issues: list[dict], level: str, product: str, kind: str,
           message: str, draw_number: Optional[int] = None,
           scope: Optional[str] = None, **extra) -> None:
    """`scope="history"` = ett historiskt bortfall (stängd omgång) som inte
    säger något om dagens insamling. Övriga varningar gäller NU."""
    issues.append({"level": level, "product": product, "kind": kind,
                   "draw_number": draw_number, "message": message,
                   **({"scope": scope} if scope else {}), **extra})


def _sharp_coverage(store, product: str, draw: dict,
                    now: dt.datetime) -> Optional[dict]:
    """Andel matcher med färsk sharp enligt pool-sharp-freshness-v1.

    Matchlistan är omgångens egna SvS-snapshots (första snapshoten skriver
    varje match och tecken) — lokalt, inget nätanrop. Saknas snapshots finns
    ingen matchlista; `draw_missing` larmar redan för det."""
    from .pool_sharp_freshness import coverage
    events = [int(row[0]) for row in store.conn.execute(
        "SELECT DISTINCT event_number FROM snapshots "
        "WHERE product=? AND draw_number=?", (product, draw["draw_number"]))]
    if not events:
        return None
    return coverage(store, product, draw["draw_number"], now, events)


def _backup_issues(issues: list[dict], path: Path, now: dt.datetime) -> None:
    """Varna när den nattliga kopian saknas, är gammal eller inte nått GitHub."""
    try:
        status = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        _issue(issues, "warning", "server", "backup_missing",
               "ingen databasbackup har körts (status saknas)")
        return
    except (OSError, ValueError) as exc:
        _issue(issues, "warning", "server", "backup_unreadable",
               f"backupstatus kunde inte läsas ({type(exc).__name__})")
        return
    limit = now - dt.timedelta(hours=BACKUP_MAX_AGE_H)
    error = f" · senaste fel: {status['error']}" if status.get("error") else ""
    last_ok, last_push = _at(status.get("last_ok_at")), _at(status.get("last_pushed_at"))
    if last_ok is None or last_ok < limit:
        when = _iso(last_ok) if last_ok else "aldrig"
        _issue(issues, "warning", "server", "backup_stale",
               f"senaste lyckade databasbackup {when} (gräns {BACKUP_MAX_AGE_H} h){error}",
               last_ok_at=status.get("last_ok_at"))
    elif last_push is None or last_push < limit:
        when = _iso(last_push) if last_push else "aldrig"
        hard = now - dt.timedelta(hours=BACKUP_NOT_PUSHED_ERROR_H)
        level = "error" if last_push is None or last_push < hard else "warning"
        _issue(issues, level, "server", "backup_not_pushed",
               f"databasbackupen har inte nått GitHub sedan {when}{error}",
               last_pushed_at=status.get("last_pushed_at"))


def _vakt_issues(issues: list[dict], path: Path,
                 now: dt.datetime) -> Optional[dict]:
    """Driftvaktens fel och varningar blir issues med `product: "server"`.

    Info-fynd (experimentnoteringar) läggs ALDRIG här: frontendens
    `splitPoolIssues` räknar allt som inte är 'warning' som fel. De returneras
    i stället som `{checked_at, notes}` och visas under `vakt` i /api/health.
    Kända fel (vakten v2: fynd med `kand`, docs/vakt.md) blir inga issues utan
    listas under `vakt.kanda` med orsak, beslut och sista dag."""
    try:
        status = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        _issue(issues, "warning", "server", "vakt_missing",
               "driftvakten har inte körts (vakt.json saknas) — fel i källor, jobb "
               "och tester syns inte förrän den gör det")
        return None
    except (OSError, ValueError) as exc:
        _issue(issues, "warning", "server", "vakt_unreadable",
               f"driftvaktens status kunde inte läsas ({type(exc).__name__})")
        return None
    checked = _at(status.get("checked_at"))
    if checked is None or now - checked > dt.timedelta(minutes=VAKT_MAX_AGE_MIN):
        when = _iso(checked) if checked else "aldrig"
        _issue(issues, "warning", "server", "vakt_stale",
               f"driftvakten kontrollerade senast {when} (gräns {VAKT_MAX_AGE_MIN} min) "
               "— dess fynd nedan kan vara inaktuella",
               checked_at=status.get("checked_at"))
    notes, kanda = [], []
    for finding in status.get("findings") or []:
        if not isinstance(finding, dict):
            continue
        extra = {key: finding.get(key) for key in ("area", "key", "since", "last_seen")
                 if finding.get(key) is not None}
        if finding.get("held") or finding.get("carried"):
            extra["held"] = True
        kand = finding.get("kand")
        if isinstance(kand, dict) and finding.get("level") in ("error", "warning"):
            kanda.append({"kind": finding.get("kind"), "level": finding.get("level"),
                          "message": finding.get("message"), **extra,
                          **{key: kand.get(key) for key in ("varfor", "beslut", "till")}})
            continue
        if finding.get("level") in ("error", "warning"):
            _issue(issues, finding["level"], "server", str(finding.get("kind")),
                   str(finding.get("message") or finding.get("kind")), **extra)
        elif finding.get("level") == "info":
            notes.append({"kind": finding.get("kind"),
                          "message": finding.get("message"), **extra})
    return {"checked_at": status.get("checked_at"), "version": status.get("version"),
            "notes": notes, "kanda": kanda}


def report(store, *, now: Optional[dt.datetime] = None,
           products: Optional[Iterable[str]] = None,
           backup_status_path: Optional[Path] = None,
           vakt_status_path: Optional[Path] = None) -> dict:
    """Kontrollera poolens observerade slutprodukter utan externa anrop.

    `backup_status_path` och `vakt_status_path` skickas av API:t och
    `cli.py kallhalsa` (BACKUP_STATUS_PATH, VAKT_STATUS_PATH). Tester utelämnar
    dem och påverkas då aldrig av maskinens riktiga backup eller driftvakt.
    Med `vakt_status_path` bär svaret även `vakt` (checked_at + info-noteringar)."""
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    chosen = tuple(products or PRODUCTS.keys())
    issues: list[dict] = []
    product_rows: list[dict] = []
    window_start = now - dt.timedelta(hours=6)
    window_end = now + dt.timedelta(days=14)

    for product in chosen:
        draws = []
        for row in store.conn.execute(
                "SELECT draw_number, state, reg_close_time FROM draws "
                "WHERE product=? AND reg_close_time IS NOT NULL "
                "ORDER BY draw_number DESC LIMIT 100", (product,)):
            close = _at(row[2])
            # DB:n innehåller både +02:00 och Z. Jämför därför tolkade tider,
            # aldrig ISO-strängarna lexikografiskt.
            if close and window_start <= close <= window_end:
                draws.append({"draw_number": int(row[0]),
                              "state": row[1], "close": close})
        draws.sort(key=lambda d: d["close"])
        # `Defined` betyder att SvS har annonserat en framtida omgång men ännu
        # inte öppnat odds/streck. Insamlaren kan korrekt inte snapshotta den;
        # hälsan får därför inte kalla den ett bortfall bara för att spelstoppet
        # ligger i framtiden.
        open_draws = [d for d in draws
                      if d["state"] == "Open" and d["close"] > now]
        nearest = open_draws[0] if open_draws else None
        latest = store.conn.execute(
            "SELECT MAX(fetched_at) FROM pool_draw_snapshot WHERE product=?",
            (product,)).fetchone()[0]
        latest_at = _at(latest)
        read_at = _latest_read(store, product, open_draws)
        max_age = (DENSE_MAX_AGE_MIN if nearest and
                   (nearest["close"] - now).total_seconds() / 3600 <= DENSE_WITHIN_H
                   else NORMAL_MAX_AGE_MIN)

        if open_draws and latest_at is None:
            _issue(issues, "error", product, "no_snapshots",
                   "öppna omgångar finns men produkten har inga snapshots")
        elif read_at and (now - read_at).total_seconds() > max_age * 60:
            age = int((now - read_at).total_seconds() // 60)
            _issue(issues, "error", product, "stale_snapshots",
                   f"senaste lyckade hämtning var för {age} min sedan "
                   f"(gräns {max_age} min)")

        for draw in open_draws:
            draw_latest = store.conn.execute(
                "SELECT MAX(fetched_at) FROM pool_draw_snapshot "
                "WHERE product=? AND draw_number=?",
                (product, draw["draw_number"])).fetchone()[0]
            if draw_latest is None:
                _issue(issues, "error", product, "draw_missing",
                       "öppen omgång saknar helt pool-snapshot",
                       draw["draw_number"])
            # Ett cachat Pinnacle-pris är inte ett färskt pris. Analysen och
            # PH3 använder bara det som passerar pool-sharp-freshness-v1 —
            # varna när för lite gör det nära spelstopp.
            if (draw["close"] - now).total_seconds() / 3600 > SHARP_COVERAGE_WITHIN_H:
                continue
            # Pinnacle avstängd (pinnacle.ENABLED, spärrar Sverige sedan
            # 2026-11-05): ingen omgång kan få färsk Pinnacle, så täckningen
            # är ingen varning. SvS-oddsen och Kambis Ö/U bär bygget.
            from . import pinnacle as pinnacle_mod
            if not pinnacle_mod.enabled():
                continue
            cov = _sharp_coverage(store, product, draw, now)
            hours_left = (draw["close"] - now).total_seconds() / 3600
            if (cov and set(cov["reasons"]) == {"not_listed"}
                    and hours_left > SHARP_NOT_LISTED_WITHIN_H):
                continue         # Pinnacle har inte listat matcherna än
            if cov and cov["fresh"] / cov["n"] < SHARP_COVERAGE_MIN_SHARE:
                from .pool_sharp_freshness import reason_label
                reasons = sorted(cov["reasons"].items(),
                                 key=lambda item: (-item[1], item[0]))
                why = " · ".join(f"{reason_label(key)} {n}" for key, n in reasons)
                _issue(issues, "warning", product, "sharp_link_coverage",
                       f"färsk Pinnacle för {cov['fresh']} av {cov['n']} matcher "
                       f"({round(100 * cov['fresh'] / cov['n'])} %, gräns "
                       f"{round(100 * SHARP_COVERAGE_MIN_SHARE)} %) · {why}",
                       draw["draw_number"], fresh=cov["fresh"], n=cov["n"],
                       reasons=cov["reasons"])

        # Kontrollera även nyss stängda omgångar: båda horisonterna ska vara
        # frysta när deras nominella tid plus ett helt tätvarv har passerat.
        benchmark_keys = tuple(b["key"] for b in benchmarks_for(product))
        for draw in draws:
            research_families = research_families_for(
                product, draw["draw_number"])
            for horizon, (minutes, timely_tol) in FREEZE_HORIZONS.items():
                due = draw["close"] - dt.timedelta(minutes=minutes)
                horizon_label = ("3 timmar" if horizon == "h3" else
                                 "20 minuter" if horizon == "m20" else horizon)
                # h3 ligger utanför tvåtimmars-förtätningen och får därför
                # komma vid nästa 30-minutersbasvarv. Den gamla fasta
                # 15-minutersgränsen gav ett falskt rött fönster innan ett
                # helt tillåtet h3-varv hunnit ske. m20 behåller 15 min.
                grace = max(FREEZE_GRACE_MIN, timely_tol)
                if now < due + dt.timedelta(minutes=grace):
                    continue
                def _count(keys: tuple[str, ...]) -> int:
                    if not keys:
                        return 0
                    marks = ",".join("?" for _ in keys)
                    return store.conn.execute(
                        "SELECT COUNT(DISTINCT config_key) FROM pool_system_ledger "
                        "WHERE product=? AND draw_number=? AND horizon=? "
                        f"AND config_key IN ({marks})",
                        (product, draw["draw_number"], horizon, *keys),
                    ).fetchone()[0]

                count = _count(benchmark_keys)
                if count < len(benchmark_keys):
                    closed = draw["close"] <= now
                    level = "warning" if closed else "error"
                    message = (f"{horizon_label} före spelstopp: {count} av "
                               f"{len(benchmark_keys)} testsystem sparades"
                               if closed else
                               f"{horizon} har {count}/{len(benchmark_keys)} "
                               "frysta system")
                    _issue(issues, level, product, "freeze_incomplete", message,
                           draw["draw_number"],
                           scope="history" if closed else None)
                for family, configs in research_families.items():
                    research_keys = tuple(c["key"] for c in configs)
                    research_count = _count(research_keys)
                    if research_count < len(research_keys):
                        closed = draw["close"] <= now
                        level = "warning" if closed else "error"
                        family_label = {
                            "ph5": "PH5",
                            "mathmax": "matematiska 39 366-testet",
                            "reducedmax": "reducerade 20 000-testet",
                            "poolopt": "pooloptimerarens forwardtest",
                        }.get(family, family)
                        message = (
                            f"{horizon_label} före spelstopp: {research_count} "
                            f"av {len(research_keys)} system i {family_label} sparades"
                            if closed else
                            f"{horizon} har {research_count}/{len(research_keys)} "
                            f"frysta system i {family_label}")
                        _issue(
                            issues, level, product,
                            f"{family}_freeze_incomplete",
                            message,
                            draw["draw_number"],
                            scope="history" if closed else None)

        # Scanhintet ska aldrig ligga bakom en omgång som redan observerats.
        if not PRODUCTS.get(product, {}).get("listing", True):
            # `seed_hint` är numera scanANKARET och sänks avsiktligt till
            # lägsta öppna omgång. Här ska det RÅA, monotona högstavärdet
            # jämföras; annars blir ett friskt ankare ett permanent rött larm.
            hint = store.stored_seed(product)
            observed = store.conn.execute(
                "SELECT MAX(draw_number) FROM draws WHERE product=?",
                (product,)).fetchone()[0]
            if observed is not None and (hint is None or hint < int(observed)):
                _issue(issues, "error", product, "seed_behind",
                       f"scanhint {hint or 'saknas'} ligger bakom observerad omgång {observed}")

        product_rows.append({
            "product": product,
            "open_draws": len(open_draws),
            "next_draw": nearest and nearest["draw_number"],
            "next_close": nearest and _iso(nearest["close"]),
            "latest_snapshot": latest_at and _iso(latest_at),
            "latest_read": read_at and _iso(read_at),
            "max_age_minutes": max_age,
        })

    # Ett shadowspår som tyst slutat samla ska synas här, inte bara som
    # "samlar" i en katalog ingen öppnar (poolstyrkan stod still 21/8–24/9).
    # Lokalt: manifestfil + meta + captures, ingen fit och inget nätanrop.
    # En databas där spåret aldrig samlat har inget stopp att larma om.
    try:
        from .pool_strength_shadow import stop_status
        stop = stop_status(store)
        if stop["stopped"] and stop["last_capture_at"]:
            _issue(issues, "warning", "poolstyrka", "strength_shadow_stopped",
                   f"styrkeshadowen (pool-strength-blend-v1) samlar inte: "
                   f"{stop['text']}. Nytt manifest krävs för att samla vidare.",
                   last_capture_at=stop["last_capture_at"],
                   current_model_signal_version=stop["current_model_signal_version"])
    except Exception as exc:  # noqa: BLE001 — hälsan får aldrig fälla /api/health
        _issue(issues, "warning", "poolstyrka", "strength_shadow_unreadable",
               f"styrkeshadowens status kunde inte läsas "
               f"({type(exc).__name__}: {exc})"[:200])

    if backup_status_path is not None:
        _backup_issues(issues, Path(backup_status_path), now)
    vakt = (_vakt_issues(issues, Path(vakt_status_path), now)
            if vakt_status_path is not None else None)

    # En retry-tid är ett löfte från settlementmaskinen. Har den passerat med
    # mer än ett varv utan nytt facit är det en änd-till-änd-lucka, oavsett om
    # själva SvS-anropet senast såg grönt ut.
    for row in store.conn.execute(
            "SELECT c.product, c.draw_number, MAX(l.retry_after) retry_after "
            "FROM pool_played_coupon c "
            "LEFT JOIN pool_draw_settlement s ON s.product=c.product "
            " AND s.draw_number=c.draw_number "
            "LEFT JOIN pool_backfill_log l ON l.product=c.product "
            " AND l.draw_number=c.draw_number "
            "WHERE c.settled_at IS NULL AND s.draw_number IS NULL "
            "GROUP BY c.product, c.draw_number"):
        retry = _at(row[2])
        if retry and now > retry + dt.timedelta(minutes=SETTLEMENT_GRACE_MIN):
            _issue(issues, "error", row[0], "settlement_overdue",
                   f"omprövningstiden passerade {_iso(retry)} utan facit",
                   int(row[1]))

    payload = {
        "status": "error" if any(i["level"] == "error" for i in issues)
        else "ok",
        "checked_at": _iso(now),
        "issues": issues,
        "products": product_rows,
    }
    if vakt_status_path is not None:
        payload["vakt"] = vakt
    return payload


def format_report(payload: dict) -> str:
    out = ["POOLHÄLSA — snapshots, frysningar och settlement", ""]
    for row in payload.get("products") or []:
        latest = row.get("latest_snapshot") or "aldrig"
        read = row.get("latest_read") or "aldrig"
        next_text = (f"nästa {row['next_draw']} stänger {row['next_close']}"
                     if row.get("next_draw") else "ingen öppen omgång")
        out.append(f"  {row['product']:18} {next_text} · hämtad {read} · ändrad {latest}")
    issues = payload.get("issues") or []
    errors = [issue for issue in issues if issue.get("level") == "error"]
    warnings = [issue for issue in issues if issue.get("level") == "warning"]
    history = [issue for issue in warnings if issue.get("scope") == "history"]
    current = [issue for issue in warnings if issue.get("scope") != "history"]
    if not issues:
        out += ["", "  ✓ inga änd-till-änd-luckor upptäckta"]
    for title, mark, group in (("FEL:", "✗", errors), ("VARNINGAR:", "!", current),
                               ("HISTORISKA BORTFALL:", "!", history)):
        if not group:
            continue
        out += ["", f"  {title}"]
        for issue in group:
            draw = f" omg {issue['draw_number']}" if issue.get("draw_number") else ""
            out.append(f"    {mark} {issue['product']}{draw}: {issue['message']}")
    return "\n".join(out)
