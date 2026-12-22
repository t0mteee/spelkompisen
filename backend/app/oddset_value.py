"""Värde, steam, notiser och CLV-logg för Oddset-delen (Etapp 2 i docs/plan.md).

Metodregler (dyrt vunna i vm-projektet):
- Fair = power-devigad Pinnacle. AH/ÖU jämförs ENDAST när båda källorna har samma linje.
- Bara marknadspriser får logga CLV-flaggor; härledd 1X2 (P~) visas i UI men loggas ej.
- Edge = fair_prob × SvS-odds − 1 (EV per satsad krona).
- Steam = devigade sannolikhetsskift i procentenheter (jämförbart favorit/skräll).
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import math
import pathlib
import random
import subprocess
from typing import Optional

from . import anchor_v2, notify
from .analysis import _power_probs, power_probs_v2
from .storage import Storage


@functools.lru_cache(maxsize=1)
def _code_version() -> Optional[str]:
    """Kort git-hash — full reproducerbarhet (kolumnen git_hash). Som statistisk
    version är den för grov (en docs-commit fragmenterar facitet) — därför
    grupperas facitet på signal_version (fingeravtryck) i stället."""
    try:
        root = pathlib.Path(__file__).resolve().parents[2]
        out = subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=5)
        return out.stdout.strip() or None
    except Exception:  # noqa: BLE001 — utan git funkar allt utom versionstaggen
        return None


def _fingerprint(prefix: str, params: dict) -> str:
    import hashlib
    raw = json.dumps(params, sort_keys=True, ensure_ascii=False, default=str)
    return f"{prefix}-{hashlib.sha1(raw.encode()).hexdigest()[:8]}"


def signal_versions(store: Storage) -> dict[str, str]:
    """Semantiska versioner per tier (granskningspunkt 5): byts ENDAST när
    prognos-/signalalgoritm, parametrar, T-kalibrering eller databehandling
    (DATA_VERSION) ändras — inte av docs/UI-commits. Sharp och modell har
    separata namnrymder (s-/m-prefix)."""
    from . import oddset_data, oddset_model
    cal = {}
    for lg in sorted(oddset_data.MODEL_LEAGUES):
        try:
            cal[lg] = (json.loads(store.meta_get(f"oddset_cal:{lg}") or "{}")).get("t")
        except ValueError:
            cal[lg] = None
    data_v = oddset_data.DATA_VERSION
    closing = ({} if ANCHOR_BY_MARKET == LEGACY_ANCHORS
               else {"closing_anchors": sorted(ANCHOR_BY_MARKET.items())})
    return {"sharp": _fingerprint("s", {**sharp_params(), "data": data_v}),
            "model": _fingerprint("m", {**oddset_model.MODEL_PARAMS,
                                        "cal_t": cal, "data": data_v,
                                        # modellflaggorna stängs mot ankaret
                                        **closing,
                                        "price_max_age_min": PRICE_MAX_AGE_MIN,
                                        "price_presence": PRICE_PRESENCE_VERSION})}

EDGE_SHOW = 0.02       # visas i UI (grön markering)
EDGE_LOG = 0.02        # loggas i CLV-facitet (brett — facitet ska mäta även svansen)
PRICE_MAX_AGE_MIN = 45 # pris måste ha bekräftats i ett lyckat svar inom detta fönster

# SHARP-ANKARE — INTE böcker att hitta värde hos (2026-07-25). Dessa källor
# samlas i oddset_odds men får ALDRIG räknas som "bok" i värdemotorn. Smarkets
# är en börs (overround ~1,00): att jämföra dess mid mot devigad Pinnacle mäter
# ankaroenighet och bid-ask-spread, inte felprissättning. Utan denna spärr blev
# 184 av 476 sharp-flaggor felaktigt Smarkets-rader (126 i tunna
# träningsmatcher, snitt-edge 13,2 %) och började förorena CLV-facitet.
# BOOKS i oddset.py styr insamlingen; denna spärr styr VÄRDERINGEN — båda behövs.
# REFERENSBÖCKER (beslut 2026-11-06-betexplorer-bet365, val 0): mjuka böcker
# som samlas och VISAS för jämförelse mot Svenska Spel och de skarpa
# referenserna, men aldrig är en bok att slå och aldrig ett ankare
# (ANCHOR_BY_MARKET). bet365 via Betexplorer (app/betexplorer.py). Spärren
# nedan är densamma som för Smarkets/SBOBET; ingen ingår i signalversionen,
# så att lägga till en referensbok ändrar inget urval och ingen version.
# Betfair Exchange (`betfair_ex`) och BetInAsia (`betinasia`) via samma
# Betexplorer-svar (beslut driften-2026-11-06-betexplorer-per-bok, val 0):
# skarpa referenser som MÄTS mot Smarkets/SBOBET (app/betexplorer_matning.py);
# att göra någon av dem till ankare är ett nytt beslut och en ny signalversion.
REFERENCE_BOOKS = frozenset({"bet365", "betfair_ex", "betinasia"})
ANCHOR_SOURCES = frozenset({"smarkets", "sbobet"}) | REFERENCE_BOOKS
# SBOBET (2026-11-06): referenskälla efter att Pinnacle stängt Sverige. Spelas
# inte från Sverige och har ~15 % marginal på 1X2 — som "bok" hade den gett
# skräpflaggor. Samma spärr som Smarkets: insamlas, värderas aldrig som bok.

# ANDRA ANKARET — ren skuggmätning (2026-07-25). Projektets djupaste metodproblem
# är att devigmetodens val rör ~3 pp medan flaggtröskeln är 2 pp: vi kan i dag
# inte skilja "marknaden har fel pris" från "vår devig har fel". Mätt oenighet
# Pinnacle vs Smarkets: median 1,12 pp, men 11 % av selektionerna skiljer mer än
# HELA tröskeln. Därför loggas ankare 2 vid first och vid stängning — men det
# får ALDRIG påverka urval, edge, q, notiser eller signal_version, eftersom en
# selektionsändring byter signalversion och nollställer de 147 stängda flaggorna.
# Promotion till en riktig gate är förregistrerad i docs/tva-ankare-2026-07-25.md.
ANCHOR2_SOURCE = "smarkets"
ANCHOR2_MARKETS = frozenset({"1x2"})   # Smarkets täcker bara 1X2 i dag

# SKUGGKÄLLOR (2026-07-27) — ren insamling som varken är bok ELLER ankare.
# Matchbook samlas som TREDJE oberoende marknadsreferens (bästa back-odds +
# faktisk likviditet i snabbfönstret) men ska per den förregistrerade planen
# (docs/bookmaker-kallplan-2026-07-25.md) enbart skuggjämföras mot Pinnacle/
# Smarkets i minst 28 dagar: den får INTE in i BOOKS (insamlingens bokjakt),
# INTE i ANCHOR_SOURCES/ANCHOR2_SOURCE (värderingens ankare) och får aldrig
# skapa flaggor, notiser, CLV-rader eller steam. Spärren här är samma klass
# som ankarspärren ovan: utan den hade "allt utom pinnacle och ankare" gjort
# Matchbook till en bok att slå (192-flaggors-felet). matches_payload
# strippar dessutom skuggkällorna ur payloaden — dubbelt skydd.
SHADOW_SOURCES = frozenset({"matchbook"})
PRICE_PRESENCE_VERSION = "last-seen-available-cdn-age-v2"
Q_NOTIFY = 0.015       # push-notis på KVALITET q = edge/(odds−1) (Kelly-andelen):
                       # samma edge är mycket mer pålitlig på låga odds — ett litet
                       # fel i fair-sannolikheten blåser upp högoddsar-edges enormt.
                       # 0.015 ≈ edge 1,5 % @ 2.0, 3 % @ 3.0, 21 % @ 15.0.
STEAM_FLAG_PP = 3.5    # 🔥 markant (6h- eller 24h-skift)
STEAM_STRONG_PP = 6.0
NOTIFY_MAX_ODDS = 4.0  # flaggor över 4,00 har inte slagit stängningspriset. De
                       # loggas i facitet som förut men larmas inte. Samma
                       # gräns som MAX_VALUE_ODDS i frontend (lib/oddsetValue.js).
STEAM_NOTIFY_PP = 5.0  # push på 6h-skiftet (snabb rörelse = träningsmatch-caset)

_MARKET_SIGNS = {"1x2": ("1", "X", "2"), "ah": ("H", "A"), "ou": ("O", "U"),
                 "cor": ("O", "U")}
MARKET_LABEL = {"1x2": "1X2", "ah": "AH", "ou": "Ö/U", "cor": "Hörnor"}

# Signal-relevanta parametrar för SHARP-tiern (devig + trösklar + linjeregel) —
# grunden för sharp-sidans signal_version. Notisvakten ingår INTE: den styr
# larm, inte vilka flaggor som väljs/värderas.
# CLOSING-DRIFT (v8, 2026-08-07 — docs/closing-drift-v8-forregistrering-...).
# Vi jämförde bokens pris mot Pinnacles NUVARANDE pris, alltså som om dagens
# pris vore stängningspriset. Det är det inte: mätt på 10 908 parade
# observationer driftar Pinnacles egen devigade sannolikhet systematiskt per
# BAND fram till stängning — favoriter ned, outsiders upp, mitten inte alls.
#
# Följden syntes rakt i facitet: våra favoritflaggor gav +0,29 % close-EV med
# ett KI som rymmer noll (124 st), medan outsiders gav +5,96 %. Vi flaggade
# alltså mot en falsk marginal som marknaden åt upp till stängning.
#
# Driften är i praktiken KONSTANT mellan T−24h och T−3h och krymper ~5× till
# T−20m, därav två regimer i stället för en glidande skala. Detta är INTE
# momentum: korrelationen mellan tidig och sen rörelse är +0,020 (R²=0,000),
# så trenden går inte att rida. Det här är en nivåkorrigering per band.
DRIFT_EARLY_H = 3.0          # gränsen mellan de två regimerna, i timmar
DRIFT_FAV_P = 0.50           # band sätts på Pinnacles OJUSTERADE fair
DRIFT_OUT_P = 0.25
DRIFT_EARLY = {"fav": -0.0060, "mid": 0.0, "out": +0.0030}
DRIFT_LATE = {"fav": -0.0012, "mid": 0.0, "out": +0.0007}

# ANKARE PER MARKNAD (anchor-v2, aktiverad 2026-12-01 efter Samans beslut om
# Spår A utan 8-veckors väntan). Smarkets ankrar 1X2 (med spread-tak ≤ 200 bp,
# microprice och 2 pp Betfair Exchange-konsensus när den finns) och Ö/U
# (redan spread-filtrerad); SBOBET ankrar AH inklusive alt-linor från
# `oddset_anchor_v2_quote` så AH-CLV inte censureras vid linjeflytt.
# Hörnor saknar fortfarande skarpt ankare.
ANCHOR_V1_MARKETS = {"1x2": "smarkets", "ah": "sbobet"}
ANCHOR_BY_MARKET = {"1x2": "smarkets", "ah": "sbobet", "ou": "smarkets"}
# Pinnacle-perioden (sharp v8 t.o.m. 2026-11-05): samma kod med denna
# konfiguration ger exakt den gamla beräkningen OCH den gamla signalversionen
# (drift band-v8 och alt-linjer gäller bara när ankaret är Pinnacle). Används
# av testerna för den perioden och om Saman beslutar att Pinnacle ska tillbaka.
LEGACY_ANCHORS = {"1x2": "pinnacle", "ah": "pinnacle", "ou": "pinnacle",
                  "cor": "pinnacle"}
ANCHOR_LABEL = {"smarkets": "Smarkets", "sbobet": "SBOBET", "pinnacle": "Pinnacle"}
# Flaggor loggade före ANCHOR_SWITCH_AT stängs mot Pinnacle; mellan
# ANCHOR_SWITCH_AT och ANCHOR_V2_SWITCH_AT mot anchor-v1; därefter mot anchor-v2.
ANCHOR_SWITCH_AT = "2026-11-06T00:48:00Z"
ANCHOR_V2_SWITCH_AT = "2026-12-01T07:00:00Z"
DEVIG_SIGMA_P = 0.005        # basosäkerhet i devigad sannolikhet för q_cons

def sharp_params(anchors: Optional[dict] = None) -> dict:
    """Sharp-tierns signalparametrar för en ankarkonfiguration.

    Pinnacle-konfigurationen ger ORDAGRANT de gamla parametrarna, alltså samma
    fingeravtryck (s-2f14f9a6 med dagens DATA_VERSION). Varje annan
    konfiguration bär ankarna i fingeravtrycket: ankaret byter selektion och
    stängning, alltså MÅSTE signalversionen byta och facitet börja om."""
    anchors = ANCHOR_BY_MARKET if anchors is None else anchors
    base = {"devig": "power", "edge_log": EDGE_LOG,
            "same_line": True, "best_book": True,
            "price_max_age_min": PRICE_MAX_AGE_MIN,
            "price_presence": PRICE_PRESENCE_VERSION}
    if anchors == LEGACY_ANCHORS:
        return {**base,
                "alt_lines": True,   # samma-linje via sharpens alt-linjer (2026-07-20)
                "closing_drift": "band-v8",
                "drift_early": sorted(DRIFT_EARLY.items()),
                "drift_late": sorted(DRIFT_LATE.items()),
                "drift_split_h": DRIFT_EARLY_H}
    return {**base, "devig": "power_v2", "anchors": sorted(anchors.items()),
            "anchor_version": anchor_v2.VERSION,
            "spread_max_bp": anchor_v2.SPREAD_MAX_BP,
            "consensus_tol_pp": anchor_v2.CONSENSUS_TOL_PP,
            "alt_lines": True, "closing_drift": None}


SHARP_PARAMS = sharp_params()   # dagens konfiguration (läs sharp_params() i ny kod)


def drift_adjust(fair: dict[str, float], hours_to_start: Optional[float]
                 ) -> dict[str, float]:
    """Korrigera devigad sharp-fair mot FÖRVÄNTAD stängning.

    Bandet bestäms på den OJUSTERADE sannolikheten — annars blir gränsen
    cirkulär (en justering skulle kunna flytta ett tecken mellan band och
    därmed ändra sin egen justering).

    Sannolikheterna normaliseras medvetet INTE om efteråt. Det här korrigerar
    ett skattningsfel i nivå, det är ingen ny devigering; att tvinga tillbaka
    summan till 1 hade ätit upp precis den asymmetri mätningen visar.
    """
    if hours_to_start is None:
        return fair
    table = DRIFT_EARLY if hours_to_start >= DRIFT_EARLY_H else DRIFT_LATE
    out = {}
    for sign, p in fair.items():
        band = ("fav" if p >= DRIFT_FAV_P
                else "out" if p < DRIFT_OUT_P else "mid")
        # golv/tak: en justering får aldrig skapa en omöjlig sannolikhet
        out[sign] = min(0.999, max(0.001, p + table[band]))
    return out


def _devig(odds: dict, signs: tuple, *, use_v2: bool = False) -> Optional[dict[str, float]]:
    inv = {}
    for s in signs:
        o = odds.get(s)
        if not o or o <= 1.0:
            return None
        inv[s] = 1.0 / o
    return power_probs_v2(inv) if use_v2 else _power_probs(inv)


def _quote_fresh(seen_iso: Optional[str], now: dt.datetime) -> bool:
    if not seen_iso:
        return False
    try:
        seen = dt.datetime.fromisoformat(seen_iso.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return False
    return (now - seen).total_seconds() / 60 <= PRICE_MAX_AGE_MIN


def _anchor_v2_1x2_fair(m: dict, p: dict, odds: dict,
                        now_dt: dt.datetime) -> tuple[Optional[dict[str, float]], Optional[float], Optional[str]]:
    """anchor-v2 för Smarkets 1X2: spread-tak ≤ 200 bp + microprice + Betfair Ex konsensus.

    Om orderboksdjup saknas i payloaden (t.ex. före första djupinsamlingen eller
    i enklare tester) används `power_probs_v2` på Smarkets mid, men Betfair Ex-
    konsensus inom 2 pp tillämpas fortfarande om en färsk Betfair-rad finns."""
    bf_m = (odds.get("betfair_ex") or {}).get("1x2") or {}
    bf_odds = ({s: bf_m.get(s) for s in ("1", "X", "2")}
               if bf_m.get("fresh") and all(bf_m.get(s) for s in ("1", "X", "2"))
               else None)
    book = (m.get("anchor_v2") or {}).get("smarkets_1x2") or {}
    has_depth = (len(book) == 3 and all(
        _quote_fresh((book.get(s) or {}).get("last_seen_at"), now_dt)
        for s in ("1", "X", "2")))
    if has_depth:
        res = anchor_v2.anchor_1x2(book, bf_odds)
        if res["probs"] is None:
            return None, None, res["reason"]
        spreads = [(book[s]["offer"] - book[s]["bid"]) for s in ("1", "X", "2")
                   if book[s].get("bid") and book[s].get("offer")]
        return res["probs"], (max(spreads) if spreads else None), res["basis"]
    sm = _devig(p, ("1", "X", "2"), use_v2=True)
    if not sm:
        return None, None, "ofullstandig_smarkets"
    if bf_odds:
        bf = anchor_v2.devig_multiplicative(bf_odds)
        if bf:
            both = anchor_v2.consensus(sm, bf)
            if both is None:
                return None, None, "borserna_oense"
            return both, None, "konsensus"
    return sm, None, "smarkets"


def _anchor_v2_sbobet_ah_alt_fair(m: dict, line,
                                  now_dt: dt.datetime) -> Optional[dict[str, float]]:
    """SBOBET AH alt-lina ur `oddset_anchor_v2_quote` på exakt bokens lina."""
    if line is None:
        return None
    sb_alt = (m.get("anchor_v2") or {}).get("sbobet_ah") or {}
    slot = sb_alt.get(int(round(float(line) * 1000)))
    if not slot or not _quote_fresh(slot.get("last_seen_at"), now_dt):
        return None
    if not slot.get("H") or not slot.get("A"):
        return None
    return _devig({"H": slot["H"], "A": slot["A"]}, ("H", "A"), use_v2=True)


def attach_price_status(matches: list[dict],
                        now: Optional[dt.datetime] = None) -> None:
    """Stämpla varje marknad med fresh/age_minutes från observationslagret.

    Saknad provenance är avsiktligt inte färsk: en signal får hellre utebli än
    byggas på ett pris vars fortsatta närvaro inte kan bevisas.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    for match in matches:
        for markets in (match.get("odds") or {}).values():
            for market in markets.values():
                if not isinstance(market, dict):
                    continue
                seen = market.get("last_seen_at")
                try:
                    seen_at = dt.datetime.fromisoformat(seen.replace("Z", "+00:00"))
                    age = max(0.0, (now - seen_at).total_seconds() / 60)
                except (AttributeError, ValueError):
                    age = None
                market["age_minutes"] = round(age, 1) if age is not None else None
                market["fresh"] = bool(
                    market.get("available") and age is not None
                    and age <= PRICE_MAX_AGE_MIN)


