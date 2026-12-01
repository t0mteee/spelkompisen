"""pool-payout-v2 — rättad utdelningsmatematik för en NY förregistrerad PH3-utmanare.

Nattpasset 2026-11-30, WP-E (granskningen spår 3.1). Förregistrering:
docs/ph3-payout-v2-forregistrering.md. INGEN körande byggare eller `config_key` använder
modulen: standarden (PH3) och alla utmanare räknar som förut. Den här modulen är de
rena, testade byggstenarna; en utmanare som använder dem får en ny nyckel och mäts
framåt (≥ 40 parade omgångar, BH-FDR), kohorterna blandas aldrig.

Byggstenar (granskningens punkter):
  (a) `q_miss` — fältträff på en MISSAD match: förr q_i(vår rad), rätt är fältets
      andel på det tecken som faktiskt gick in, givet att vi missade.
  (b) `share_exact` — E[P/(W+1)] = P·(1 − e^−λ)/λ för Poisson-W. Förr P/(λ+1)
      (Jensen: −21 % till −23 % vid λ ∈ [1, 3]).
  (c) `share_with_floor` — Svenska Spels minsta utdelning (15 kr): en vinstnivå där
      utdelningen per rad blir lägre betalas inte (rullar vidare).
  (d) `shrink_streck` — Dirichlet/Laplace-krympning av heltalsstreck mot p.
"""
from __future__ import annotations

import math
from typing import Iterable, Optional

VERSION = "pool-payout-v2"
MIN_PAYOUT_KR = 15.0           # Svenska Spels golv per vinnande rad
SHRINK_ALPHA = 0.10            # förregistrerat mittvärde i [0,05, 0,15]


def q_miss(p: dict[str, float], q: dict[str, float], ours: str) -> float:
    """Fältets förväntade träffandel på en match vi MISSAR.

    q̄ = Σ_{s≠r} p(s)·q(s) / (1 − p(r)): när vi missar gick något annat tecken in, och
    fältet träffar då med sin andel på just det tecknet. Missade matcher är oftast
    favoriter med högt q, så den gamla q(r) underskattade fältets vinnare kraftigt."""
    rest = 1.0 - p.get(ours, 0.0)
    if rest <= 1e-12:
        return 0.0
    return sum(p[s] * q.get(s, 0.0) for s in p if s != ours) / rest


def share_exact(pool: float, lam: float) -> float:
    """E[pool / (W + 1)] för W ~ Poisson(λ): pool·(1 − e^−λ)/λ (λ→0: pool)."""
    if lam <= 1e-12:
        return pool
    return pool * (-math.expm1(-lam)) / lam


def share_plugin(pool: float, lam: float) -> float:
    """Den gamla plug-in-formeln pool/(λ + 1) — bara för jämförelse i tester/ablation."""
    return pool / (lam + 1.0)


def share_with_floor(pool: float, lam: float, min_kr: float = MIN_PAYOUT_KR,
                     max_terms: int = 2000) -> float:
    """E[pool/(W+1) · 1{pool/(W+1) ≥ min_kr}] för W ~ Poisson(λ).

    Utdelning under golvet betalas inte. Summan går över w = 0 … ⌊pool/min_kr⌋ − 1."""
    if pool <= 0:
        return 0.0
    w_max = int(math.floor(pool / min_kr)) - 1
    if w_max < 0:
        return 0.0
    total = 0.0
    log_pmf = -lam                       # log P(W = 0)
    for w in range(min(w_max, max_terms) + 1):
        if w > 0:
            log_pmf += math.log(lam) - math.log(w) if lam > 0 else -math.inf
        if log_pmf == -math.inf:
            break
        total += math.exp(log_pmf) * pool / (w + 1)
    return total


def shrink_streck(q_obs: dict[str, float], p: dict[str, float],
                  alpha: float = SHRINK_ALPHA, eps: float = 1e-4) -> dict[str, float]:
    """q̃ = (1 − α)·q_obs + α·p + ε, normerad. Heltalsstreck (1 % = [0,5, 1,5) %) och
    sent skarpt inflöde gör q_obs brusigt; krympningen mot p tar bort vinnarens förbannelse
    på de minsta strecken."""
    raw = {s: (1 - alpha) * q_obs.get(s, 0.0) + alpha * p.get(s, 0.0) + eps for s in p}
    total = sum(raw.values())
    return {s: v / total for s, v in raw.items()}


def poisson_binomial(probs: Iterable[float]) -> list[float]:
    """Fördelningen för antalet lyckade bland oberoende försök (DP, O(n²))."""
    dist = [1.0]
    for pr in probs:
        nxt = [0.0] * (len(dist) + 1)
        for k, v in enumerate(dist):
            nxt[k] += v * (1 - pr)
            nxt[k + 1] += v * pr
        dist = nxt
    return dist


def field_hits_given_misses(q_hit: list[float], q_missed: list[float]) -> list[float]:
    """Fältradens antal rätt givet vilka matcher VI träffade (q_hit = fältets andel på
    vårt tecken där vi har rätt) och missade (q_missed = `q_miss` per missad match).
    Ger P(fältrad har c rätt) — underlaget för antalet medvinnare på varje nivå."""
    return poisson_binomial([*q_hit, *q_missed])


def expected_winners(n_field_rows: float, dist: list[float], level: int) -> float:
    """λ för en vinstnivå: fältets rader × P(fältrad har exakt `level` rätt)."""
    if level < 0 or level >= len(dist):
        return 0.0
    return n_field_rows * dist[level]


def relative_bias(lam: float) -> Optional[float]:
    """(plug-in − exakt)/exakt för en enhetspott — storleken på Jensen-felet."""
    exact = share_exact(1.0, lam)
    return (share_plugin(1.0, lam) - exact) / exact if exact > 0 else None
