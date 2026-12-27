"""Måndagsrundan: vad lovade testsystemen, vad blev det, och bör något ändras?

Körs varje måndag (`cli.py mandag`, launchd com.saman.spelkompisen.mandag).
Rapporten räknas helt ur databasen och ändrar ingenting. Den svarar på:

1. Systemen: tillbaka per 100 kr mot vad modellen lovade, och full pott mot
   väntat antal. Lovat mot utfall går att bedöma på några tiotal omgångar,
   medan "vilket system tjänade mest" kräver tusentals.
2. Dina kuponger, bredvid standardsystemet på samma omgångar.
3. Modellens delar var för sig: kryssen, slutstrecken och jackpotpotten.
4. Omspel: samma omgångar med andra reglage, så att en justering kan prövas
   utan att nya testsystem måste samla i månader.

En justering föreslås bara när ett mått ligger utanför slumpen (|z| ≥ 2,5).
"""
from __future__ import annotations

import datetime as dt
import json
import math
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from typing import Optional

from . import pool_rad, pool_v5
from .analysis import _normalize_odds
from .builder import _prize_pools, kappa_for
from .pool_system_ledger import (EIGHT_MATCH_PRODUCTS, SPREAD_KEY_13, X4_REFERENCE_KEY,
                                 X5_CONFIGS, _iso, _parse, _prize_plan)
from .svenskaspel import family_of

VERSION = "mandag-v1"
SIGNS = pool_v5.SIGNS
FAMILY_NAME = {"8": "Topptipset", "13": "Stryk- och Europatipset"}
Z_LIMIT = 2.5
MIN_ROUNDS = 30
REPLAY_DAYS = 120
REPLAY_MINUTES = 20
REPLAY_K = (0.25, 0.5, 0.75, 1.0)
REPLAY_ROWS = {"8": 256, "13": 512}
FIRST_X5 = "2026-12-22T00:00:00Z"
# Testsystemet som är samma kupong som appens förslag och spelråd.
STANDARD_KEY = {"8": "x5-b256", "13": SPREAD_KEY_13}


def _fam(product: str) -> str:
    return "8" if product in EIGHT_MATCH_PRODUCTS else "13"


def _per_100(payout: float, cost: float) -> Optional[float]:
    return round(100.0 * payout / cost, 1) if cost else None


# ── 1. testsystemen ──────────────────────────────────────────────────────

def systems(store, since: Optional[str] = None, until: Optional[str] = None) -> list[dict]:
    """En rad per spel × system × frystid, bara tidsriktiga och rättade."""
    label = {c["key"]: c["label"] for c in X5_CONFIGS}
    label[X4_REFERENCE_KEY] = "256 rader, gamla modellen"
    marks = ",".join("?" for _ in label)
    query = (
        "SELECT l.product, l.config_key, l.horizon, l.draw_number, l.cost_kr, l.payout_kr, "
        "l.correct_max, f.p_full, f.expected_kr FROM pool_system_ledger l "
        "JOIN pool_draw_settlement s ON s.product=l.product AND s.draw_number=l.draw_number "
        "LEFT JOIN pool_system_forecast f ON f.product=l.product "
        "AND f.draw_number=l.draw_number AND f.horizon=l.horizon AND f.config_key=l.config_key "
        f"WHERE l.config_key IN ({marks}) AND l.timely=1 AND l.payout_complete=1 "
        "AND s.reg_close_time>=? AND s.reg_close_time<?")
    groups: dict[tuple, dict] = {}
    for (product, key, horizon, draw, cost, payout, best, p_full, expected) in store.conn.execute(
            query, (*label, since or FIRST_X5, until or "9999")):
        fam = _fam(product)
        g = groups.setdefault((fam, key, horizon), {
            "family": fam, "game": FAMILY_NAME[fam], "config_key": key,
            "label": label[key], "horizon": horizon, "rounds": 0, "cost": 0.0, "payout": 0.0,
            "expected": 0.0, "with_forecast": 0, "full": 0, "p": [], "rows": []})
        g["rounds"] += 1
        g["cost"] += cost
        g["payout"] += payout or 0.0
        full = int(best == (8 if fam == "8" else 13))
        g["full"] += full
        if p_full is not None:
            g["with_forecast"] += 1
            g["expected"] += expected or 0.0
            g["p"].append(p_full)
            g["rows"].append(full)
    out = []
    for g in groups.values():
        p, hit = g.pop("p"), g.pop("rows")
        var = sum(x * (1 - x) for x in p)
        forecast_cost = g["cost"] * g["with_forecast"] / g["rounds"]
        g.update(
            per_100=_per_100(g["payout"], g["cost"]),
            promised_per_100=_per_100(g.pop("expected"), forecast_cost),
            full_expected=round(sum(p), 2) if p else None,
            z=round((sum(hit) - sum(p)) / math.sqrt(var), 2) if var > 0 else None,
            cost=round(g["cost"], 2), payout=round(g["payout"], 2))
        out.append(g)
    order = {key: i for i, key in enumerate(label)}
    return sorted(out, key=lambda g: (g["family"], g["horizon"], order[g["config_key"]]))