def _alt_fair(alt_market: dict, line, signs: tuple,
              now: dt.datetime) -> Optional[dict[str, float]]:
    """Devigad fair från sharpens alt-linje på EXAKT bokens lina — färsk
    (≤ PRICE_MAX_AGE_MIN, available) annars None. Rent marknadspris, ingen
    modellhärledning; samma-linje-metodregeln uppfylls per konstruktion."""
    if line is None:
        return None
    slot = alt_market.get(int(round(float(line) * 1000)))
    if not slot or not slot.get("available"):
        return None
    try:
        seen = dt.datetime.fromisoformat(slot["last_seen_at"].replace("Z", "+00:00"))
    except (KeyError, AttributeError, ValueError):
        return None
    if (now - seen).total_seconds() / 60 > PRICE_MAX_AGE_MIN:
        return None
    odds = {s: slot.get(s) for s in signs}
    if any(not o for o in odds.values()):
        return None
    return _devig(odds, signs)


def anchor2_fair(odds: dict, market: str,
                 signs: tuple) -> tuple[Optional[dict[str, float]], Optional[str]]:
    """Devigad fair från ANDRA ankaret, eller (None, skäl).

    Skuggmätning: returvärdet får aldrig gå in i edge/urval — bara i loggen.
    Samma färskhetskrav som huvudankaret, annars mäter vi mot ett dött pris.
    """
    if market not in ANCHOR2_MARKETS:
        return None, f"{ANCHOR2_SOURCE} saknar {MARKET_LABEL.get(market, market)}"
    a2 = (odds.get(ANCHOR2_SOURCE) or {}).get(market)
    if not a2:
        return None, "ankare 2 saknar matchen"
    if not a2.get("fresh"):
        return None, f"ankare 2 äldre än {PRICE_MAX_AGE_MIN} min"
    fair = _devig(a2, signs)
    if not fair:
        return None, "ankare 2 ofullständig marknad"
    return fair, None


