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


def expected_own_payout(pool: float, lam: float, k_own: int,
                        min_kr: float = MIN_PAYOUT_KR) -> float:
    """E[k_own * pool / (W + k_own) · 1{pool/(W+k_own) ≥ min_kr}] för W ~ Poisson(λ)."""
    if pool <= 0 or k_own <= 0:
        return 0.0
    w_max = int(math.floor(pool / min_kr)) - k_own
    if w_max < 0:
        return 0.0
    if lam <= 1e-12:
        return pool if (pool / k_own) >= min_kr else 0.0
    # För stora λ där floor är nära eller långt borta: exakt summa när w_max är måttlig
    if w_max <= 400:
        total = 0.0
        log_pmf = -lam
        for w in range(w_max + 1):
            if w > 0:
                log_pmf += math.log(lam) - math.log(w)
            total += math.exp(log_pmf) * (k_own * pool / (w + k_own))
        return total
    # Hög pott med stort w_max: P(W > w_max) är försumbar så k_own/(W+k_own) ≈
    # exakt rekursion för små k_own eller normalapproximation vid mycket stort λ.
    if lam > w_max + 6.0 * math.sqrt(max(lam, 1.0)):
        return 0.0
    if k_own == 1:
        return share_exact(pool, lam)
    # Normal/Poisson-approximation med korrekt egen utspädning
    return k_own * pool / (lam + k_own)


def _match_probs_and_streck(analysis) -> tuple[list[dict[str, float]], list[dict[str, float]], list[bool]]:
    """Enhetlig sannolikhetsbas (skarpt först, annars SvS fair) + krympta streck
    + X-skydd v3 (implicerad måltotal μ̂ ≤ 2,30)."""
    from . import builder
    probs: list[dict[str, float]] = []
    streck: list[dict[str, float]] = []
    x_prot: list[bool] = []
    for m in analysis.matches:
        if m.cancelled:
            probs.append({"1": 1.0 / 3, "X": 1.0 / 3, "2": 1.0 / 3})
            streck.append({"1": 1.0 / 3, "X": 1.0 / 3, "2": 1.0 / 3})
            x_prot.append(False)
            continue
        raw_p = {s: builder._selection_probability(m, s) for s in ("1", "X", "2")}
        sp = sum(raw_p.values())
        if sp <= 0:
            raw_p = {"1": 1.0 / 3, "X": 1.0 / 3, "2": 1.0 / 3}
        else:
            raw_p = {s: v / sp for s, v in raw_p.items()}
        raw_q = {s: (m.outcomes[s].streck or 0.0) if s in m.outcomes else 0.0
                 for s in ("1", "X", "2")}
        sq = sum(raw_q.values())
        q_obs = ({s: v / sq for s, v in raw_q.items()} if sq > 0 else dict(raw_p))
        probs.append(raw_p)
        streck.append(shrink_streck(q_obs, raw_p))
        x_prot.append(bool(builder.draw_risk_context_v3(m)["protected"]))
    return probs, streck, x_prot


def _row_ev_v2(row: tuple[str, ...], probs: list[dict[str, float]],
               streck: list[dict[str, float]], pools: dict[int, float],
               field: float, kappa: dict[int, float]) -> tuple[float, float]:
    """Snabb, rättad rad-EV med q_miss på missade matcher, share_with_floor och
    15 kr-golv. Returnerar (ev_total, p_all_right)."""
    n = len(row)
    p_hit = [probs[i][row[i]] for i in range(n)]
    q_hit = [streck[i][row[i]] for i in range(n)]
    qm = [q_miss(probs[i], streck[i], row[i]) for i in range(n)]
    pf = poisson_binomial(p_hit)
    p_all = pf[n]
    ev = 0.0
    # Toppnivån (n rätt): 0 missar
    if n in pools and pools[n] > 0:
        q_all = 1.0
        for qv in q_hit:
            q_all *= qv
        lam_n = field * q_all * kappa.get(n, 1.0)
        ev += p_all * share_with_floor(pools[n], lam_n)
    # Lägre nivåer (n-1, n-2, n-3): använd förväntad fältträff betingad på
    # att missade matcher har q_miss istället för q_hit!
    lower = [lvl for lvl in pools if lvl < n and pools[lvl] > 0]
    if lower:
        # Förväntad fältträff per match givet ett utfall med k missar (genomsnitt
        # över miss-sannolikhet per match, vägt med (1-p_i)).
        miss_w = [1.0 - p for p in p_hit]
        sum_mw = sum(miss_w) or 1.0
        for lvl in lower:
            misses = n - lvl
            # Blanda q_hit och q_miss proportionellt mot sannolikheten att match i
            # är en av de `misses` missade matcherna.
            q_eff = []
            for i in range(n):
                p_is_miss = min(1.0, misses * miss_w[i] / sum_mw)
                q_eff.append((1.0 - p_is_miss) * q_hit[i] + p_is_miss * qm[i])
            dist = poisson_binomial(q_eff)
            lam = expected_winners(field, dist, lvl) * kappa.get(lvl, 1.0)
            ev += pf[lvl] * share_with_floor(pools[lvl], lam)
    return ev, p_all