def advice_outcome(store, since: Optional[str] = None) -> list[dict]:
    """Rådets facit: standardsystemet 20 min före stopp, delat på rådets nivå."""
    out: dict[tuple, dict] = {}
    for product, key, cost, payout, expected, p_full in store.conn.execute(
            "SELECT l.product, l.config_key, l.cost_kr, l.payout_kr, f.expected_kr, f.p_full "
            "FROM pool_system_ledger l JOIN pool_system_forecast f ON f.product=l.product "
            "AND f.draw_number=l.draw_number AND f.horizon=l.horizon AND f.config_key=l.config_key "
            "WHERE l.horizon='m20' AND l.timely=1 AND l.payout_complete=1 AND l.frozen_at>=?",
            (since or FIRST_X5,)):
        fam = _fam(product)
        if key != STANDARD_KEY[fam]:
            continue
        level = pool_rad.level_for(100.0 * expected / cost, fam)
        g = out.setdefault((fam, level), {
            "family": fam, "game": FAMILY_NAME[fam], "level": level,
            "label": pool_rad.LEVELS[level], "rounds": 0, "cost": 0.0, "payout": 0.0, "expected": 0.0})
        g["rounds"] += 1
        g["cost"] += cost
        g["payout"] += payout or 0.0
        g["expected"] += expected
    for g in out.values():
        g["per_100"] = _per_100(g["payout"], g["cost"])
        g["promised_per_100"] = _per_100(g.pop("expected"), g["cost"])
    return sorted(out.values(), key=lambda g: (g["family"], g["level"]))


# ── 2. spelade kuponger ──────────────────────────────────────────────────

def played(store, since: str, until: str) -> dict:
    """Dina kuponger i perioden, per spel, bredvid x5-standarden på samma omgångar."""
    coupons, totals = [], defaultdict(lambda: {"n": 0, "cost": 0.0, "payout": 0.0})
    for row in store.conn.execute(
            "SELECT c.product, c.draw_number, c.n_rows, c.cost_kr, c.payout_kr, c.correct_max, "
            "c.payout_complete, s.reg_close_time FROM pool_played_coupon c "
            "LEFT JOIN pool_draw_settlement s ON s.product=c.product "
            "AND s.draw_number=c.draw_number "
            "WHERE COALESCE(s.reg_close_time, c.played_at)>=? "
            "AND COALESCE(s.reg_close_time, c.played_at)<? ORDER BY s.reg_close_time",
            (since, until)):
        product, draw, rows, cost, payout, best, complete, close = row
        fam = _fam(product)
        reference = store.conn.execute(
            "SELECT payout_kr, cost_kr FROM pool_system_ledger WHERE product=? AND draw_number=? "
            "AND horizon='m20' AND config_key=? AND payout_complete=1",
            (product, draw, STANDARD_KEY[fam])).fetchone()
        coupons.append({"product": product, "draw_number": draw, "rows": rows, "cost": cost,
                        "payout": payout, "best": best, "close": close,
                        "settled": bool(complete),
                        "standard_per_100": _per_100(*reference) if reference else None})
        if complete:
            t = totals[family_of(product)]
            t["n"] += 1
            t["cost"] += cost
            t["payout"] += payout or 0.0
    return {"coupons": coupons, "totals": [
        {"family": fam, **{k: round(v, 2) for k, v in t.items()},
         "per_100": _per_100(t["payout"], t["cost"])} for fam, t in sorted(totals.items())]}


# ── 3. modellens delar ───────────────────────────────────────────────────