def _held_after_sharp_change(sharp: dict, book: dict) -> bool:
    """Bevisat kvarhängande bokpris efter sharpens senaste prisändring.

    `fetched_at` flyttas bara när priset ändras, medan `last_seen_at` flyttas
    när samma pris återbekräftas. Boken står alltså bevisligen kvar när dess
    nuvarande pris skapades före sharpändringen och därefter observerades igen.
    Färskhet/available kontrolleras separat av attach_value.
    """
    try:
        sharp_changed = dt.datetime.fromisoformat(
            sharp["fetched_at"].replace("Z", "+00:00"))
        book_changed = dt.datetime.fromisoformat(
            book["fetched_at"].replace("Z", "+00:00"))
        book_seen = dt.datetime.fromisoformat(
            book["last_seen_at"].replace("Z", "+00:00"))
    except (KeyError, AttributeError, ValueError):
        return False
    return book_changed < sharp_changed <= book_seen


def attach_value(matches: list[dict]) -> None:
    """Sätter m['value'] = {market: {sign: {edge, fair, odds, book, anchor}}}.
    Fair = devigat ankarpris (ANCHOR_BY_MARKET: Smarkets för 1X2, SBOBET för
    handikapp); edge räknas mot BÄSTA odds bland de spelbara böckerna —
    posten säger vilken bok och vilket ankare. Handikappet kräver samma lina
    som ankaret. Startade matcher hoppas över (live-odds ljuger)."""
    now_dt = dt.datetime.now(dt.timezone.utc)
    attach_price_status(matches, now_dt)
    now = now_dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    for m in matches:
        val: dict = {}
        m["value"] = val
        if m.get("data_conflict"):
            continue
        if (m.get("start") or "9") <= now:
            continue
        odds = m.get("odds") or {}
        # Böcker vi letar värde HOS = allt utom Pinnacle, ankarkällorna OCH
        # skuggkällorna (Smarkets är sharp-referens, Matchbook ren skugga —
        # ingen av dem är en spelbar mjuk bok).
        books = {src: v for src, v in odds.items()
                 if src != "pinnacle" and src not in ANCHOR_SOURCES
                 and src not in SHADOW_SOURCES}
        alt = m.get("sharp_alt") or {}
        # Timmar kvar till avspark styr driftregimen (bara Pinnacle-ankaret).
        hours_left = None
        if m.get("start"):
            try:
                start_dt = dt.datetime.fromisoformat(
                    m["start"].replace("Z", "+00:00"))
                hours_left = (start_dt - now_dt).total_seconds() / 3600.0
            except ValueError:
                hours_left = None
        for market, signs in _MARKET_SIGNS.items():
            anchor = ANCHOR_BY_MARKET.get(market)
            if not anchor:
                continue          # inget ankare för marknaden ⇒ inga flaggor
            p = (odds.get(anchor) or {}).get(market)
            if not p or not p.get("fresh"):
                continue
            pinnacle_anchor = anchor == "pinnacle"
            spread_p = None
            anchor_basis = None
            if market == "1x2" and anchor == "smarkets":
                fair_main, spread_p, anchor_basis = _anchor_v2_1x2_fair(
                    m, p, odds, now_dt)
            else:
                fair_main = _devig(p, signs, use_v2=not pinnacle_anchor)
            if not fair_main:
                continue
            if pinnacle_anchor:
                # band-v8 är uppmätt på Pinnacles stängning och gäller bara där.
                fair_main = drift_adjust(fair_main, hours_left)
            for sign in signs:
                # bästa EDGE över böckerna: samma-linje-regeln uppfylls antingen
                # via huvudlinan eller via ankarets alt-linje på BOKENS lina —
                # båda är rena marknadspriser. SvS först så ties inte visas som sidobok.
                best = None   # (edge, bok, odds, fair, linje, via_alt)
                for bk in sorted(books, key=lambda b: b != "svenskaspel"):
                    s = books[bk].get(market)
                    if not s or not s.get("fresh") or not s.get(sign):
                        continue
                    via_alt = False
                    if market == "1x2" or p.get("line") == s.get("line"):
                        fair_here = fair_main
                    elif pinnacle_anchor:
                        # Alt-linjen är samma sorts sharp-pris och driftar
                        # likadant — den måste justeras med, annars vore
                        # huvudlinan och alt-linan olika estimand.
                        fair_here = _alt_fair(alt.get(market) or {},
                                              s.get("line"), signs, now_dt)
                        if fair_here:
                            fair_here = drift_adjust(fair_here, hours_left)
                        via_alt = fair_here is not None
                    elif anchor == "sbobet" and market == "ah":
                        fair_here = _anchor_v2_sbobet_ah_alt_fair(
                            m, s.get("line"), now_dt)
                        via_alt = fair_here is not None
                    else:
                        continue      # övriga marknader kräver huvudlinan
                    if not fair_here:
                        continue
                    edge = fair_here[sign] * s[sign] - 1.0
                    if best is None or edge > best[0]:
                        line = p.get("line") if market == "1x2" else s.get("line")
                        best = (edge, bk, s[sign], fair_here[sign], line, via_alt)
                if not best:
                    continue
                edge, bk, o, fp, line, via_alt = best
                sigma_p = math.hypot((spread_p / 2.0) if spread_p else 0.0, DEVIG_SIGMA_P)
                edge_cons = (fp - sigma_p) * o - 1.0
                entry = {
                    "edge": round(edge, 4), "fair": round(fp, 4),
                    "q": round(edge / max(o - 1.0, 0.01), 4),  # Kelly-kvalitet
                    "q_cons": round(edge_cons / max(o - 1.0, 0.01), 4),
                    "odds": o, "book": bk, "anchor": anchor,
                    "line": line, "derived": bool(p.get("derived"))}
                if anchor_basis:
                    entry["anchor_basis"] = anchor_basis
                if via_alt:
                    entry["alt_line"] = True
                elif _held_after_sharp_change(p, books[bk][market]):
                    # UI:t får säga "står kvar" endast med detta tidsbevis.
                    # Det påverkar inte edge, urval, notiser eller signalversion.
                    entry["held_after_sharp"] = True
                    entry["sharp_changed_at"] = p.get("fetched_at")
                # ANDRA ANKARET BORTKOPPLAT 2026-08-07. Smarkets har 56 030
                # priser på 1X2 och NOLL på AH/Ö/U/hörnor, så den kunde bara
                # mäta 225 av 931 sharp-flaggor (24 %) — och 271 av
                # frånvaronoteringarna var "saknar AH"/"saknar Ö/U", alltså
                # brus om ett känt strukturellt hål. Spärren i
                # ANCHOR_SOURCES står kvar: den är en SÄKERHETSSPÄRR, inte en
                # användning. Utan den blir Smarkets en spelbar bok igen, och
                # det gav 184 av 476 felaktiga sharp-flaggor 2026-07-25.
                val.setdefault(market, {})[sign] = entry


