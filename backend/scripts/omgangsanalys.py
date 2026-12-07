#!/usr/bin/env python3
"""Löpande strukturell omgångsanalys för avgjorda poolspelsomgångar (read-only).

Fångar strukturella byggarfel (t.ex. kryss-kollaps, 0-X-folkrader, dolda spikar,
tidig död på 12/13 rätt, eller synkfel mellan standard och agent) redan efter
omgång 1–2 i stället för att vänta 40 omgångar på BH-FDR.

Används både av serverns Forskare (via `efteranalys` i roller.py) och av
extern uppföljning (Antigravity). Öppnar alltid databasen med `mode=ro`.

Exempel:
    python backend/scripts/omgangsanalys.py --product europatipset --draw 2631
    python backend/scripts/omgangsanalys.py --latest 4
    python backend/scripts/omgangsanalys.py --since-days 5 --json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Optional

DEFAULT_DB = Path("/Users/saman/spelkompisen/backend/data/stryktips.db")
DEFAULT_PRODUCTS = ("stryktipset", "europatipset")
SIGNS = ("1", "X", "2")

# Prioriterade aktiva konfigurationer att visa först i tabellen
PRIORITY_PREFIXES = (
    "x4-",
    "ph5-v6-x4-",
    "reducedmax-v4-x4-",
    "mathmax-v3-x3-",
    "x3-",
    "ph5-v5-x3-",
    "reducedmax-v3-x3-",
)


def _open_ro(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _poisson_binomial(probs: list[float]) -> list[float]:
    dist = [1.0]
    for p in probs:
        p = max(0.0, min(1.0, p))
        nxt = [0.0] * (len(dist) + 1)
        for j, v in enumerate(dist):
            nxt[j] += v * (1.0 - p)
            nxt[j + 1] += v * p
        dist = nxt
    return dist


def _devig_x_prob(o1: Optional[float], ox: Optional[float], o2: Optional[float]) -> float:
    if o1 and ox and o2 and o1 > 1.0 and ox > 1.0 and o2 > 1.0:
        inv = (1.0 / o1) + (1.0 / ox) + (1.0 / o2)
        if inv > 0:
            return (1.0 / ox) / inv
    return 1.0 / 3.0


def _table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
    ).fetchone()
    return row is not None


def _market_x_probs(
    conn: sqlite3.Connection,
    product: str,
    draw_number: int,
    events: list[sqlite3.Row],
) -> tuple[list[float], str]:
    """Hämta marknadens X-sannolikheter per match (PIT h3 sharp → SVS → startodds)."""
    pit_by_ev: dict[int, sqlite3.Row] = {}
    if _table_exists(conn, "pool_pit_match_features"):
        for r in conn.execute(
            """
            SELECT event_number, p_sharp_x, p_svs_x
            FROM pool_pit_match_features
            WHERE product = ? AND draw_number = ? AND horizon = 'h3'
            ORDER BY feature_version DESC
            """,
            (product, draw_number),
        ).fetchall():
            pit_by_ev.setdefault(r["event_number"], r)

    probs: list[float] = []
    used_pit = 0
    for ev in events:
        pr = pit_by_ev.get(ev["event_number"])
        if pr is not None and pr["p_sharp_x"] is not None:
            probs.append(float(pr["p_sharp_x"]))
            used_pit += 1
        elif pr is not None and pr["p_svs_x"] is not None:
            probs.append(float(pr["p_svs_x"]))
            used_pit += 1
        else:
            probs.append(
                _devig_x_prob(ev["start_odds_one"], ev["start_odds_x"], ev["start_odds_two"])
            )
    source = "pit_h3" if used_pit == len(events) and events else "startodds"
    return probs, source


def _parse_rows(rows_text: str) -> list[str]:
    out: list[str] = []
    for line in (rows_text or "").splitlines():
        cleaned = "".join(ch for ch in line.strip().upper() if ch in SIGNS)
        if cleaned:
            out.append(cleaned)
    return out


def _parse_events_order(raw: Optional[str]) -> list[int]:
    text = (raw or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            vals = json.loads(text)
            return [int(x) for x in vals]
        except (ValueError, TypeError):
            pass
    return [int(x.strip()) for x in text.split(",") if x.strip().isdigit()]


def _analyze_coupon_rows(
    rows: list[str],
    events: list[sqlite3.Row],
    events_order: list[int],
    expected_x: float,
    *,
    is_13: bool,
    config_key: str = "",
) -> dict[str, Any]:
    n_rows = len(rows)
    n_events = len(events)
    if n_rows == 0 or n_events == 0:
        return {"n_rows": 0, "warnings": ["TOM_KUPONG"]}

    ev_by_num = {ev["event_number"]: ev for ev in events}
    ordered_evs = [ev_by_num[num] for num in events_order if num in ev_by_num]
    if len(ordered_evs) != n_events:
        ordered_evs = list(events)

    # 1. Kryssfördelning
    x_counts = Counter(r.count("X") for r in rows)
    avg_x = sum(k * v for k, v in x_counts.items()) / n_rows
    pct_0x = 100.0 * x_counts.get(0, 0) / n_rows
    pct_0_1x = 100.0 * (x_counts.get(0, 0) + x_counts.get(1, 0)) / n_rows
    pct_4plus_x = 100.0 * sum(v for k, v in x_counts.items() if k >= 4) / n_rows
    delta_x = avg_x - expected_x

    # 2. Koncentration & dolda spikar (>= 90 % på ett tecken)
    hard_spikes = []
    missed_hard_spikes = []
    for idx, ev in enumerate(ordered_evs):
        sign_c = Counter(r[idx] for r in rows if idx < len(r))
        top_sign, top_cnt = sign_c.most_common(1)[0]
        share = top_cnt / n_rows
        if share >= 0.90:
            actual = ev["outcome"]
            item = {
                "event": ev["event_number"],
                "match": ev["description"] or f"{ev['home']} - {ev['away']}",
                "sign": top_sign,
                "share_pct": round(share * 100.0, 1),
                "actual": actual,
                "hit": actual == top_sign,
            }
            hard_spikes.append(item)
            if actual in SIGNS and actual != top_sign:
                missed_hard_spikes.append(item)

    # 3. Tidig överlevnad (sorterat på match_start, sedan event_number)
    chrono_indices = sorted(
        range(len(ordered_evs)),
        key=lambda i: (ordered_evs[i]["match_start"] or "9999", ordered_evs[i]["event_number"]),
    )
    row_misses = [0] * n_rows
    dead_top_at: Optional[int] = None
    dead_top_minus_1_at: Optional[int] = None
    early_killers: list[str] = []
    for step, idx in enumerate(chrono_indices, start=1):
        ev = ordered_evs[idx]
        actual = ev["outcome"]
        if actual not in SIGNS:
            continue
        prev_alive_top = sum(1 for m in row_misses if m == 0)
        prev_alive_m1 = sum(1 for m in row_misses if m <= 1)
        for ri, r in enumerate(rows):
            if idx < len(r) and r[idx] != actual:
                row_misses[ri] += 1
        alive_top = sum(1 for m in row_misses if m == 0)
        alive_m1 = sum(1 for m in row_misses if m <= 1)
        if dead_top_at is None and prev_alive_top > 0 and alive_top == 0:
            dead_top_at = step
            early_killers.append(
                f"M{ev['event_number']} ({ev['home']}-{ev['away']}={actual}) slog ut {n_events} rätt (match {step}/{n_events})"
            )
        if dead_top_minus_1_at is None and prev_alive_m1 > 0 and alive_m1 == 0:
            dead_top_minus_1_at = step
            early_killers.append(
                f"M{ev['event_number']} ({ev['home']}-{ev['away']}={actual}) slog ut {n_events - 1} rätt (match {step}/{n_events})"
            )

    # 4. Automatiska strukturella varningsflaggor (endast 13-matchsspel / ev-rader)
    warnings: list[str] = []
    is_mathmax = "mathmax" in config_key
    is_x4 = ("x4-" in config_key) or ("v6-x4" in config_key) or ("v4-x4" in config_key)
    if is_13 and not is_mathmax:
        if abs(delta_x) > 0.45:
            warnings.append(f"VARNING_X_DRIFT (snitt {avg_x:.2f} vs E[X] {expected_x:.2f})")
        if is_x4 and x_counts.get(0, 0) > 0:
            warnings.append(f"VARNING_0X_I_X4 ({x_counts.get(0, 0)} rader med 0 X!)")
        elif pct_0x > 5.0:
            warnings.append(f"VARNING_0X_ANDEL ({pct_0x:.1f}% rader med 0 X)")
        if pct_0_1x > 25.0:
            warnings.append(f"VARNING_LAG_X ({pct_0_1x:.1f}% rader på 0–1 X)")
        if n_rows >= 256 and dead_top_minus_1_at is not None and dead_top_minus_1_at <= 4:
            warnings.append(f"VARNING_TIDIG_DOD (12 rätt borta efter {dead_top_minus_1_at} matcher)")
        if 128 <= n_rows <= 512 and len(hard_spikes) >= 6:
            warnings.append(f"VARNING_HARDA_SPIKAR ({len(hard_spikes)} matcher ≥90% på ett tecken)")

    x_dist = {k: x_counts[k] for k in sorted(x_counts)}
    return {
        "n_rows": n_rows,
        "avg_x": round(avg_x, 2),
        "delta_x": round(delta_x, 2),
        "pct_0x": round(pct_0x, 1),
        "pct_0_1x": round(pct_0_1x, 1),
        "pct_4plus_x": round(pct_4plus_x, 1),
        "x_dist": x_dist,
        "n_hard_spikes": len(hard_spikes),
        "missed_hard_spikes": missed_hard_spikes,
        "dead_top_at": dead_top_at,
        "dead_top_minus_1_at": dead_top_minus_1_at,
        "early_killers": early_killers,
        "warnings": warnings,
    }


def _config_sort_key(config_key: str) -> tuple[int, str]:
    for idx, pref in enumerate(PRIORITY_PREFIXES):
        if config_key.startswith(pref):
            return (idx, config_key)
    return (len(PRIORITY_PREFIXES), config_key)


def analyze_draw(conn: sqlite3.Connection, product: str, draw_number: int) -> dict[str, Any]:
    draw = conn.execute(
        """
        SELECT product, draw_number, draw_state, reg_close_time, net_sale,
               n_events, n_cancelled, jackpot_close
        FROM pool_draw_settlement
        WHERE product = ? AND draw_number = ?
        """,
        (product, draw_number),
    ).fetchone()
    if draw is None:
        raise ValueError(f"Ingen avgjord omgång hittades för {product} {draw_number}.")

    events = conn.execute(
        """
        SELECT event_number, description, home, away, match_start, outcome,
               cancelled, streck_one, streck_x, streck_two,
               start_odds_one, start_odds_x, start_odds_two
        FROM pool_event_settlement
        WHERE product = ? AND draw_number = ?
        ORDER BY event_number ASC
        """,
        (product, draw_number),
    ).fetchall()

    tiers = {
        r["correct"]: {"winners": r["winners"], "amount": r["amount"]}
        for r in conn.execute(
            """
            SELECT correct, winners, amount
            FROM pool_payout_tier
            WHERE product = ? AND draw_number = ?
            ORDER BY correct DESC
            """,
            (product, draw_number),
        ).fetchall()
    }

    actual_signs = "".join(ev["outcome"] or "?" for ev in events)
    actual_counts = Counter(ev["outcome"] for ev in events if ev["outcome"] in SIGNS)
    upsets = []
    for ev in events:
        out = ev["outcome"]
        st_map = {"1": ev["streck_one"], "X": ev["streck_x"], "2": ev["streck_two"]}
        st = st_map.get(out)
        if st is not None and st < 20:
            upsets.append(f"M{ev['event_number']} {ev['home']}-{ev['away']}={out} ({st}%)")

    x_probs, x_source = _market_x_probs(conn, product, draw_number, events)
    expected_x = sum(x_probs)
    pb_dist = _poisson_binomial(x_probs)
    is_13 = (draw["n_events"] or len(events)) > 8

    # Frysta modellsystem (h3 primärt, annars senaste tillgängliga horisont per config)
    ledger_rows = conn.execute(
        """
        SELECT horizon, config_key, code_version, budget, n_rows, cost_kr,
               events_order, rows_text, settled_at, correct_max, correct_dist,
               payout_kr, roi
        FROM pool_system_ledger
        WHERE product = ? AND draw_number = ? AND settled_at IS NOT NULL
        ORDER BY CASE horizon WHEN 'h3' THEN 0 WHEN 'h24' THEN 1 ELSE 2 END, config_key
        """,
        (product, draw_number),
    ).fetchall()

    seen_cfg: set[str] = set()
    systems: list[dict[str, Any]] = []
    for lr in sorted(ledger_rows, key=lambda r: _config_sort_key(r["config_key"])):
        if lr["config_key"] in seen_cfg:
            continue
        seen_cfg.add(lr["config_key"])
        rows = _parse_rows(lr["rows_text"])
        ev_order = _parse_events_order(lr["events_order"])
        diag = _analyze_coupon_rows(
            rows, events, ev_order, expected_x, is_13=is_13, config_key=lr["config_key"]
        )
        systems.append(
            {
                "config_key": lr["config_key"],
                "horizon": lr["horizon"],
                "code_version": lr["code_version"],
                "budget": lr["budget"],
                "cost_kr": lr["cost_kr"],
                "correct_max": lr["correct_max"],
                "correct_dist": json.loads(lr["correct_dist"]) if lr["correct_dist"] else {},
                "payout_kr": lr["payout_kr"],
                "roi": round(lr["roi"] * 100.0, 1) if lr["roi"] is not None else None,
                **diag,
            }
        )

    # Spelade kuponger (Samans egna spelade rader)
    played: list[dict[str, Any]] = []
    if _table_exists(conn, "pool_played_coupon"):
        for pr in conn.execute(
            """
            SELECT id, label, build_kind, strategy, budget, n_rows, cost_kr,
                   events_order, rows_text, code_version, settled_at,
                   correct_max, correct_dist, payout_kr, roi
            FROM pool_played_coupon
            WHERE product = ? AND draw_number = ?
            ORDER BY id ASC
            """,
            (product, draw_number),
        ).fetchall():
            rows = _parse_rows(pr["rows_text"])
            ev_order = _parse_events_order(pr["events_order"])
            diag = _analyze_coupon_rows(
                rows, events, ev_order, expected_x, is_13=is_13, config_key=pr["label"] or ""
            )
            played.append(
                {
                    "id": pr["id"],
                    "label": pr["label"] or pr["build_kind"] or f"kupong #{pr['id']}",
                    "cost_kr": pr["cost_kr"],
                    "code_version": pr["code_version"],
                    "correct_max": pr["correct_max"],
                    "correct_dist": json.loads(pr["correct_dist"]) if pr["correct_dist"] else {},
                    "payout_kr": pr["payout_kr"],
                    "roi": round(pr["roi"] * 100.0, 1) if pr["roi"] is not None else None,
                    **diag,
                }
            )

    # Synkkoll i spelai_pool_proposal (standard vs agent)
    sync_pairs: list[dict[str, Any]] = []
    if _table_exists(conn, "spelai_pool_proposal"):
        by_key: dict[tuple[str, int], dict[str, sqlite3.Row]] = {}
        for sr in conn.execute(
            """
            SELECT horizon, level_kr, role, status, rows_hash, strategy_version
            FROM spelai_pool_proposal
            WHERE product = ? AND draw_number = ?
            ORDER BY horizon, level_kr
            """,
            (product, draw_number),
        ).fetchall():
            by_key.setdefault((sr["horizon"], sr["level_kr"]), {})[sr["role"]] = sr
        for (horizon, level_kr), roles in sorted(by_key.items()):
            std = roles.get("standard")
            ag = roles.get("agent")
            if std and ag:
                same = (std["rows_hash"] == ag["rows_hash"]) and (std["status"] == ag["status"] == "fryst")
                sync_pairs.append(
                    {
                        "horizon": horizon,
                        "level_kr": level_kr,
                        "same": same,
                        "standard_status": std["status"],
                        "agent_status": ag["status"],
                        "standard_ver": std["strategy_version"],
                        "agent_ver": ag["strategy_version"],
                    }
                )

    all_warnings = []
    for s in systems:
        for w in s["warnings"]:
            all_warnings.append(f"{s['config_key']}: {w}")
    for p in played:
        for w in p["warnings"]:
            all_warnings.append(f"spelad#{p['id']} ({p['label']}): {w}")
    sync_diffs = [sp for sp in sync_pairs if not sp["same"]]
    if sync_diffs:
        all_warnings.append(
            f"SYNKAVVIKELSE ({len(sync_diffs)}/{len(sync_pairs)} par i spelai_pool_proposal skiljer sig)"
        )

    return {
        "product": product,
        "draw_number": draw_number,
        "reg_close_time": draw["reg_close_time"],
        "net_sale": draw["net_sale"],
        "n_events": draw["n_events"] or len(events),
        "actual_signs": actual_signs,
        "actual_counts": dict(actual_counts),
        "actual_x": actual_counts.get("X", 0),
        "upsets": upsets,
        "tiers": tiers,
        "expected_x": round(expected_x, 2),
        "expected_x_source": x_source,
        "market_p_x": {i: round(pb_dist[i] * 100.0, 1) for i in range(min(8, len(pb_dist)))},
        "systems": systems,
        "played": played,
        "sync_pairs": sync_pairs,
        "warnings": all_warnings,
    }


def _find_draws(
    conn: sqlite3.Connection,
    products: tuple[str, ...],
    *,
    latest: Optional[int] = None,
    since_days: Optional[int] = None,
) -> list[tuple[str, int]]:
    placeholders = ",".join("?" for _ in products)
    params: list[Any] = list(products)
    where = [
        f"d.product IN ({placeholders})",
        "d.draw_state = 'Finalized'",
        "EXISTS (SELECT 1 FROM pool_system_ledger l WHERE l.product = d.product AND l.draw_number = d.draw_number AND l.settled_at IS NOT NULL)",
    ]
    if since_days is not None:
        cutoff = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=since_days)).isoformat()
        where.append("d.reg_close_time >= ?")
        params.append(cutoff)
    sql = (
        f"SELECT d.product, d.draw_number FROM pool_draw_settlement d "
        f"WHERE {' AND '.join(where)} ORDER BY d.reg_close_time DESC"
    )
    if latest is not None:
        sql += f" LIMIT {int(latest)}"
    return [(r["product"], int(r["draw_number"])) for r in conn.execute(sql, params).fetchall()]


def format_markdown(report: dict[str, Any]) -> str:
    lines: list[str] = []
    prod = report["product"].capitalize()
    lines.append(f"## {prod} omg {report['draw_number']} ({(report['reg_close_time'] or '')[:10]})")
    tier_str = " · ".join(
        f"{c} rätt: {int(t['amount']):,} kr ({t['winners']} st)".replace(",", " ")
        for c, t in sorted(report["tiers"].items(), reverse=True)
    )
    lines.append(
        f"- **Facit:** `{report['actual_signs']}` "
        f"(1: {report['actual_counts'].get('1', 0)}, **X: {report['actual_x']}**, 2: {report['actual_counts'].get('2', 0)}) "
        f"| Marknadens E[#X]: **{report['expected_x']:.2f}** ({report['expected_x_source']})"
    )
    if tier_str:
        lines.append(f"- **Utdelning:** {tier_str}")
    if report["upsets"]:
        lines.append(f"- **Skrällar (<20% streck):** {', '.join(report['upsets'])}")
    if report["warnings"]:
        lines.append(f"- **STRUKTURELLA VARNINGAR ({len(report['warnings'])}):**")
        for w in report["warnings"]:
            lines.append(f"  - ⚠️ {w}")
    else:
        lines.append("- **Strukturella varningar:** Inga (OK)")

    if report["systems"]:
        lines.append("")
        lines.append("| System | Rader | Snitt-X (Δ) | 0 X | 0–1 X | 4+ X | Spikar ≥90% (bom) | Max rätt | Utdelning | ROI |")
        lines.append("|---|---:|---:|---:|---:|---:|---|---:|---:|---:|")
        for s in report["systems"]:
            bom = len(s["missed_hard_spikes"])
            pay = f"{int(round(s['payout_kr'] or 0)):,} kr".replace(",", " ")
            roi = f"{s['roi']:+.1f}%" if s["roi"] is not None else "–"
            lines.append(
                f"| `{s['config_key']}` | {s['n_rows']} | {s['avg_x']:.2f} ({s['delta_x']:+.2f}) "
                f"| {s['pct_0x']:.1f}% | {s['pct_0_1x']:.1f}% | {s['pct_4plus_x']:.1f}% "
                f"| {s['n_hard_spikes']} ({bom}) | {s['correct_max']} | {pay} | {roi} |"
            )

    if report["played"]:
        lines.append("")
        lines.append("### Spelade kuponger")
        for p in report["played"]:
            pay = f"{int(round(p['payout_kr'] or 0)):,} kr".replace(",", " ")
            roi = f"{p['roi']:+.1f}%" if p["roi"] is not None else "–"
            lines.append(
                f"- **#{p['id']} {p['label']}** ({p['n_rows']} rader, {int(round(p['cost_kr']))} kr): "
                f"snitt-X **{p['avg_x']:.2f}** (Δ {p['delta_x']:+.2f}), 0 X: {p['pct_0x']:.1f}%, "
                f"0–1 X: {p['pct_0_1x']:.1f}%, 4+ X: {p['pct_4plus_x']:.1f}%, "
                f"max **{p['correct_max']} rätt**, utdelning {pay} ({roi})."
            )
            for killer in p["early_killers"]:
                lines.append(f"  - Tidig utslagning: {killer}")

    if report["sync_pairs"]:
        n_ok = sum(1 for sp in report["sync_pairs"] if sp["same"])
        lines.append("")
        lines.append(f"- **Synk (standard vs agent):** {n_ok}/{len(report['sync_pairs'])} par identiska.")
        for sp in report["sync_pairs"]:
            if not sp["same"]:
                lines.append(
                    f"  - ⚠️ {sp['horizon']} {sp['level_kr']} kr: "
                    f"std={sp['standard_status']} ({sp['standard_ver']}) vs "
                    f"agent={sp['agent_status']} ({sp['agent_ver']})"
                )
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Strukturell omgångsanalys (read-only).")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB)
    parser.add_argument("--product", type=str, help="En specifik produkt (t.ex. europatipset)")
    parser.add_argument("--draw", type=int, help="Omgångsnummer (tillsammans med --product)")
    parser.add_argument("--latest", type=int, help="Analysera de N senaste avgjorda omgångarna")
    parser.add_argument("--since-days", type=int, help="Analysera alla avgjorda omgångar senaste N dygnen")
    parser.add_argument(
        "--products",
        type=str,
        default=",".join(DEFAULT_PRODUCTS),
        help="Kommaseparerad produktlista för --latest/--since-days",
    )
    parser.add_argument("--json", action="store_true", help="Skriv ut JSON i stället för markdown")
    args = parser.parse_args(argv)

    if not args.db.exists():
        print(f"Databasen hittades inte: {args.db}", file=sys.stderr)
        return 2

    conn = _open_ro(args.db)
    try:
        if args.product and args.draw:
            targets = [(args.product, args.draw)]
        else:
            products = tuple(p.strip() for p in args.products.split(",") if p.strip())
            targets = _find_draws(
                conn,
                products,
                latest=args.latest if (args.latest is not None or args.since_days is None) else None,
                since_days=args.since_days,
            )
            if args.latest is None and args.since_days is None:
                targets = targets[:3]

        reports = [analyze_draw(conn, prod, dn) for prod, dn in targets]
    finally:
        conn.close()

    if args.json:
        print(json.dumps(reports, ensure_ascii=False, indent=2))
    else:
        if not reports:
            print("Inga avgjorda omgångar matchade urvalet.")
        else:
            print("\n\n".join(format_markdown(r) for r in reports))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