def _forecast_rows(store, since: str) -> list[dict]:
    """En post per omgång × frystid med modellens tal och slutstrecken."""
    seen, out = set(), []
    for product, draw, horizon, minutes, blob in store.conn.execute(
            "SELECT f.product, f.draw_number, f.horizon, f.minutes_left, f.model_json "
            "FROM pool_system_forecast f JOIN pool_draw_settlement s "
            "ON s.product=f.product AND s.draw_number=f.draw_number "
            "WHERE s.reg_close_time>=? ORDER BY f.product, f.draw_number, f.config_key", (since,)):
        if (product, draw, horizon) in seen:
            continue
        seen.add((product, draw, horizon))
        out.append({"product": product, "draw": draw, "horizon": horizon,
                    "minutes": minutes, "model": json.loads(blob)})
    return out


def _events(store, product: str, draw: int) -> dict[int, dict]:
    return {int(e): {"outcome": o, "cancelled": bool(c), "streck": (s1, sx, s2)}
            for e, o, c, s1, sx, s2 in store.conn.execute(
                "SELECT event_number, outcome, cancelled, streck_one, streck_x, streck_two "
                "FROM pool_event_settlement WHERE product=? AND draw_number=?", (product, draw))}


def _shares(values) -> Optional[tuple]:
    if not values or not any(values):
        return None
    return pool_v5._norm([max(float(v or 0) / 100.0, pool_v5.Q_FLOOR) for v in values])


def _kl(truth, guess) -> float:
    return sum(t * math.log(t / g) for t, g in zip(truth, guess))


def model_parts(store, since: str = FIRST_X5) -> dict:
    """Kryssen (väntat mot utfall) och slutstrecket (prognos mot "strecken nu")."""
    x_n = x_hit = x_sum = x_var = 0.0
    streck: dict[tuple, list] = defaultdict(list)
    for item in _forecast_rows(store, since):
        events = _events(store, item["product"], item["draw"])
        fam = _fam(item["product"])
        for number, (p, now, final) in item["model"].items():
            event = events.get(int(number))
            if not event or event["cancelled"]:
                continue
            if item["horizon"] == "m20" and event["outcome"] in SIGNS:
                x_n += 1
                x_hit += event["outcome"] == "X"
                x_sum += p[1]
                x_var += p[1] * (1 - p[1])
            truth, q_now = _shares(event["streck"]), _shares(now)
            if truth and q_now:
                guess = pool_v5._norm([max(v, 0.1) for v in final])
                streck[(fam, item["horizon"])].append((_kl(truth, q_now), _kl(truth, guess)))
    rows = []
    for (fam, horizon), pairs in sorted(streck.items()):
        now, guess = (sum(v[i] for v in pairs) / len(pairs) for i in (0, 1))
        rows.append({"family": fam, "horizon": horizon, "matches": len(pairs),
                     "error_now": round(1e4 * now, 1), "error_forecast": round(1e4 * guess, 1),
                     "better_pct": round(100 * (1 - guess / now), 1) if now else None})
    return {"x": {"matches": int(x_n), "drawn": int(x_hit), "expected": round(x_sum, 1),
                  "z": round((x_hit - x_sum) / math.sqrt(x_var), 2) if x_var else None},
            "streck": rows}


def jackpot_rule(store, since: str) -> list[dict]:
    """Toppotten enligt vår regel mot vad som faktiskt delades ut."""
    out = []
    for product, draw, sale, jackpot, winners, amount in store.conn.execute(
            "SELECT s.product, s.draw_number, s.net_sale, s.jackpot_close, t.winners, t.amount "
            "FROM pool_draw_settlement s JOIN pool_payout_tier t ON t.product=s.product "
            "AND t.draw_number=s.draw_number WHERE s.jackpot_close>0 AND t.winners>0 "
            "AND s.reg_close_time>=? AND t.correct=CASE WHEN s.product LIKE 'topp%' "
            "THEN 8 ELSE 13 END ORDER BY s.reg_close_time", (since,)):
        plan = _prize_plan(product)
        if not plan or not sale:
            continue
        pools = _prize_pools(sale, plan, jackpot)
        rule, actual = pools[max(pools)], winners * amount
        out.append({"product": product, "draw_number": draw, "rule": round(rule),
                    "actual": round(actual), "off_pct": round(100 * (rule / actual - 1), 1)})
    return out


# ── 4. omspel ────────────────────────────────────────────────────────────