def _probs_at(pts: dict[str, list], signs: tuple, t: dt.datetime,
              oldest_ok_after: Optional[dt.datetime] = None) -> Optional[dict[str, float]]:
    """Devigade sannolikheter vid tidpunkt t ur punktserier {sign: [{'t','o'},...]}.
    oldest_ok_after: om serien är yngre än fönstret men äldsta punkten är äldre än
    denna gräns används den — skift över kortare tid är en STARKARE signal, och
    utan fallback är steam blind tills insamlingen samlat ett helt fönster."""
    odds = {}
    for s in signs:
        seq = pts.get(s) or []
        last = None
        for p in seq:
            if p["t"] <= t:
                last = p["o"]
            else:
                break
        if last is None and oldest_ok_after and seq and seq[0]["t"] <= oldest_ok_after:
            last = seq[0]["o"]
        if not last:
            return None
        odds[s] = last
    return _devig(odds, signs)


def attach_steam(matches: list[dict]) -> None:
    """Sätter m['steam'] = {sign: {'h6': pp, 'h24': pp}} ur 1X2-ankarets serie
    (Smarkets sedan anchor-v1). Positivt = sannolikheten UPP sedan dess."""
    now = dt.datetime.now(dt.timezone.utc)
    signs = _MARKET_SIGNS["1x2"]
    anchor = ANCHOR_BY_MARKET["1x2"]
    for m in matches:
        if m.get("data_conflict"):
            continue
        current = ((m.get("odds") or {}).get(anchor) or {}).get("1x2") or {}
        if not current.get("fresh"):
            continue
        mv = ((m.get("movement") or {}).get(anchor) or {}).get("1x2") or {}
        pts = {}
        for s in signs:
            pl = []
            for p in (mv.get(s) or {}).get("pts") or []:
                try:
                    pl.append({"t": dt.datetime.fromisoformat(p["t"].replace("Z", "+00:00")),
                               "o": p["o"]})
                except ValueError:
                    pass
            pts[s] = pl
        cur = _probs_at(pts, signs, now)
        if not cur:
            continue
        steam: dict = {}
        for hours, key in ((6, "h6"), (24, "h24")):
            then = _probs_at(pts, signs, now - dt.timedelta(hours=hours),
                             oldest_ok_after=now - dt.timedelta(hours=hours / 2))
            if not then:
                continue
            for s in signs:
                pp = (cur[s] - then[s]) * 100
                if abs(pp) >= 0.05:
                    steam.setdefault(s, {})[key] = round(pp, 1)
        if steam:
            m["steam"] = steam