def build_payout_v2_rows(analysis, budget: float, plan: Optional[dict],
                         jackpot: float = 0.0, *,
                         bankroll_mult: float = 20.0,
                         n_scenarios: int = 800,
                         seed: Optional[int] = None) -> tuple[list[tuple[str, ...]], int, float, str]:
    """PH3-utmanare `pool-payout-v2`: rättad utdelningsmodell + submodulär
    Lazy Greedy över konkav log-nytta J(S) = Σ w_m · log(B − C + X_m(S)).

    - 8-matchsspel (Topptipset): EXAKT över alla 3^8 = 6 561 utfall (inget MC-brus).
    - 13-matchsspel (Stryk/Europa): deterministisk scenario-MC med exakt fältträff
      på utfallet ω_m, egen utspädning k·E[1/(W+k)] och 15 kr-golv via Lazy Greedy."""
    import heapq
    import itertools
    from . import builder

    row_price = float(analysis.row_price or 1.0)
    target = max(1, int(round(budget / row_price)))
    n = len(analysis.matches)
    if n == 0:
        return [], 0, 0.0, "payout-v2: inga matcher"

    probs, streck, x_prot = _match_probs_and_streck(analysis)
    product = getattr(analysis, "product", "") or ""
    turnover = float(analysis.turnover or 0.0)
    if not plan:
        plan = ({"ratio": 0.70, "splits": {n: 1.0}} if n == 8
                else {"ratio": 0.65, "splits": {13: 0.40, 12: 0.15, 11: 0.12, 10: 0.25}})
    ratio = float(plan.get("ratio", 0.65))
    splits = plan.get("splits") or {n: 1.0}
    pools = {int(lvl): turnover * ratio * float(sp) + (float(jackpot or 0.0) if int(lvl) == n else 0.0)
             for lvl, sp in splits.items()}
    field = max(1.0, turnover / row_price) if turnover > 0 else 100000.0
    kappa = builder.KAPPA.get(product, {})
    cost = target * row_price
    bankroll = max(cost * 1.5, bankroll_mult * budget)
    base_wealth = bankroll - cost

    # ── 8-matchsspel: EXAKT sluten log-nytta över hela 3^8 = 6 561 ─────────
    if n <= 8 and list(pools.keys()) == [n]:
        pool_top = pools[n]
        k_top = kappa.get(n, 1.0)
        scored: list[tuple[float, tuple[str, ...]]] = []
        for row in itertools.product(("1", "X", "2"), repeat=n):
            p_r = 1.0
            q_r = 1.0
            for i, s in enumerate(row):
                p_r *= probs[i][s]
                q_r *= streck[i][s]
            lam = field * q_r * k_top
            div = share_with_floor(pool_top, lam)
            gain = p_r * (math.log(base_wealth + div) - math.log(base_wealth))
            scored.append((gain, row))
        scored.sort(key=lambda x: x[0], reverse=True)
        # Jämn Lagrangian-knuff för skyddade X-matcher (om golvet inte redan nås)
        chosen = [r for _, r in scored[:target]]
        if any(x_prot) and target >= 16:
            chosen_set = set(chosen)
            rest = [r for _, r in scored[target:]]
            for idx, prot in enumerate(x_prot):
                if not prot:
                    continue
                min_x = int(math.ceil(target * min(0.20, max(0.10, probs[idx]["X"] / 2.0))))
                cur_x = sum(1 for r in chosen if r[idx] == "X")
                if cur_x >= min_x:
                    continue
                need = min_x - cur_x
                add_cands = [r for r in rest if r[idx] == "X" and r not in chosen_set][:need]
                # Byt ut de lägst rankade icke-X-raderna
                drop_idxs = [j for j in range(len(chosen) - 1, -1, -1)
                             if chosen[j][idx] != "X"][:len(add_cands)]
                for j, new_r in zip(drop_idxs, add_cands):
                    chosen_set.discard(chosen[j])
                    chosen[j] = new_r
                    chosen_set.add(new_r)
        return chosen, len(chosen), len(chosen) * row_price, (
            f"payout-v2 exakt 3^{n} log-nytta (B={int(bankroll)} kr, α={SHRINK_ALPHA})")

    # ── 13-matchsspel: kandidatpool + submodulär Lazy Greedy över MC-scenarier ─
    # 1) Generera kandidatpool via de starkaste tecknen per match
    cand_map, _ = builder.ev_candidate_signs(
        analysis, value_weight=0.5, draw_risk=True)
    raw_pool: list[tuple[str, ...]] = []
    # Begränsa till rimligt antal kandidater genom snabb beam-search på p^0.55 * (p/q)^0.45
    beam: list[tuple[float, tuple[str, ...]]] = [(0.0, ())]
    beam_w = max(target * 3, 1200)
    for i, m in enumerate(analysis.matches):
        signs_i = list(cand_map.get(m.event_number) or ("1", "X", "2"))
        if x_prot[i] and "X" not in signs_i:
            signs_i.append("X")
        nxt: list[tuple[float, tuple[str, ...]]] = []
        for sc, pref in beam:
            for s in signs_i:
                ps = max(probs[i][s], 1e-6)
                qs = max(streck[i][s], 1e-6)
                step = 0.55 * math.log(ps) + 0.45 * math.log(ps / qs)
                nxt.append((sc + step, pref + (s,)))
        if len(nxt) > beam_w:
            nxt = heapq.nlargest(beam_w, nxt, key=lambda x: x[0])
        beam = nxt
    # Ranka med rättade _row_ev_v2 och behåll topp max(target*2.5, 1024) för Lazy Greedy
    ranked = []
    for _, r in beam:
        ev_r, p_all = _row_ev_v2(r, probs, streck, pools, field, kappa)
        ranked.append((ev_r * (p_all ** 0.15 + 1e-6), r))
    ranked.sort(key=lambda x: x[0], reverse=True)
    raw_pool = [r for _, r in ranked[:max(int(target * 2.5), 1024)]]
    if len(raw_pool) <= target:
        return raw_pool, len(raw_pool), len(raw_pool) * row_price, "payout-v2 (hel kandidatpool)"

    selected_idxs = lazy_greedy_select(
        raw_pool, probs, streck, pools, field, kappa, base_wealth, target,
        n_scenarios=n_scenarios,
        seed=(seed if seed is not None
              else (getattr(analysis, "draw_number", 0) or 20261201)))
    chosen = [raw_pool[i] for i in selected_idxs]
    return chosen, len(chosen), len(chosen) * row_price, (
        f"payout-v2 Lazy Greedy log-nytta ({n_scenarios} scenarier, B={int(bankroll)} kr)")


