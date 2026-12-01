"""Härleda 1X2 från asiatisk handikapp (spread) + over/under (total).

När Pinnacle ännu inte öppnat moneyline (1X2) men har spread/total kan vi ändå
uppskatta 1X2 — och, viktigast, fånga hur oddset *rör sig* när linjerna rör sig.

Metod (väletablerad):
  supremacy  = balanserad handikapplinje (där hemma/borta är 50/50) -> förväntad
               måldifferens hemma−borta
  total      = balanserad over/under-linje -> förväntat antal mål
  hemma_xg = (total + supremacy)/2,  borta_xg = (total − supremacy)/2
  Poisson (oberoende lag) -> P(1), P(X), P(2) -> decimalodds
Detta är en uppskattning, inte Pinnacles riktiga 1X2 — markeras som "derived".
"""
from __future__ import annotations

import math
from typing import Optional


def american_to_prob(a: Optional[float]) -> Optional[float]:
    if a is None:
        return None
    return (-a) / (-a + 100) if a < 0 else 100 / (a + 100)


def _cross_at_half(pairs: list[tuple[float, float]]) -> Optional[float]:
    """Linje (x) där sannolikheten (y) korsar 0.5, linjär interpolation."""
    pts = sorted(pairs)
    if not pts:
        return None
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if (y1 - 0.5) * (y2 - 0.5) <= 0 and y2 != y1:
            return x1 + (0.5 - y1) * (x2 - x1) / (y2 - y1)
    return min(pts, key=lambda p: abs(p[1] - 0.5))[0]  # närmast 0.5


def _supremacy(spread_prices: list[dict]) -> Optional[float]:
    """Förväntad måldifferens hemma−borta från spread-marknaderna."""
    pairs = []
    by_line: dict[float, dict] = {}
    for p in spread_prices:
        by_line.setdefault(abs(p["points"]), {})[p["designation"]] = p
    for _, hp in by_line.items():
        if "home" not in hp or "away" not in hp:
            continue
        ph = american_to_prob(hp["home"]["price"])
        pa = american_to_prob(hp["away"]["price"])
        if not ph or not pa:
            continue
        line = hp["home"]["points"]            # hemmalagets handikapp (+ = underdog)
        pairs.append((line, ph / (ph + pa)))   # P(hemma täcker), ökar med line
    if len(pairs) < 2:
        return None
    h_star = _cross_at_half(pairs)             # line där hemma är 50/50
    return None if h_star is None else -h_star  # supremacy = −balanserad linje


def _expected_total(total_prices: list[dict]) -> Optional[float]:
    pairs = []
    by_line: dict[float, dict] = {}
    for p in total_prices:
        by_line.setdefault(p["points"], {})[p["designation"]] = p
    for line, ou in by_line.items():
        if "over" not in ou or "under" not in ou:
            continue
        po = american_to_prob(ou["over"]["price"])
        pu = american_to_prob(ou["under"]["price"])
        if not po or not pu:
            continue
        pairs.append((line, po / (po + pu)))   # P(over), minskar med line
    if len(pairs) < 2:
        return None
    return _cross_at_half(pairs)


def _poisson(k: int, lam: float) -> float:
    return math.exp(-lam) * lam ** k / math.factorial(k)


def goal_expectations(spread_prices: list[dict],
                      total_prices: list[dict]) -> Optional[tuple[float, float]]:
    """Förväntade mål (home_xg, away_xg) ur Pinnacles spread + total.
    Underlag för både derive_1x2 och Bombens resultatmodell (oberoende Poisson)."""
    sup = _supremacy(spread_prices)
    mu = _expected_total(total_prices)
    if sup is None or mu is None or mu <= 0:
        return None
    return max(0.03, (mu + sup) / 2), max(0.03, (mu - sup) / 2)


def derive_1x2(spread_prices: list[dict], total_prices: list[dict],
               max_goals: int = 12) -> Optional[dict]:
    """Returnerar {'1','X','2'} decimalodds eller None om underlag saknas."""
    xg = goal_expectations(spread_prices, total_prices)
    if xg is None:
        return None
    home_xg, away_xg = xg
    ph = pd = pa = 0.0
    home_pmf = [_poisson(i, home_xg) for i in range(max_goals + 1)]
    away_pmf = [_poisson(j, away_xg) for j in range(max_goals + 1)]
    for i in range(max_goals + 1):
        for j in range(max_goals + 1):
            p = home_pmf[i] * away_pmf[j]
            if i > j:
                ph += p
            elif i == j:
                pd += p
            else:
                pa += p
    tot = ph + pd + pa
    if tot <= 0:
        return None
    ph, pd, pa = ph / tot, pd / tot, pa / tot
    if min(ph, pd, pa) <= 0:
        return None
    return {"1": round(1 / ph, 2), "X": round(1 / pd, 2), "2": round(1 / pa, 2)}


# ---------------------------------------------------------------------------
# derive-dc2d-v1 (nattpasset 2026-11-30, WP-D, förregistrerad i
# docs/anchor-v2-forregistrering.md). NY funktion — derive_1x2 ovan står orörd
# för de versioner som redan kör på den.
#
# Felet i den gamla vägen: en balanserad Ö/U-lina är MEDIANEN av målsumman, inte
# medelvärdet, och supremacy ur en balanserad handikapplina är också en median.
# Poisson är skev, så "total = balanserad lina" ger fel μ (typiskt 0,1–0,2 mål).
# Här inverteras modellen i stället: sök (μ_h, μ_a) så att Dixon-Coles-modellens
# EGNA rättvisa sannolikheter för EN handikapplina och EN Ö/U-lina blir exakt
# marknadens devigade. Inga lutningar mellan linor behövs, så det fungerar med
# SBOBET:s AH-huvudlina + Smarkets Ö/U (inga Pinnacle-priser).
# ---------------------------------------------------------------------------
DC2D_VERSION = "derive-dc2d-v1"
DC2D_MAX_GOALS = 12