# --- CLV-logg + notiser (körs från oddset.collect) -----------------------------

def _fmt_pct(x: float) -> str:
    return f"{x * 100:+.1f}%"


def log_and_notify(store: Storage, matches: list[dict],
                   present: Optional[set] = None) -> dict:
    """Logga sharp-edges i CLV-facitet (first/best) och pusha notiser (ntfy).
    Härledd fair (P~) loggas ALDRIG — bara riktiga marknadspriser.

    present = notisvakten (WP2-mini): mängden (match_id, källa, marknad) som
    observerades i det aktuella lyckade insamlingsvarvet. En notis (inkl.
    🔔-historikposten) skapas BARA om både bokpriset och Pinnacle-priset för
    marknaden är närvarobekräftade — ett pris som försvunnit ur källans svar
    (suspenderat/plockat/källfel) kan inte larmas på. None = ingen vakt
    (bakåtkompatibelt för direktanrop); CLV-loggningen berörs inte (facitets
    färskhet hanteras av fulla WP2)."""
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    git = _code_version()
    vers = signal_versions(store)
    n_logged = n_pushed = n_gated = 0

    def _fresh(mid: str, book: Optional[str], market: str) -> bool:
        if present is None:
            return True
        return ((mid, book, market) in present
                and (mid, ANCHOR_BY_MARKET.get(market), market) in present)
    for m in matches:
        if m.get("data_conflict"):
            continue
        desc = f"{m['home']} – {m['away']}"
        for market, per_sign in (m.get("value") or {}).items():
            for sign, v in per_sign.items():
                if v["edge"] < EDGE_LOG or v.get("derived"):
                    continue
                store.oddset_log_flag({
                    "match_id": m["id"], "market": market, "sign": sign,
                    "line": v.get("line"), "league": m.get("league"),
                    "description": desc, "match_start": m.get("start"),
                    "at": at, "odds": v["odds"], "fair": v["fair"],
                    "edge": v["edge"], "book": v.get("book"),
                    "model_version": vers["sharp"], "git_hash": git,
                    # skuggmätning — ingår INTE i signalversionen
                    # ankare 2 bortkopplat 2026-08-07; kolumnerna behålls i
                    # tabellen för historikens skull men fylls inte längre
                    "anchor2_source": None, "anchor2_fair": None,
                    "anchor2_edge": None, "anchor2_note": None})
                n_logged += 1
                if v.get("q", 0) >= Q_NOTIFY and v["odds"] <= NOTIFY_MAX_ODDS:
                    if not _fresh(m["id"], v.get("book"), market):
                        n_gated += 1   # priset ej sett i detta varv — larma inte
                        continue
                    key = f"oddset_ntfy_edge:{m['id']}:{market}:{sign}"
                    if not store.meta_get(key):
                        lt = f" {v['line']:+g}" if market == "ah" else \
                             f" {v['line']:g}" if market in ("ou", "cor") else ""
                        bok = {"svenskaspel": "SvS"}.get(v.get("book"),
                                                         (v.get("book") or "?").title())
                        title = f"Värde: {desc}"
                        msg = (f"{MARKET_LABEL[market]}{lt} {sign} @ {v['odds']:.2f} hos {bok}"
                               f" — fair {1 / v['fair']:.2f} "
                               f"({ANCHOR_LABEL.get(v.get('anchor'), v.get('anchor'))})"
                               f" = {_fmt_pct(v['edge'])} edge")
                        # trigga alltid (historiken i UI); pusha bara med NTFY_TOPIC
                        sent = notify.enabled() and notify.push(title, msg, tags="moneybag")
                        store.meta_set(key, json.dumps(
                            {"at": at, "title": title, "msg": msg, "sent": bool(sent)},
                            ensure_ascii=False))
                        n_pushed += bool(sent)
        # modellens forward-logg (amber-tier, market 'm1x2'): loggas för facit,
        # notifierar ALDRIG. Det här är vägen mot grönt — modellen får grön status
        # per liga först när dess loggade flaggor visar positiv close-EV över tid.
        # loggtröskel 2 % (lägre än UI-pillens 5 %): backtest v2 visade att just
        # 2–8 %-bandet var det intressanta i Allsvenskan — och fler loggade
        # flaggor ger snabbare facit (grönt-kriteriet kräver ≥50 stängda).
        # Även AH/ÖU forward-loggas (market mah/mou) — facit per marknad.
        md = m.get("model") or {}
        svs_all = (m.get("odds") or {}).get("svenskaspel") or {}
        model_flags = [("m1x2", None, sign, e, md.get("p", {}).get(sign),
                        (svs_all.get("1x2") or {}).get(sign))
                       for sign, e in (md.get("edges") or {}).items()]
        for market in ("ah", "ou"):
            mp = md.get(market)
            if not mp:
                continue
            sv = svs_all.get(market) or {}
            model_flags += [(f"m{market}", mp.get("line"), sd, e,
                             mp.get(f"p{sd}"), sv.get(sd))
                            for sd, e in (mp.get("edges") or {}).items()]
        for mkt, line, sign, e, fair, svs_odds in model_flags:
            if e is None or e < 0.02 or not svs_odds or fair is None:
                continue
            store.oddset_log_flag({
                "match_id": m["id"], "market": mkt, "sign": sign,
                "line": line, "league": m.get("league"), "description": desc,
                "match_start": m.get("start"), "at": at, "odds": svs_odds,
                "fair": fair, "edge": e, "book": "svenskaspel",
                "tier": "model", "model_version": vers["model"], "git_hash": git})
            n_logged += 1
        # snabb sharp-rörelse (6h) — boken kan hänga efter (träningsmatch-caset)
        for sign, sh in (m.get("steam") or {}).items():
            pp = sh.get("h6")
            if pp is None or abs(pp) < STEAM_NOTIFY_PP:
                continue
            if present is not None and (m["id"], ANCHOR_BY_MARKET["1x2"], "1x2") not in present:
                n_gated += 1   # steam-siffran bygger på en serie som inte
                continue       # bekräftades i detta varv — larma inte
            key = f"oddset_ntfy_steam:{m['id']}:{sign}"
            if not store.meta_get(key):
                title = f"Steam: {desc}"
                msg = (f"{ANCHOR_LABEL[ANCHOR_BY_MARKET['1x2']]} har flyttat {sign} {pp:+.1f} pp på 6 h — "
                       f"kolla om SvS/andra böcker hängt med")
                sent = notify.enabled() and notify.push(title, msg, tags="fire")
                store.meta_set(key, json.dumps(
                    {"at": at, "title": title, "msg": msg, "sent": bool(sent)},
                    ensure_ascii=False))
                n_pushed += bool(sent)
    return {"logged": n_logged, "pushed": n_pushed, "gated": n_gated}


