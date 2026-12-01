"""Retroaktiv PIT-ablation för `pool-payout-v2` mot championen (`dr1-b256-medel`).

Read-only mot stryktips.db (`Storage(read_only=True)`). Bygger om frysta
30m-indatapaket (spelai_input) före 2026-12-01 och jämför championen mot
`pool_payout_v2.build_payout_v2_rows` på kontrafaktisk utdelning (PH1-facit).
Beskrivande diagnostik — väljer aldrig parametrar (α=0,10, B=20×budget är frysta).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import main as main_mod, pool_payout_v2, pool_settlement, pool_system_ledger
from app.spelai import frysning
from app.storage import Storage

CUTOFF = "2026-12-01T00:00:00Z"


def run(db_path: Path | None = None, limit: int = 80) -> dict:
    db_file = db_path or (Path(__file__).resolve().parents[1] / "data" / "stryktips.db")
    store = Storage(db_file, read_only=True)
    try:
        rows = store.conn.execute(
            "SELECT product, draw_number, horizon, payload_json, captured_at "
            "FROM spelai_input WHERE horizon='30m' AND captured_at < ? "
            "AND product IN ('stryktipset','europatipset','topptipset','topptipsetextra','topptipsetstryk') "
            "ORDER BY id DESC LIMIT ?",
            (CUTOFF, limit)).fetchall()
        bench_champ = next(b for b in pool_system_ledger.BENCHMARKS
                           if b["key"] == pool_system_ledger.CHAMPION_KEY)
        per_prod: dict[str, list[dict]] = {}
        for r in rows:
            product, draw_nr = r["product"], int(r["draw_number"])
            if not pool_settlement.is_settled(store, product, draw_nr):
                continue
            payload = json.loads(r["payload_json"])
            analysis, jp = frysning.analysis_from_payload(payload)
            if not analysis or not analysis.matches:
                continue
            events = [m.event_number for m in analysis.matches]
            plan = pool_system_ledger._prize_plan(product)
            champ_rows, _, champ_cost, _ = pool_system_ledger.build_config_rows(
                analysis, bench_champ, "30m", plan, jp)
            v2_rows, _, v2_cost, _ = pool_payout_v2.build_payout_v2_rows(
                analysis, 256.0, plan, jackpot=jp)
            c_res = pool_system_ledger.counterfactual_settle(
                store, product, draw_nr, events, champ_rows, champ_cost)
            v_res = pool_system_ledger.counterfactual_settle(
                store, product, draw_nr, events, v2_rows, v2_cost)
            if not c_res or not v_res or not c_res["complete"] or not v_res["complete"]:
                continue
            champ_set = {tuple(x) for x in champ_rows}
            v2_set = {tuple(x) for x in v2_rows}
            overlap = len(champ_set & v2_set) / max(1, len(v2_set))
            per_prod.setdefault(product, []).append({
                "draw": draw_nr,
                "champ_cost": champ_cost, "champ_pay": float(c_res["payout"] or 0.0),
                "champ_best": int(c_res["correct_max"] or 0),
                "v2_cost": v2_cost, "v2_pay": float(v_res["payout"] or 0.0),
                "v2_best": int(v_res["correct_max"] or 0),
                "overlap": round(overlap, 3),
            })
        return per_prod
    finally:
        store.close()


def format_md(per_prod: dict[str, list[dict]]) -> str:
    lines = [
        "# Retroaktiv PIT-ablation: `pool-payout-v2` mot champion (`dr1-b256-medel`)",
        "",
        f"Underlag: frysta 30m-indatapaket (`spelai_input`) före `{CUTOFF}`, rättade kontrafaktiskt mot PH1-facit.",
        "Beskrivande kontroll (parametrar α = 0,10 och B = 20 × budget är förregistrerade, aldrig optimerade här).",
        "",
        "| Produkt | Omgångar | Champ insats | Champ utd. | Champ ROI | v2 insats | v2 utd. | v2 ROI | Medel-överlapp | v2 ≥ Champ rätt |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    tot_cc = tot_cp = tot_vc = tot_vp = 0.0
    tot_n = 0
    for prod, items in sorted(per_prod.items()):
        n = len(items)
        cc = sum(x["champ_cost"] for x in items)
        cp = sum(x["champ_pay"] for x in items)
        vc = sum(x["v2_cost"] for x in items)
        vp = sum(x["v2_pay"] for x in items)
        ov = sum(x["overlap"] for x in items) / n
        ge = sum(1 for x in items if x["v2_best"] >= x["champ_best"])
        tot_n += n; tot_cc += cc; tot_cp += cp; tot_vc += vc; tot_vp += vp
        lines.append(
            f"| {prod} | {n} | {cc:.0f} kr | {cp:.0f} kr | {(cp/cc - 1)*100:+.1f} % "
            f"| {vc:.0f} kr | {vp:.0f} kr | {(vp/vc - 1)*100:+.1f} % | {ov*100:.0f} % | {ge}/{n} |")
    if tot_n:
        lines.append(
            f"| **Totalt** | **{tot_n}** | **{tot_cc:.0f} kr** | **{tot_cp:.0f} kr** "
            f"| **{(tot_cp/tot_cc - 1)*100:+.1f} %** | **{tot_vc:.0f} kr** | **{tot_vp:.0f} kr** "
            f"| **{(tot_vp/tot_vc - 1)*100:+.1f} %** | – | – |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    data = run()
    print(format_md(data))