def dc_grid(mu_h: float, mu_a: float, rho: float,
            max_goals: int = DC2D_MAX_GOALS) -> list[list[float]]:
    """Dixon-Coles-matris P(i, j), normerad (tau-korrektion på 0–1 mål)."""
    hp = [_poisson(i, mu_h) for i in range(max_goals + 1)]
    ap = [_poisson(j, mu_a) for j in range(max_goals + 1)]
    tau = {(0, 0): 1 - mu_h * mu_a * rho, (0, 1): 1 + mu_h * rho,
           (1, 0): 1 + mu_a * rho, (1, 1): 1 - rho}
    grid = [[hp[i] * ap[j] * max(tau.get((i, j), 1.0), 0.0)
             for j in range(max_goals + 1)] for i in range(max_goals + 1)]
    total = sum(map(sum, grid))
    return [[p / total for p in row] for row in grid]


def _half_lines(line: float) -> tuple[float, ...]:
    """Kvartslina → två halvor (−0,75 = −0,5 och −1,0); annars linan själv."""
    if abs(line * 4 - round(line * 4)) < 1e-9 and abs(line * 2 - round(line * 2)) > 1e-9:
        return (line - 0.25, line + 0.25)
    return (line,)


def _two_way_fair(outcome: list[tuple[float, float]]) -> float:
    """[(andel, marginal)] → rättvis tvåvägssannolikhet för "vår" sida, push borträknad.

    Varje halvlina ger vinst om marginal > 0, push om = 0, förlust om < 0. Rättvis
    tvåvägssannolikhet = vinst / (vinst + förlust) med halvorna vägda — samma normering
    som när en boks två priser devigas till q och 1 − q."""
    win = lose = 0.0
    for weight, margin in outcome:
        if margin > 1e-9:
            win += weight
        elif margin < -1e-9:
            lose += weight
    return win / (win + lose) if win + lose > 0 else 0.5


def ah_home_prob(grid: list[list[float]], line: float) -> float:
    """Rättvis P(hemma täcker) för handikapp `line` i hemmalagets tecken (−0,5 = hemma ger)."""
    halves = _half_lines(line)
    win = lose = 0.0
    for i, row in enumerate(grid):
        for j, p in enumerate(row):
            for h in halves:
                margin = (i - j) + h
                share = p / len(halves)
                if margin > 1e-9:
                    win += share
                elif margin < -1e-9:
                    lose += share
    return win / (win + lose) if win + lose > 0 else 0.5


def over_prob(grid: list[list[float]], line: float) -> float:
    """Rättvis P(över `line`) med push borträknad (hel- och kvartslinor)."""
    halves = _half_lines(line)
    win = lose = 0.0
    for i, row in enumerate(grid):
        for j, p in enumerate(row):
            for h in halves:
                share = p / len(halves)
                if i + j > h + 1e-9:
                    win += share
                elif i + j < h - 1e-9:
                    lose += share
    return win / (win + lose) if win + lose > 0 else 0.5


def _bisect(f, lo: float, hi: float, iters: int = 60) -> float:
    """Rot till monoton f på [lo, hi] (f(lo) och f(hi) med olika tecken), annars närmaste kant."""
    flo, fhi = f(lo), f(hi)
    if flo * fhi > 0:
        return lo if abs(flo) < abs(fhi) else hi
    for _ in range(iters):
        mid = (lo + hi) / 2
        fm = f(mid)
        if flo * fm <= 0:
            hi, fhi = mid, fm
        else:
            lo, flo = mid, fm
    return (lo + hi) / 2


def dc_invert(ah_line: float, q_home: float, ou_line: float, q_over: float,
              rho: float = -0.01) -> Optional[tuple[float, float]]:
    """(μ_h, μ_a) så att DC-modellens P(hemma täcker ah_line) = q_home och P(över ou_line)
    = q_over (båda devigade tvåvägssannolikheter). None vid orimlig indata.

    Nästlad bisektion: yttre över totalen μ = μ_h + μ_a (Ö/U), inre över supremacy
    s = μ_h − μ_a (handikapp) vid given total. Båda är monotona i sin parameter."""
    if not (0.02 < q_home < 0.98 and 0.02 < q_over < 0.98):
        return None

    def split(total: float, sup: float) -> tuple[float, float]:
        return max(0.02, (total + sup) / 2), max(0.02, (total - sup) / 2)

    def sup_for(total: float) -> float:
        span = total - 0.04
        return _bisect(lambda s: ah_home_prob(dc_grid(*split(total, s), rho), ah_line) - q_home,
                       -span, span, iters=40)

    total = _bisect(lambda t: over_prob(dc_grid(*split(t, sup_for(t)), rho), ou_line) - q_over,
                    0.2, 7.0, iters=40)
    return split(total, sup_for(total))


def dc_1x2(mu_h: float, mu_a: float, rho: float = -0.01) -> dict[str, float]:
    """Sannolikheter {'1','X','2'} ur DC-matrisen."""
    grid = dc_grid(mu_h, mu_a, rho)
    p1 = sum(p for i, row in enumerate(grid) for j, p in enumerate(row) if i > j)
    px = sum(grid[i][i] for i in range(len(grid)))
    return {"1": p1, "X": px, "2": 1.0 - p1 - px}