def closing_snapshot(store: Storage, row: dict) -> dict:
    """Rent marknadsfacit för en flagga/prediktion, utan att skriva i DB."""
    def _seen_after(row: dict, threshold: dt.datetime) -> bool:
        try:
            return dt.datetime.fromisoformat(
                row["last_seen_at"].replace("Z", "+00:00")) >= threshold
        except (AttributeError, ValueError):
            return False

    def _move_score(market: str, sign: str, delta: float) -> float:
        if market == "ah":
            return -delta if sign == "H" else delta
        return delta if sign == "O" else -delta

    # modell-flaggor (m1x2/mah/mou) stängs mot samma sharp-marknad utan m-prefix
    hist_market = (row["market"][1:] if row["market"].startswith("m")
                   else row["market"])
    signs = _MARKET_SIGNS.get(hist_market)
    if not signs:
        return {"fair": None, "odds": None, "note": "okänd sharp-marknad"}
    sources = closing_sources(row, hist_market)
    if not sources:
        return {"fair": None, "odds": None, "note": "inget ankare för marknaden"}
    legacy = sources == ("pinnacle", "derived")
    rows = store.oddset_history_before(
        row["match_id"], hist_market, row["match_start"], sources=sources)
    last: dict[str, dict] = {}
    for price in rows:
        last[price["sign"]] = price
    if len(last) < len(signs):
        return {"fair": None, "odds": None, "note": "ingen sharp-stängning"}
    if any(not price.get("available") for price in last.values()):
        return {"fair": None, "odds": None,
                "note": "sharp-stängning ej tillgänglig"}
    start = dt.datetime.fromisoformat(row["match_start"].replace("Z", "+00:00"))
    fresh_after = start - dt.timedelta(minutes=PRICE_MAX_AGE_MIN)
    if any(not _seen_after(price, fresh_after) for price in last.values()):
        return {"fair": None, "odds": None,
                "note": f"sharp-stängning äldre än {PRICE_MAX_AGE_MIN} min"}

    if hist_market == "1x2":
        target = last
        closing_line = line_delta = move_score = None
        note = None
    else:
        closing_lines = {last[s].get("line") for s in signs}
        if len(closing_lines) != 1 or None in closing_lines:
            return {"fair": None, "odds": None,
                    "note": "inkonsistent sharp-stängningslina"}
        closing_line = closing_lines.pop()
        flag_line = row.get("line")
        if flag_line is None:
            return {"fair": None, "odds": None, "note": "flagglina saknas"}
        line_delta = round(closing_line - flag_line, 4)
        move_score = round(_move_score(hist_market, row["sign"], line_delta), 4)
        target = {}
        target_key = int(round(float(flag_line) * 1000))
        for price in rows:
            line = price.get("line")
            if line is not None and int(round(float(line) * 1000)) == target_key:
                target[price["sign"]] = price
        same_line_fresh = (len(target) == len(signs)
                           and all(_seen_after(price, fresh_after)
                                   for price in target.values()))
        if not same_line_fresh and legacy:
            # alt-linjelagret (Pinnacle): sharpens pris på FLAGGANS lina kan finnas där
            # även när huvudlinan flyttat — färskt exakt-line-close utan censur
            alt_target: dict[str, dict] = {}
            for price in store.oddset_sharp_alt_before(
                    row["match_id"], hist_market, row["match_start"]):
                if int(round(float(price["line"]) * 1000)) == target_key:
                    alt_target[price["sign"]] = price
            if (len(alt_target) == len(signs)
                    and all(price.get("available") for price in alt_target.values())
                    and all(_seen_after(price, fresh_after)
                            for price in alt_target.values())):
                target = alt_target
                same_line_fresh = True
        elif not same_line_fresh and sources == ("sbobet",) and hist_market == "ah":
            # anchor-v2: SBOBET:s alt-linor i oddset_anchor_v2_quote löser AH-censureringen
            alt_target = {}
            for price in store.anchor_v2_sbobet_ah_before(
                    row["match_id"], row["match_start"]):
                if (price.get("line") is not None
                        and int(round(float(price["line"]) * 1000)) == target_key
                        and price.get("odds")):
                    alt_target[price["sign"]] = price
            if (len(alt_target) == len(signs)
                    and all(_seen_after(price, fresh_after)
                            for price in alt_target.values())):
                target = alt_target
                same_line_fresh = True
        note = None if same_line_fresh else (
            "linje flyttad" if line_delta else
            f"sharp-stängning äldre än {PRICE_MAX_AGE_MIN} min")

    fair = (_devig({s: target[s]["odds"] for s in signs}, signs, use_v2=not legacy)
            if len(target) == len(signs) and note is None else None)
    # Andra ankaret är meningslöst när Smarkets själv är ankaret.
    a2_close = (_anchor2_closing(store, row, hist_market, signs, fresh_after)
                if legacy else None)
    if not fair:
        return {"fair": None, "odds": None,
                "note": note or "ingen sharp-stängning på flaggans lina",
                "closing_line": closing_line, "line_delta": line_delta,
                "line_move_score": move_score, "anchor2_fair": a2_close}
    return {"fair": round(fair[row["sign"]], 4),
            "odds": target[row["sign"]]["odds"], "note": None,
            "closing_line": closing_line, "line_delta": line_delta,
            "line_move_score": move_score, "anchor2_fair": a2_close}


