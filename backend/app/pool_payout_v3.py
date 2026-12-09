"""pool-payout-v3 — payout-v2:s utdelningsmodell på x4:s kandidater och X-kvot (13 matcher).

Beslut forskaren-2026-12-09-payout-v2-krysskollaps, val 0. Forskarens strukturprov
visade att payout-v2 på 13 matcher hade samma krysskollaps som x3 (1,15 X per rad mot
marknadens E[#X] 3,09, 23 % rader med 0 X): 13-matchsvägen byggde egna kandidater
(`ev_candidate_signs`, utan model_v3 och X-kvot). Förregistreringen säger att
championens kandidatgenerering ska vara oförändrad, och championen är x4 sedan
2026-12-06. payout-v3 är därför en NY versionerad utmanare:

- **Kandidater:** exakt x4:s (`builder._rank_ev_rows` med model_v3, x_quota och fullt
  3^13-universum, värdevikt 0,5 — samma anrop som `x4-b*-medel`).
- **X-kvot:** x4:s kvoter (`_largest_remainder_quotas` över marknadens P(#X) klippt
  till 1–6 X) som en partitionsmatroid i Lazy Greedy: högst kvoten rader per X-klass.
- **Utdelningsmodell och urval:** oförändrade från payout-v2 (q_miss, exakt Poisson,
  15 kr-golv, Dirichlet-krympning α = 0,10, enhetlig sannolikhetsbas, B = 20 × budget,
  800 deterministiska scenarier seedade på omgången).

Bara 13-matchsspel. payout-v2 fortsätter oförändrad på 8 matcher; dess 13-matchsrader
ligger kvar orörda under sina egna nycklar. Mätning som payout-v2: parat mot
championen, ≥ 40 parade omgångar och BH-FDR 10 % innan något kallas förbättring.
"""
from __future__ import annotations

from typing import Optional

from . import pool_payout_v2 as v2

VERSION = "pool-payout-v3"
VALUE_WEIGHT = 0.5      # x4-b*-medel


def build_payout_v3_rows(analysis, budget: float, plan: Optional[dict],
                         jackpot: float = 0.0, *,
                         bankroll_mult: float = 20.0,
                         n_scenarios: int = 800,
                         seed: Optional[int] = None
                         ) -> tuple[list[tuple[str, ...]], int, float, str]:
    """Bygg payout-v3:s rader. Fel antal matcher eller saknat underlag ⇒ []
    (frysningen hoppar över, aldrig ett delsystem)."""
    from . import builder

    n = len(analysis.matches)
    if n <= 8:
        return [], 0, 0.0, "payout-v3: bara 13-matchsspel"
    row_price = float(analysis.row_price or 1.0)
    try:
        ranked = builder._rank_ev_rows(  # noqa: SLF001 — x4:s enda kandidatväg
            analysis, budget, row_price, VALUE_WEIGHT, plan, jackpot,
            full_universe=True, draw_risk=True, model_v3=True, x_quota=True)
    except ValueError as exc:
        return [], 0, 0.0, f"payout-v3: {exc}"
    target = ranked.target
    raw_pool = [row for _score, _ev, row in ranked.rows]

    # X-kvoten exakt som x4:s urval (`_select_draw_risk_rows`).
    capacities: dict[int, int] = {}
    for row in raw_pool:
        capacities[row.count("X")] = capacities.get(row.count("X"), 0) + 1
    quotas = builder._largest_remainder_quotas(  # noqa: SLF001
        builder._x_quota_weights_13(analysis), target, capacities)  # noqa: SLF001
    if len(raw_pool) <= target:
        return raw_pool, len(raw_pool), len(raw_pool) * row_price, (
            f"{VERSION} (hel x4-kandidatpool)")

    probs, streck, _x_prot = v2._match_probs_and_streck(analysis)  # noqa: SLF001
    turnover = float(analysis.turnover or 0.0)
    pools = {int(lvl): turnover * float(plan["ratio"]) * float(share)
             + (float(jackpot or 0.0) if int(lvl) == n else 0.0)
             for lvl, share in plan["splits"].items()}
    field = max(1.0, turnover / row_price)
    kappa = builder.KAPPA.get(getattr(analysis, "product", "") or "", {})
    cost = target * row_price
    bankroll = max(cost * 1.5, bankroll_mult * budget)

    selected = v2.lazy_greedy_select(
        raw_pool, probs, streck, pools, field, kappa, bankroll - cost, target,
        n_scenarios=n_scenarios,
        seed=(seed if seed is not None
              else (getattr(analysis, "draw_number", 0) or 20261209)),
        class_of=lambda row: row.count("X"), quotas=quotas)
    chosen = [raw_pool[i] for i in selected]
    kvot = ", ".join(f"{x} X: {q}" for x, q in sorted(quotas.items()) if q)
    return chosen, len(chosen), len(chosen) * row_price, (
        f"{VERSION} Lazy Greedy log-nytta på x4:s kandidater ({len(raw_pool)}) "
        f"med x4:s X-kvot ({kvot}; {n_scenarios} scenarier, B={int(bankroll)} kr)")