def _market_at(store, product: str, draw: int, close: dt.datetime, minutes: float) -> dict:
    """Senaste odds och streck vid eller före `minutes` innan spelstopp."""
    cutoff = close - dt.timedelta(minutes=minutes)
    out: dict[int, dict] = defaultdict(lambda: {"odds": {}, "streck": {}})
    for event, sign, odds, streck, at in store.conn.execute(
            "SELECT event_number, sign, odds, streck, fetched_at FROM snapshots "
            "WHERE product=? AND draw_number=? ORDER BY fetched_at", (product, draw)):
        seen = _parse(at)
        if seen is None or seen > cutoff:
            continue
        if odds:
            out[int(event)]["odds"][sign] = odds
        if streck is not None:
            out[int(event)]["streck"][sign] = streck
    return out


def arm(k: float = 0.5, w: Optional[float] = None, kryss: Optional[float] = None,
        rows: Optional[int] = None) -> dict:
    """Ett läge i omspelet. None = dagens inställning."""
    return {"k": k, "w": w, "kryss": kryss, "n": rows}


def _models(market: dict, events: list[int], minutes: float, fam: str,
            w: Optional[float] = None, kryss: Optional[float] = None) -> Optional[list[dict]]:
    models = []
    for event in events:
        odds, streck = market[event]["odds"], market[event]["streck"]
        fair = (_normalize_odds(odds) if len(odds) == 3 and all(v > 1 for v in odds.values())
                else {})
        match = SimpleNamespace(
            prob_source="odds" if fair else "streck",
            outcomes={s: SimpleNamespace(streck=streck.get(s), sharp_prob=None,
                                         fair_prob=fair.get(s)) for s in SIGNS})
        model = pool_v5.match_model(match, minutes, fam, w=w, kryss=kryss)
        if model is None:
            return None
        models.append(model)
    return models


def replay_round(store, product: str, draw: int, close_iso: str, sale: float,
                 jackpot: float, arms: Optional[list[dict]] = None,
                 minutes: float = REPLAY_MINUTES) -> Optional[list[dict]]:
    """Samma omgång med varje läge: lovat, värt vid stopp och utfall per 100 kr."""
    arms = arms or [arm(k) for k in REPLAY_K]
    fam, plan, close = _fam(product), _prize_plan(product), _parse(close_iso)
    events = _events(store, product, draw)
    numbers = sorted(events)
    if (not plan or close is None or len(numbers) != max(plan["splits"])
            or any(events[e]["outcome"] not in SIGNS for e in numbers)):
        return None
    before = _market_at(store, product, draw, close, minutes)
    early = [_models(before, numbers, minutes, fam, a["w"], a["kryss"]) for a in arms]
    late = _models(_market_at(store, product, draw, close, 0), numbers, 0, fam)
    finals = [_shares(events[e]["streck"]) for e in numbers]
    if not all(early) or not late or not all(finals):
        return None
    tiers = {int(c): (w or 0, a or 0.0) for c, w, a in store.conn.execute(
        "SELECT correct, winners, amount FROM pool_payout_tier WHERE product=? "
        "AND draw_number=? AND correct IS NOT NULL", (product, draw))}
    pools = _prize_pools(sale, plan, jackpot)
    top = max(pools)
    if top not in tiers:
        return None
    p_ref = [pool_v5.shrink(m["p_market"], q, pool_v5.SHRINK[fam])
             for m, q in zip(late, finals)]
    result = "".join(events[e]["outcome"] for e in numbers)
    out = []
    for a, models in zip(arms, early):
        k = a["k"]
        ps, qs = [m["p"] for m in models], [m["q_final"] for m in models]
        ranked = pool_v5.select_rows(ps, qs, sale, pools[top], kappa_for(product, top), k,
                                     a["n"] or REPLAY_ROWS[fam], pool_rad.distance_for(top))
        rows = [r[3] for r in ranked]
        names = {"product": product, "draw_number": draw}
        promised = pool_v5.forecast_rows(ps, qs, rows, plan, sale, jackpot, samples=500, **names)
        worth = pool_v5.forecast_rows(p_ref, finals, rows, plan, sale, jackpot,
                                      samples=500, **names)
        hits: dict[int, int] = defaultdict(int)
        for row in rows:
            hits[sum(a == b for a, b in zip(row, result))] += 1
        paid = 0.0
        for c, own in hits.items():
            if c in tiers and c in pools:
                winners, amount = tiers[c]
                paid += own * (winners * amount / (winners + own) if winners else pools[c] / own)
        out.append({"k": k, "promised": promised["per_100"], "worth": worth["per_100"],
                    "actual": 100.0 * paid / len(rows), "full": int(hits.get(top, 0) > 0),
                    "p_full": promised["p_full"]})
    return out