def closing_sources(row: dict, market: str) -> tuple[str, ...]:
    """Källorna en flagga stängs mot: samma ankare som värderade den.

    Flaggor loggade före ANCHOR_SWITCH_AT stängs mot Pinnacle (inkl. härledd);
    mellan ANCHOR_SWITCH_AT och ANCHOR_V2_SWITCH_AT mot anchor-v1 (1X2/AH);
    från ANCHOR_V2_SWITCH_AT mot ANCHOR_BY_MARKET (anchor-v2: 1X2/AH/Ö/U).
    En prediktion som bär sitt ankare (`fair_source`) stängs mot just det ankaret."""
    own = row.get("fair_source")
    if own in ("pinnacle", "derived"):
        return ("pinnacle", "derived")
    if own in ANCHOR_SOURCES:
        return (own,)
    if ANCHOR_BY_MARKET == LEGACY_ANCHORS:
        return ("pinnacle", "derived")
    first = row.get("first_at") or row.get("captured_at") or row.get("at") or ""
    if first < ANCHOR_SWITCH_AT:
        anchor = "pinnacle"
    elif first < ANCHOR_V2_SWITCH_AT:
        anchor = ANCHOR_V1_MARKETS.get(market)
    else:
        anchor = ANCHOR_BY_MARKET.get(market)
    if anchor == "pinnacle":
        return ("pinnacle", "derived")
    return (anchor,) if anchor else ()


def _anchor2_closing(store: Storage, row: dict, hist_market: str, signs: tuple,
                     fresh_after: dt.datetime) -> Optional[float]:
    """Andra ankarets stängningsfair för selektionen — skuggmätning.

    Samma färskhetskrav som huvudstängningen. Returnerar None så snart något
    fattas: en halvmätt stängning är värre än ingen, för den ser ut som enighet.
    """
    if hist_market not in ANCHOR2_MARKETS:
        return None
    rows = store.oddset_history_before(
        row["match_id"], hist_market, row["match_start"],
        sources=(ANCHOR2_SOURCE,))
    last: dict[str, dict] = {}
    for price in rows:
        last[price["sign"]] = price
    if len(last) < len(signs) or any(not p.get("available") for p in last.values()):
        return None
    for price in last.values():
        try:
            seen = dt.datetime.fromisoformat(
                price["last_seen_at"].replace("Z", "+00:00"))
        except (AttributeError, KeyError, ValueError):
            return None
        if seen < fresh_after:
            return None
    fair = _devig({s: last[s]["odds"] for s in signs}, signs)
    return round(fair[row["sign"]], 4) if fair else None


def resolve_closings(store: Storage) -> int:
    """Stäng flaggor mot färskt ankarpris strax före avspark (closing_sources)."""
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = 0
    for flag in store.oddset_unresolved_closings(now):
        close = closing_snapshot(store, flag)
        store.oddset_set_closing(
            flag, close.get("fair"), close.get("odds"), close.get("note"),
            close.get("closing_line"), close.get("line_delta"),
            close.get("line_move_score"), close.get("anchor2_fair"))
        n += 1
    return n


def resolve_outcomes(store: Storage) -> int:
    """Settla 1X2-flaggor mot facitresultat (P2, 2026-07-28).

    KOMPLEMENT till close-EV: grindarna (grönt-kriteriet) ägs oförändrat av
    stängningslinjen — utfallet är validering mot verkligheten och bär allt
    brus låga n innebär. Endast 1X2 i v1; par-marknadernas push-/kvarts-
    linjelogik är en egen fråga. Joinen är oddset_v2._outcome — samma som
    modellspåret (alias, ±1 dygn, tvetydighet ⇒ ingen gissning)."""
    from . import oddset_data
    from .oddset_v2 import _outcome
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    flags = store.oddset_unsettled_outcomes(now)
    if not flags:
        return 0
    results = {lg: oddset_data.merged_results(store, lg)
               for lg in {f.get("league") or "?" for f in flags}}
    n = 0
    for flag in flags:
        match = store.oddset_match(flag["match_id"])
        if not match or not match.get("start"):
            continue
        facit, key = _outcome(store, match, results)
        if facit is None:
            continue
        store.oddset_set_outcome(flag, 1 if facit == flag["sign"] else 0, key)
        n += 1
    return n


def _outcome_stats(rows: list[dict]) -> dict:
    """Resultat-facit (display-only): ROI till first-odds på settlade flaggor."""
    settled = [r for r in rows
               if r.get("outcome") is not None and r.get("first_odds")]
    if not settled:
        return {"n_outcomes": 0, "result_roi": None, "hit_rate": None}
    returns = [(r["first_odds"] if r["outcome"] else 0.0) - 1.0
               for r in settled]
    return {"n_outcomes": len(settled),
            "result_roi": round(sum(returns) / len(settled), 4),
            "hit_rate": round(sum(1 for r in settled if r["outcome"])
                              / len(settled), 4)}


GREEN_MIN_N = 50          # grönt-kriterium v2 (granskningen 2026-07-13):
GREEN_CI_ALPHA = 0.10     # ≥50 stängda OCH undre 90 %-KI-gräns > 0 — KI via
WINSOR_EV = 0.20          # kluster-bootstrap per MATCH (flaggor i samma match är
                          # korrelerade); close-EV winsoriseras ±20 % så en enda
                          # högoddsare inte kan bära (eller sänka) hela snittet


def _cluster_ci(resolved: list[dict], iters: int = 1000,
                alpha: float = GREEN_CI_ALPHA) -> Optional[tuple[float, float]]:
    """Bootstrap-KI för snitt-close-EV med matchen som block (resampla matcher,
    inte flaggor). Deterministiskt seedad — rapporten ska inte fladdra."""
    by_match: dict[str, list[float]] = {}
    for r in resolved:
        by_match.setdefault(r["match_id"], []).append(r["close_ev_w"])
    clusters = list(by_match.values())
    if len(clusters) < 3:
        return None
    rng = random.Random(f"clv:{len(resolved)}:{len(clusters)}")
    means = []
    for _ in range(iters):
        sample = [v for c in rng.choices(clusters, k=len(clusters)) for v in c]
        means.append(sum(sample) / len(sample))
    means.sort()
    lo = means[int(len(means) * alpha / 2)]
    hi = means[min(len(means) - 1, int(len(means) * (1 - alpha / 2)))]
    return round(lo, 4), round(hi, 4)


