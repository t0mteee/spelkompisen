"""Poolmodell x5 (2026-12-22): rätt sannolikhet, rätt streck, rätt pott.

Tre fel i x4 och tidigare rättas (docs/poolmodell-x5.md):

1. SANNOLIKHETEN. Krysset är underprissatt i Svenska Spels odds (24,75 % mot
   utfall 25,94 %, n = 30 560 matcher). `calibrate` lägger tillbaka det. Dessutom
   krymps sannolikheten en bit mot strecken: byggaren väljer de rader där modellen
   och folket är MEST oense, och just där är modellen oftast fel (vinnarens
   förbannelse). Krympningen är vald så att väntad återbetalning stämmer med utfall.
2. STRECKET. x4 räknade på strecken vid bygget. Folket spelar mest på slutet och
   rättar då till de värden vi såg. `forecast_streck` prognostiserar
   slutstrecket ur odds, streck nu och tid kvar.
3. RADVALET. Ingen X-kvot och inget X-golv. Kvoten tvingade ut raderna över 1–6
   kryss och sänkte chansen till 13 rätt med en tredjedel utan mätbart mervärde.
   Kryssen kommer i stället med för att deras sannolikhet är rätt.

Radvalet är exakt: alla 3^8 respektive 3^13 rader prövas mot
P(rad)^(1+k) × väntad utdelning, k = 2·(1 − värdevikt).

Konstanterna är låsta under MODEL_VERSION. Nya värden = ny version och nya
config_key:er, aldrig en ändring här.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import heapq
import math
import random
from dataclasses import replace
from typing import Optional

SIGNS = ("1", "X", "2")
MODEL_VERSION = "pool-x5-v1"
DEFAULT_VALUE_WEIGHT = 0.75     # k = 0,5

# p ∝ p_devig^a · exp(b·[tecken = X]). (a, b) skattade på 30 560 matcher med
# Svenska Spels odds resp. 44 231 matcher med Pinnacles stängning.
CALIBRATION = {"odds": (1.02, 0.063), "sharp": (1.03, 0.03)}
# p_eff ∝ p^(1−w) · q_slut^w. Vald där väntat = utfall: 765 Topptips- och
# 329 trettonmatchsomgångar med stängningsodds.
SHRINK = {"8": 0.15, "13": 0.20}
# Slutstreck: ln q_slut = a·ln p + b·ln q_nu + c·[X], per familj och minuter
# kvar. Tränad på alla avgjorda omgångar med streckserie till 2026-12-21;
# strukturen är prövad på 191 senare omgångar än träningen (felet mot
# slutstrecket sjönk med 65–75 % i alla fönster 20–180 min).
STRECK_WEIGHTS = {
    "8": ((0, 0.0, 1.0, 0.0), (10, 0.220, 0.749, -0.015), (20, 0.246, 0.717, -0.018),
          (30, 0.266, 0.694, -0.019), (45, 0.283, 0.672, -0.020), (60, 0.299, 0.653, -0.021),
          (90, 0.320, 0.629, -0.020), (120, 0.346, 0.599, -0.020), (180, 0.374, 0.569, -0.021),
          (240, 0.399, 0.544, -0.020), (360, 0.440, 0.506, -0.015), (720, 0.590, 0.387, -0.001),
          (1440, 0.764, 0.253, 0.010)),
    "13": ((0, 0.0, 1.0, 0.0), (10, 0.172, 0.832, -0.010), (20, 0.258, 0.754, -0.011),
           (30, 0.299, 0.713, -0.014), (45, 0.352, 0.665, -0.014), (60, 0.378, 0.642, -0.013),
           (90, 0.404, 0.617, -0.014), (120, 0.432, 0.594, -0.012), (180, 0.456, 0.575, -0.011),
           (240, 0.485, 0.554, -0.009), (360, 0.531, 0.525, -0.004), (720, 0.631, 0.450, 0.0),
           (1440, 0.706, 0.398, 0.004)),
}
Q_FLOOR = 0.005                 # heltalsstreck: 0 % betyder "under en halv"
MIN_DIVIDEND_KR = 15.0          # Svenska Spel betalar inte ut lägre belopp
LOWER_TIER_SAMPLES = 3000


def family(n_matches: int) -> str:
    return "8" if n_matches <= 8 else "13"


def minutes_left(close_iso: Optional[str], now: Optional[dt.datetime] = None) -> float:
    """Minuter till spelstopp, aldrig negativt. Okänt stopp räknas som nu."""
    if not close_iso:
        return 0.0
    try:
        close = dt.datetime.fromisoformat(str(close_iso).replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    if close.tzinfo is None:
        close = close.replace(tzinfo=dt.timezone.utc)
    now = now or dt.datetime.now(dt.timezone.utc)
    return max(0.0, (close - now).total_seconds() / 60.0)


def _norm(values) -> tuple[float, float, float]:
    total = sum(values)
    return tuple(v / total for v in values)


def calibrate(p: tuple[float, float, float], source: str = "odds",
              kryss: Optional[float] = None) -> tuple[float, float, float]:
    """Rätta marknadens devigade sannolikhet, framför allt för krysset."""
    a, b = CALIBRATION[source]
    b = b if kryss is None else kryss
    return _norm([max(v, 1e-6) ** a * (math.exp(b) if i == 1 else 1.0)
                  for i, v in enumerate(p)])


def streck_weights(minutes: float, fam: str) -> tuple[float, float, float]:
    """Vikterna interpolerade över log(1 + minuter), konstanta efter ett dygn."""
    knots = STRECK_WEIGHTS[fam]
    if minutes >= knots[-1][0]:
        return knots[-1][1:]
    x = math.log1p(max(0.0, minutes))
    for low, high in zip(knots, knots[1:]):
        if minutes <= high[0]:
            x0, x1 = math.log1p(low[0]), math.log1p(high[0])
            t = (x - x0) / (x1 - x0)
            return tuple(u + t * (v - u) for u, v in zip(low[1:], high[1:]))
    return knots[-1][1:]


def forecast_streck(p, q, minutes: float, fam: str) -> tuple[float, float, float]:
    """Väntat slutstreck (andelar) ur kalibrerad sannolikhet och streck nu."""
    a, b, c = streck_weights(minutes, fam)
    return _norm([pi ** a * qi ** b * (math.exp(c) if i == 1 else 1.0)
                  for i, (pi, qi) in enumerate(zip(p, q))])


def shrink(p, q_final, w: float) -> tuple[float, float, float]:
    """Dra sannolikheten en bit mot folkets: p^(1−w) · q^w."""
    return _norm([pi ** (1.0 - w) * qi ** w for pi, qi in zip(p, q_final)])


def match_model(match, minutes: float, fam: str, *, w: Optional[float] = None,
                kryss: Optional[float] = None) -> Optional[dict]:
    """{p, p_market, q_now, q_final} per match, eller None utan underlag.
    `w` och `kryss` ersätter SHRINK och kryssrättningen, bara för omspel."""
    outcomes = [match.outcomes[s] for s in SIGNS]
    streck = [o.streck for o in outcomes]
    q_now = (_norm([max(float(v or 0) / 100.0, Q_FLOOR) for v in streck])
             if any(streck) else None)
    sharp = [o.sharp_prob for o in outcomes]
    fair = [o.fair_prob for o in outcomes]
    if all(v is not None for v in sharp):
        p, has_odds = calibrate(_norm(sharp), "sharp", kryss), True
    elif all(v is not None for v in fair):
        has_odds = getattr(match, "prob_source", "odds") != "streck"
        p = calibrate(_norm(fair), "odds", kryss) if has_odds else _norm(fair)
    elif q_now:
        p, has_odds = q_now, False
    else:
        return None
    if q_now is None:
        q_now = q_final = p
    else:
        q_final = forecast_streck(p, q_now, minutes, fam) if has_odds else q_now
    return {"p": shrink(p, q_final, SHRINK[fam] if w is None else w), "p_market": p, "q_now": q_now, "q_final": q_final}


def prepare(analysis, minutes: Optional[float] = None, now: Optional[dt.datetime] = None):
    """Kopia av analysen med x5:s sannolikhet och väntat slutstreck.

    Alla byggare och all värdering läser `fair_prob` och `streck`; därför byts
    just de fälten i kopian och originalet lämnas orört. `sharp_prob` nollas:
    den är redan inräknad."""
    if minutes is None:
        minutes = minutes_left(analysis.reg_close_time, now)
    fam = family(len(analysis.matches))
    matches = []
    for match in analysis.matches:
        model = match_model(match, minutes, fam)
        if model is None:
            matches.append(match)
            continue
        outcomes = {}
        for i, sign in enumerate(SIGNS):
            p, q = model["p"][i], 100.0 * model["q_final"][i]
            outcomes[sign] = replace(
                match.outcomes[sign], fair_prob=p, streck=q, value=100.0 * p - q,
                sharp_prob=None, sharp_odds=None, value_sharp=None, edge_vs_ss=None,
                prob_pool=p, streck_final=q)
        matches.append(replace(match, outcomes=outcomes))
    return replace(analysis, matches=matches)


def annotate(analysis, minutes: Optional[float] = None, now: Optional[dt.datetime] = None) -> None:
    """Lägg x5:s tal som egna fält i analysen (API:t), utan att röra marknadens."""
    prepared = prepare(analysis, minutes, now)
    for match, model in zip(analysis.matches, prepared.matches):
        for sign in SIGNS:
            match.outcomes[sign].prob_pool = model.outcomes[sign].prob_pool
            match.outcomes[sign].streck_final = model.outcomes[sign].streck_final


def tables(analysis) -> tuple[list[tuple[float, ...]], list[tuple[float, ...]]]:
    """(p, q) per match ur en FÖRBEREDD analys."""
    ps, qs = [], []
    for match in analysis.matches:
        ps.append(_norm([max(match.outcomes[s].fair_prob or 0.0, 1e-6) for s in SIGNS]))
        qs.append(_norm([max((match.outcomes[s].streck or 0.0) / 100.0, 1e-4) for s in SIGNS]))
    return ps, qs


def _half(ps, qs, exponent):
    out = [(1.0, 1.0, "")]
    for p, q in zip(ps, qs):
        out = [(a * p[i], b * q[i], s + SIGNS[i]) for a, b, s in out for i in range(3)]
    return [(p ** exponent, p, q, s) for p, q, s in out]


def rank_rows(ps, qs, field: float, pot: float, kappa: float, k: float,
              keep: int) -> list[tuple[float, float, float, str]]:
    """De `keep` bästa raderna av ALLA 3^n: (poäng, P, väntad utdelning vid full
    träff, rad). Exakt; 3^13 delas i två halvor så att det går på cirka en sekund."""
    split = len(ps) // 2
    left, right = _half(ps[:split], qs[:split], 1.0 + k), _half(ps[split:], qs[split:], 1.0 + k)
    scale = field * kappa
    expm1 = math.expm1

    def scores():
        for li, (le, _lp, lq, _s) in enumerate(left):
            lam0 = scale * lq
            base = li * len(right)
            for ri, (re, _rp, rq, _t) in enumerate(right):
                lam = lam0 * rq
                yield (le * re * (-expm1(-lam) / lam if lam > 1e-9 else 1.0), base + ri)

    out = []
    for score, index in heapq.nlargest(keep, scores()):
        _le, lp, lq, ls = left[index // len(right)]
        _re, rp, rq, rs = right[index % len(right)]
        lam = scale * lq * rq
        share = -expm1(-lam) / lam if lam > 1e-9 else 1.0
        out.append((score * pot, lp * rp, pot * share, ls + rs))
    return out


SPREAD_DISTANCE = 3             # matcher som två rader minst skiljer sig i
SPREAD_KEEP = 50                # rankade rader per vald rad; 47 var djupast på 876 omgångar


def _near(row: tuple[int, ...], radius: int, powers: tuple[int, ...]) -> set[int]:
    """Alla rader (som bas 3-tal) som skiljer sig från `row` i högst `radius` matcher."""
    out = {sum(v * w for v, w in zip(row, powers))}
    edge = {(next(iter(out)), 0)}
    for _ in range(radius):
        step = set()
        for value, start in edge:
            for i in range(start, len(row)):
                for sign in range(3):
                    if sign != row[i]:
                        step.add((value + (sign - row[i]) * powers[i], i + 1))
        out.update(value for value, _start in step)
        edge = step
    return out


def spread_rows(ranked, target: int, distance: int = SPREAD_DISTANCE) -> list:
    """De bästa raderna där två rader alltid skiljer sig i minst `distance` matcher.

    `ranked` är sorterad med bäst först. Utan avståndet blir de bästa raderna nästan
    kopior av varandra: samma tecken i fyra matcher på nästan alla rader, och två
    missar där fäller hela kupongen. Kan ge färre rader än `target`."""
    if distance <= 1 or not ranked:
        return list(ranked[:target])
    index = {s: i for i, s in enumerate(SIGNS)}
    n = len(ranked[0][3])
    powers = tuple(3 ** (n - 1 - i) for i in range(n))
    blocked: set[int] = set()
    out = []
    for item in ranked:
        row = tuple(index[s] for s in item[3])
        if sum(v * w for v, w in zip(row, powers)) in blocked:
            continue
        out.append(item)
        if len(out) == target:
            break
        blocked |= _near(row, distance - 1, powers)
    return out


def select_rows(ps, qs, field: float, pot: float, kappa: float, k: float,
                target: int, distance: int = 1) -> list[tuple[float, float, float, str]]:
    """Radvalet: de bästa raderna, med minst `distance` matcher mellan två rader."""
    if distance <= 1:
        return rank_rows(ps, qs, field, pot, kappa, k, target)
    total, keep = 3 ** len(ps), SPREAD_KEEP * target
    while True:
        chosen = spread_rows(rank_rows(ps, qs, field, pot, kappa, k, min(keep, total)),
                             target, distance)
        if len(chosen) == target or keep >= total:
            return chosen
        keep *= 4


def system_forecast(analysis, rows, plan: dict, turnover: float, jackpot: float = 0.0,
                    row_price: float = 1.0, samples: int = LOWER_TIER_SAMPLES) -> Optional[dict]:
    """De tal en spelare behöver om EN kupong, på en förberedd analys.

    p_full = chans till full pott, typical_win = medianutdelningen OM den sitter,
    expected_return = väntat tillbaka i kronor. Toppnivån räknas exakt. Lägre
    nivåer simuleras över matchutfall med ett frö ur omgångsnumret, så att samma
    kupong alltid ger samma tal. `at_least` = chansen att bästa raden når nivån."""
    ps, qs = tables(analysis)
    return forecast_rows(ps, qs, rows, plan, turnover, jackpot, row_price, samples,
                         product=getattr(analysis, "product", None),
                         draw_number=getattr(analysis, "draw_number", ""))


def forecast_rows(ps, qs, rows, plan: dict, turnover: float, jackpot: float = 0.0,
                  row_price: float = 1.0, samples: int = LOWER_TIER_SAMPLES, *,
                  product: Optional[str] = None, draw_number="") -> Optional[dict]:
    """`system_forecast` direkt på sannolikhets- och strecktabeller."""
    from .builder import _prize_pools, kappa_for
    from .pool_mc import (_own_correct_counts, _poisson_binomial, _row_masks,
                          _weighted_percentile, expected_poisson_reciprocal)
    rows = [tuple(row) for row in rows]
    n = len(ps)
    if not rows or not plan or turnover <= 0 or any(len(r) != n for r in rows):
        return None
    index = {s: i for i, s in enumerate(SIGNS)}
    pools = _prize_pools(turnover, plan, jackpot)
    top = max(pools)
    field = turnover / row_price
    p_full = top_return = 0.0
    wins = []
    for row in set(rows):
        p = q = 1.0
        for i, sign in enumerate(row):
            j = index[sign]
            p *= ps[i][j]
            q *= qs[i][j]
        win = pools[top] * expected_poisson_reciprocal(field * q * kappa_for(product, top), 1)
        p_full += p
        top_return += p * win
        wins.append((win, p))
    lower = {c: 0.0 for c in pools if c != top}
    reached = {c: 0 for c in lower}
    if lower:
        masks, everything = _row_masks([list(r) for r in rows], n)
        seed = f"{MODEL_VERSION}|{product}|{draw_number}|{len(rows)}"
        rng = random.Random(int(hashlib.sha256(seed.encode()).hexdigest()[:12], 16))
        for _ in range(samples):
            outcome = tuple(0 if (u := rng.random()) < p[0] else 1 if u < p[0] + p[1] else 2
                            for p in ps)
            own = _own_correct_counts(outcome, masks, everything)
            for c in reached:
                reached[c] += any(own[c:])
            if not any(own[c] for c in lower):
                continue
            hits = _poisson_binomial([qs[i][j] for i, j in enumerate(outcome)])
            for c in lower:
                if own[c]:
                    lam = field * hits[c] * kappa_for(product, c)
                    each = pools[c] * expected_poisson_reciprocal(lam, own[c])
                    if each >= MIN_DIVIDEND_KR:
                        lower[c] += own[c] * each / samples
    cost = len(rows) * row_price
    expected = top_return + sum(lower.values())
    return {
        "model_version": MODEL_VERSION, "rows": len(rows), "cost": round(cost, 2),
        "p_full": round(p_full, 6),
        "typical_win": round(_weighted_percentile(wins, 0.5)) if p_full > 0 else None,
        "low_win": round(_weighted_percentile(wins, 0.1)) if p_full > 0 else None,
        "high_win": round(_weighted_percentile(wins, 0.9)) if p_full > 0 else None,
        "expected_return": round(expected, 2),
        "per_100": round(100.0 * expected / cost, 1),
        "top_return": round(top_return, 2),
        "lower_return": {str(c): round(v, 2) for c, v in sorted(lower.items(), reverse=True)},
        "at_least": {str(c): round(v / samples, 3) for c, v in sorted(reached.items(), reverse=True)},
    }


def build_system(analysis, strategy: str, budget: float, plan: Optional[dict],
                 jackpot: float = 0.0, row_price: float = 1.0,
                 value_weight: float = DEFAULT_VALUE_WEIGHT, min_distance: int = 1):
    """x5:s kupong på en FÖRBEREDD analys (`prepare`). `analysis.turnover` ska
    redan vara prognosen för slutomsättningen. `min_distance` = matcher som två
    rader minst skiljer sig i; 1 är det ursprungliga radvalet, som testsystemen
    utan egen inställning ligger kvar på."""
    from .builder import MatchPick, System, _prize_pools, _role, kappa_for
    turnover = float(analysis.turnover or 0.0)
    if not plan or turnover <= 0:
        raise ValueError("Radvalet kräver aktuell omsättning och vinstplan.")
    n = len(analysis.matches)
    if max(plan["splits"]) != n:
        raise ValueError(f"Vinstplanen gäller inte {n} matcher.")
    target = min(max(1, int(budget / row_price)), 3 ** n)
    k = 2.0 * (1.0 - max(0.0, min(1.0, value_weight)))
    pools = _prize_pools(turnover, plan, jackpot)
    ps, qs = tables(analysis)
    ranked = select_rows(ps, qs, turnover / row_price, pools[n],
                         kappa_for(getattr(analysis, "product", None), n), k, target,
                         min_distance)
    rows = [list(row) for _score, _p, _win, row in ranked]
    forecast = system_forecast(analysis, rows, plan, turnover, jackpot, row_price)
    cost = round(len(rows) * row_price, 2)
    picks = []
    for i, match in enumerate(analysis.matches):
        share = {s: sum(row[i] == s for row in rows) / len(rows) for s in SIGNS}
        used = [s for s in SIGNS if share[s] > 0]
        lead = max(SIGNS, key=lambda s: share[s])
        j = SIGNS.index(lead)
        picks.append(MatchPick(
            match.event_number, match.description, _role(len(used)), used, match.favourite,
            f"{lead} på {100 * share[lead]:.0f} % av raderna (chans {100 * ps[i][j]:.0f} %, "
            f"väntat streck {100 * qs[i][j]:.0f} %)"))
    text = lambda v: f"{v:,.0f}".replace(",", " ")
    return System(
        strategy=strategy, system_type="reducerat" if min_distance > 1 else "värderader",
        budget=budget, row_price=row_price, num_rows=len(rows), cost=cost, picks=picks, rows=rows,
        rule=(f"Alla {text(3 ** n)} möjliga rader prövades. En rad väljs när den har god chans "
              "att gå in och få väntas dela potten. Sannolikheten kommer från oddsen, "
              "medvinnarna från strecken som de väntas se ut vid spelstopp."
              + (f" Två rader skiljer sig alltid i minst {min_distance} matcher, så att "
                 "kupongen inte hänger på några få spikar." if min_distance > 1 else "")
              + (f" Toppotten räknas som minst jackpoten, {text(jackpot)} kr."
                 if jackpot > 0 else "")),
        note=(f"{MODEL_VERSION}: väntat tillbaka {text(forecast['expected_return'])} kr på "
              f"{text(cost)} kr insats vid {text(turnover)} kr omsättning."),
        jackpot=max(0.0, jackpot), prognos=forecast)


def model_json(market, prepared) -> str:
    """Per match [[p1,pX,p2],[streck nu],[väntat slutstreck]] för måndagsrundan."""
    import json
    out = {}
    for before, after in zip(market.matches, prepared.matches):
        out[str(after.event_number)] = [
            [round(after.outcomes[s].fair_prob or 0.0, 4) for s in SIGNS],
            [before.outcomes[s].streck for s in SIGNS],
            [round(after.outcomes[s].streck or 0.0, 2) for s in SIGNS]]
    return json.dumps(out, separators=(",", ":"))
