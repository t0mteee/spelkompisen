"""PH3: systemledger — frys byggarens konkreta förslag före spelstopp och
settla mot riktigt facit + riktig utdelning (pool_draw_settlement).

Benchmarkmatrisen är FÖRREGISTRERAD: ändra aldrig en befintlig config_key i
efterhand — lägg till nya nycklar om något nytt ska mätas. Dagens byggare är
champion; ingen policyändring promoveras på det material som valde den
(förregistrerad gate + out-of-time-fönster, se överlämningen 2026-07-24).

Frysning sker i snapshotvarvet med varvets PIT-färska draw-objekt (inga
extra API-anrop utom jackpot). Sena frysningar sparas men flaggas
`timely=0` — poolvarvets kadens är 30 min (5 min i tätläget), därav
horisonttoleranserna nedan. Bomben ingår inte (egen kolumnbyggare, ingen
1X2-EV-motor).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import itertools
import json
import random
from typing import Optional

from . import pool_settlement
from .analysis import DrawAnalysis, _normalize_odds, analyze_draw
from .builder import (build_ev_system, build_max_math_system,
                      draw_risk_values, ev_candidate_signs,
                      apply_reserve_totals, DRAW_RISK_VERSION)
from .storage import Storage
from .svenskaspel import Draw, family_of

# (minuter före spelstopp, timely-tolerans i minuter)
FREEZE_HORIZONS = {"h3": (180, 30), "m20": (20, 10)}
SETTLEMENT_VERSION = "counterfactual-v2"
CANCELLED_NOTE = "omgången inställd — ingen insats, inget facit"

# Förregistrerad gate (docs/ph3-gate-2026-07-26.md): en utmanare får inte
# promoveras till champion på mindre underlag än så här, oavsett hur bra deltat
# ser ut. FDR_Q matchar Oddset-sidans utforskande familj.
GATE_MIN_DRAWS = 40
FDR_Q = 0.10
BOOTSTRAP_ITERS = 2000

# GENERATION 2, förregistrerad 2026-08-05 (Samans beslut, se
# docs/historik-ui-2026-08-05.md). Full grid: fyra budgetar × tre riskprofiler.
#
# Budgetarna är radantal: radpriset är 1,00 kr för SAMTLIGA produkter, så
# budget i kronor = antal rader. 144 är en exakt Hamming-täckning (R 4-4-144),
# resten är tvåpotenser. Generation 1:s 50/256 valdes utan den kopplingen.
#
# Riskprofilen är EN axel: strategin sätter bara värdeviktens startpunkt
# 20/50/80 (samma regel som UI-reglaget), så `value_weight` är härledd ur
# `strategy` och inte en fri parameter. Därför bär nyckeln inte längre `vw`.
#
# Matrisstorleken kostar inget i tid — byggaren mättes till 0,12 s oberoende
# av budget, alltså ~15 s för hela matrisen per varv. Priset är statistiskt:
# 12 konfigurationer × 5 produkter = 60 utmanarjämförelser, där ~3 ser
# signifikanta ut av ren slump. Grinden använder därför BH-FDR över
# utmanarfamiljen (`challenger_fdr`), aldrig per grupp isolerat.
#
# GENERATION 1 (`ev50-medel-vw50` ★, `ev50-tuff-vw80`, `ev256-medel-vw50`) är
# PENSIONERAD. Dess rader ligger kvar under sina egna config_key:er och blandas
# aldrig in — en config_key ändras ALDRIG i efterhand. Championen där var
# dessutom felaktigt etiketterad: den registrerades som 50 kr medan appens
# byggare stod på 128 kr, så "champion = dagens byggare" var inte sant.
#
# (nyckelslug, byggarens strateginamn, värdevikt). Sluggen är ASCII så
# config_key förblir URL- och filnamnssäker; strategivärdet MÅSTE vara exakt
# `builder.STRATEGIES`-nyckeln ("säker" med ä), annars KeyError vid frysning.
RISK_PROFILES = (("saker", "säker", 0.2),
                 ("medel", "medel", 0.5),
                 ("tuff", "tuff", 0.8))
BUDGETS = (144.0, 256.0, 512.0, 1024.0)
# GENERATION 4 (`x4`, 2026-12-06, pool-x3-v2):
# Stratifierad 3^13-beam med exakt marknadskalibrerad X-kvotering (Poisson-
# binomial P(#X) klippt till 1–6 kryss) och normal träffchansvikt k=2,0·(1−vw).
# Backtest på 57 avgjorda 13-matchsomgångar: +18 till +27 pp ROI över x3-v1
# på 256 / 5 000 / 20 000 kr. Generation 3 (`x3-*`, `ph5-v5-x3-*`,
# `reducedmax-v3-x3-*`) pensioneras orörd som arkiv; `mathmax-v3-x3-*` är
# oförändrad och fortsätter utan avbrott.
#
# GENERATION 5 (`x5`, 2026-12-22, app/pool_v5.py, docs/poolmodell-x5.md):
# kalibrerat kryss, prognos för slutstrecket, jackpot som hel toppott och inget
# X-kvotat radval. Samtidigt städades testsystemen från femton till fem per
# spel: grinden på 40 parade omgångar kunde aldrig skilja så många varianter åt
# (det krävs 250 till 8 000 omgångar för 10 procentenheter). Måndagsrundan
# (app/pool_mandag.py) bedömer dem i stället på lovat mot utfall.
CHAMPION_KEY = "x5-b256"

# STÄDNINGEN 2026-10-18 (beslut koordinatorn-2026-10-18-stada-poolvarianter,
# val 0; underlag spel-ai-kompisens P2-granskning). Nycklarna fryses inte
# längre men deras rader ligger kvar och redovisas som pensionerade — en
# config_key ändras aldrig i efterhand. Ingen förbättring påstås: tuff gav
# sämst utfall överallt, övriga mätte budgetar och armar som inte spelas.
# Generationens definition (BENCHMARKS, PROB_BASE_CHALLENGERS,
# POOLOPT_FORWARD_CONFIGS) står kvar så att historiken bär sina parametrar.
RETIRED_2026_10_18 = (
    "dr1-b144-saker", "dr1-b144-medel", "dr1-b144-tuff",
    "dr1-b256-tuff", "dr1-b512-saker", "dr1-b512-tuff",
    "dr1-b1024-saker", "dr1-b1024-medel", "dr1-b1024-tuff",
    "dr1-b256-medel-sharp",
    "poolopt-v1-b256-traff", "poolopt-v1-b256-balans", "poolopt-v1-b256-xkvot",
)
# MODELLBYTET 2026-12-04: Generation 2 (`dr1-*`) ersätts av Generation 3 (`x3-*`).
# Samtliga frysta dr1-rader ligger kvar orörda som arkiv (append-once).
RETIRED_2026_12_04 = (
    "dr1-b256-medel", "dr1-b256-saker", "dr1-b512-medel",
    "ph5-v4-dr1-b5000-medel", "ph5-v4-dr1-b5000-byggarslump",
    "ph5-v4-dr1-b5000-favoritrad", "ph5-v4-dr1-b5000-maxev",
    "reducedmax-v2-dr1-b20000-ev50", "reducedmax-v2-dr1-b20000-ev80",
    "mathmax-v2-dr1-b39366-ev50", "mathmax-v2-dr1-b39366-ev80",
)
# MODELLBYTET 2026-12-06: Generation 3 (`x3-*` med mild X-bonus) ersätts av
# Generation 4 (`x4-*` med marknadskalibrerad X-kvotering 1–6 X). `mathmax-v3`
# är oförändrad och rullar vidare. All x3-historik ligger kvar orörd.
RETIRED_2026_12_06 = (
    "x3-b256-medel", "x3-b256-saker", "x3-b512-medel",
    "ph5-v5-x3-b5000-medel", "ph5-v5-x3-b5000-byggarslump",
    "ph5-v5-x3-b5000-favoritrad", "ph5-v5-x3-b5000-maxev",
    "reducedmax-v3-x3-b20000-ev50", "reducedmax-v3-x3-b20000-ev80",
)
# MODELLBYTET 2026-12-22: generation 4 och alla kvarvarande försöksserier.
# `x4-b256-medel` fortsätter på Topptipset som jämförelse med den gamla
# modellen och är bara pensionerad på 13-matchsspelen (`retired_for`), där
# jackpoträttningen annars hade bytt räkneregel mitt i serien.
RETIRED_2026_12_22 = (
    "x4-b256-saker", "x4-b512-medel",
    "payout-v2-b256-medel", "payout-v2-b512-medel",
    "payout-v3-b256-medel", "payout-v3-b512-medel",
    "ph5-v6-x4-b5000-medel", "ph5-v6-x4-b5000-byggarslump",
    "ph5-v6-x4-b5000-favoritrad", "ph5-v6-x4-b5000-maxev",
    "reducedmax-v4-x4-b20000-ev50", "reducedmax-v4-x4-b20000-ev80",
    "mathmax-v3-x3-b39366-ev50", "mathmax-v3-x3-b39366-ev80",
)
X4_REFERENCE_KEY = "x4-b256-medel"
RETIRED_KEYS = (
    "ev50-medel-vw50", "ev50-tuff-vw80", "ev256-medel-vw50",
    *(f"b{int(budget)}-{slug}" for budget in BUDGETS
      for slug, _strategy, _weight in RISK_PROFILES),
    *RETIRED_2026_10_18,
    *RETIRED_2026_12_04,
    *RETIRED_2026_12_06,
    *RETIRED_2026_12_22,
)
# Dolda men aktiva nycklar. Tomt sedan 2026-12-22: ett system som inte är värt
# att visa är inte heller värt att frysa.
HIDDEN_KEYS: frozenset[str] = frozenset()

RETIRED_BENCHMARKS = tuple(
    {"key": f"b{int(budget)}-{slug}", "budget": budget,
     "strategy": strategy, "value_weight": weight,
     "draw_risk": False, "model_v3": False}
    for budget in BUDGETS
    for slug, strategy, weight in RISK_PROFILES
)
BENCHMARKS = tuple(
    {"key": f"dr1-b{int(budget)}-{slug}", "budget": budget,
     "strategy": strategy, "value_weight": weight,
     "draw_risk": True, "model_v3": False,
     "primary": False}
    for budget in BUDGETS
    for slug, strategy, weight in RISK_PROFILES
)
BENCHMARKS_V3 = (
    {"key": "x3-b256-saker", "budget": 256.0, "strategy": "säker",
     "value_weight": 0.2, "draw_risk": True, "full_universe": True,
     "model_v3": True, "x_quota": False, "primary": False},
    {"key": "x3-b256-medel", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "full_universe": True,
     "model_v3": True, "x_quota": False, "primary": False},
    {"key": "x3-b512-medel", "budget": 512.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "full_universe": True,
     "model_v3": True, "x_quota": False, "primary": False},
)
BENCHMARKS_V4 = (
    {"key": "x4-b256-saker", "budget": 256.0, "strategy": "säker",
     "value_weight": 0.2, "draw_risk": True, "full_universe": True,
     "model_v3": True, "x_quota": True, "primary": False},
    {"key": "x4-b256-medel", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "full_universe": True,
     "model_v3": True, "x_quota": True, "primary": False},
    {"key": "x4-b512-medel", "budget": 512.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "full_universe": True,
     "model_v3": True, "x_quota": True, "primary": False},
)

# GENERATION 5. `value_weight` 0,75 (k = 0,5) är standard och 0,5 (k = 1) är
# kontrollen "säkrare rader". Samma radval på alla storlekar.
# `min_distance` = matcher som två rader minst skiljer sig i. Den står bara i
# nycklar som registrerats med den; de äldre har det ursprungliga radvalet (1).
def _x5(rows: int, *, suffix: str = "", value_weight: float = 0.75,
        label: str, primary: bool = False, min_distance: int = 1) -> dict:
    config = {"key": f"x5-b{rows}{suffix}", "budget": float(rows),
              "strategy": "medel", "value_weight": value_weight, "method": "x5",
              "draw_risk": False, "primary": primary, "label": label}
    return {**config, "min_distance": min_distance} if min_distance > 1 else config


# Radvalet som byggaren föreslår på 13 matcher sedan 2026-12-27.
SPREAD_KEY_13 = "x5-b512-spridd"


X5_BASE = (_x5(256, label="256 rader", primary=True), _x5(512, label="512 rader"))
X5_CONFIGS_8 = (*X5_BASE,
                _x5(256, suffix="-sakrare", value_weight=0.5, label="256 rader, säkrare"))
X5_CONFIGS_13 = (*X5_BASE,
                 _x5(512, suffix="-spridd", label="512 rader, spridda (appens förslag)",
                     min_distance=3),
                 # 2026-12-26: 512 rader som ger mer plats åt rader folket inte
                 # spelar (k = 0,3). Standardens k = 0,5 väljer på 13 matcher rader
                 # som är mer streckade än sin chans; se docs/poolmodell-x5.md.
                 _x5(512, suffix="-djarvare", value_weight=0.85, label="512 rader, djärvare"),
                 _x5(5000, label="5 000 rader"),
                 _x5(5000, suffix="-sakrare", value_weight=0.5, label="5 000 rader, säkrare"),
                 _x5(20000, label="20 000 rader"),
                 _x5(39366, label="39 366 rader"))
X5_CONFIGS = (*X5_CONFIGS_8, *(c for c in X5_CONFIGS_13 if c not in X5_BASE))
COMPACT_ROWS_FROM = 5000      # stora x5-system lagras i det kompakta radformatet

# SANNOLIKHETSBAS-UTMANARE (förregistrerad 2026-09-02, docs/ph3-
# sannolikhetsbas-v1-2026-09-02.md). Championen rankar EV på SvS-odds med
# Pinnacle som reserv; den här nyckeln är SAMMA byggare med Pinnacle först.
# Bara Topptipset-familjen: där är b256 champion, där är PH4:s out-of-time-
# krav passerat och där finns retroaktiva pit-v4-omgångar att jämföra mot.
# Egen nyckel, aldrig en ändring av dr1-b256-medel. Ingår i benchmarks_for
# och därmed i championrapportens FDR-familj som en vanlig utmanare.
PROB_BASE_CHALLENGERS = (
    {"key": "dr1-b256-medel-sharp", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "primary": False,
     "prob_base": "sharp"},
)

# PAYOUT-V2-UTMANARE (förregistrerad 2026-12-01, docs/ph3-payout-v2-forregistrering.md):
# Rättad utdelningsmodell (q_miss, exakt Poisson, 15 kr-golv, Dirichlet-krympning,
# enhetlig sannolikhetsbas, X-skydd v3 på implicerad μ̂ ≤ 2,30) + submodulär
# Lazy Greedy över konkav log-nytta J(S) med B = 20 × budget.
PAYOUT_V2_CHALLENGERS = (
    {"key": "payout-v2-b256-medel", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "primary": False,
     "method": "payout_v2"},
    {"key": "payout-v2-b512-medel", "budget": 512.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "primary": False,
     "method": "payout_v2"},
)
# PAYOUT-V2 STOPPAD PÅ 13 MATCHER (beslut forskaren-2026-12-09-payout-v2-
# krysskollaps, val 0). 13-matchsvägen byggde egna kandidater utan x4:s X-kvot
# (1,15 X per rad mot marknadens 3,09; 23 % rader med 0 X), så jämförelsen mot
# championen blev en jämförelse av kryssprofil. payout-v2 fortsätter på
# 8-matchsspelen; dess 13-matchsrader ligger kvar orörda och redovisas som
# pensionerade för de produkterna (`retired_for`). Nycklarna är globala, så
# pensioneringen är per produkt, aldrig i RETIRED_KEYS.
PAYOUT_V2_STOPPED_PRODUCTS = frozenset({"stryktipset", "europatipset"})
PAYOUT_V2_KEYS = frozenset(b["key"] for b in PAYOUT_V2_CHALLENGERS)
# PAYOUT-V3-UTMANARE (samma beslut): payout-v2:s utdelningsmodell och Lazy
# Greedy på x4:s kandidater med x4:s X-kvot (1–6 X) som partitionsmatroid.
# Bara 13-matchsspel; mäts som payout-v2 (parat, ≥ 40 omgångar, BH-FDR).
# app/pool_payout_v3.py, docs/ph3-payout-v2-forregistrering.md.
PAYOUT_V3_CHALLENGERS = (
    {"key": "payout-v3-b256-medel", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "primary": False,
     "method": "payout_v3"},
    {"key": "payout-v3-b512-medel", "budget": 512.0, "strategy": "medel",
     "value_weight": 0.5, "draw_risk": True, "primary": False,
     "method": "payout_v3"},
)

# PH5 FORWARD, RESEARCH-ONLY (förregistrerat 2026-08-15 före omgång 4966).
#
# Historiken gav en lovande 5 000-raderssignal men passerade INTE grinden mot
# folk-/favoritrad. Därför får dessa nycklar samla äkta point-in-time-facit,
# men de ingår ALDRIG i `benchmarks_for`, championrapporten eller automatisk
# promotion. Fyra armar med samma radantal gör testet tolkningsbart.
PH5_FORWARD_START_DRAW = 4969

# EUROPATIPSET KOM MED 2026-08-18 (Samans beslut). Det var dessutom den
# produkt som PASSERADE den historiska grinden — mot folk-, favorit- OCH
# byggarslump på BÅDA budgetarna — medan Stryktipset föll. Att bara följa
# Stryktipset framåt var alltså att samla data på den svagare hypotesen.
#
# Kör hen på 5 000 som Stryktipset, inte på 4 096. Skälet är praktiskt: det är
# beloppet som faktiskt övervägs, och nycklarna är research-only och kan aldrig
# promoveras, så budgetvalet är inte ett urval på data i den mening
# beslutsregeln förbjuder. Men det betyder också att ett FRAMTIDA
# promotionsargument för Europatipset inte kan luta sig mot den här serien:
# förregistreringen pekade ut 4 096 som lägsta passerande budget, och den
# frågan får en egen grind.
PH5_FORWARD_PRODUCTS = ("stryktipset", "europatipset")
PH5_FORWARD_START_DRAW_BY_PRODUCT = {
    "stryktipset": 4969,
    # V4 börjar på nästa ofrysta omgång. V3 ligger kvar som pensionerad
    # evidens; ett system byggt efter facit vore falsk evidens.
    "europatipset": 2604,
}

# FOLKRAD ÄR AVSLUTAD 2026-08-18 — den var en dubblett, inte en kontroll.
#
# Uppmätt på omgång 4966: `favoritrad` och `folkrad` delade 4 576 av 5 000
# exakta rader vid h3 (91,5 %) och 4 503 av 5 000 vid m20 (90,1 %). Båda gav
# dessutom identiskt facit, 9 respektive 8 rätt. Det är väntat — poolfolkets
# streck ligger nära marknadens sannolikhet på teckennivå — men det betyder
# att "slå tre kontroller" i praktiken var "slå två". Till jämförelse delade
# `varderader` bara 1–2 % av raderna med dem och 12 % med byggarslump.
#
# Att blanda ihop dem till en kombinerad arm hade inte hjälpt: en blandning av
# två 91-procentigt identiska rankningar är samma rankning igen. Slotten går
# därför till `maxev`, som testar något ingen annan arm gör — byggarens EGEN
# balansknapp. Ordinarie medel kör `träffchans^1 × EV`; maxev kör ren EV utan
# träffchansdämpning (`value_weight=1.0`, k=0). Skiljer de sig i facit vet vi
# att knappen bär vikt; gör de inte det är den ett reglage utan verkan.
#
# De frysta folkrad-raderna från 4966 ligger kvar (append-once) och redovisas
# som en avslutad arm. De får inte blandas in i maxev-serien. Nyckeln står
# därför kvar i `PH5_RETIRED_CONFIGS`: översikten filtrerar bort config_key:er
# som inte hör till någon känd familj (för att en b1024-rad på ett 8-matchsspel
# inte ska se ut som en levande utmanare), och utan den här listan hade
# folkraden tystnat i stället för att redovisas som avslutad.
PH5_RETIRED_CONFIGS = (
    {"key": "ph5-v3-b5000-folkrad", "budget": 5000.0,
     "strategy": "folkrad", "value_weight": 0.0,
     "method": "folkrad"},
    {"key": "ph5-v3-b5000-medel", "budget": 5000.0,
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "model_v3": False},
    {"key": "ph5-v3-b5000-byggarslump", "budget": 5000.0,
     "strategy": "byggarslump", "value_weight": 0.5,
     "method": "byggarslump"},
    {"key": "ph5-v3-b5000-favoritrad", "budget": 5000.0,
     "strategy": "favoritrad", "value_weight": 0.0,
     "method": "favoritrad"},
    {"key": "ph5-v3-b5000-maxev", "budget": 5000.0,
     "strategy": "maxev", "value_weight": 1.0,
     "method": "maxev", "model_v3": False},
    {"key": "ph5-v4-dr1-b5000-medel", "budget": 5000.0,
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "draw_risk": True, "model_v3": False,
     "label": "EV medel · v4 före 2026-12-04"},
    {"key": "ph5-v4-dr1-b5000-byggarslump", "budget": 5000.0,
     "strategy": "byggarslump", "value_weight": 0.5,
     "method": "byggarslump", "draw_risk": True},
    {"key": "ph5-v4-dr1-b5000-favoritrad", "budget": 5000.0,
     "strategy": "favoritrad", "value_weight": 0.0,
     "method": "favoritrad", "draw_risk": False},
    {"key": "ph5-v4-dr1-b5000-maxev", "budget": 5000.0,
     "strategy": "maxev", "value_weight": 1.0,
     "method": "maxev", "draw_risk": True, "model_v3": False},
    {"key": "ph5-v5-x3-b5000-medel", "budget": 5000.0,
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "draw_risk": True,
     "full_universe": True, "model_v3": True, "x_quota": False,
     "label": "EV medel · v5 före 2026-12-06"},
    {"key": "ph5-v5-x3-b5000-byggarslump", "budget": 5000.0,
     "strategy": "byggarslump", "value_weight": 0.5,
     "method": "byggarslump", "draw_risk": True},
    {"key": "ph5-v5-x3-b5000-favoritrad", "budget": 5000.0,
     "strategy": "favoritrad", "value_weight": 0.0,
     "method": "favoritrad", "draw_risk": False},
    {"key": "ph5-v5-x3-b5000-maxev", "budget": 5000.0,
     "strategy": "maxev", "value_weight": 1.0,
     "method": "maxev", "draw_risk": True,
     "full_universe": True, "model_v3": True, "x_quota": False},
)
PH5_FORWARD_CONFIGS = (
    {"key": "ph5-v6-x4-b5000-medel", "budget": 5000.0,
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "draw_risk": True,
     "full_universe": True, "model_v3": True, "x_quota": True},
    {"key": "ph5-v6-x4-b5000-byggarslump", "budget": 5000.0,
     "strategy": "byggarslump", "value_weight": 0.5,
     "method": "byggarslump", "draw_risk": True},
    {"key": "ph5-v6-x4-b5000-favoritrad", "budget": 5000.0,
     "strategy": "favoritrad", "value_weight": 0.0,
     "method": "favoritrad", "draw_risk": False},
    {"key": "ph5-v6-x4-b5000-maxev", "budget": 5000.0,
     "strategy": "maxev", "value_weight": 1.0,
     "method": "maxev", "draw_risk": True,
     "full_universe": True, "model_v3": True, "x_quota": True},
)

# 40 000-PILOTEN, AVSLUTAD (förregistrerad 2026-08-26, avslutad 2026-08-29).
#
# Samans fråga är vad radbyggaren gör nära den praktiska maxskalan, inte
# om ytterligare kontrollarmar kan slå modellen. Därför fryses bara två rena
# modellarmar: samma EV-rankning med värdevikt 50 respektive 80 procent. De
# jämförs parat på exakt samma produkt, omgång och horisont och kan aldrig
# promoveras automatiskt eller påverka vanliga kupongförslag.
#
# Topptipset ingår inte: dess HELA utfallsrum är bara 3^8 = 6 561 rader, så
# "40 000 rader" skulle vara sex kopior av samma utfall och inte ett radval.
MAX40_RETIRED_PRODUCTS = ("stryktipset", "europatipset")
MAX40_RETIRED_START_DRAW_BY_PRODUCT = {
    # Första omgångarna vars h3-fönster fortfarande låg i framtiden när
    # kontraktet skrevs. Ingen retrofrysning är tillåten.
    "stryktipset": 4968,
    "europatipset": 2602,
}
MAX40_RETIRED_CONFIGS = (
    {"key": "max40-v1-b40000-ev50", "budget": 40000.0,
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "label": "EV medel",
     "research_family": "max40", "full_universe": True},
    {"key": "max40-v1-b40000-ev80", "budget": 40000.0,
     "strategy": "tuff", "value_weight": 0.8,
     "method": "varderader", "label": "EV högt",
     "research_family": "max40", "full_universe": True},
)

# MAXTESTER V2, RESEARCH-ONLY (förregistrerade 2026-08-31).
#
# Den gamla 40 000-piloten var ett explicit urval ur 3^13 och därmed
# reducerad till sin konstruktion. Nu separeras de två frågor som piloten
# blandade ihop. Matematiskt max v2 är det kartesiska M-systemet 3 spikar,
# 1 halv och 9 hela = 39 366 rader. Reducerat max följer Spelkompisens
# verkliga leveransväg:
# externa E-rader med officiellt tak 20 000 kr, uppdelat i högst 10 000 rader
# per fil vid eventuell manuell export. Inga riktiga spel lämnas in här.
MAX_TEST_PRODUCTS = ("stryktipset", "europatipset")
MAX_TEST_START_DRAW_BY_PRODUCT = {
    # Båda h3-fönstren låg i framtiden när kontraktet skrevs. Ingen
    # retrofrysning eller återanvändning av 40 000-pilotens rader är tillåten.
    "stryktipset": 4969,
    "europatipset": 2604,
}
MATH_MAX_ROWS = 39366
REDUCED_MAX_ROWS = 20000
MATHMAX_RETIRED_CONFIGS = (
    {"key": "mathmax-v1-b41472-ev50", "budget": 41472.0,
     "strategy": "medel", "value_weight": 0.5,
     "method": "matematiskt", "label": "EV medel · gamla 4H+9h",
     "research_family": "mathmax", "model_v3": False},
    {"key": "mathmax-v1-b41472-ev80", "budget": 41472.0,
     "strategy": "tuff", "value_weight": 0.8,
     "method": "matematiskt", "label": "EV högt · gamla 4H+9h",
     "research_family": "mathmax", "model_v3": False},
    {"key": "mathmax-v2-dr1-b39366-ev50", "budget": float(MATH_MAX_ROWS),
     "strategy": "medel", "value_weight": 0.5,
     "method": "matematiskt", "label": "EV medel · v2 före 2026-12-04",
     "research_family": "mathmax", "draw_risk": True, "model_v3": False},
    {"key": "mathmax-v2-dr1-b39366-ev80", "budget": float(MATH_MAX_ROWS),
     "strategy": "tuff", "value_weight": 0.8,
     "method": "matematiskt", "label": "EV högt · v2 före 2026-12-04",
     "research_family": "mathmax", "draw_risk": True, "model_v3": False},
)
MATHMAX_FORWARD_CONFIGS = (
    {"key": "mathmax-v3-x3-b39366-ev50", "budget": float(MATH_MAX_ROWS),
     "strategy": "medel", "value_weight": 0.5,
     "method": "matematiskt", "label": "EV medel",
     "research_family": "mathmax", "draw_risk": True, "model_v3": True},
    {"key": "mathmax-v3-x3-b39366-ev80", "budget": float(MATH_MAX_ROWS),
     "strategy": "tuff", "value_weight": 0.8,
     "method": "matematiskt", "label": "EV högt",
     "research_family": "mathmax", "draw_risk": True, "model_v3": True},
)
# AVSKRIVEN 2026-12-22: startades aldrig, serien avslutades med x5.
# MATHMAX-V4, VÄNTADE PÅ GRANSKAREN (beslut forskaren-2026-12-10-mathmax-v3-
# dubblett, val 1; docs/ph3-mathmax-v4-forregistrering.md). I mathmax-v3 läser
# byggaren aldrig värdevikten, så `-ev80` ger samma rows_hash som `-ev50` i
# varje frysning och paret är ett test utan information. Ersättaren väljer
# halvgarderingens andra tecken på värde (`builder.MATHMAX_VALUE_HALF_VERSION`).
# Den FRYSES INTE förrän Granskaren godkänt förregistreringen; då flyttas den
# in i MATHMAX_FORWARD_CONFIGS och `mathmax-v3-x3-b39366-ev80` in i
# RETIRED_KEYS i samma commit (aktiveringen i förregistreringen). Tills dess
# fryses ev80 som förut, så 39 366 kr aldrig står utan par i grinden.
MATHMAX_PENDING_CONFIGS = (
    {"key": "mathmax-v4-x3-b39366-ev80", "budget": float(MATH_MAX_ROWS),
     "strategy": "tuff", "value_weight": 0.8,
     "method": "matematiskt", "label": "EV högt · värdehalv",
     "research_family": "mathmax", "draw_risk": True, "model_v3": True,
     "value_half": True},
)
REDUCEDMAX_RETIRED_CONFIGS = (
    {"key": "reducedmax-v1-b20000-ev50", "budget": 20000.0,
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "label": "EV medel · utan X-golv",
     "research_family": "reducedmax", "full_universe": True, "model_v3": False},
    {"key": "reducedmax-v1-b20000-ev80", "budget": 20000.0,
     "strategy": "tuff", "value_weight": 0.8,
     "method": "varderader", "label": "EV högt · utan X-golv",
     "research_family": "reducedmax", "full_universe": True, "model_v3": False},
    {"key": "reducedmax-v2-dr1-b20000-ev50", "budget": float(REDUCED_MAX_ROWS),
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "label": "EV medel · v2 före 2026-12-04",
     "research_family": "reducedmax", "full_universe": True,
     "draw_risk": True, "model_v3": False},
    {"key": "reducedmax-v2-dr1-b20000-ev80", "budget": float(REDUCED_MAX_ROWS),
     "strategy": "tuff", "value_weight": 0.8,
     "method": "varderader", "label": "EV högt · v2 före 2026-12-04",
     "research_family": "reducedmax", "full_universe": True,
     "draw_risk": True, "model_v3": False},
    {"key": "reducedmax-v3-x3-b20000-ev50", "budget": float(REDUCED_MAX_ROWS),
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "label": "EV medel · v3 före 2026-12-06",
     "research_family": "reducedmax", "full_universe": True,
     "draw_risk": True, "model_v3": True, "x_quota": False},
    {"key": "reducedmax-v3-x3-b20000-ev80", "budget": float(REDUCED_MAX_ROWS),
     "strategy": "tuff", "value_weight": 0.8,
     "method": "varderader", "label": "EV högt · v3 före 2026-12-06",
     "research_family": "reducedmax", "full_universe": True,
     "draw_risk": True, "model_v3": True, "x_quota": False},
)
REDUCEDMAX_FORWARD_CONFIGS = (
    {"key": "reducedmax-v4-x4-b20000-ev50", "budget": float(REDUCED_MAX_ROWS),
     "strategy": "medel", "value_weight": 0.5,
     "method": "varderader", "label": "EV medel",
     "research_family": "reducedmax", "full_universe": True,
     "draw_risk": True, "model_v3": True, "x_quota": True},
    {"key": "reducedmax-v4-x4-b20000-ev80", "budget": float(REDUCED_MAX_ROWS),
     "strategy": "tuff", "value_weight": 0.8,
     "method": "varderader", "label": "EV högt",
     "research_family": "reducedmax", "full_universe": True,
     "draw_risk": True, "model_v3": True, "x_quota": True},
)
LARGE_RESEARCH_FAMILIES = frozenset({"max40", "mathmax", "reducedmax"})

# POOLOPTIMERARE V1, FORWARD (förregistrerad 2026-09-02,
# docs/poolopt-v1-forward-2026-09-02.md). Den historiska sökningen
# (poolopt-topptips256-v1, 10 000 konfigurationer, 2 006 omgångar, final_only)
# nominerade tre tydligt olika armar ur den historiska slutauditen på 402
# omgångar som ALDRIG användes för urval. Ingen slog championen på ROI där;
# träff-armen hade +3 träffar (KI90 [0; +0,017] per omgång) och är den enda
# med hela KI:t på rätt sida. Armarna är research-only: de kan aldrig
# promoveras eller påverka kupongförslag; promotion kräver en egen
# förregistrerad PH3-utmanare. Rader byggs av app/pool_optimizer.rows_for —
# EXAKT sökningens radval, på samma frysta referensmodell (fair_prob +
# streck, ingen jackpot) och samma prognosomsättning som championen.
# = EIGHT_MATCH_PRODUCTS (definieras längre ned); låst av testet på familjen.
POOLOPT_FORWARD_PRODUCTS = ("topptipset", "topptipsetstryk", "topptipsetextra")
POOLOPT_FORWARD_START_DRAW_BY_PRODUCT = {
    # Nästa omgång vars h3-fönster inte öppnat vid driftsättningen 2026-09-02.
    "topptipset": 4309,
    "topptipsetstryk": 979,
    "topptipsetextra": 1864,
}
POOLOPT_FORWARD_CONFIGS = (
    {"key": "poolopt-v1-b256-traff", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.29, "method": "poolopt", "label": "träff",
     "research_family": "poolopt", "draw_risk": False,
     "source_config_id": "cfg-ed3168f57bceacd6",
     "optimizer": {"kappa_scale": 1.114, "sign_cap": 1.0,
                   "value_weight": 0.29, "x_curve": -0.039,
                   "x_quota": 0.0, "x_slope": -0.008}},
    {"key": "poolopt-v1-b256-balans", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.32, "method": "poolopt", "label": "balans",
     "research_family": "poolopt", "draw_risk": False,
     "source_config_id": "cfg-6c2b6d8c8b242b82",
     "optimizer": {"kappa_scale": 1.117, "sign_cap": 1.0,
                   "value_weight": 0.32, "x_curve": 0.025,
                   "x_quota": 0.0, "x_slope": 0.085}},
    {"key": "poolopt-v1-b256-xkvot", "budget": 256.0, "strategy": "medel",
     "value_weight": 0.33, "method": "poolopt", "label": "X-kvot",
     "research_family": "poolopt", "draw_risk": False,
     "source_config_id": "cfg-859356724deca5af",
     "optimizer": {"kappa_scale": 1.345, "sign_cap": 1.0,
                   "value_weight": 0.33, "x_curve": 0.106,
                   "x_quota": 0.25, "x_slope": 0.084}},
)

# BUDGETTAK FÖR 8-MATCHSSPELEN (Samans beslut 2026-08-09).
#
# Budgeten är antal rader, och hur mycket en budget "är" beror på hur stort
# utfallsrummet är. Topptipset-spelen har 8 matcher, alltså 3^8 = 6 561
# möjliga rader: 1 024 rader köper då 15,6 % av HELA rummet. Det är inte
# längre ett radval utan en mattbombning, och spelen har dessutom bara EN
# vinstnivå (8 rätt) att fördela på. Samma 1 024 rader på ett 13-matchsspel
# är 1 024 / 1 594 323 = 0,06 % — en genuin selektion. Matrisen måste därför
# vara produktberoende; en gemensam budgetlista mätte olika saker i samma
# namn.
#
# ÄRLIGHETSNOT: uteslutningen gjordes EFTER att de första b1024-raderna var
# synliga (2–3 per produkt/horisont, alla från 2026-08-06 och framåt). Den
# vilar på utfallsrummets storlek och inte på deras ROI, men den är därmed
# inte en ren förregistrering, och de kvarvarande Topptipset-jämförelserna
# ska läsas med det i minnet. Se docs/db-atgarder.md 2026-08-09.
EIGHT_MATCH_PRODUCTS = frozenset(
    {"topptipset", "topptipsetstryk", "topptipsetextra"})
EIGHT_MATCH_MAX_BUDGET = 512.0


def benchmarks_for(product: str) -> tuple[dict, ...]:
    """Benchmarkfamiljen för EN produkt — enda källan till vad som mäts.

    Frysning, championrapport och översikt MÅSTE läsa samma familj, annars
    dyker en konfiguration upp i tabellen som varvet inte längre fryser.
    """
    if product in EIGHT_MATCH_PRODUCTS:
        family = (*X5_CONFIGS_8,
                  *(b for b in (*BENCHMARKS_V4, *BENCHMARKS_V3, *BENCHMARKS)
                    if b["budget"] <= EIGHT_MATCH_MAX_BUDGET),
                  *PROB_BASE_CHALLENGERS,
                  *(b for b in PAYOUT_V2_CHALLENGERS
                    if b["budget"] <= EIGHT_MATCH_MAX_BUDGET))
    else:
        family = (*X5_CONFIGS_13,
                  *(b for b in BENCHMARKS_V4 if b["key"] != X4_REFERENCE_KEY),
                  *BENCHMARKS_V3, *BENCHMARKS,
                  *(b for b in PAYOUT_V2_CHALLENGERS
                    if product not in PAYOUT_V2_STOPPED_PRODUCTS),
                  *PAYOUT_V3_CHALLENGERS)
    return _active(family)


def retired_for(product: str, key: str) -> bool:
    """Pensionerad för just den här produkten (globalt eller per produkt)."""
    return (key in RETIRED_KEYS
            or (key in PAYOUT_V2_KEYS and product in PAYOUT_V2_STOPPED_PRODUCTS)
            or (key == X4_REFERENCE_KEY and product not in EIGHT_MATCH_PRODUCTS))


def _active(configs: tuple[dict, ...]) -> tuple[dict, ...]:
    """Pensionerade nycklar fryses aldrig mer, oavsett familj."""
    return tuple(c for c in configs if c["key"] not in RETIRED_KEYS)


def research_families_for(
        product: str,
        draw_number: Optional[int] = None) -> dict[str, tuple[dict, ...]]:
    """Aktiva forwardfamiljer per produkt/omgång, med separata identiteter.

    Hälsokontrollen behöver veta VILKEN familj som saknas. Den gamla platta
    listan fick annars ett bortfall i en maxfamilj att heta "PH5 saknas".
    """
    families: dict[str, tuple[dict, ...]] = {}
    for family, configs in _research_families_all(product, draw_number).items():
        if _active(configs):
            families[family] = _active(configs)
    return families


def _research_families_all(
        product: str,
        draw_number: Optional[int] = None) -> dict[str, tuple[dict, ...]]:
    families: dict[str, tuple[dict, ...]] = {}
    if product in PH5_FORWARD_PRODUCTS:
        start = PH5_FORWARD_START_DRAW_BY_PRODUCT.get(
            product, PH5_FORWARD_START_DRAW)
        if draw_number is None or draw_number >= start:
            families["ph5"] = PH5_FORWARD_CONFIGS
    if product in MAX_TEST_PRODUCTS:
        start = MAX_TEST_START_DRAW_BY_PRODUCT[product]
        if draw_number is None or draw_number >= start:
            families["mathmax"] = MATHMAX_FORWARD_CONFIGS
            families["reducedmax"] = REDUCEDMAX_FORWARD_CONFIGS
    if product in POOLOPT_FORWARD_PRODUCTS:
        start = POOLOPT_FORWARD_START_DRAW_BY_PRODUCT[product]
        if draw_number is None or draw_number >= start:
            families["poolopt"] = POOLOPT_FORWARD_CONFIGS
    return families


def research_configs_for(product: str,
                         draw_number: Optional[int] = None) -> tuple[dict, ...]:
    """Alla research-only-frysningar; aldrig en del av promotionsfamiljen."""
    return tuple(config
                 for family in research_families_for(product, draw_number).values()
                 for config in family)


def _parse(ts: Optional[str]) -> Optional[dt.datetime]:
    if not ts:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


def _iso(t: dt.datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def _frozen(store: Storage, product: str, draw_number: int,
            horizon: str, key: str) -> bool:
    return store.conn.execute(
        "SELECT 1 FROM pool_system_ledger WHERE product=? AND draw_number=? "
        "AND horizon=? AND config_key=?",
        (product, draw_number, horizon, key)).fetchone() is not None


def _encode_rows(rows: list[list[str]], *, compact: bool = False) -> str:
    """Versionslöst radformat: gamla kommaseparerade eller kompakt 1X2-text.

    En stor researchfrysning skulle annars lagra tolv onödiga kommatecken per
    rad. Det kompakta formatet halverar nästan seriens DB-volym utan
    schemaändring. Läsaren accepterar båda formaten så historiken rörs inte.
    """
    separator = "" if compact else ","
    return "\n".join(separator.join(row) for row in rows)


def _decode_rows(rows_text: Optional[str]) -> list[list[str]]:
    rows = []
    for line in (rows_text or "").splitlines():
        if not line:
            continue
        rows.append(line.split(",") if "," in line else list(line))
    return rows


def _ph5_binary_rows(analysis: DrawAnalysis, n_rows: int,
                     method: str) -> list[list[str]]:
    """PH5:s folk-/favoritkontroll ur samma binära pool som historiken."""
    per_match: list[list[str]] = []
    for match in analysis.matches:
        ranked = sorted(
            ("1", "X", "2"),
            key=lambda sign: -float(
                match.outcomes[sign].fair_prob
                if match.outcomes[sign].fair_prob is not None else 1 / 3),
        )
        per_match.append(ranked[:2])

    def score(row: tuple[str, ...]) -> float:
        value = 1.0
        for match, sign in zip(analysis.matches, row):
            outcome = match.outcomes[sign]
            if method == "folkrad":
                total = sum(match.outcomes[s].streck or 0
                            for s in ("1", "X", "2")) or 1
                probability = max((outcome.streck or 0) / total, 0.001)
            else:
                probability = float(
                    outcome.fair_prob
                    if outcome.fair_prob is not None else 1 / 3)
            value *= probability
        return value

    rows = list(itertools.product(*per_match))
    rows.sort(key=score, reverse=True)
    return [list(row) for row in rows[:n_rows]]


def _poolopt_rows(analysis: DrawAnalysis, config: dict,
                  plan: Optional[dict]) -> list[list[str]]:
    """Pooloptimerarens radval live — samma kärna som den historiska sökningen.

    Omsättningen är `analysis.turnover` som freeze_due redan höjt till
    prognosen — samma tal som championen värderas mot. Sökningen kördes med
    slutomsättning (final_only); framåt är prognosen det ärliga substitutet.
    Ingen jackpot, precis som i sökningen. Fel antal matcher ⇒ [] (frysningen
    hoppar över, aldrig ett delsystem).
    """
    from .pool_optimizer import rows_for
    if plan is None or len(analysis.matches) != 8:
        return []
    turnover = float(analysis.turnover or 0.0)
    if turnover <= 0:
        return []
    try:
        return rows_for(analysis.product, analysis, config["optimizer"],
                        turnover, analysis.row_price or 1.0, plan,
                        budget=int(config["budget"] / (analysis.row_price or 1.0)))
    except ValueError:
        return []


def _ph5_control_rows(analysis: DrawAnalysis, config: dict,
                      horizon: str) -> list[list[str]]:
    """Bygg en deterministisk kontroll med samma 5 000-radersbudget."""
    row_price = analysis.row_price or 1.0
    target = max(1, int(config["budget"] / row_price))
    method = config["method"]
    if method in ("folkrad", "favoritrad"):
        return _ph5_binary_rows(analysis, target, method)
    if method == "maxev":
        system = build_ev_system(
            analysis, "maxev", config["budget"], row_price=row_price,
            value_weight=1.0, plan=_prize_plan(analysis.product),
            jackpot=0.0, full_universe=bool(config.get("full_universe")),
            draw_risk=bool(config.get("draw_risk", True)),
            model_v3=bool(config.get("model_v3", False)),
            x_quota=bool(config.get("x_quota", False)))
        return [list(row) for row in system.rows]
    if method != "byggarslump":
        raise ValueError(f"okänd PH5-kontroll: {method}")
    signs, _universe = ev_candidate_signs(
        analysis, value_weight=0.5,
        draw_risk=bool(config.get("draw_risk", True)))
    pool = list(itertools.product(*(
        signs[match.event_number] for match in analysis.matches)))
    seed_text = (f"ph5-forward-v4|{analysis.product}|{analysis.draw_number}|"
                 f"{horizon}|{config['key']}")
    seed = int(hashlib.sha256(seed_text.encode()).hexdigest()[:16], 16)
    rng = random.Random(seed)
    return [list(row) for row in rng.sample(pool, min(target, len(pool)))]


def _freshness_note(sharp_stale: Optional[dict]) -> str:
    """Revisionsnot: vilka cachade Pinnacle-priser färskhetsregeln tog bort.

    Gör varje frysning efter pool-sharp-freshness-v1 självdokumenterande —
    `system_detail` rekonstruerar sharp ur `sharp_snapshots` och kan inte se
    att ett pris var inaktuellt när det frystes. Påverkar inte rows_hash."""
    if not sharp_stale:
        return ""
    from .pool_sharp_freshness import VERSION, reason_label
    parts = []
    for event in sorted(sharp_stale):
        entry = sharp_stale[event]
        key = (entry.get("lost_status") if entry.get("reason") == "link_lost"
               else "too_old")
        parts.append(f"{event}: {reason_label(key)}")
    return (f"{VERSION}: cachad Pinnacle ej använd i {len(parts)} "
            f"match{'er' if len(parts) != 1 else ''} ({', '.join(parts)}).")


X5_HORIZON_MIN = {"h3": 180.0, "m20": 20.0, "6h": 360.0, "30m": 30.0}


def build_x5_system(analysis: DrawAnalysis, bench: dict, horizon: str,
                    plan: Optional[dict], jp: float,
                    minutes: Optional[float] = None, prepared=None):
    """x5:s system för en konfiguration. `minutes` = tid kvar till spelstopp
    vid frysningen; utan den gäller horisontens nominella tid."""
    from . import pool_v5
    if prepared is None:
        prepared = pool_v5.prepare(
            analysis, X5_HORIZON_MIN.get(horizon, 0.0) if minutes is None else minutes)
    return pool_v5.build_system(
        prepared, bench["strategy"], bench["budget"], plan, jp,
        row_price=analysis.row_price or 1.0, value_weight=bench["value_weight"],
        min_distance=bench.get("min_distance", 1))


def build_config_rows(analysis: DrawAnalysis, bench: dict, horizon: str,
                      plan: Optional[dict], jp: float
                      ) -> tuple[list, int, float, Optional[str]]:
    """Bygg EN konfigurations rader — frysningens enda byggväg.

    Delas med spel-ai-kompisens standard (app/spelai/frysning.py), så att
    standarden aldrig blir en parallell byggare: samma config-dict, samma
    analys och samma jackpot ger byte-identiska rader.
    Returnerar (rows, n_rows, cost, build_note)."""
    method = bench.get("method", "varderader")
    use_v3 = bool(bench.get("model_v3", False))
    use_x_quota = bool(bench.get("x_quota", False))
    if method == "x5":
        system = build_x5_system(analysis, bench, horizon, plan, jp)
        return system.rows, system.num_rows, system.cost, system.note
    if method == "varderader":
        system = build_ev_system(
            analysis, bench["strategy"], bench["budget"],
            row_price=analysis.row_price or 1.0,
            value_weight=bench["value_weight"], plan=plan, jackpot=jp,
            full_universe=bool(bench.get("full_universe")),
            draw_risk=bool(bench.get("draw_risk", True)),
            prob_base=bench.get("prob_base", "svs"),
            model_v3=use_v3,
            x_quota=use_x_quota)
        rows = system.rows
        n_rows = system.num_rows
        cost = system.cost
        build_note = system.note
        if bench.get("full_universe"):
            build_note = (
                f"Fullt 3^{len(analysis.matches)}-kandidatuniversum. "
                f"{build_note or ''}").strip()
    elif method == "matematiskt":
        system = build_max_math_system(
            analysis, bench["strategy"],
            row_price=analysis.row_price or 1.0,
            value_weight=bench["value_weight"],
            draw_risk=bool(bench.get("draw_risk", True)),
            model_v3=use_v3,
            value_half=bool(bench.get("value_half", False)))
        rows = system.rows
        n_rows = system.num_rows
        cost = system.cost
        build_note = system.note
    elif method == "payout_v2":
        from . import pool_payout_v2
        rows, n_rows, cost, build_note = pool_payout_v2.build_payout_v2_rows(
            analysis, bench["budget"], plan, jackpot=jp)
    elif method == "payout_v3":
        from . import pool_payout_v3
        rows, n_rows, cost, build_note = pool_payout_v3.build_payout_v3_rows(
            analysis, bench["budget"], plan, jackpot=jp)
    elif method == "poolopt":
        rows = _poolopt_rows(analysis, bench, plan)
        n_rows = len(rows)
        cost = n_rows * (analysis.row_price or 1.0)
        build_note = (
            f"Pooloptimerare v1 forward ({bench.get('label')}, "
            f"{bench.get('source_config_id')}): sökningens radval på "
            f"referensmodellen, prognosomsättning "
            f"{int(analysis.turnover or 0)}, ingen jackpot.")
    else:
        rows = _ph5_control_rows(analysis, bench, horizon)
        n_rows = len(rows)
        cost = n_rows * (analysis.row_price or 1.0)
        build_note = (f"PH5 forward research-only: {method}, "
                      f"{n_rows} frysta rader")
    return rows, n_rows, cost, build_note


def freeze_pending(store: Storage, product: str, draw: Draw,
                   now: dt.datetime) -> bool:
    """Väntar en X-skyddad frysning på den här omgången just nu? Samma
    horisonter och nycklar som freeze_due, ingen skrivning. Styr bara när
    Ö/U-reserven hämtar inför bygget (pool_reserve.refresh_for_build)."""
    close = _parse(draw.reg_close_time)
    if close is None or close <= now:
        return False
    for horizon, (minutes, _tol) in FREEZE_HORIZONS.items():
        if now < close - dt.timedelta(minutes=minutes):
            continue
        for bench in (*benchmarks_for(product),
                      *research_configs_for(product, draw.draw_number)):
            if (bench.get("draw_risk", True)
                    and not _frozen(store, product, draw.draw_number,
                                    horizon, bench["key"])):
                return True
    return False


def freeze_due(store: Storage, product: str, draw: Draw,
               sharp: Optional[dict] = None, movement: Optional[dict] = None,
               jackpot: Optional[float] = None,
               jackpot_source: str = "missing",
               now: Optional[dt.datetime] = None,
               code_version: str = "dev",
               sharp_stale: Optional[dict] = None,
               reserve_totals: Optional[dict] = None) -> dict:
    """Frys benchmarksystem för en öppen omgång vars horisontfönster öppnats.
    draw = varvets färska Draw-objekt (point-in-time). `sharp` ska redan ha
    passerat pool-sharp-freshness-v1; `sharp_stale` (det som togs bort)
    skrivs bara som revisionsnot i build_note. `reserve_totals` =
    pool_reserve.build_totals vid samma klocka (pool-draw-risk-v2): Kambis
    Ö/U-lina styr X-skyddet där Pinnacle-totalen saknas."""
    now = now or dt.datetime.now(dt.timezone.utc)
    stale_note = _freshness_note(sharp_stale)
    close = _parse(draw.reg_close_time)
    report = {"frozen": 0}
    if close is None or close <= now:
        return report
    due = [(hz, mins, tol) for hz, (mins, tol) in FREEZE_HORIZONS.items()
           if now >= close - dt.timedelta(minutes=mins)]
    if not due:
        return report
    plan = _prize_plan(product)
    from . import pool_v5
    analysis: Optional[DrawAnalysis] = None
    prepared = None
    for horizon, minutes, tol in due:
        configs = (*benchmarks_for(product),
                   *research_configs_for(product, draw.draw_number))
        for bench in configs:
            if _frozen(store, product, draw.draw_number, horizon, bench["key"]):
                continue
            if analysis is None:
                analysis = analyze_draw(draw, sharp or {}, movement or {})
                n_reserve_total = apply_reserve_totals(analysis, reserve_totals)
                turnover_used, basis = _valuation_turnover(
                    store, product, analysis.turnover or 0.0,
                    close_iso=close.isoformat(), now=now)
                if turnover_used > (analysis.turnover or 0.0):
                    analysis.turnover = turnover_used
                jp = max(0.0, jackpot or 0.0)
            forecast = None
            if bench.get("method") == "x5":
                if prepared is None:
                    minutes_left = (close - now).total_seconds() / 60.0
                    prepared = pool_v5.prepare(analysis, minutes_left)
                try:
                    system = build_x5_system(
                        analysis, bench, horizon, plan, jp, prepared=prepared)
                except ValueError:
                    continue   # omsättning saknas — nästa varv försöker igen
                rows, n_rows, cost, build_note = (
                    system.rows, system.num_rows, system.cost, system.note)
                forecast = system.prognos
            else:
                rows, n_rows, cost, build_note = build_config_rows(
                    analysis, bench, horizon, plan, jp)
            if not rows:
                continue   # gick inte att bygga — nästa varv försöker igen
            if stale_note:
                build_note = (f"{build_note} {stale_note}"
                              if build_note else stale_note)
            if n_reserve_total and bench.get("draw_risk", True):
                total_note = (f"X-skyddets Ö/U från SvS/Kambi i {n_reserve_total} "
                              f"matcher ({DRAW_RISK_VERSION}).")
                build_note = (f"{build_note} {total_note}"
                              if build_note else total_note)
            if "method" in bench:
                research_target = max(
                    1, int(bench["budget"] / (analysis.row_price or 1.0)))
                if n_rows != research_target:
                    continue   # delsystem får inte se ut som ett giltigt test
            events_order = ",".join(
                str(match.event_number) for match in analysis.matches)
            # Stora researchserier får det kompakta, fullt reversibla
            # textformatet. Övriga rader behåller byte-identiskt format så
            # deras hash och auditkontrakt inte ändras.
            rows_text = _encode_rows(
                rows, compact=(bench.get("research_family")
                               in LARGE_RESEARCH_FAMILIES
                               or (forecast is not None
                                   and n_rows >= COMPACT_ROWS_FROM)))
            covered = sum(
                1 for match in analysis.matches
                if any(match.outcomes[s].fair_prob is not None
                       for s in ("1", "X", "2")))
            cutoff = close - dt.timedelta(minutes=minutes)
            lag = round((now - cutoff).total_seconds() / 60, 1)
            store.conn.execute(
                "INSERT INTO pool_system_ledger (product, draw_number, horizon, "
                "config_key, frozen_at, lag_min, timely, code_version, budget, "
                "strategy, value_weight, row_price, n_rows, cost_kr, "
                "events_order, rows_text, rows_hash, n_events_covered, "
                "turnover_used, turnover_basis, jackpot_used, jackpot_source, "
                "build_note) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (product, draw.draw_number, horizon, bench["key"], _iso(now),
                 lag, int(lag <= tol), code_version, bench["budget"],
                 bench["strategy"], bench["value_weight"],
                 analysis.row_price or 1.0, n_rows, cost,
                 events_order, rows_text,
                 hashlib.sha256(rows_text.encode()).hexdigest()[:16],
                 covered, turnover_used, basis, jp, jackpot_source, build_note))
            if forecast is not None:
                store.conn.execute(
                    "INSERT OR IGNORE INTO pool_system_forecast (product, draw_number, "
                    "horizon, config_key, model_version, frozen_at, minutes_left, p_full, "
                    "typical_win_kr, expected_kr, cost_kr, model_json) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (product, draw.draw_number, horizon, bench["key"],
                     forecast["model_version"], _iso(now), round(minutes_left, 1),
                     forecast["p_full"], forecast["typical_win"],
                     forecast["expected_return"], cost,
                     pool_v5.model_json(analysis, prepared)))
            if not store._bulk:  # noqa: SLF001
                store.conn.commit()
            report["frozen"] += 1
    return report


def _valuation_turnover(store: Storage, product: str, current: float,
                        close_iso: str | None = None,
                        now: Optional[dt.datetime] = None) -> tuple[float, str]:
    """Samma värderingshorisont som /api/system: prognostiserad slutomsättning
    om den är högre än live-omsättningen (annars glädje-EV tidigt i veckan)."""
    try:
        from .main import _projected_turnover
        projected = (_projected_turnover(product, current, close_iso=close_iso,
                                         store=store, now=now) or current)
    except Exception:  # noqa: BLE001 — prognosfel får inte stoppa frysningen
        projected = current
    if projected > current:
        return projected, "projected"
    return current, "live"


def _prize_plan(product: str) -> Optional[dict]:
    try:
        from .main import PRIZE_PLANS
        return PRIZE_PLANS.get(product)
    except Exception:  # noqa: BLE001
        return None


def counterfactual_payout(
        correct_dist: dict[int, int],
        tiers: dict[int, tuple[Optional[int], Optional[float]]],
) -> tuple[Optional[float], float, bool, str]:
    """Räkna vad våra vinst-enheter hade fått efter egen utspädning.

    Svenska Spel publicerar vinnare + belopp per vinnare. Därmed kan den
    observerade nivåtpotten skattas som winners × amount. Om våra rader hade
    deltagit delas samma observerade pott på winners + own_winners. När
    officiella vinnare är noll är potten/rollovern inte identifierbar ur
    settlementpayloaden; då blir facitet uttryckligen ofullständigt och ROI
    får inte räknas som noll.
    """
    diluted = 0.0
    published = 0.0
    complete = True
    notes = []
    for correct, own_winners in correct_dist.items():
        if own_winners <= 0 or correct not in tiers:
            continue
        winners, amount = tiers[correct]
        if winners is None or amount is None:
            complete = False
            notes.append(f"{correct} rätt saknar vinnar-/beloppsdata")
            continue
        published += own_winners * amount
        if winners <= 0:
            complete = False
            notes.append(f"{correct} rätt hade 0 officiella vinnare (rullpott okänd)")
            continue
        observed_pool = winners * amount
        diluted += own_winners * observed_pool / (winners + own_winners)
    note = ("egen vinst utspädd mot observerad nivåtpottsproxy"
            if complete else "; ".join(notes))
    return (round(diluted, 2) if complete else None,
            round(published, 2), complete, note)


UNRESOLVABLE_NOTE = "utfall saknas för minst en match"


def counterfactual_settle(store: Storage, product: str, draw_number: int,
                          events: list[int], rows, cost: Optional[float]
                          ) -> Optional[dict]:
    """PH3:s kontrafaktiska rättning av konkreta rader mot settlementlagret.

    Officiellt utfall per eventNumber ur `pool_event_settlement` (struken
    match = SvS fastställda tecken), publicerade vinnare/belopp ur
    `pool_payout_tier` och egen utspädning via `counterfactual_payout`
    (0 officiella vinnare = rullpott okänd ⇒ ofullständigt facit). Delas med
    spel-ai-kompisens rättning. None = utfall saknas för minst en match.
    `rows` = sekvenser av tecken i `events`-ordning (listor eller strängar)."""
    outcomes = dict(store.conn.execute(
        "SELECT event_number, outcome FROM pool_event_settlement "
        "WHERE product=? AND draw_number=?", (product, draw_number)))
    tiers = {int(r[0]): (r[1], r[2]) for r in store.conn.execute(
        "SELECT correct, winners, amount FROM pool_payout_tier "
        "WHERE product=? AND draw_number=? AND correct IS NOT NULL",
        (product, draw_number))}
    if any(outcomes.get(e) not in ("1", "X", "2") for e in events):
        return None
    facit = [outcomes[e] for e in events]
    dist: dict[int, int] = {}
    for signs in rows:
        correct = sum(1 for sign, res in zip(signs, facit) if sign == res)
        dist[correct] = dist.get(correct, 0) + 1
    correct_max = max(dist) if dist else 0
    payout, published, payout_complete, payout_note = \
        counterfactual_payout(dist, tiers)
    roi = (round(payout / cost - 1.0, 4)
           if payout_complete and payout is not None and cost else None)
    return {"dist": dist, "correct_max": correct_max, "payout": payout,
            "published": published, "complete": payout_complete,
            "note": payout_note, "roi": roi}


def settle_pending(store: Storage, now: Optional[dt.datetime] = None) -> dict:
    """Settla frysta system där omgångens facit finns i settlementlagret."""
    now = now or dt.datetime.now(dt.timezone.utc)
    rows = store.conn.execute(
        "SELECT l.product, l.draw_number, l.horizon, l.config_key, "
        "l.events_order, l.rows_text, l.cost_kr, s.draw_state "
        "FROM pool_system_ledger l JOIN pool_draw_settlement s "
        "ON s.product=l.product AND s.draw_number=l.draw_number "
        "WHERE l.settled_at IS NULL").fetchall()
    report = {"settled": 0, "unresolvable": 0, "cancelled": 0}
    for (product, draw_number, horizon, key, events_order, rows_text, cost,
         draw_state) in rows:
        # En INSTÄLLD omgång spelades aldrig: insatsen betalas tillbaka och
        # det finns ingenting att ha rätt på. Den är inte "oläsbar" — den är
        # inte en observation. Skiljs ut så att facitet inte räknar den som
        # ett misslyckat försök att rätta.
        if draw_state == pool_settlement.CANCELLED_STATE:
            store.conn.execute(
                "UPDATE pool_system_ledger SET settled_at=?, settle_note=? "
                "WHERE product=? AND draw_number=? AND horizon=? AND config_key=?",
                (_iso(now), CANCELLED_NOTE,
                 product, draw_number, horizon, key))
            report["cancelled"] += 1
            continue
        events = [int(e) for e in events_order.split(",")]
        facit = counterfactual_settle(store, product, draw_number, events,
                                      _decode_rows(rows_text), cost)
        if facit is None:
            # utfall saknas för någon match (extremfall) — märk, försök inte
            note = UNRESOLVABLE_NOTE
            store.conn.execute(
                "UPDATE pool_system_ledger SET settled_at=?, settle_note=? "
                "WHERE product=? AND draw_number=? AND horizon=? AND config_key=?",
                (_iso(now), note, product, draw_number, horizon, key))
            report["unresolvable"] += 1
            continue
        dist = facit["dist"]
        correct_max = facit["correct_max"]
        payout = facit["payout"]
        published = facit["published"]
        payout_complete = facit["complete"]
        payout_note = facit["note"]
        roi = facit["roi"]
        store.conn.execute(
            "UPDATE pool_system_ledger SET settled_at=?, correct_max=?, "
            "correct_dist=?, payout_kr=?, published_payout_kr=?, "
            "payout_complete=?, settlement_version=?, roi=?, settle_note=? "
            "WHERE product=? AND draw_number=? AND horizon=? AND config_key=?",
            (_iso(now), correct_max,
             json.dumps(dist, sort_keys=True), payout, published,
             int(payout_complete), SETTLEMENT_VERSION, roi, payout_note,
             product, draw_number, horizon, key))
        report["settled"] += 1
    if rows and not store._bulk:  # noqa: SLF001
        store.conn.commit()
    return report


def _bench(key: str, stored: Optional[dict] = None,
           product: Optional[str] = None) -> dict:
    """`_bench_params` plus pensionering och dold-markering per nyckel.
    Med `product` räknas även pensionering per produkt (`retired_for`)."""
    bench = _bench_params(key, stored)
    if key in RETIRED_KEYS or (product is not None
                               and retired_for(product, key)):
        bench.update(primary=False, retired=True, promotion_eligible=False)
    bench["hidden"] = key in HIDDEN_KEYS
    return bench


def _bench_params(key: str, stored: Optional[dict] = None) -> dict:
    """Konfigurationens parametrar — även för pensionerade nycklar.

    Gamla rader måste kunna visas med samma kolumner som nya. Parametrarna
    läses i första hand ur matrisen, annars ur den frysta raden själv
    (`budget`/`strategy`/`value_weight` lagras per frysning) — ALDRIG tolkade
    ur nyckelsträngen. Det var just den tolkningen som gjorde `ev50-tuff-vw80`
    oläsbar.
    """
    for bench in (*X5_CONFIGS, *BENCHMARKS_V4, *BENCHMARKS_V3, *BENCHMARKS,
                  *PROB_BASE_CHALLENGERS,
                  *PAYOUT_V2_CHALLENGERS, *PAYOUT_V3_CHALLENGERS):
        if bench["key"] == key:
            return {**bench, "retired": False, "research": False,
                    "promotion_eligible": True,
                    "method": bench.get("method", "varderader")}
    for bench in RETIRED_BENCHMARKS:
        if bench["key"] == key:
            return {**bench, "primary": False, "retired": True,
                    "research": False, "promotion_eligible": False,
                    "method": "varderader"}
    for config in (*PH5_FORWARD_CONFIGS, *POOLOPT_FORWARD_CONFIGS):
        if config["key"] == key:
            return {**config, "primary": False, "retired": False,
                    "research": True, "promotion_eligible": False}
    for config in PH5_RETIRED_CONFIGS:
        if config["key"] == key:
            return {**config, "primary": False, "retired": True,
                    "research": True, "promotion_eligible": False}
    for config in MATHMAX_FORWARD_CONFIGS:
        if config["key"] == key:
            return {**config, "primary": False, "retired": False,
                    "research": True, "promotion_eligible": False}
    for config in MATHMAX_RETIRED_CONFIGS:
        if config["key"] == key:
            return {**config, "primary": False, "retired": True,
                    "research": True, "promotion_eligible": False}
    for config in REDUCEDMAX_FORWARD_CONFIGS:
        if config["key"] == key:
            return {**config, "primary": False, "retired": False,
                    "research": True, "promotion_eligible": False}
    for config in REDUCEDMAX_RETIRED_CONFIGS:
        if config["key"] == key:
            return {**config, "primary": False, "retired": True,
                    "research": True, "promotion_eligible": False}
    for config in MAX40_RETIRED_CONFIGS:
        if config["key"] == key:
            return {**config, "primary": False, "retired": True,
                    "research": True, "promotion_eligible": False}
    stored = stored or {}
    return {"key": key, "budget": stored.get("budget"),
            "strategy": stored.get("strategy"),
            "value_weight": stored.get("value_weight"),
            "primary": False, "retired": True, "research": False,
            "promotion_eligible": False, "method": "legacy"}


def _paired_draw_roi(store: Storage, products: tuple[str, ...], horizon: str,
                     keys: tuple[str, ...]) -> dict[str, dict[tuple, float]]:
    """ROI per omgång för givna konfigurationer — bara utvärderbara rader.

    Parvis jämförelse kräver SAMMA omgångar: en utmanare som råkar sakna de
    dyra omgångarna ska inte kunna se bättre ut än championen av den orsaken.

    Nyckeln är (produkt, omgång), inte omgångsnumret ensamt. En familj som
    Topptipset har tre oberoende nummerserier — Dagens 4260, Extra 1856 och
    Stryk 975 — och utan produkten i nyckeln skulle två olika omgångar med
    samma nummer para ihop sig som om de vore samma.
    """
    out: dict[str, dict[tuple, float]] = {key: {} for key in keys}
    placeholders = ",".join("?" for _ in keys)
    marks_p = ",".join("?" for _ in products)
    for product, key, draw_number, cost, payout in store.conn.execute(
            f"SELECT product, config_key, draw_number, cost_kr, COALESCE(payout_kr, 0) "
            f"FROM pool_system_ledger WHERE product IN ({marks_p}) AND horizon=? "
            f"AND config_key IN ({placeholders}) AND timely=1 "
            f"AND correct_max IS NOT NULL AND payout_complete=1",
            (*products, horizon, *keys)):
        if cost:
            out[key][(product, int(draw_number))] = payout / cost - 1
    return out


def _signflip_p(diffs: list[float], key: tuple,
                iters: int = BOOTSTRAP_ITERS) -> Optional[float]:
    """Ensidigt p-värde för "utmanaren slår championen".

    Samma konvention som `oddset_ledger._bootstrap`: nollhypotesen centreras
    med teckenflip, inte med svansen i en fördelning som redan ligger runt det
    observerade medelvärdet. Under tre parade omgångar finns inget att testa.
    """
    if len(diffs) < 3:
        return None
    observed = sum(diffs) / len(diffs)
    if observed <= 0:
        return 1.0
    rng = random.Random(
        int(hashlib.sha1("|".join(map(str, key)).encode()).hexdigest()[:8], 16))
    null_means = []
    for _ in range(iters):
        flipped = [value * rng.choice((-1, 1)) for value in diffs]
        null_means.append(sum(flipped) / len(flipped))
    return round((1 + sum(m >= observed for m in null_means)) / (iters + 1), 4)


def _bh_pass(tests: list[dict]) -> set[tuple]:
    """Benjamini–Hochberg över HELA utmanarfamiljen.

    12 konfigurationer × 5 produkter ger 60 jämförelser; utan FDR ser ~3 av
    dem signifikanta ut av ren slump. Familjen är alla testbara utmanare, inte
    en produkt i taget — det är över hela matrisen selektionen sker.
    """
    ranked = sorted(((t["p_value"], t["key"]) for t in tests
                     if t["p_value"] is not None), key=lambda item: item[0])
    accepted = 0
    for rank, (p_value, _) in enumerate(ranked, 1):
        if p_value <= rank / len(ranked) * FDR_Q:
            accepted = rank
    return {key for _, key in ranked[:accepted]}


def champion_report(store: Storage) -> dict:
    """Per produkt × horisont: championen mot sin bästa utmanare.

    Svarar på de två frågor systemfacitet finns för — "vad ska jag spela?" och
    "ska jag ändra inställningar?" — i en rad. Jämförelsen är PARAD över samma
    omgångar och FDR-korrigerad över hela utmanarfamiljen.
    """
    rows, tests = [], []
    # SPELFAMILJ, inte produktslug. Topptipset Dagens/Stryk/Extra kör samma
    # benchmarkfamilj på samma spelform, så deras omgångar hör till samma
    # jämförelse. Att mäta dem var för sig delade underlaget i tre och gjorde
    # varje del för tunn för grinden. Pareringen sker på (produkt, omgång), så
    # de tre nummerserierna kan inte blandas ihop.
    families: dict[str, list[str]] = {}
    for (product,) in store.conn.execute(
            "SELECT DISTINCT product FROM pool_system_ledger ORDER BY product"):
        families.setdefault(family_of(product), []).append(product)
    for family, members in sorted(families.items()):
        # Utmanarfamiljen är SPELETS egen — och det krymper även FDR-familjen,
        # vilket är hela poängen: en budget vi aldrig skulle spela ska inte
        # stjäla en jämförelse. Snittet skyddar mot en framtida grupp där
        # medlemmarna inte delar benchmarkfamilj.
        gemensamma = set.intersection(*[
            {b["key"] for b in benchmarks_for(m) if not b["primary"]}
            for m in members])
        challengers = tuple(b["key"] for b in benchmarks_for(members[0])
                            if not b["primary"] and b["key"] in gemensamma)
        all_keys = (CHAMPION_KEY, *challengers)
        for horizon in FREEZE_HORIZONS:
            roi = _paired_draw_roi(store, tuple(members), horizon, all_keys)
            champion = roi[CHAMPION_KEY]
            if not champion:
                continue
            entry = {
                "product": family, "horizon": horizon,
                "horizon_minutes": FREEZE_HORIZONS[horizon][0],
                "champion_key": CHAMPION_KEY,
                "champion_n": len(champion),
                "champion_roi": round(sum(champion.values()) / len(champion), 4),
                "challengers": [],
            }
            for key in challengers:
                shared = sorted(set(champion) & set(roi[key]))
                if not shared:
                    continue
                diffs = [roi[key][d] - champion[d] for d in shared]
                test_key = (family, horizon, key)
                p_value = _signflip_p(diffs, test_key)
                entry["challengers"].append({
                    "config_key": key, "hidden": key in HIDDEN_KEYS,
                    "n_paired": len(shared),
                    "roi": round(sum(roi[key][d] for d in shared) / len(shared), 4),
                    "delta_roi": round(sum(diffs) / len(diffs), 4),
                    "p_value": p_value, "key": test_key,
                })
                tests.append({"p_value": p_value, "key": test_key})
            rows.append(entry)
    passed = _bh_pass(tests)
    for entry in rows:
        for challenger in entry["challengers"]:
            challenger["fdr_pass"] = challenger.pop("key") in passed
        entry["challengers"].sort(key=lambda c: -c["delta_roi"])
        best = entry["challengers"][0] if entry["challengers"] else None
        entry["best_challenger"] = best
        # Promotion kräver BÅDE FDR och det förregistrerade underlaget. Ett
        # positivt delta på tre omgångar är brus, inte ett skäl att byta.
        entry["promotable"] = bool(
            best and best["fdr_pass"] and best["delta_roi"] > 0
            and best["n_paired"] >= GATE_MIN_DRAWS)
    return {"champion_key": CHAMPION_KEY, "gate_min_draws": GATE_MIN_DRAWS,
            "fdr_q": FDR_Q, "rows": rows}


def _streck_at(store: Storage, product: str, draw_number: int,
               at: Optional[str]) -> dict[int, dict[str, dict]]:
    """Folkets procent och odds som de såg ut vid `at`.

    `snapshots` är en FÖRÄNDRINGSSERIE — den skriver bara när något ändras.
    Värdet vid en tidpunkt är alltså sista raden med `fetched_at <= at`, inte
    en rad som råkar ha den tidsstämpeln. Utan `at` returneras sista kända.
    """
    query = ("SELECT event_number, sign, streck, odds, fetched_at "
             "FROM snapshots WHERE product=? AND draw_number=?")
    args: list = [product, draw_number]
    if at:
        query += " AND fetched_at<=?"
        args.append(at)
    query += " ORDER BY fetched_at"
    out: dict[int, dict[str, dict]] = {}
    for event_number, sign, streck, odds, fetched_at in store.conn.execute(
            query, args):
        out.setdefault(int(event_number), {})[sign] = {
            "streck": streck, "odds": odds, "observed_at": fetched_at}
    return out


def _sharp_at(store: Storage, product: str, draw_number: int,
              at: Optional[str]) -> dict[int, dict[str, dict]]:
    """Sharp-oddset som senast observerats vid eller före en frysning."""
    query = ("SELECT event_number, sign, odds, fetched_at "
             "FROM sharp_snapshots WHERE product=? AND draw_number=?")
    args: list = [product, draw_number]
    if at:
        query += " AND fetched_at<=?"
        args.append(at)
    query += " ORDER BY fetched_at"
    out: dict[int, dict[str, dict]] = {}
    for event_number, sign, odds, fetched_at in store.conn.execute(query, args):
        out.setdefault(int(event_number), {})[sign] = {
            "odds": odds, "observed_at": fetched_at}
    return out


def _total_at(store: Storage, product: str, draw_number: int,
              at: Optional[str]) -> dict[int, dict]:
    """Senaste verkligt observerade Pinnacle-total vid frysningen."""
    query = ("SELECT event_number,line,over_odds,under_odds,fetched_at "
             "FROM sharp_total_snapshots WHERE product=? AND draw_number=?")
    args: list = [product, draw_number]
    if at:
        query += " AND fetched_at<=?"
        args.append(at)
    query += " ORDER BY fetched_at,id"
    out = {}
    for event, line, over, under, observed_at in store.conn.execute(query, args):
        out[int(event)] = {
            "line": line, "O": over, "U": under,
            "observed_at": observed_at,
        }
    return out


def _sharp_stale_at_freeze(store: Storage, product: str, draw_number: int,
                           frozen_at: Optional[str]) -> dict[int, dict]:
    """Per match: var Pinnacle-underlaget inaktuellt vid frysningen?

    `_sharp_at` rekonstruerar priset ur förändringsserien `sharp_snapshots`
    och kan inte se att länken redan var tappad eller priset för gammalt.
    Regeln är tillägget 2026-09-24 i docs/ph3-sannolikhetsbas-v1-2026-09-02.md
    med pool-sharp-freshness-v1:s konstanter: matchen har en länkad
    sharp-capture (LINK_STATUSES) med fetched_at ≤ frozen_at, OCH antingen har
    den senaste sharp-capturen ≤ frozen_at en status utanför LINK_STATUSES,
    eller är den senaste länkade capturen äldre än SHARP_MAX_AGE_MIN vid
    frozen_at. En match som aldrig länkats räknas inte: där föll bygget
    tillbaka på Svenska Spels odds.

    `used`: frysningar före IN_EFFECT_FROM läste det cachade priset ändå,
    senare frysningar fick det bortplockat av färskhetsregeln. `last_seen` är
    den senaste länkade capturen (senaste bekräftelse, inte prisändring).
    Tider jämförs som tider, aldrig som strängar. Bara läsning.
    """
    from .pool_sharp_freshness import (IN_EFFECT_FROM, LINK_STATUSES,
                                       SHARP_MAX_AGE_MIN, reason_label)
    at = _parse(frozen_at)
    if at is None:
        return {}
    used = at < _parse(IN_EFFECT_FROM)
    per_event: dict[int, list[tuple[dt.datetime, str, str]]] = {}
    for event, fetched_at, status in store.conn.execute(
            "SELECT event_number, fetched_at, status FROM pool_market_capture "
            "WHERE product=? AND draw_number=? AND source='sharp'",
            (product, draw_number)):
        seen = _parse(fetched_at)
        if seen is None or seen > at:
            continue
        per_event.setdefault(int(event), []).append(
            (seen, str(status), fetched_at))
    oldest = at - dt.timedelta(minutes=SHARP_MAX_AGE_MIN)
    out: dict[int, dict] = {}
    for event, seq in per_event.items():
        seq.sort(key=lambda capture: capture[0])
        linked = [capture for capture in seq if capture[1] in LINK_STATUSES]
        if not linked:
            continue
        latest, last_linked = seq[-1], linked[-1]
        if latest[1] not in LINK_STATUSES:
            reason = latest[1]
        elif last_linked[0] < oldest:
            reason = "too_old"
        else:
            continue
        out[event] = {"reason": reason, "label": reason_label(reason),
                      "last_seen": last_linked[2], "used": used}
    return out


def system_detail(store: Storage, product: str, draw_number: int,
                  horizon: str, config_key: str) -> dict:
    """Ett fryst system mot facit, match för match.

    Syftet är mänsklig granskning: VAR missade förslaget, och hur såg folkets
    streck ut just då? Därför visas både strecket vid frysningen och vid
    spelstopp — rörelsen däremellan är ofta hela förklaringen.

    Ingen ny insamling behövs: raderna ligger i ledgern, utfallet i
    settlementlagret och strecken i `snapshots`.
    """
    row = store.conn.execute(
        "SELECT frozen_at, timely, lag_min, budget, strategy, value_weight, "
        "n_rows, cost_kr, events_order, rows_text, correct_max, correct_dist, "
        "payout_kr, payout_complete, roi, settle_note, turnover_used, "
        "turnover_basis, build_note FROM pool_system_ledger WHERE product=? AND "
        "draw_number=? AND horizon=? AND config_key=?",
        (product, draw_number, horizon, config_key)).fetchone()
    if row is None:
        return {"available": False}
    (frozen_at, timely, lag_min, budget, strategy, value_weight, n_rows,
     cost_kr, events_order, rows_text, correct_max, correct_dist, payout_kr,
     payout_complete, roi, settle_note, turnover_used, turnover_basis,
     build_note) = row
    bench = _bench(config_key, {"budget": budget, "strategy": strategy,
                                "value_weight": value_weight}, product)
    draw_risk_applied = bool(bench.get("draw_risk", False))

    order = [int(n) for n in (events_order or "").split(",") if n]
    rows = _decode_rows(rows_text)
    facit = {int(r[0]): {"description": r[1], "home": r[2], "away": r[3],
                         "outcome": r[4], "cancelled": bool(r[5]),
                         "streck_close": {"1": r[6], "X": r[7], "2": r[8]}}
             for r in store.conn.execute(
                 "SELECT event_number, description, home, away, outcome, "
                 "cancelled, streck_one, streck_x, streck_two "
                 "FROM pool_event_settlement WHERE product=? AND draw_number=?",
                 (product, draw_number))}
    at_freeze = _streck_at(store, product, draw_number, frozen_at)
    sharp_at_freeze = _sharp_at(store, product, draw_number, frozen_at)
    total_at_freeze = _total_at(store, product, draw_number, frozen_at)
    stale_at_freeze = _sharp_stale_at_freeze(
        store, product, draw_number, frozen_at)
    # pool-draw-risk-v2: byggnoten säger när Kambis lina styrde X-skyddet;
    # samma läsning som bygget (build_totals), vid frysningen. frozen_at är
    # avrundad till sekund medan journalens tider har mikrosekunder, därav +1 s.
    if build_note and "SvS/Kambi" in build_note:
        from .pool_reserve import build_totals
        frozen_dt = _parse(frozen_at)
        kambi = (build_totals(store, product, draw_number,
                              frozen_dt + dt.timedelta(seconds=1))
                 if frozen_dt else {})
        for event_number, quote in kambi.items():
            if event_number in stale_at_freeze or event_number not in total_at_freeze:
                total_at_freeze[event_number] = {
                    "line": quote["line"], "O": quote["over_odds"],
                    "U": quote["under_odds"], "observed_at": quote["observed_at"],
                    "source": quote["source"]}

    events = []
    ordered_outcomes = []
    for index, event_number in enumerate(order):
        sign_counts = {
            sign: sum(index < len(system_row) and system_row[index] == sign
                      for system_row in rows)
            for sign in ("1", "X", "2")
        }
        covered = [sign for sign in ("1", "X", "2") if sign_counts[sign]]
        info = facit.get(event_number, {})
        outcome = info.get("outcome")
        ordered_outcomes.append(outcome)
        frozen_signs = at_freeze.get(event_number, {})
        frozen_sharp = sharp_at_freeze.get(event_number, {})
        frozen_total = total_at_freeze.get(event_number)
        observed = [
            value.get("observed_at") for value in
            (*frozen_signs.values(), *frozen_sharp.values())
            if value.get("observed_at")
        ]
        if frozen_total and frozen_total.get("observed_at"):
            observed.append(frozen_total["observed_at"])
        # Samma bas som byggarens `_selection_probability`: skarpt pris först, annars
        # SvS fair. Förr lästes bara Pinnacle, så utan Pinnacle (spärrad sedan
        # 2026-11-05) visade granskningen alltid protected = False (nattpasset WP-E).
        x_prob = (_normalize_odds({
            sign: frozen_sharp.get(sign, {}).get("odds") for sign in ("1", "X", "2")
        }).get("X") or _normalize_odds({
            sign: frozen_signs.get(sign, {}).get("odds") for sign in ("1", "X", "2")
        }).get("X") or 0.0)
        risk_audit = draw_risk_values(
            x_prob,
            frozen_total.get("line") if frozen_total else None,
        )
        risk_audit["applied"] = draw_risk_applied
        events.append({
            "event_number": event_number,
            "description": info.get("description"),
            "home": info.get("home"), "away": info.get("away"),
            "outcome": outcome, "cancelled": info.get("cancelled"),
            "covered": covered,
            # `covered` säger bara om tecknet finns på MINST en rad. I ett
            # Stora researchsystem är det nästan alltid sant och döljer därför
            # modellens verkliga viktning. Antal/andel gör bl.a. X-bortfall
            # synligt utan att någon urvalsregel ändras i efterhand.
            "sign_counts": sign_counts,
            "sign_shares": {
                sign: (sign_counts[sign] / len(rows) if rows else None)
                for sign in ("1", "X", "2")
            },
            # Den enda frågan som spelar roll för facitet: täckte vi tecknet
            # som gick in? En enda missad match kapar hela systemets tak.
            "hit": None if not outcome else outcome in covered,
            "streck_at_freeze": {s: frozen_signs.get(s, {}).get("streck")
                                 for s in ("1", "X", "2")},
            "odds_at_freeze": {s: frozen_signs.get(s, {}).get("odds")
                               for s in ("1", "X", "2")},
            "sharp_odds_at_freeze": {
                s: frozen_sharp.get(s, {}).get("odds")
                for s in ("1", "X", "2")
            },
            # Inaktuellt Pinnacle-underlag vid frysningen (None = färskt eller
            # aldrig länkat): {reason, label, last_seen, used}.
            "sharp_stale_at_freeze": stale_at_freeze.get(event_number),
            "total_at_freeze": frozen_total,
            "draw_risk": risk_audit,
            "market_observed_at": max(observed) if observed else None,
            "streck_at_close": info.get("streck_close"),
            "x_omitted": sign_counts["X"] == 0,
            "x_thin": bool(rows) and 0 < sign_counts["X"] / len(rows) < 0.10,
            "x_was_outcome_but_omitted": (
                outcome == "X" and sign_counts["X"] == 0),
        })
    missed = [e for e in events if e["hit"] is False]
    facit_complete = bool(order) and all(
        outcome in ("1", "X", "2") for outcome in ordered_outcomes)
    stored_dist = json.loads(correct_dist) if correct_dist else None
    row_results = []
    calculated_dist: dict[int, int] = {}
    tiers = {int(r[0]): (r[1], r[2]) for r in store.conn.execute(
        "SELECT correct, winners, amount FROM pool_payout_tier "
        "WHERE product=? AND draw_number=? AND correct IS NOT NULL",
        (product, draw_number))}
    for index, signs in enumerate(rows, 1):
        correct = None
        if facit_complete:
            correct = sum(sign == outcome for sign, outcome in zip(
                signs, ordered_outcomes))
            calculated_dist[correct] = calculated_dist.get(correct, 0) + 1
        row_results.append({
            "index": index,
            "signs": "".join(signs),
            "correct": correct,
            "payout_kr": None if not facit_complete else 0.0,
        })
    if facit_complete:
        # Payouten är kontrafaktisk: lägg till systemets egna vinnande rader i
        # nämnaren på samma sätt som `counterfactual_payout`. Då summerar
        # radbeloppen till detaljens systemutdelning (avrundningsöre undantaget).
        for result in row_results:
            winners, amount = tiers.get(result["correct"], (None, None))
            own_winners = calculated_dist.get(result["correct"], 0)
            if winners is not None and winners > 0 and amount is not None \
                    and own_winners > 0:
                result["payout_kr"] = round(
                    winners * amount / (winners + own_winners), 2)
            else:
                result["payout_kr"] = 0.0
        row_results.sort(key=lambda result: (-result["correct"], result["index"]))
    return {
        "available": True, "product": product, "draw_number": draw_number,
        "horizon": horizon, "horizon_minutes": FREEZE_HORIZONS.get(
            horizon, (None, None))[0],
        "config_key": config_key, "budget": budget, "strategy": strategy,
        "value_weight": value_weight, "retired": bench["retired"],
        "research": bench["research"],
        "promotion_eligible": bench["promotion_eligible"],
        "method": bench["method"], "label": bench.get("label"),
        "research_family": bench.get("research_family"),
        "draw_risk_applied": draw_risk_applied,
        "frozen_at": frozen_at, "timely": bool(timely), "lag_min": lag_min,
        "n_rows": n_rows, "cost_kr": cost_kr,
        "correct_max": correct_max,
        "correct_dist": stored_dist,
        "payout_kr": payout_kr,
        "payout_complete": (bool(payout_complete)
                            if payout_complete is not None else None),
        "roi": roi, "settle_note": settle_note,
        "turnover_used": turnover_used, "turnover_basis": turnover_basis,
        "build_note": build_note,
        "events": events,
        "n_missed": len(missed),
        "missed_events": [e["event_number"] for e in missed],
        "x_summary": {
            "events": len(events),
            "omitted": sum(e["x_omitted"] for e in events),
            "thin": sum(e["x_thin"] for e in events),
            "x_outcomes": sum(e["outcome"] == "X" for e in events),
            "x_outcomes_omitted": sum(
                e["x_was_outcome_but_omitted"] for e in events),
            "row_share": (
                sum(e["sign_counts"]["X"] for e in events)
                / (len(events) * len(rows))
                if events and rows else None),
        },
        # Exakta rader hämtas bara när användaren öppnar EN frysning. Lägg
        # aldrig detta i `/api/pool/systems`: 5 000–39 366 × 13 tecken gör
        # annars hela Historik tung på mobil.
        "facit_complete": facit_complete,
        "facit": "".join(ordered_outcomes) if facit_complete else None,
        "rows": row_results,
        "calculated_dist": calculated_dist if facit_complete else None,
        "audit_matches_stored": (
            {int(key): int(value) for key, value in (stored_dist or {}).items()}
            == calculated_dist if facit_complete and stored_dist is not None
            else None),
    }


def system_live_coupon(store: Storage, product: str, draw_number: int,
                       horizon: str, config_key: str) -> Optional[dict]:
    """Minimal kupongform för den gemensamma liverättningen.

    Ledgern lagrar äldre PH5-rader kommaseparerat och stora tester kompakt.
    `pool_played.live_status` arbetar med ett tecken per kolumn, så båda
    formaten normaliseras här. Funktionen hämtar varken källdata eller facit
    och är därför en rent lokal, testbar brygga mellan de två lagren.
    """
    row = store.conn.execute(
        "SELECT rows_text, events_order, n_rows, cost_kr, settled_at "
        "FROM pool_system_ledger WHERE product=? AND draw_number=? "
        "AND horizon=? AND config_key=?",
        (product, draw_number, horizon, config_key)).fetchone()
    if row is None:
        return None
    rows_text, events_order, n_rows, cost_kr, settled_at = row
    order = [int(value) for value in (events_order or "").split(",")
             if value]
    compact_rows = ["".join(signs) for signs in _decode_rows(rows_text)]
    return {
        "product": product, "draw_number": int(draw_number),
        "horizon": horizon, "config_key": config_key,
        "rows_text": "\n".join(compact_rows),
        "events_order": json.dumps(order),
        "n_rows": int(n_rows or len(compact_rows)),
        "cost_kr": float(cost_kr or 0),
        "settled": settled_at is not None,
    }


def _research_overview(
        store: Storage, *, configs: tuple[dict, ...],
        products: tuple[str, ...], rows_per_test: int,
        active_methods: int, start_draws: dict[str, int],
        paired_overlap: bool = False) -> dict:
    """Lätt översikt för en isolerad researchfamilj.

    Ingen `rows_text` skickas till klienten. Raderna avkodas bara lokalt för
    teckenvikt och eventuell parad överlappskontroll; exakt kupong hämtas via
    `system_detail` när användaren faktiskt öppnar den.
    """
    keys = tuple(config["key"] for config in configs)
    marks = ",".join("?" for _ in keys)
    tests = []
    pair_overlaps = []
    pending_pairs: dict[tuple, dict] = {}
    for row in store.conn.execute(
            "SELECT l.product, l.draw_number, l.horizon, l.config_key, "
            "l.frozen_at, l.timely, l.lag_min, l.n_rows, l.cost_kr, "
            "l.strategy, l.value_weight, l.settled_at, l.correct_max, "
            "l.correct_dist, l.payout_kr, l.payout_complete, l.roi, "
            "l.settle_note, COALESCE(s.reg_close_time,d.reg_close_time) "
            ", l.events_order, l.rows_text "
            "FROM pool_system_ledger l "
            "LEFT JOIN pool_draw_settlement s ON s.product=l.product "
            "AND s.draw_number=l.draw_number "
            "LEFT JOIN draws d ON d.product=l.product "
            "AND d.draw_number=l.draw_number "
            f"WHERE l.config_key IN ({marks}) "
            "ORDER BY COALESCE(s.reg_close_time,d.reg_close_time,l.frozen_at) "
            "DESC, l.product, l.draw_number DESC, l.horizon, l.config_key",
            keys):
        bench = _bench(row[3], {
            "budget": row[8], "strategy": row[9],
            "value_weight": row[10],
        }, row[0])
        event_order = [int(value) for value in (row[19] or "").split(",")
                       if value]
        system_rows = _decode_rows(row[20])
        outcomes = {int(event_number): outcome for event_number, outcome in
                    store.conn.execute(
                        "SELECT event_number,outcome FROM pool_event_settlement "
                        "WHERE product=? AND draw_number=?",
                        (row[0], row[1]))}
        x_counts = [sum(index < len(system_row)
                        and system_row[index] == "X"
                        for system_row in system_rows)
                    for index in range(len(event_order))]
        x_omitted = sum(count == 0 for count in x_counts)
        x_outcomes = sum(outcomes.get(event_number) == "X"
                         for event_number in event_order)
        x_outcomes_omitted = sum(
            outcomes.get(event_number) == "X" and x_counts[index] == 0
            for index, event_number in enumerate(event_order))
        test = {
            "product": row[0], "draw_number": int(row[1]),
            "horizon": row[2],
            "horizon_minutes": FREEZE_HORIZONS.get(row[2], (None, None))[0],
            "config_key": row[3], "frozen_at": row[4],
            "timely": bool(row[5]), "lag_min": row[6],
            "n_rows": row[7], "cost_kr": row[8],
            "strategy": bench["strategy"],
            "value_weight": bench["value_weight"],
            "method": bench["method"],
            "label": bench.get("label"),
            "retired": bench["retired"],
            "hidden": bench["hidden"],
            "settled_at": row[11], "correct_max": row[12],
            "correct_dist": json.loads(row[13]) if row[13] else None,
            "payout_kr": row[14],
            "payout_complete": (
                bool(row[15]) if row[15] is not None else None),
            "roi": row[16], "settle_note": row[17], "close": row[18],
            "x_share": (
                sum(x_counts) / (len(event_order) * len(system_rows))
                if event_order and system_rows else None),
            "x_omitted_events": x_omitted,
            "x_outcomes": x_outcomes,
            "x_outcomes_omitted": x_outcomes_omitted,
        }
        tests.append(test)

        # Håll högst ett stort radpar i minnet. Att först bygga mängder
        # för HELA historiken skulle växa med 160 000 rader per avgjord
        # omgång och till sist göra själva översiktssidan onödigt tung.
        if paired_overlap and not test["retired"]:
            pair_key = (test["product"], test["draw_number"], test["horizon"])
            if pending_pairs and pair_key not in pending_pairs:
                # SQL-sorteringen håller ett pars två config_key intill
                # varandra. Har nästa par börjat var det förra ofullständigt;
                # släpp dess mängd direkt i stället för att bära historiska
                # halva par genom hela svaret.
                for unmatched in pending_pairs.values():
                    unmatched.pop("_row_keys", None)
                pending_pairs.clear()
            test["_row_keys"] = {
                "".join(system_row) for system_row in system_rows}
            other = pending_pairs.pop(pair_key, None)
            if other is None:
                pending_pairs[pair_key] = test
            else:
                common = len(other["_row_keys"] & test["_row_keys"])
                denominator = min(len(other["_row_keys"]),
                                  len(test["_row_keys"]))
                overlap = common / denominator if denominator else None
                if overlap is not None:
                    pair_overlaps.append(overlap)
                for member in (other, test):
                    member["paired_overlap"] = overlap
                    member["unique_rows"] = len(member["_row_keys"]) - common
                    member.pop("_row_keys", None)

    active = [test for test in tests if not test["retired"]]
    for unmatched in pending_pairs.values():
        unmatched.pop("_row_keys", None)
    groups = research_groups(tests)

    model_tests = [test for test in active if test["method"] == "varderader"]
    evaluable = [test for test in active if test["timely"]
                 and test["correct_max"] is not None
                 and test["payout_complete"] is True]
    all_evaluable = [test for test in tests if test["timely"]
                     and test["correct_max"] is not None
                     and test["payout_complete"] is True]
    return {
        "available": bool(tests),
        "tests": tests,
        "summary": {
            "draws": len({(t["product"], t["draw_number"])
                          for t in active}),
            "freezes": len(active),
            "evaluated": len(evaluable),
            "all_draws": len({(t["product"], t["draw_number"])
                              for t in tests}),
            "all_freezes": len(tests),
            "all_evaluated": len(all_evaluable),
            "methods": active_methods,
            "rows_per_test": rows_per_test,
            "paired_freezes": len(pair_overlaps),
            "average_overlap": (
                sum(pair_overlaps) / len(pair_overlaps)
                if pair_overlaps else None),
            "simulated_cost_kr": sum(t["cost_kr"] or 0 for t in evaluable),
            "simulated_payout_kr": sum(t["payout_kr"] or 0 for t in evaluable),
            "x_omitted_events": sum(t["x_omitted_events"] for t in active),
            "x_outcomes": sum(t["x_outcomes"] for t in active),
            "x_outcomes_omitted": sum(
                t["x_outcomes_omitted"] for t in active),
            "model_x_omitted_events": sum(
                t["x_omitted_events"] for t in model_tests),
            "model_x_outcomes": sum(t["x_outcomes"] for t in model_tests),
            "model_x_outcomes_omitted": sum(
                t["x_outcomes_omitted"] for t in model_tests),
        },
        "configs": [{**config, "retired": _bench(config["key"])["retired"],
                     "hidden": config["key"] in HIDDEN_KEYS}
                    for config in configs],
        "products": list(products),
        # Per testkategori (arm/metod × frystid): saldo, träffar per nivå, ROI.
        "groups": groups,
        "start_draws": dict(start_draws),
        "horizons": {
            key: {"minutes": value[0], "tolerance_min": value[1]}
            for key, value in FREEZE_HORIZONS.items()
        },
    }


def ph5_overview(store: Storage) -> dict:
    """Alla PH5-frysningar för den separata 5 000-testvyn."""
    return _research_overview(
        store,
        configs=(*PH5_FORWARD_CONFIGS, *PH5_RETIRED_CONFIGS),
        products=PH5_FORWARD_PRODUCTS,
        rows_per_test=5000,
        active_methods=len(PH5_FORWARD_CONFIGS),
        start_draws=PH5_FORWARD_START_DRAW_BY_PRODUCT,
    )


def max40_overview(store: Storage) -> dict:
    """Den avslutade 40 000-piloten, kvar som oföränderlig historik."""
    return _research_overview(
        store,
        configs=MAX40_RETIRED_CONFIGS,
        products=MAX40_RETIRED_PRODUCTS,
        rows_per_test=40000,
        active_methods=0,
        start_draws=MAX40_RETIRED_START_DRAW_BY_PRODUCT,
    )


def mathmax_overview(store: Storage) -> dict:
    """De aktiva 39 366-armarna plus de pensionerade 41 472-armarna."""
    return _research_overview(
        store,
        configs=(*MATHMAX_FORWARD_CONFIGS, *MATHMAX_RETIRED_CONFIGS),
        products=MAX_TEST_PRODUCTS,
        rows_per_test=MATH_MAX_ROWS,
        active_methods=len(MATHMAX_FORWARD_CONFIGS),
        start_draws=MAX_TEST_START_DRAW_BY_PRODUCT,
        paired_overlap=True,
    )


def reducedmax_overview(store: Storage) -> dict:
    """De två parade reducerade 20 000-radersarmarna."""
    return _research_overview(
        store,
        configs=(*REDUCEDMAX_FORWARD_CONFIGS, *REDUCEDMAX_RETIRED_CONFIGS),
        products=MAX_TEST_PRODUCTS,
        rows_per_test=REDUCED_MAX_ROWS,
        active_methods=len(REDUCEDMAX_FORWARD_CONFIGS),
        start_draws=MAX_TEST_START_DRAW_BY_PRODUCT,
        paired_overlap=True,
    )


def poolopt_overview(store: Storage) -> dict:
    """Pooloptimerarens tre forwardarmar (256 rader, Topptipset-familjen),
    pensionerade 2026-10-18 och kvar som historik."""
    return _research_overview(
        store,
        configs=POOLOPT_FORWARD_CONFIGS,
        products=POOLOPT_FORWARD_PRODUCTS,
        rows_per_test=256,
        active_methods=len(_active(POOLOPT_FORWARD_CONFIGS)),
        start_draws=POOLOPT_FORWARD_START_DRAW_BY_PRODUCT,
        paired_overlap=True,
    )


def summary(store: Storage) -> dict:
    """Champion-baseline per produkt × config × horisont.

    ROI-gaten använder enbart timely=1, lösbara rader med komplett
    kontrafaktisk utdelning. Sena/ofullständiga rader redovisas diagnostiskt.
    """
    out = []
    latest_by_group = {}
    for product, key, horizon, draw_number, frozen_at in store.conn.execute(
            "SELECT product, config_key, horizon, draw_number, frozen_at "
            "FROM pool_system_ledger ORDER BY frozen_at DESC"):
        latest_by_group.setdefault(
            (product, key, horizon),
            {"latest_product": product,
             "latest_draw_number": int(draw_number),
             "latest_frozen": frozen_at})
    for row in store.conn.execute(
            "SELECT product, config_key, horizon, COUNT(*) n, "
            "SUM(CASE WHEN settled_at IS NOT NULL AND correct_max IS NOT NULL "
            "THEN 1 ELSE 0 END) n_settled, "
            "SUM(CASE WHEN timely=1 THEN 1 ELSE 0 END) n_timely, "
            "SUM(CASE WHEN timely=1 AND correct_max IS NOT NULL "
            "AND payout_complete=1 THEN 1 ELSE 0 END) n_evaluable, "
            "SUM(CASE WHEN settled_at IS NOT NULL AND correct_max IS NULL "
            "AND COALESCE(settle_note,'')<>? THEN 1 ELSE 0 END) n_unresolvable, "
            "SUM(CASE WHEN settle_note=? THEN 1 ELSE 0 END) n_cancelled, "
            "SUM(CASE WHEN correct_max IS NOT NULL AND payout_complete=0 "
            "THEN 1 ELSE 0 END) n_payout_incomplete, "
            "SUM(CASE WHEN timely=1 AND correct_max IS NOT NULL "
            "AND payout_complete=1 THEN cost_kr ELSE 0 END) cost, "
            "SUM(CASE WHEN timely=1 AND correct_max IS NOT NULL "
            "AND payout_complete=1 THEN COALESCE(payout_kr,0) ELSE 0 END) payout, "
            "MAX(CASE WHEN timely=1 THEN correct_max END) best, "
            "MAX(budget) budget, MAX(strategy) strategy, "
            "MAX(value_weight) value_weight, MAX(frozen_at) latest_frozen "
            "FROM pool_system_ledger GROUP BY product, config_key, horizon "
            "ORDER BY product, config_key, horizon",
            (CANCELLED_NOTE, CANCELLED_NOTE)):
        (product, key, horizon, n, n_settled, n_timely, n_evaluable,
         n_unresolvable, n_cancelled, n_payout_incomplete, cost, payout, best,
         budget, strategy, value_weight, latest_frozen) = row
        if not any(b["key"] == key for b in benchmarks_for(product)) \
                and not retired_for(product, key) \
                and not any(c["key"] == key
                            for c in research_configs_for(product)) \
                and not any(c["key"] == key for c in (
                    *PH5_RETIRED_CONFIGS, *MATHMAX_RETIRED_CONFIGS,
                    *REDUCEDMAX_RETIRED_CONFIGS)):
            # Utanför produktens familj (t.ex. b1024 på ett 8-matchsspel):
            # varvet fryser den inte längre, så den ska inte heller stå kvar
            # i tabellen och se ut som en levande utmanare. Pensionerade
            # nycklar är ett eget, redan hanterat fall.
            continue
        bench = _bench(key, {"budget": budget, "strategy": strategy,
                             "value_weight": value_weight}, product)
        latest = latest_by_group.get((product, key, horizon), {})
        out.append({
            "product": product, "config_key": key, "horizon": horizon,
            "horizon_minutes": FREEZE_HORIZONS.get(horizon, (None, None))[0],
            # Parametrarna var förr inbakade i nyckelsträngen (`ev50-tuff-vw80`),
            # vilket läste som procent och veckonummer. De är egna fält nu.
            "budget": bench["budget"], "strategy": bench["strategy"],
            "value_weight": bench["value_weight"], "retired": bench["retired"],
            "hidden": bench["hidden"],
            "research": bench["research"],
            "promotion_eligible": bench["promotion_eligible"],
            "method": bench["method"],
            "latest_frozen": latest_frozen,
            # Gör gruppsummeringen öppningsbar utan att skicka dess tunga
            # rows_text. Själva raderna hämtas först via detail-endpointen.
            "latest_product": latest.get("latest_product", product),
            "latest_draw_number": latest.get("latest_draw_number"),
            "n_frozen": n,
            "n_settled": n_settled, "n_timely": n_timely,
            "n_evaluable": n_evaluable, "n_unresolvable": n_unresolvable,
            "n_cancelled": n_cancelled,
            "n_payout_incomplete": n_payout_incomplete,
            # cost_kr är ACKUMULERAT över utvärderbara omgångar. Insatsen per
            # omgång är budgeten — att visa summan under rubriken "Insats" fick
            # Topptipsets 50 kr × 22 omgångar att se ut som ett 1 100-kronorsspel.
            "cost_kr": round(cost or 0, 2), "payout_kr": round(payout or 0, 2),
            "cost_per_draw_kr": (round(cost / n_evaluable, 2)
                                 if n_evaluable and cost else bench["budget"]),
            "roi": (round((payout or 0) / cost - 1, 4)
                    if n_evaluable and cost else None),
            "best_correct": best,
            "primary": bench["primary"],
        })
    recent = []
    for r in store.conn.execute(
            "SELECT l.product, l.draw_number, l.horizon, l.config_key, "
            "l.frozen_at, l.timely, l.n_rows, l.cost_kr, l.correct_max, "
            "l.payout_kr, l.published_payout_kr, l.payout_complete, "
            "l.settlement_version, l.roi, l.settle_note, "
            "COALESCE(s.reg_close_time, d.reg_close_time), "
            "l.budget, l.strategy, l.value_weight "
            "FROM pool_system_ledger l LEFT JOIN pool_draw_settlement s "
            "ON s.product=l.product AND s.draw_number=l.draw_number "
            "LEFT JOIN draws d "
            "ON d.product=l.product AND d.draw_number=l.draw_number "
            "ORDER BY l.frozen_at DESC LIMIT 200"):
        bench = _bench(r[3], {"budget": r[16], "strategy": r[17],
                              "value_weight": r[18]}, r[0])
        recent.append({
            "product": r[0], "draw_number": r[1], "horizon": r[2],
            "horizon_minutes": FREEZE_HORIZONS.get(r[2], (None, None))[0],
            "config_key": r[3], "frozen_at": r[4], "timely": bool(r[5]),
            "n_rows": r[6], "cost_kr": r[7], "correct_max": r[8],
            "payout_kr": r[9], "published_payout_kr": r[10],
            "payout_complete": bool(r[11]) if r[11] is not None else None,
            "settlement_version": r[12], "roi": r[13], "settle_note": r[14],
            # Vilken omgång raden gäller går inte att läsa ur nyckeln — datumet
            # kommer ur omgångens spelstopp, inte ur frysningstiden. En öppen
            # omgång saknar ännu settlementrad och faller därför tillbaka på
            # draws — datumet ska synas redan när förslaget fryses.
            "close": r[15],
            "budget": bench["budget"], "strategy": bench["strategy"],
            "value_weight": bench["value_weight"], "retired": bench["retired"],
            "hidden": bench["hidden"],
            "research": bench["research"],
            "promotion_eligible": bench["promotion_eligible"],
            "method": bench["method"],
        })
    return {"benchmarks": [dict(b) for b in _active((*X5_CONFIGS, *BENCHMARKS_V4, *BENCHMARKS_V3, *BENCHMARKS))],
            "research_configs": [dict(c) for c in PH5_FORWARD_CONFIGS],
            "champion_key": CHAMPION_KEY,
            "retired_keys": list(RETIRED_KEYS),
            "horizons": {k: {"minutes": v[0], "tolerance_min": v[1]}
                         for k, v in FREEZE_HORIZONS.items()},
            "groups": out, "recent": recent,
            "champion_report": champion_report(store)}


# ── Summering per testkategori och liveläge utan att öppna kupongen ─────────

def _levels_for(product: str) -> list[int]:
    return [8] if product in EIGHT_MATCH_PRODUCTS else [13, 12, 11, 10]


def research_groups(tests: list[dict]) -> list[dict]:
    """Saldo och facit per produkt × exakt konfiguration × frystid.

    Etiketter är inte identiteter: äldre och aktuella nycklar kan heta samma
    sak. Separata grupper låter UI filtrera samma population i listan och
    summeringen utan att räkna om pengar. Arkivet finns kvar, aldrig blandat
    med aktuell version. Kronor kräver tidsriktig kupong och känd utdelning.
    """
    groups: dict[tuple, dict] = {}
    for test in tests:
        key = (test["product"], test["config_key"], test["horizon"])
        group = groups.setdefault(key, {
            "key": ":".join(key),
            "product": test["product"], "config_key": test["config_key"],
            "retired": test["retired"], "hidden": test.get("hidden", False),
            # `label` bara när armen har en egen etikett; PH5:s metoder
            # namnges av frontendens PH5_METHOD_LABEL via `method`.
            "label": test.get("label"),
            "method": test["method"], "horizon": test["horizon"],
            "horizon_minutes": test.get("horizon_minutes"),
            "levels": _levels_for(test["product"]),
            "n": 0, "n_active": 0, "n_open": 0, "n_facit": 0, "n_settled": 0,
            "cost_kr": 0.0, "payout_kr": 0.0, "hits": {},
        })
        group["n"] += 1
        if not test["retired"]:
            group["n_active"] += 1
        if test["correct_max"] is None:
            group["n_open"] += 1
            continue
        group["n_facit"] += 1
        level = int(test["correct_max"])
        if level in group["levels"]:
            group["hits"][level] = group["hits"].get(level, 0) + 1
        if test["timely"] and test["payout_complete"] is True:
            group["n_settled"] += 1
            group["cost_kr"] += float(test["cost_kr"] or 0)
            group["payout_kr"] += float(test["payout_kr"] or 0)
    out = []
    for group in groups.values():
        group["hits"] = {level: group["hits"].get(level, 0) for level in group["levels"]}
        group["cost_kr"] = round(group["cost_kr"], 2)
        group["payout_kr"] = round(group["payout_kr"], 2)
        group["balance_kr"] = round(group["payout_kr"] - group["cost_kr"], 2)
        group["roi"] = (round((group["payout_kr"] - group["cost_kr"]) / group["cost_kr"], 4)
                        if group["cost_kr"] else None)
        out.append(group)
    out.sort(key=lambda g: (g["product"], g["label"] or g["method"],
                           g["config_key"], -(g["horizon_minutes"] or 0)))
    return out


RESEARCH_FAMILY_CONFIGS: dict[str, tuple[dict, ...]] = {
    "ph5": (*PH5_FORWARD_CONFIGS, *PH5_RETIRED_CONFIGS),
    "mathmax": (*MATHMAX_FORWARD_CONFIGS, *MATHMAX_RETIRED_CONFIGS),
    "reducedmax": (*REDUCEDMAX_FORWARD_CONFIGS, *REDUCEDMAX_RETIRED_CONFIGS),
    "poolopt": POOLOPT_FORWARD_CONFIGS,
}

LIVE_OVERVIEW_KEYS = ("n_events", "n_decided", "all_decided", "best_secure",
                      "current_known", "current_best", "max_possible",
                      "out_of_contention", "alive_per_level",
                      "alive_min_per_level", "alive_max_per_level")


def research_live_overview(store: Storage, family: str, states_for) -> dict:
    """Liveläge för ALLA öppna testkuponger i en familj, utan att öppna dem.

    `states_for(draw_keys)` levererar `(states_by_draw, errors_by_draw)` —
    i drift `main._pool_live_states` (single-flight, 20 s), i test en attrapp.
    En omgång hämtas en gång oavsett hur många armar som är frysta på den.
    Samma `pool_played.live_status` som detaljkortet, utan radlistor och utan
    oddsbaserad chans: det här är läget, aldrig facit och aldrig utdelning.
    """
    from . import pool_played
    configs = RESEARCH_FAMILY_CONFIGS.get(family)
    if configs is None:
        raise ValueError(f"okänd researchfamilj: {family}")
    keys = tuple(config["key"] for config in configs)
    marks = ",".join("?" for _ in keys)
    open_rows = store.conn.execute(
        "SELECT product, draw_number, horizon, config_key FROM pool_system_ledger "
        f"WHERE config_key IN ({marks}) AND settled_at IS NULL "
        "ORDER BY product, draw_number, horizon, config_key", keys).fetchall()
    draw_keys = sorted({(row[0], int(row[1])) for row in open_rows})
    states_by_draw, errors_by_draw = states_for(draw_keys) if draw_keys else ({}, {})
    tests, errors = [], {}
    for product, draw_number, horizon, config_key in open_rows:
        key = (product, int(draw_number))
        label = f"{product}:{draw_number}"
        if key in errors_by_draw:
            errors[label] = str(errors_by_draw[key])
            continue
        states = states_by_draw.get(key)
        if states is None:
            errors[label] = "omgångens livestatus saknas"
            continue
        coupon = system_live_coupon(store, product, int(draw_number), horizon, config_key)
        if coupon is None or coupon["settled"]:
            continue
        live = pool_played.live_status(coupon, states, include_chance=False,
                                       include_row_details=False)
        tests.append({"product": product, "draw_number": int(draw_number),
                      "horizon": horizon, "config_key": config_key,
                      **{name: live.get(name) for name in LIVE_OVERVIEW_KEYS}})
    return {"family": family, "tests": tests, "errors": errors,
            "draws": [f"{product}:{draw}" for product, draw in draw_keys]}


# ── Förregistrerade researchgrindar — avläsning för `cli.py gater` ────────
# Trösklarna är AVSKRIFTER ur respektive förregistrering (källa i `doc`),
# inga nya. `pair` säger vad "parad omgång" betyder för familjen:
#   all_active — alla aktiva armar frysta tidsriktigt och rättade med komplett
#                utdelning på samma produkt × omgång × horisont (PH5: värderader
#                mot alla tre kontrollerna; maxtesterna: ev50 mot ev80).
#   champion   — armen och championen `dr1-b256-medel` på samma omgång och
#                horisont (pooloptimeraren mäts mot championen, inte inbördes).
# `unit` säger vad en OBEROENDE omgång räknas per: produkt (Stryk och Europa är
# två serier som aldrig delar underlag) eller familj (Topptipset Dagens/Stryk/
# Extra är ETT spel i all redovisning, `svenskaspel.family_of`).
LAST_GENERATION = {"ph5": PH5_FORWARD_CONFIGS, "mathmax": MATHMAX_FORWARD_CONFIGS,
                   "reducedmax": REDUCEDMAX_FORWARD_CONFIGS}
X5_CLOSED_NOTE = "avslutad 2026-12-22, ersatt av modell x5 och måndagsrundan"
RESEARCH_GATES: dict[str, dict] = {
    # Alla tre avslutade 2026-12-22 när x5 ersatte generation 4.
    "ph5": {"doc": "docs/ph5-forward-2026-08-15.md", "min_paired_draws": 40,
            "closed": True, "closed_note": X5_CLOSED_NOTE,
            "pair": "all_active", "unit": "product"},
    "mathmax": {"doc": "docs/maxtester-2026-08-29.md", "min_paired_draws": 40,
                "closed": True, "closed_note": X5_CLOSED_NOTE,
                "preliminary_from": 10, "pair": "all_active", "unit": "product"},
    "reducedmax": {"doc": "docs/maxtester-2026-08-29.md", "min_paired_draws": 40,
                   "closed": True, "closed_note": X5_CLOSED_NOTE,
                   "preliminary_from": 10, "pair": "all_active", "unit": "product"},
    # Pensionerad 2026-10-18 (beslut koordinatorn-2026-10-18-stada-
    # poolvarianter) före avslutsgränsen 120; ingen sista avläsning görs.
    "poolopt": {"doc": "docs/poolopt-v1-forward-2026-09-02.md", "min_paired_draws": 40,
                "closed": True,
                "closed_note": "pensionerad 2026-10-18 före sista avläsningen",
                "pair": "champion", "unit": "family", "per_arm": True,
                "end_after_forward_draws": 120,
                # Samans beslut 5aA 2026-09-24: EXAKT två avläsningar, vid 40
                # par och sist vid avslutsgränsen. Däremellan bara räknare.
                "readings": ({"paired": 40, "date": "2026-09-24",
                              "result": "ej passerad",
                              "doc": "docs/poolopt-v1-avlasning-2026-09-24.md"},)},
    "max40": {"doc": "docs/max40-forward-2026-08-26.md", "closed": True,
              "pair": "all_active", "unit": "product"},
}


def research_version(keys) -> Optional[str]:
    """`ph5-v4-dr1-b5000-medel` → `ph5-v4`. Versionen bärs av nyckeln, aldrig
    av en etikett — etiketter kan heta samma sak över versioner."""
    import re
    for key in keys:
        m = re.match(r"^([a-z0-9]+-v\d+)", key)
        if m:
            return m.group(1)
    return None


def _unit_of(product: str, unit: str) -> str:
    if unit == "family":
        from .svenskaspel import family_of
        return family_of(product)
    return product


def research_gate(store: Storage, family: str) -> dict:
    """Familjens förregistrerade grind, AVLÄST i oberoende omgångar.

    Fyra metoder × två frystider på samma omgång är åtta kuponger men EN
    omgång; grinden räknar omgångar. "Parad" följer familjens egen definition
    (`RESEARCH_GATES[family]["pair"]`), och varje rättad omgång som inte är
    parad redovisas med sin orsak, så att `samlar 3/40` går att skilja från
    "3 av 9 frysta omgångar dög". Inget beslut fattas här: `underlag klart`
    betyder att den förregistrerade parade rapporten får köras, inget mer.
    """
    gate = RESEARCH_GATES[family]
    configs = (MAX40_RETIRED_CONFIGS if family == "max40"
               else RESEARCH_FAMILY_CONFIGS[family])
    # En avslutad serie läses av på sin SISTA generation; äldre armar delar
    # aldrig omgång med den och skulle göra varje par ofullständigt.
    active = ([c for c in configs if not _bench(c["key"])["retired"]]
              or list(LAST_GENERATION.get(family, configs)))
    keys = tuple(c["key"] for c in active)
    labels = {c["key"]: c.get("label") or c.get("method") or c["key"] for c in active}
    per_arm = bool(gate.get("per_arm"))
    pair_champion = gate["pair"] == "champion"
    query_keys = (*keys, CHAMPION_KEY) if pair_champion else keys
    marks = ",".join("?" for _ in query_keys)
    cells: dict[tuple, dict[tuple, dict[str, dict]]] = {}
    champion: dict[tuple, dict] = {}
    for product, draw, horizon, key, timely, correct_max, payout_complete in store.conn.execute(
            "SELECT product, draw_number, horizon, config_key, timely, correct_max, "
            f"payout_complete FROM pool_system_ledger WHERE config_key IN ({marks})",
            query_keys):
        if horizon not in FREEZE_HORIZONS:
            continue
        row = {"timely": bool(timely), "open": correct_max is None,
               "complete": bool(payout_complete) if payout_complete is not None else False}
        if pair_champion and key == CHAMPION_KEY:
            champion[(product, int(draw), horizon)] = row
            continue
        cell = cells.setdefault((_unit_of(product, gate["unit"]), horizon,
                                 key if per_arm else None), {})
        cell.setdefault((product, int(draw)), {})[key] = row

    required = gate.get("min_paired_draws")
    out = []
    for (unit, horizon, arm), draws in sorted(
            cells.items(),
            key=lambda kv: (kv[0][0], -FREEZE_HORIZONS[kv[0][1]][0], kv[0][2] or "")):
        missing_label = "saknad champion" if pair_champion else "saknad arm"
        dropout = {missing_label: 0, "sen frysning": 0, "utdelning ej komplett": 0}
        open_draws = settled = paired = 0
        for (product, draw), rows in draws.items():
            if pair_champion:
                partner = champion.get((product, draw, horizon))
                members = [rows[arm]] + ([partner] if partner else [])
                missing = partner is None
            else:
                members = [rows[k] for k in keys if k in rows]
                missing = len(members) < len(keys)
            if any(m["open"] for m in members):
                open_draws += 1
                continue
            settled += 1
            if missing:
                dropout[missing_label] += 1
            elif not all(m["timely"] for m in members):
                dropout["sen frysning"] += 1
            elif not all(m["complete"] for m in members):
                dropout["utdelning ej komplett"] += 1
            else:
                paired += 1
        note = ""
        done = [r for r in gate.get("readings") or () if paired >= r["paired"]]
        if gate.get("closed"):
            status = "avslutad"
            note = " · ".join(
                ([gate["closed_note"]] if gate.get("closed_note") else [])
                + [f"avläst vid {r['paired']} par {r['date']}: {r['result']}"
                   for r in done])
        elif done:
            # Avläst enligt plan. `underlag klart` vore en inbjudan att titta
            # igen; nästa och sista avläsning sker vid avslutsgränsen.
            last = done[-1]
            end_after = gate.get("end_after_forward_draws")
            status = ("avslutsgräns nådd" if end_after and len(draws) >= end_after
                      else "samlar")
            note = (f"avläst vid {last['paired']} par {last['date']}: {last['result']}"
                    + (f" · sista avläsning vid {end_after} framåtomgångar"
                       if end_after else ""))
        elif required is not None and paired >= required:
            status = "underlag klart"
        else:
            status = "samlar"
            end_after = gate.get("end_after_forward_draws")
            if end_after and len(draws) >= end_after:
                status = "avslutsgräns nådd"
            prelim = gate.get("preliminary_from")
            if prelim and paired >= prelim:
                note = f"preliminärt från {prelim} par"
        out.append({"unit": unit, "horizon": horizon,
                    "horizon_minutes": FREEZE_HORIZONS[horizon][0],
                    "arm": arm, "arm_label": labels.get(arm) if arm else None,
                    "forward_draws": len(draws), "open_draws": open_draws,
                    "settled_draws": settled, "paired_draws": paired,
                    "dropout": dropout, "status": status, "note": note})
    return {"family": family, "version": research_version(keys), "doc": gate["doc"],
            "required": required, "closed": bool(gate.get("closed")),
            "pair": gate["pair"], "unit": gate["unit"],
            "end_after_forward_draws": gate.get("end_after_forward_draws"),
            "preliminary_from": gate.get("preliminary_from"),
            "readings": list(gate.get("readings") or ()),
            "active_keys": list(keys), "cells": out}