def _tier_stats(trows: list[dict]) -> dict:
    resolved = [r for r in trows if r["close_ev"] is not None]
    moved = [r for r in trows if r.get("line_move_score") is not None
             and abs(r["line_move_score"]) > 1e-9]
    # ESTIMAND-REGEL (2026-07-24): huvudsiffran och konfidensintervallet måste
    # mäta SAMMA storhet. Tidigare rapporterades det owinsoriserade snittet
    # bredvid ett KI beräknat på det winsoriserade — intervallet kunde då
    # utesluta sitt eget medelvärde (observerat: snitt +6,6 % med KI
    # [+1,1..+4,1]). Nu är avg_close_ev det winsoriserade snittet, precis som
    # KI:t och grönt-kriteriet; det råa snittet redovisas separat som
    # avg_close_ev_raw så att svansarnas storlek fortfarande syns.
    avg_raw = (sum(r["close_ev"] for r in resolved) / len(resolved)) if resolved else None
    avg_w = (sum(r["close_ev_w"] for r in resolved) / len(resolved)) if resolved else None
    ci = _cluster_ci(resolved)
    avg_move = (sum(r["line_move_score"] for r in moved) / len(moved)) if moved else None

    # CENSURERINGSDIAGNOSTIK (2026-07-24). Facitet vägrar med rätta fabricera
    # close-EV när linjen flyttat och inget färskt pris finns på flaggans lina
    # — men då betingas snittet på "linjen stod still", vilket tar bort exakt
    # de fall CLV ska mäta. Vi kan inte hitta på EV för dem, men vi kan visa
    # hur stor censuren är och åt vilket håll den lutar: line_move_score > 0
    # betyder att linjen rörde sig MED selektionen (sannolikt en bra flagga
    # som faller ur snittet), < 0 att den rörde sig emot.
    censored = [r for r in trows
                if r["close_ev"] is None and r.get("line_move_score") is not None]
    cens_pos = sum(1 for r in censored if r["line_move_score"] > 0)
    closable = len(resolved) + len(censored)
    resolved_share = (len(resolved) / closable) if closable else None
    return {"n": len(trows), "n_resolved": len(resolved),
            "n_line_moved": len(moved),
            "n_line_moved_positive": sum(r["line_move_score"] > 0 for r in moved),
            "avg_line_move_score": round(avg_move, 4) if avg_move is not None else None,
            "avg_close_ev": round(avg_w, 4) if avg_w is not None else None,
            "avg_close_ev_raw": round(avg_raw, 4) if avg_raw is not None else None,
            "estimand": f"winsoriserad ±{int(WINSOR_EV * 100)} %",
            "n_censored": len(censored),
            "n_censored_favorable": cens_pos,
            "resolved_share": round(resolved_share, 3) if resolved_share else None,
            "ci": list(ci) if ci else None,
            # Grönt kräver nu även att facitet är representativt: är mer än
            # hälften av de stängbara flaggorna censurerade mäter snittet ett
            # icke-slumpmässigt urval och får inte ensamt ge grönt.
            "green_ready": bool(len(resolved) >= GREEN_MIN_N and ci and ci[0] > 0
                                and (resolved_share or 0) >= 0.5)}


def clv_report(store: Storage) -> dict:
    """Facit per tier: höll edgen till stängning? close_ev = closing_fair ×
    first_odds − 1. 'sharp' är den spelbara signalen; 'model' är forward-testet.
    Grönt-kriterium v2: n_resolved ≥ 50 OCH undre bootstrap-KI-gränsen > 0
    (kluster per match, winsoriserad EV) — per tier och per liga/marknad i
    'groups'. Positivt snitt ensamt räcker inte (brus, korrelation, extremodds)."""
    rows = store.oddset_clv_rows()
    for r in rows:
        if r["closing_fair"] is not None and r["first_odds"]:
            ev = r["closing_fair"] * r["first_odds"] - 1.0
            r["close_ev"] = round(ev, 4)
            r["close_ev_w"] = max(-WINSOR_EV, min(WINSOR_EV, ev))
        else:
            r["close_ev"] = None
    out = {"rows": rows}
    for tier in ("sharp", "model"):
        trows = [r for r in rows if (r.get("tier") or "sharp") == tier]
        out[tier] = {**_tier_stats(trows), **_outcome_stats(trows)}
    # Aktiva versioner per tier: UI:t måste kunna skilja "gäller nu" från
    # historik — Labb visade 26 rader gamla hashar utan markering innan
    # (docs/labb-ui-nulage-2026-08-05.md). Markeringen är display; grupperingen
    # och grönt-kriteriet är oförändrade.
    vers = signal_versions(store)
    out["active_versions"] = vers
    # nedbrutet facit: liga × marknad × version inom tier (bara grupper med data)
    groups: dict[tuple, list[dict]] = {}
    for r in rows:
        key = ((r.get("tier") or "sharp"), r.get("league") or "?",
               r.get("market") or "?", r.get("model_version") or "-")
        groups.setdefault(key, []).append(r)

    def _span(v: list[dict]) -> dict:
        # first_at är ISO-strängar — lexikal min/max är kronologisk
        ts = [r["first_at"] for r in v if r.get("first_at")]
        return {"first_at_min": min(ts) if ts else None,
                "first_at_max": max(ts) if ts else None}

    out["groups"] = [
        {"tier": k[0], "league": k[1], "market": k[2], "version": k[3],
         "active": k[3] == vers.get(k[0]), **_span(v),
         **_tier_stats(v), **_outcome_stats(v)}
        for k, v in sorted(groups.items()) if any(r["close_ev"] is not None for r in v)]
    # bakåtkompatibelt (UI:t före tier-uppdelningen)
    out["n"], out["n_resolved"] = out["sharp"]["n"], out["sharp"]["n_resolved"]
    out["avg_close_ev"] = out["sharp"]["avg_close_ev"]
    out["anchor2"] = anchor2_report(rows)
    return out


def anchor2_report(rows: list[dict]) -> dict:
    """Skuggfacit för andra ankaret: är edgen marknadens eller devigens?

    Svarar på tre frågor, alla utan att ändra en enda flagga:
      1. Hur ofta är ankarna oense mer än hela flaggtröskeln (EDGE_LOG)?
      2. Håller edgen även mot ankare 2 vid first (`survives`)?
      3. Skiljer close-EV mellan de som höll mot båda och de som bara höll
         mot Pinnacle?

    Promotion till en riktig gate är förregistrerad i
    docs/tva-ankare-2026-07-25.md — den här funktionen BESLUTAR ingenting.
    Gamla flaggor (före 2026-07-25) har anchor2_fair = NULL och räknas som
    ej mätta, aldrig som eniga.
    """
    sharp = [r for r in rows if (r.get("tier") or "sharp") == "sharp"]
    measured = [r for r in sharp if r.get("anchor2_fair") is not None
                and r.get("anchor2_edge") is not None]
    disagree = sorted(abs(r["first_fair"] - r["anchor2_fair"]) * 100
                      for r in measured if r.get("first_fair") is not None)
    survives = [r for r in measured if r["anchor2_edge"] >= EDGE_LOG]

    def _ev(subset: list[dict]) -> Optional[float]:
        evs = [r["close_ev_w"] for r in subset if r.get("close_ev") is not None]
        return round(sum(evs) / len(evs), 4) if evs else None

    notes: dict[str, int] = {}
    for r in sharp:
        if r.get("anchor2_fair") is None:
            notes[r.get("anchor2_note") or "ej mätt (före 2026-07-25)"] = \
                notes.get(r.get("anchor2_note") or "ej mätt (före 2026-07-25)", 0) + 1
    return {
        "source": ANCHOR2_SOURCE,
        "n_sharp": len(sharp),
        "n_measured": len(measured),
        "n_survives_both": len(survives),
        "median_disagree_pp": (round(disagree[len(disagree) // 2], 2)
                               if disagree else None),
        # andelen där oenigheten ensam är större än hela tröskeln = andelen
        # flaggor vars existens kan bero på vilket ankare vi råkade välja
        "share_disagree_over_threshold": (
            round(sum(1 for d in disagree if d / 100 > EDGE_LOG) / len(disagree), 4)
            if disagree else None),
        "avg_close_ev_survives_both": _ev(survives),
        "avg_close_ev_pinnacle_only": _ev([r for r in measured
                                           if r["anchor2_edge"] < EDGE_LOG]),
        "unmeasured_reasons": dict(sorted(notes.items(), key=lambda kv: -kv[1])),
    }