def replay(store, now: dt.datetime, days: int = REPLAY_DAYS,
           arms: Optional[list[dict]] = None, minutes: float = REPLAY_MINUTES,
           families: tuple[str, ...] = ("8", "13")) -> list[dict]:
    """Omspelets summering per spel och läge, alltid mot dagens inställning."""
    arms = arms or [arm(k) for k in REPLAY_K]
    standard = arm(rows=arms[0]["n"])       # dagens läge med samma radantal
    if standard not in arms:
        arms = [standard, *arms]
    since = _iso(now - dt.timedelta(days=days))
    grouped: dict[str, list] = defaultdict(list)
    for product, draw, close, sale, jackpot in store.conn.execute(
            "SELECT product, draw_number, reg_close_time, net_sale, jackpot_close "
            "FROM pool_draw_settlement WHERE draw_state='Finalized' AND net_sale>0 "
            "AND reg_close_time>=? AND reg_close_time<? ORDER BY reg_close_time",
            (since, _iso(now))).fetchall():
        if _fam(product) not in families:
            continue
        try:
            got = replay_round(store, product, draw, close, sale, jackpot or 0.0, arms, minutes)
        except (ValueError, KeyError, ZeroDivisionError):
            got = None
        if got:
            grouped[_fam(product)].append(got)
    out = []
    for fam, rounds in sorted(grouped.items()):
        base = [r[arms.index(standard)] for r in rounds]
        n = len(rounds)
        for i, setting in enumerate(arms):
            k, got = setting["k"], [r[i] for r in rounds]
            diff = [a["worth"] - b["worth"] for a, b in zip(got, base)]
            mean = sum(diff) / n
            sd = math.sqrt(sum((d - mean) ** 2 for d in diff) / max(1, n - 1))
            out.append({
                "family": fam, "game": FAMILY_NAME[fam], "k": k,
                "value_weight": round(1 - k / 2, 3), "w": setting["w"], "kryss": setting["kryss"],
                "rows": setting["n"] or REPLAY_ROWS[fam], "rounds": n,
                "standard": setting == standard,
                "promised": round(sum(a["promised"] for a in got) / n, 1),
                "worth": round(sum(a["worth"] for a in got) / n, 1),
                "actual": round(sum(a["actual"] for a in got) / n, 1),
                "full": sum(a["full"] for a in got),
                "full_expected": round(sum(a["p_full"] for a in got), 1),
                "worth_diff": round(mean, 1),
                "worth_t": round(mean / (sd / math.sqrt(n)), 2) if sd > 0 else None})
    return out


# ── slutsatser ───────────────────────────────────────────────────────────

def _num(value, decimals: int = 0) -> str:
    return f"{value:,.{decimals}f}".replace(",", " ").replace(".", ",")