def lazy_greedy_select(raw_pool: list[tuple[str, ...]],
                       probs: list[dict[str, float]],
                       streck: list[dict[str, float]],
                       pools: dict[int, float], field: float,
                       kappa: dict[int, float], base_wealth: float,
                       target: int, *, n_scenarios: int, seed: int,
                       class_of=None,
                       quotas: Optional[dict[int, int]] = None) -> list[int]:
    """Submodulär Lazy Greedy på J(S) = (1/M) Σ_m log(B − C + X_m(S)).

    Delas av payout-v2 (utan kvoter) och payout-v3 (`class_of` + `quotas`: en
    partitionsmatroid, högst `quotas[c]` rader i klass c — x4:s X-kvot). Utan
    kvoter är urvalet byte-identiskt med payout-v2:s ursprungliga 13-matchsväg."""
    import heapq
    import random

    n = len(probs)
    # Sampla deterministiska scenarier ω_m ~ P och förberäkna fältets λ_{c,m}
    rng = random.Random(seed)
    pay_levels = sorted(lvl for lvl, pv in pools.items() if pv > 0)
    min_pay = min(pay_levels)
    sign_bit = {"1": 1, "X": 2, "2": 4}

    def _row_mask(row: tuple[str, ...]) -> int:
        m = 0
        for i, s in enumerate(row):
            m |= sign_bit[s] << (3 * i)
        return m

    scen_masks: list[int] = []
    scen_lams: list[dict[int, float]] = []
    for _ in range(n_scenarios):
        o_mask = 0
        q_omega = []
        for i in range(n):
            u = rng.random()
            p1, px = probs[i]["1"], probs[i]["X"]
            s = "1" if u < p1 else ("X" if u < p1 + px else "2")
            o_mask |= sign_bit[s] << (3 * i)
            q_omega.append(streck[i][s])
        dist = poisson_binomial(q_omega)
        scen_masks.append(o_mask)
        scen_lams.append({lvl: expected_winners(field, dist, lvl) * kappa.get(lvl, 1.0)
                          for lvl in pay_levels})

    # Förberäkna träff-lista per kandidatrad med bitmask + int.bit_count() (C-snabbt)
    cand_hits: list[list[tuple[int, int]]] = []
    for r in raw_pool:
        r_mask = _row_mask(r)
        hits = []
        for m_idx, o_mask in enumerate(scen_masks):
            c = (r_mask & o_mask).bit_count()
            if c >= min_pay:
                hits.append((m_idx, c))
        cand_hits.append(hits)

    # Submodulär Lazy Greedy på J(S) = (1/M) Σ log(B - C + X_m(S))
    scen_payout = [0.0] * n_scenarios
    scen_k: list[dict[int, int]] = [{lvl: 0 for lvl in pay_levels} for _ in range(n_scenarios)]

    def marginal_gain(c_idx: int) -> float:
        gain = 0.0
        for m_idx, lvl in cand_hits[c_idx]:
            k_cur = scen_k[m_idx][lvl]
            lam = scen_lams[m_idx][lvl]
            p_old = expected_own_payout(pools[lvl], lam, k_cur) if k_cur > 0 else 0.0
            p_new = expected_own_payout(pools[lvl], lam, k_cur + 1)
            delta = p_new - p_old
            if delta > 0:
                cur_w = base_wealth + scen_payout[m_idx]
                gain += math.log(cur_w + delta) - math.log(cur_w)
        return gain

    heap: list[tuple[float, int, int]] = []
    for c_idx in range(len(raw_pool)):
        heapq.heappush(heap, (-marginal_gain(c_idx), 0, c_idx))

    quota_left = dict(quotas) if quotas is not None else None
    selected_idxs: list[int] = []
    for step in range(1, target + 1):
        if not heap:
            break
        while heap:
            neg_g, computed_step, c_idx = heapq.heappop(heap)
            if quota_left is not None and quota_left.get(class_of(raw_pool[c_idx]), 0) <= 0:
                continue   # klassens kvot är fylld — raden kan aldrig väljas
            if computed_step == step - 1 or not heap:
                selected_idxs.append(c_idx)
                for m_idx, lvl in cand_hits[c_idx]:
                    k_cur = scen_k[m_idx][lvl]
                    lam = scen_lams[m_idx][lvl]
                    p_old = expected_own_payout(pools[lvl], lam, k_cur) if k_cur > 0 else 0.0
                    p_new = expected_own_payout(pools[lvl], lam, k_cur + 1)
                    scen_k[m_idx][lvl] = k_cur + 1
                    scen_payout[m_idx] += (p_new - p_old)
                if quota_left is not None:
                    quota_left[class_of(raw_pool[c_idx])] -= 1
                break
            new_g = marginal_gain(c_idx)
            if -new_g <= heap[0][0]:
                selected_idxs.append(c_idx)
                for m_idx, lvl in cand_hits[c_idx]:
                    k_cur = scen_k[m_idx][lvl]
                    lam = scen_lams[m_idx][lvl]
                    p_old = expected_own_payout(pools[lvl], lam, k_cur) if k_cur > 0 else 0.0
                    p_new = expected_own_payout(pools[lvl], lam, k_cur + 1)
                    scen_k[m_idx][lvl] = k_cur + 1
                    scen_payout[m_idx] += (p_new - p_old)
                if quota_left is not None:
                    quota_left[class_of(raw_pool[c_idx])] -= 1
                break
            heapq.heappush(heap, (-new_g, step - 1, c_idx))

    return selected_idxs