def findings(report: dict) -> list[dict]:
    """Regelstyrda slutsatser: `ok`, `samlar` eller `justera`."""
    out = []

    def add(area, status, text, suggestion=None):
        out.append({"area": area, "status": status, "text": text, "suggestion": suggestion})

    x = report["model"]["x"]
    if x["matches"] < 100:
        add("Kryssen", "samlar", f"{x['matches']} matcher hittills, bedöms från 100.")
    elif abs(x["z"]) >= Z_LIMIT:
        way = "för få" if x["z"] > 0 else "för många"
        add("Kryssen", "justera", f"{x['drawn']} kryss mot väntade {_num(x['expected'], 1)}.",
            f"Modellen räknar med {way} kryss. Skatta om CALIBRATION och släpp en ny modellversion.")
    else:
        add("Kryssen", "ok", f"{x['drawn']} kryss mot väntade {_num(x['expected'], 1)} "
            f"på {x['matches']} matcher.")
    for row in report["model"]["streck"]:
        name = f"Slutstrecket, {FAMILY_NAME[row['family']]} {row['horizon']}"
        if row["matches"] < 100:
            add(name, "samlar", f"{row['matches']} matcher hittills, bedöms från 100.")
        elif row["better_pct"] < 25:
            add(name, "justera", f"Prognosen är bara {_num(row['better_pct'])} % bättre än "
                "strecken vid frysningen (väntat 60–75 %).",
                "Skatta om STRECK_WEIGHTS på de senaste månaderna.")
        else:
            add(name, "ok", f"Prognosfelet är {_num(row['better_pct'])} % mindre än om man "
                "räknar på strecken som de står.")
    off = [r["off_pct"] for r in report["jackpot"]]
    if off:
        mean = sum(off) / len(off)
        bad = abs(mean) > 15 and len(off) >= 5
        add("Jackpotpotten", "justera" if bad else "ok",
            f"Regeln träffade inom {_num(abs(mean), 1)} % i snitt på {len(off)} jackpotomgångar.",
            "Kontrollera Svenska Spels jackpotregel." if bad else None)
    for g in report["systems"]["all"]:
        if not g["config_key"].startswith("x5") or g["horizon"] != "m20":
            continue
        name = f"{g['game']}, {g['label']}"
        if (g["with_forecast"] < MIN_ROUNDS or (g["full_expected"] or 0) < 5) or g["z"] is None:
            add(name, "samlar", f"{g['rounds']} omgångar, {g['full']} fulla potter mot väntade "
                f"{_num(g['full_expected'] or 0, 1)}.")
        elif abs(g["z"]) >= Z_LIMIT:
            add(name, "justera", f"{g['full']} fulla potter mot väntade "
                f"{_num(g['full_expected'], 1)} på {g['rounds']} omgångar.",
                "Chansen är fel räknad. Pröva SHRINK och CALIBRATION i omspelet.")
        else:
            add(name, "ok", f"{g['full']} fulla potter mot väntade {_num(g['full_expected'], 1)} "
                f"på {g['rounds']} omgångar.")
    for fam in sorted({r["family"] for r in report["replay"]}):
        arms = [r for r in report["replay"] if r["family"] == fam]
        base = next(r for r in arms if r["standard"])
        better = [r for r in arms if not r["standard"] and r["rounds"] >= 100
                  and (r["worth_t"] or 0) >= Z_LIMIT and r["worth_diff"] >= 3
                  and r["actual"] > base["actual"]]
        if better:
            best = max(better, key=lambda r: r["worth_diff"])
            add(f"Värdereglaget, {FAMILY_NAME[fam]}", "justera",
                f"k = {_num(best['k'], 2)} var värt {_num(best['worth_diff'], 1)} kr mer per 100 kr "
                f"och gav bättre utfall på {best['rounds']} omgångar.",
                f"Lägg till ett testsystem med värdevikt {_num(best['value_weight'], 2)}. Låga k "
                "lovar alltid för mycket, så byt inte standard på omspelet ensamt.")
        else:
            add(f"Värdereglaget, {FAMILY_NAME[fam]}", "ok",
                f"Inget annat läge slår dagens i både värde och utfall ({base['rounds']} omgångar).")
    return out


def build(store, now: Optional[dt.datetime] = None, *, with_replay: bool = True) -> dict:
    now = (now or dt.datetime.now(dt.timezone.utc)).astimezone(dt.timezone.utc)
    week = _iso(now - dt.timedelta(days=7))
    until = _iso(now)
    report = {
        "version": VERSION, "model_version": pool_v5.MODEL_VERSION,
        "generated_at": until, "since": week,
        "systems": {"week": systems(store, week, until), "all": systems(store)},
        "advice": advice_outcome(store),
        "played": {"week": played(store, week, until),
                   "all": {"totals": played(store, "2000", until)["totals"]}},
        "model": model_parts(store),
        "jackpot": jackpot_rule(store, _iso(now - dt.timedelta(days=90))),
        "replay": replay(store, now) if with_replay else [],
    }
    report["findings"] = findings(report)
    return report


def markdown(report: dict) -> str:
    """Rapporten i klartext, underlaget till analysen."""
    show = lambda v, d=0: "–" if v is None else _num(v, d)
    out = [f"# Måndagsrundan {report['generated_at'][:10]}", ""]
    for f in report["findings"]:
        mark = {"ok": "OK", "samlar": "SAMLAR", "justera": "JUSTERA"}[f["status"]]
        out.append(f"- **{mark}** {f['area']}: {f['text']}"
                   + (f" → {f['suggestion']}" if f["suggestion"] else ""))
    for title, rows in (("Testsystemen, veckan", report["systems"]["week"]),
                        ("Testsystemen sedan x5 startade", report["systems"]["all"])):
        out += ["", f"## {title}", "",
                "| Spel | System | Fryst | Omg | Lovat/100 | Tillbaka/100 | Full pott | Väntat | z |",
                "|---|---|---|---|---|---|---|---|---|"]
        out += [f"| {g['game']} | {g['label']} | {g['horizon']} | {g['rounds']} | "
                f"{show(g['promised_per_100'])} | {show(g['per_100'])} | {g['full']} | "
                f"{show(g['full_expected'], 1)} | {show(g['z'], 1)} |" for g in rows]
    out += ["", "## Spelråden", "", "| Spel | Råd | Omg | Lovat/100 | Tillbaka/100 |", "|---|---|---|---|---|"]
    out += [f"| {g['game']} | {g['label']} | {g['rounds']} | {show(g['promised_per_100'])} | "
            f"{show(g['per_100'])} |" for g in report["advice"]]
    out += ["", "## Spelade kuponger i veckan", "",
            "| Omgång | Rader | Insats | Tillbaka | Bäst | Standardsystemet/100 |", "|---|---|---|---|---|---|"]
    out += [f"| {c['product']} {c['draw_number']} | {c['rows']} | {show(c['cost'])} | "
            f"{show(c['payout']) if c['settled'] else 'öppen'} | {show(c['best'])} | "
            f"{show(c['standard_per_100'])} |" for c in report["played"]["week"]["coupons"]]
    out += ["", "Totalt per spel: " + ("; ".join(
        f"{t['family']} {t['n']} kuponger, {show(t['cost'])} kr → {show(t['payout'])} kr "
        f"({show(t['per_100'])} per 100)" for t in report["played"]["all"]["totals"]) or "inga")]
    out += ["", f"## Omspel med andra reglage, {REPLAY_DAYS} dagar, {REPLAY_MINUTES} min före stopp", "",
            "Värt = kupongens värde med slutodds och slutstreck. Mindre brus än utfallet.", "",
            "| Spel | k | Omg | Lovat | Värt | Utfall | Full pott | Väntat | Skillnad i värde | t |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    out += [f"| {r['game']} | {show(r['k'], 2)}{' (standard)' if r['standard'] else ''} | {r['rounds']} | "
            f"{show(r['promised'])} | {show(r['worth'])} | {show(r['actual'])} | {r['full']} | "
            f"{show(r['full_expected'], 1)} | {show(r['worth_diff'], 1)} | {show(r['worth_t'], 1)} |"
            for r in report["replay"]]
    x = report["model"]["x"]
    out += ["", "## Modellens delar", "",
            f"Kryss: {x['drawn']} av {x['matches']} matcher, väntat {show(x['expected'], 1)} (z {show(x['z'], 1)}).", "",
            "| Spel | Fryst | Matcher | Fel: strecken nu | Fel: prognosen | Bättre % |", "|---|---|---|---|---|---|"]
    out += [f"| {FAMILY_NAME[r['family']]} | {r['horizon']} | {r['matches']} | {show(r['error_now'], 1)} | "
            f"{show(r['error_forecast'], 1)} | {show(r['better_pct'])} |" for r in report["model"]["streck"]]
    if report["jackpot"]:
        out += ["", "| Jackpotomgång | Regeln | Faktisk toppott | Avvikelse % |", "|---|---|---|---|"]
        out += [f"| {j['product']} {j['draw_number']} | {show(j['rule'])} | {show(j['actual'])} | "
                f"{show(j['off_pct'], 1)} |" for j in report["jackpot"]]
    return "\n".join(out) + "\n"


# ── lagring (backend/data, aldrig i det publika repot) ───────────────────

def folder(store) -> Path:
    return Path(store.db_path).parent / "mandag"


def save(store, report: dict) -> Path:
    path = folder(store)
    path.mkdir(parents=True, exist_ok=True)
    day = report["generated_at"][:10]
    (path / f"{day}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    text = path / f"{day}.md"
    text.write_text(markdown(report), encoding="utf-8")
    return text


def latest(store) -> dict:
    """Senaste rundan och dess analys, för API:t. Tomt innan första körningen."""
    path = folder(store)
    days = sorted(p.stem for p in path.glob("????-??-??.json")) if path.is_dir() else []
    if not days:
        return {"available": False}
    report = json.loads((path / f"{days[-1]}.json").read_text(encoding="utf-8"))
    analysis = path / f"{days[-1]}-analys.md"
    return {"available": True, "days": days, **report,
            "analysis": analysis.read_text(encoding="utf-8") if analysis.exists() else None}
