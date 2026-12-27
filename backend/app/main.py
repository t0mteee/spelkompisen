"""FastAPI-backend.

Endpoints
---------
GET /api/health
GET /api/draw?product=stryktipset            -> aktuell omgång (rå data)
GET /api/analysis?product=stryktipset        -> analyserad omgång (spik/värde/rörelse)
GET /api/spikar?product=stryktipset          -> matcher sorterade efter spik-score
POST /api/snapshot?product=stryktipset       -> hämta + spara snapshot, returnerar antal rader
GET /api/history?draw=...&event=...&sign=1   -> oddshistorik för ett utfall
"""
from __future__ import annotations

import datetime as dt
import logging
import math
import statistics
import subprocess
import threading
import time as _time
from dataclasses import asdict
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware

from . import config  # noqa: F401 — laddar .env (ODDS_API_KEY) vid import
from . import steam as steam_mod
from .analysis import analyze_draw, analysis_to_dict
from .builder import (_prize_pools, build_math_system, build_ev_math_system, build_reduced_system,
                      build_guarantee_system, build_svs_rsystem,
                      build_complementary_ev_systems,
                      build_topptips_row_shape_system,
                      build_color_system, SVS_R12,
                      kappa_for, system_to_dict,
                      topptips_row_shape_kappa)
from .collector import collector
from .pool_mc import materialize_system_rows, simulate_pool_portfolio
from .pinnacle import Pinnacle
from .storage import Storage
from .adminauth import require_admin
from .svenskaspel import SvenskaSpel, draw_to_dict, GAME_GROUPS, PRODUCTS

app = FastAPI(title="Spelkompisen", version="0.1.0")


# WAL-hållaren (spel-ai-kompisen, 2026-10-01): en sandboxad läsare med mode=ro
# kan inte skapa `-wal`/`-shm`, så agentens tjänster kan bara läsa databasen
# när någon annan process har den öppen (docs/spelai-facit.md, WAL-fyndet).
# Backend är långlivad under launchd och håller därför EN anslutning öppen
# utan transaktion — den läser aldrig efter starten och blockerar inga
# checkpoints. Misslyckas den påverkar det bara agentens läsningar.
_wal_keeper = None


@app.on_event("startup")
def _hall_wal_oppen() -> None:
    global _wal_keeper
    try:
        from .storage import DEFAULT_DB
        import sqlite3 as _sqlite3
        _wal_keeper = _sqlite3.connect(DEFAULT_DB, check_same_thread=False)
        _wal_keeper.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchall()
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).warning("WAL-hållaren startade inte: %s", exc)
logger = logging.getLogger(__name__)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5175", "http://127.0.0.1:5175"],
    allow_methods=["*"],
    allow_headers=["*"],
)


PRODUCTS_PUBLIC = ["topptipset", "stryktipset", "europatipset"]


# Scanhintet ägs av Storage sedan 2026-08-09 — insamlingsvarvet behöver exakt
# samma hint som API:t, och två kopior gled isär i fem dygn utan att någon
# märkte det. Se `Storage.seed_hint`.
def _seed_hint(product: str) -> int | None:
    store = Storage()
    try:
        return store.seed_hint(product)
    finally:
        store.close()


def _store_seed(product: str, draws) -> None:
    store = Storage()
    try:
        store.store_seed(product, draws)
    finally:
        store.close()


# `/draw/1/jackpots` är EN global payload. `/api/payouts` hämtade den TVÅ
# gånger per anrop (jackpot + garantier) och startsidan frågar för tre
# produkter — sex identiska uppströmshämtningar på kritiska vägen, uppmätt
# 2 293 ms för det långsammaste payouts-anropet 2026-08-10.
#
# Cachen ligger HÄR och inte i klienten med flit: insamlingsvarvet skriver
# jackpotten till PIT-serien med observationstid, och ett cachat värde får
# aldrig bokföras som en ny observation. Varvet anropar `get_jackpot()` utan
# `data` och hämtar därmed färskt, precis som förut.
_JACKPOTS_TTL_S = 120.0
_jackpots_cache: dict = {}
_jackpots_lock = threading.Lock()

# Historikpanelen gör avsiktligt två läsningar: en snabb liverättning utan den
# dyra sannolikhetsmotorn, därefter samma observation med chansberäkning. Före
# den här cachen hämtade båda anropen SvS + samtliga liveböcker på nytt. Det
# både dubblerade källtrycket och kunde blanda två olika ögonblick i samma
# kort. Cachen gäller bara den berikade LIVEBILDEN; kupongraderna och själva
# chansen räknas om per anrop. Insamlingsjobb och PIT-ledgers går aldrig hit.
_POOL_LIVE_TTL_S = 20.0
_pool_live_cache: dict[tuple, tuple[float, dict, dict]] = {}
# Slutomsättningen ur samma livepayload (`currentNetSale`), per omgång. Snapshot-
# serien slutar vid sista basvarvet före stopp, men försäljningen fortsätter till
# spelstopp — potten ska räknas på det som faktiskt omsattes.
_pool_live_sale: dict[tuple[str, int], float] = {}
# Radpriset ur samma payload: livesidans prognos för omgångar utan egen kupong.
_pool_live_row_price: dict[tuple[str, int], float] = {}
_pool_live_lock = threading.Lock()


def _jackpots_for_ui(ss: SvenskaSpel) -> dict | None:
    now = _time.monotonic()
    hit = _jackpots_cache.get("hit")
    if hit and now - hit[0] < _JACKPOTS_TTL_S:
        return hit[1]
    # Payouts för tre produkter startar parallellt. Utan single-flight såg
    # alla tre en kall cache och gjorde var sitt identiskt uppströmsanrop.
    # Recheck inne i låset gör att exakt den första hämtar; övriga återbrukar.
    with _jackpots_lock:
        now = _time.monotonic()
        hit = _jackpots_cache.get("hit")
        if hit and now - hit[0] < _JACKPOTS_TTL_S:
            return hit[1]
        data = ss.jackpots_payload()
        _jackpots_cache["hit"] = (_time.monotonic(), data)
        return data


def _pool_live_states(store: Storage,
                      keys: list[tuple[str, int]], *,
                      include_odds: bool = True) -> tuple[dict, dict]:
    """Hämta en gemensam, kortlivad livebild för öppna poolomgångar.

    Låset ger single-flight: om snabb- och fullsvaret råkar starta samtidigt
    gör bara det första källanropen. Samma nyckel betyder samma unika
    produkt/omgångar, oberoende av kupongernas ordning.
    """

    draw_keys = tuple(sorted(keys))
    if not draw_keys:
        return {}, {}
    # En snabb liverättning av stora forskningssystem behöver inga odds.
    # Separera cacheidentiteten så att ett sådant svar aldrig kan förväxlas
    # med Historikens fulla kupongbild, där oddsbaserad chans ska finnas.
    cache_key = (bool(include_odds), *draw_keys)
    now = _time.monotonic()
    hit = _pool_live_cache.get(cache_key)
    if hit and now - hit[0] < _POOL_LIVE_TTL_S:
        return hit[1], hit[2]

    with _pool_live_lock:
        now = _time.monotonic()
        hit = _pool_live_cache.get(cache_key)
        if hit and now - hit[0] < _POOL_LIVE_TTL_S:
            return hit[1], hit[2]

        from . import pool_played
        states_by_draw: dict[tuple[str, int], list[dict]] = {}
        errors_by_draw: dict[tuple[str, int], Exception] = {}
        with SvenskaSpel() as ss:
            for key in draw_keys:
                try:
                    raw = ss.get_draw_raw(*key)
                    states_by_draw[key] = [
                        pool_played.event_state(e)
                        for e in (raw.get("drawEvents") or [])]
                    sale = _svs_float(raw.get("currentNetSale"))
                    if sale:
                        _pool_live_sale[key] = sale
                    price = _svs_float(raw.get("rowPrice"))
                    if price:
                        _pool_live_row_price[key] = price
                except Exception as source_exc:  # noqa: BLE001
                    errors_by_draw[key] = source_exc

        all_states = [state for states in states_by_draw.values()
                      for state in states]
        if all_states:
            try:
                pool_played.attach_regulation_time(all_states)
                if include_odds:
                    pool_played.attach_live_odds(store, all_states)
            except Exception as source_exc:  # noqa: BLE001
                for key in states_by_draw:
                    errors_by_draw[key] = source_exc

        # Behåll både snabb status utan odds och Historikens fulla livebild.
        # Gamla omgångsuppsättningar lever bara TTL-tiden och rensas här så
        # cachen ändå förblir strikt begränsad.
        cutoff = _time.monotonic() - _POOL_LIVE_TTL_S
        for old_key, old_hit in list(_pool_live_cache.items()):
            if old_hit[0] < cutoff:
                _pool_live_cache.pop(old_key, None)
        if len(_pool_live_cache) >= 4:
            oldest = min(_pool_live_cache,
                         key=lambda item: _pool_live_cache[item][0])
            _pool_live_cache.pop(oldest, None)
        _pool_live_cache[cache_key] = (
            _time.monotonic(), states_by_draw, errors_by_draw)
        return states_by_draw, errors_by_draw


def _get_draw(product: str, draw_number: int | None = None):
    with SvenskaSpel() as ss:
        if draw_number:
            draw = ss.get_draw(draw_number, product)
        else:
            draw = ss.get_current_draw(product, start_hint=_seed_hint(product))
    if draw is None:
        raise HTTPException(404, f"Ingen öppen omgång för {product}")
    _store_seed(product, [draw])
    return draw


def _analyze(product: str, draw_number: int | None = None,
             now: dt.datetime | None = None):
    """Analysera vald omgång och väv in cachade sharp-odds + rörelse.

    Cachade Pinnacle-priser passerar pool-sharp-freshness-v1 först: ett pris
    som är för gammalt eller vars länk observerats tappad efter priset
    används inte, och matchen bär i stället `sharp_stale` med orsaken. En
    stängd omgång bedöms vid spelstoppet (`as_of`), en öppen vid `now`."""
    from . import pool_sharp_freshness as freshness
    draw = _get_draw(product, draw_number)
    at = freshness.as_of(draw.reg_close_time,
                         now or dt.datetime.now(dt.timezone.utc))
    store = Storage()
    try:
        sharp, stale = freshness.fresh_sharp(store, product, draw.draw_number, at)
        # oddsrörelse (sharp först) + streck-rörelse + devigat steam-skift,
        # sammanvävt i en dict — samma helper som ntfy-notiserna använder.
        # Inaktuella matcher får SvS-serien i stället för en stannad sharp.
        merged = steam_mod.movement_with_steam(
            store, product, draw.draw_number, stale=stale)
        from .pool_reserve import build_totals, read_for_draw
        reserves = read_for_draw(store, product, draw.draw_number)
        # pool-draw-risk-v2: samma as-of som bygget (PH3 läser vid frysningen).
        reserve_totals = build_totals(store, product, draw.draw_number, at)
        from . import pool_reference
        references = pool_reference.read_for_draw(store, draw, at)
        references_ou = pool_reference.read_ou_for_draw(store, draw, at)
    finally:
        store.close()
    analysis = analyze_draw(draw, sharp, merged)
    from .builder import apply_reserve_totals
    apply_reserve_totals(analysis, reserve_totals)
    for match in analysis.matches:
        if match.total_source != "pinnacle" and match.event_number in reserves:
            match.reserve_total = {
                **reserves[match.event_number],
                "used_by_builder": match.total_source == "svenskaspel_kambi"}
        match.reference_1x2 = references.get(match.event_number)
        match.reference_ou = references_ou.get(match.event_number)
        if match.event_number in stale:
            match.sharp_stale = {
                **stale[match.event_number],
                "text": freshness.explain(stale[match.event_number], at),
                "version": freshness.VERSION}
    return analysis



def _read_store() -> Storage:
    """Läsande anslutning för GET-endpoints (nattpasset 2026-11-30, WP-B).

    `mode=ro`: en GET kan aldrig skriva, hålla skrivlås eller köra schema/
    migreringar. Finns databasen inte än (ny klon, tom testdatabas) skapas den
    först av en vanlig Storage, så att läsningen har ett schema att läsa.
    """
    from . import storage as storage_mod
    path = Path(storage_mod.DEFAULT_DB)
    if not path.exists():
        Storage(path).close()
    return Storage(path, read_only=True)

@app.get("/api/health")
def health():
    # HTTP-processen kan vara frisk samtidigt som en hel poolprodukt slutat
    # samlas. Returnera därför även den rent lokala änd-till-änd-kontrollen.
    from . import oddset_health, oddset_v22, pool_health
    store = _read_store()
    try:
        # Driftvaktens fel/varningar (app/vakt.py) blir pool-issues med
        # product "server"; dess info-noteringar ligger under `vakt`.
        pools = pool_health.report(
            store, backup_status_path=pool_health.BACKUP_STATUS_PATH,
            vakt_status_path=pool_health.VAKT_STATUS_PATH)
        vakt = pools.pop("vakt", None)
        v22 = oddset_v22.health(store)
        # Tystnad i Oddset-varvet, liveradarn eller pooltick-jobbet: samma
        # änd-till-änd-princip som poolhälsan, helt lokalt utan anrop.
        oddset = oddset_health.report(store)
        # En avslutad V2.2-kohort ("ended") samlar inte och larmar inte.
        healthy = (pools["status"] == "ok" and v22["status"] in ("ok", "ended")
                   and oddset["status"] == "ok")
        return {"status": "ok" if healthy else "degraded",
                "pools": pools, "v22": v22, "oddset": oddset, "vakt": vakt}
    finally:
        store.close()


# Omgångslistningen live-scannar SvS-API:t (topptipsgruppen = nummerscanning
# × 3 slugs ≈ 40-55 requests). v3-dashboarden pollar var 2:e min — utan cache
# blev det 1 500+ upstream-requests/timme från en öppen flik, mer än hela
# launchd-insamlingen.
#
# TTL:n höjdes 300 → 1800 s 2026-08-10. Skälet är inte artighet utan att
# INSAMLINGSVARVET numera fyller cachen (`Storage.draws_cache_put` i
# `cmd_snapshot`): basvarvet går var 30:e minut, så en femminuters-TTL gick
# ut mellan varven och lämnade appstarten att betala scanningen själv —
# uppmätt 1 616 ms för topptipset, mitt bland ~15 samtidiga startanrop.
# Listan tål det: nya omgångar publiceras dagar i förväg och stopptider är
# fasta, så en halvtimmes eftersläpning syns inte. Går den ändå ut hämtar
# API:t själv, per slug och bara den som saknas.
DRAWS_CACHE_TTL_S = 1800


def _draws_cached(product: str):
    import json as _json
    store = Storage()
    try:
        raw = store.meta_get(f"draws_cache:{product}")
        if not raw:
            return None
        obj = _json.loads(raw)
        at = dt.datetime.fromisoformat(obj["at"])
        age = (dt.datetime.now(dt.timezone.utc) - at).total_seconds()
        return obj["payload"] if 0 <= age < DRAWS_CACHE_TTL_S else None
    except Exception:  # noqa: BLE001 — trasig cache = hämta live
        return None
    finally:
        store.close()


def _draws_cache_put(product: str, payload: dict) -> None:
    import json as _json
    store = Storage()
    try:
        store.meta_set(f"draws_cache:{product}", _json.dumps(
            {"at": dt.datetime.now(dt.timezone.utc).isoformat(),
             "payload": payload}))
    except Exception:  # noqa: BLE001 — cachefel får inte fälla svaret
        pass
    finally:
        store.close()


@app.get("/api/draws")
def draws(product: str = "stryktipset"):
    """Lista tillgängliga omgångar för spelet/gruppen (för omgångsväljaren).
    Topptipset-gruppen aggregerar flera produkter; varje omgång bär sin egen
    'product' (slug) så efterföljande anrop använder rätt produkt.
    Svaret cachas i DRAWS_CACHE_TTL_S sekunder — se kommentaren ovan."""
    if product == "bomben":
        # Bomben har en egen hämtväg (ingen nummerscanning) och behåller
        # därför gruppcachen. Poolprodukterna cachas per slug längre ned.
        cached = _draws_cached(product)
        if cached is not None:
            return cached
        with SvenskaSpel() as ss:
            raw = ss.bomben_draws()
        ds = [{"product": "bomben", "draw_number": d["drawNumber"],
               "state": d.get("drawState"), "reg_close_time": d.get("regCloseTime")}
              for d in raw]
        ds.sort(key=lambda d: d.get("reg_close_time") or "")
        payload = {"product": "bomben", "draws": ds,
                   "open": [d for d in ds if d["state"] == "Open"]}
        _draws_cache_put(product, payload)
        return payload
    slugs = GAME_GROUPS.get(product, [product])
    all_draws = []
    store = Storage()
    try:
        # Insamlingsvarvet listar samma slugs i sitt basvarv och lägger
        # resultatet i slug-cachen. Scanningen görs bara för de slugs varvet
        # inte hunnit fylla — se `Storage.draws_cache_get`.
        missing = [s for s in slugs
                   if store.draws_cache_get(s, DRAWS_CACHE_TTL_S) is None]
        if missing:
            with SvenskaSpel() as ss:
                for slug in missing:
                    rows = ss.list_draws(slug, start_hint=store.seed_hint(slug))
                    store.store_seed(slug, rows)
                    store.draws_cache_put(slug, rows)
        for slug in slugs:
            all_draws.extend(store.draws_cache_get(slug, DRAWS_CACHE_TTL_S) or [])
    finally:
        store.close()
    all_draws.sort(key=lambda d: d.get("reg_close_time") or "")
    opens = [d for d in all_draws if d["state"] == "Open"]
    # Ingen gruppcache här: slug-cachen ÄR sanningen, och en gruppkopia hade
    # kunnat skugga en färskare slug-listning från varvet.
    return {"product": product, "draws": all_draws, "open": opens}


@app.get("/api/draw")
def draw(product: str = "stryktipset", draw: int | None = None):
    return draw_to_dict(_get_draw(product, draw))


def _bomben_pinnacle_index():
    """Pinnacles index för Bomben, eller None (folk-only).

    Avstängd Pinnacle (pinnacle.ENABLED, spärrar Sverige sedan 2026-11-05)
    frågas inte alls — förut gav varje sidvisning ett 403-anrop.
    """
    from . import pinnacle as pinnacle_mod, bomben as bomben_mod
    if pinnacle_mod.enabled():
        try:
            with Pinnacle() as p:
                return p.soccer_index(include_without_odds=True)
        except Exception:  # noqa: BLE001 — fall tillbaka till lokalt marknadsindex
            pass
    try:
        with Storage(read_only=True) as store:
            idx = bomben_mod.market_index_from_store(store)
            return idx or None
    except Exception:  # noqa: BLE001
        return None


@app.get("/api/bomben")
def bomben(draw: int | None = None):
    """Bomben-analys: exakt-resultat-modell (Pinnacle-xg → Poisson) vs folkets
    resultatfördelning. Separat speltyp — inga 1X2-odds från Svenska Spel."""
    from . import bomben as bomben_mod
    with SvenskaSpel() as ss:
        draws = ss.bomben_draws()
    if not draws:
        raise HTTPException(404, "Inga Bomben-omgångar")
    d = next((x for x in draws if x["drawNumber"] == draw), None) if draw \
        else next((x for x in draws if x.get("drawState") == "Open"), draws[0])
    if not d:
        raise HTTPException(404, f"Bomben-omgång {draw} hittades inte")
    idx = _bomben_pinnacle_index()
    res = bomben_mod.analyze_bomben(d, idx)
    jp = 0.0
    with SvenskaSpel() as ss:
        try:
            jp = ss.get_jackpot("bomben", d["drawNumber"]) or 0.0
        except Exception:  # noqa: BLE001
            jp = 0.0
    res["jackpot"] = jp
    res["sharp_available"] = idx is not None
    return res


@app.get("/api/bomben/system")
def bomben_system(draw: int, budget: float = 50.0, row_price: float = 1.0):
    """Radbyggare för Bomben: rangordnar konkreta resultat-rader efter EV."""
    from . import bomben as bomben_mod
    with SvenskaSpel() as ss:
        draws = ss.bomben_draws()
    d = next((x for x in draws if x["drawNumber"] == draw), None)
    if not d:
        raise HTTPException(404, f"Bomben-omgång {draw} hittades inte")
    idx = _bomben_pinnacle_index()
    res = bomben_mod.analyze_bomben(d, idx)
    sysm = bomben_mod.build_bomben_system(res, budget=budget, row_price=row_price)
    sysm["draw_number"] = draw
    return sysm


# Svenska Spels officiella vinstplaner: återbetalningsandel + andel per nivå.
# (Validerat mot faktiska utfall.) Topptipset: bara 8 rätt delar potten.
# Vinstplaner OMMÄTTA 2026-07-24 mot settlementlagret (PH1): median av
# faktisk utbetalning per nivå ÷ (omsättning × ratio), 150 omgångar/produkt.
# Stryktipset bekräftade den gamla planen exakt, men Europatipset visade sig
# ha en EGEN plan — 12 rätt får 0,22 (inte 0,15) och 13 rätt 0,39. Den gamla
# koden kopierade Stryktipsets plan och underskattade Europatipsets
# 12-rättspott med ~47 %. Splitsen summerar medvetet till < 1 (Stryk 0,92,
# Europa 0,98); resten går till jackpot-/rullpottsfonder och betalas alltså
# inte ut i den aktuella omgången — se _payout_ratio nedan.
PRIZE_PLANS = {
    "stryktipset":     {"ratio": 0.65, "splits": {13: 0.40, 12: 0.15, 11: 0.12, 10: 0.25}},
    "europatipset":    {"ratio": 0.65, "splits": {13: 0.39, 12: 0.22, 11: 0.12, 10: 0.25}},
    "topptipset":      {"ratio": 0.70, "splits": {8: 1.00}},
    "topptipsetstryk": {"ratio": 0.70, "splits": {8: 1.00}},
    "topptipsetextra": {"ratio": 0.70, "splits": {8: 1.00}},
}


def _payout_ratio(plan: dict) -> float:
    """Andel av omsättningen som FAKTISKT betalas ut i omgången.

    `ratio` ensamt (0,65/0,70) är den gamla rubriksiffran, men eftersom
    splitsen inte summerar till 1 betalas bara ratio × Σsplits ut: Stryk
    59,8 %, Europa 63,7 %, Topptipset 70,0 % — verifierat mot 120 avgjorda
    omgångar per produkt. Break-even kräver därmed att radvalet slår fältet
    med 1/andel − 1 (Stryk +67 %, inte +54 %).
    """
    return plan["ratio"] * sum(plan["splits"].values())


def _spelvarde(plan: dict, turnover: float | None, jackpot: float | None) -> float:
    """Andel av omsättningen som betalas ut i den här omgången, med jackpot.

    Jackpotbeloppet är hela toppotten: bara det som överstiger den ordinarie
    potten är extra (builder._prize_pools, uppmätt på 36 omgångar)."""
    if not turnover:
        return _payout_ratio(plan)
    return sum(_prize_pools(turnover, plan, jackpot or 0.0).values()) / turnover


# Grind för en jackpotjusterad omsättningsprognos (förregistrerad 2026-09-02):
# först vid så här många settlade omgångar per produkt med observerad
# `jackpot_close` får en jackpotdimension i `_projected_turnover` prövas —
# och då som rullande backtest mot den jackpotblinda medianen, aldrig som
# fri kurvanpassning. Uppmätt 2026-09-02 på 6/11 omgångar: Stryk +12 %,
# Europa −11 % vid jackpot — ingen riktning, för få omgångar.
JACKPOT_MODEL_MIN_N = 30


# Omsättningsprognosens METODVERSION. Den ingår i cachenyckeln
# (`finalturn_<produkt>:<version>:wd<N>`) så att ett värde som räknats med en
# äldre metod aldrig lever kvar i meta efter en metodändring.
#   tp1 (2026-07-28 → 2026-09-24): veckodag mot blandad, ÖVRE median.
#   tp2 (2026-09-24): SANN median (medel av de två mittvärdena), dagtypsläget
#       som tredje kandidat i samma backtest, spelstoppets veckodag i svensk
#       tid. Ändrar PH3-frysningarnas värderingsomsättning och därmed radvalet
#       för EV-/färgsystem från och med driftsättningen.
#   tp3 (2026-12-26): TAKTEN sista dygnet. Dagens omsättning × medianen av
#       slutomsättning ÷ omsättning lika långt före stopp i jämförbara omgångar.
#       tp2 såg inte dagens omsättning och låg 27 % för lågt på jackpot-
#       omgångarna. Rullande backtest (medianfel tp2 → takt): 20 min före
#       Stryk 19 → 1 %, Europa 18 → 3 %, Topptipset 25 → 6 %; 3 h före
#       19 → 4, 18 → 7, 53 → 18 %; 24 h före 19 → 9, 17 → 13, 67 → 40 %.
#       Längre bort än ett dygn är takten inte bättre, så där gäller tp2:s
#       median. Takten är fortfarande jackpotblind (se grinden ovan): den läser
#       bara försäljningen. Ändrar värderingsomsättningen i frysningarna från
#       och med driftsättningen, precis som tp2 gjorde.
TURNOVER_PROJECTION_VERSION = "tp3"
# Kandidatlägen i PRIORORDNING: mest specifik först. Ett senare läge väljer
# bort ett tidigare bara på ett UPPMÄTT lägre backtestfel.
TURNOVER_MODES = ("weekday", "dagtyp", "blandad")
_TURNOVER_SAME_N = 8        # veckodag/dagtyp: senaste 8 jämförbara omgångar
_TURNOVER_MIX_N = 6         # blandad: senaste 6 oavsett dag
_TURNOVER_ROWS = 60         # settlementrader (nyast först) som prognosen ser
_TURNOVER_BACKTEST_N = 20   # rullande backtestmål
_TURNOVER_BACKTEST_HIST = 10  # minst så många äldre rader bakom varje mål
_TURNOVER_CACHE_S = 6 * 3600
_PACE_MAX_MIN = 24 * 60     # längre före stopp säger takten inget mer än medianen
_PACE_N = 8                 # så många jämförbara omgångar bär medianen
_PACE_MIN_N = 4
_PACE_SCAN = 24             # avgjorda omgångar med avläsning som prövas
_PACE_CLOSE_H = 2.0         # "samma stopptid" = inom två timmar på dygnet


def _finalturn_key(product: str, weekday: int | None) -> str:
    return (f"finalturn_{product}:{TURNOVER_PROJECTION_VERSION}:"
            + (f"wd{weekday}" if weekday is not None else "any"))


def _parse_close(close_iso: str | None) -> dt.datetime | None:
    if not close_iso:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(close_iso).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed


def _close_weekday(close_iso: str | None) -> int | None:
    """Spelstoppets veckodag i SVENSK tid (mån=0).

    Settlementlagret bär lokal offset (`+02:00`), men PH3-ledgern skickar
    UTC (`close.isoformat()`). En Topptipsetomgång med stopp 00:29 lokal tid
    fick annars fredag i ledgern och lördag i /api/system — samma omgång,
    två prognoser. Z betyder UTC och konverteras (regel 8)."""
    parsed = _parse_close(close_iso)
    if parsed is None:
        return None
    from zoneinfo import ZoneInfo
    return parsed.astimezone(ZoneInfo("Europe/Stockholm")).weekday()


def _day_type(weekday: int | None) -> str | None:
    """Dagtyp: vardag mån–fre, helg lör–sön."""
    if weekday is None:
        return None
    return "helg" if weekday >= 5 else "vardag"


def _true_median(xs):
    """SANN median — medel av de två mittvärdena vid jämnt antal. tp1 tog
    `sorted(xs)[len(xs) // 2]`, alltså det ÖVRE mittvärdet."""
    return statistics.median(xs) if xs else None


def _turnover_candidates(hist: list[tuple[str, float]],
                         weekday: int | None) -> dict[str, list[float]]:
    """Kandidatlägenas underlag ur `hist` (nyast först, bara omgångar som
    var avgjorda före målet)."""
    daytype = _day_type(weekday)
    same_wd: list[float] = []
    same_dt: list[float] = []
    for close_at, sale in hist:
        if len(same_wd) >= _TURNOVER_SAME_N and len(same_dt) >= _TURNOVER_SAME_N:
            break
        wd = _close_weekday(close_at)
        if wd is None:
            continue
        if weekday is not None and wd == weekday and len(same_wd) < _TURNOVER_SAME_N:
            same_wd.append(sale)
        if daytype is not None and _day_type(wd) == daytype \
                and len(same_dt) < _TURNOVER_SAME_N:
            same_dt.append(sale)
    return {"weekday": same_wd, "dagtyp": same_dt,
            "blandad": [sale for _, sale in hist[:_TURNOVER_MIX_N]]}


def _turnover_projection(rows: list[tuple[str, float]], weekday: int | None,
                         median=_true_median) -> dict | None:
    """Prognosen ur `rows` (nyast först, redan beskurna till fönstret).

    METODVALET ÄR DATADRIVET PER PRODUKT (2026-07-28): för veckoprodukter
    (Stryk) vinner veckodagsmedianen, men för dagliga produkter (Topptipset)
    är 8 samma-veckodagar = 8 veckors säsongsdrift. En rullande backtest på
    senaste 20 omgångarna — bara på data som fanns FÖRE respektive omgång —
    mäter medianabsolutfelet per läge. Utan backtestunderlag gäller
    priorordningen i TURNOVER_MODES; bara ett uppmätt LÄGRE fel väljer bort
    ett mer specifikt läge. Dagtypsläget (tp2) fångar vardagsomgångar som
    byter veckodag (Europatipset ons/tors) utan att blanda in söndagar.
    `median` är injicerbar enbart för före/efter-redovisningen."""
    errs: dict[str, list[float]] = {mode: [] for mode in TURNOVER_MODES}
    for i in range(min(_TURNOVER_BACKTEST_N,
                       max(0, len(rows) - _TURNOVER_BACKTEST_HIST))):
        target_close, actual = rows[i]
        if actual <= 0:
            continue
        cands = _turnover_candidates(rows[i + 1:], _close_weekday(target_close))
        for mode, vals in cands.items():
            if len(vals) >= 3:
                errs[mode].append(abs(median(vals) - actual) / actual)
    err = {mode: median(e) for mode, e in errs.items()}
    cands = _turnover_candidates(rows, weekday)
    chosen = None
    for mode in TURNOVER_MODES:
        if len(cands[mode]) < (1 if mode == "blandad" else 3):
            continue
        if chosen is None or (err[chosen] is not None and err[mode] is not None
                              and err[mode] < err[chosen]):
            chosen = mode
    if chosen is None:
        return None
    vals = cands[chosen]
    return {"median": median(vals), "mode": chosen, "n": len(vals),
            "errors": err, "n_backtest": {m: len(e) for m, e in errs.items()}}


def _settled_turnover_all(store: Storage, product: str
                          ) -> list[tuple[dt.datetime, str, float]]:
    """Alla avgjorda omgångar (tid, spelstopp, slutomsättning), nyast först,
    sorterade som TIDER — settlementlagret blandar `+01:00` och `+02:00`, så
    strängordning är inte tidsordning."""
    parsed = []
    for close_at, sale in store.conn.execute(
            "SELECT reg_close_time, net_sale FROM pool_draw_settlement "
            "WHERE product=? AND net_sale > 0 AND reg_close_time IS NOT NULL",
            (product,)):
        at = _parse_close(close_at)
        if at is not None:
            parsed.append((at, close_at, float(sale)))
    parsed.sort(key=lambda item: item[0], reverse=True)
    return parsed


def _settled_turnover_rows(store: Storage, product: str,
                           before: dt.datetime | None = None,
                           settled: list | None = None
                           ) -> list[tuple[str, float]]:
    """Prognosfönstret: de `_TURNOVER_ROWS` senaste avgjorda omgångarna
    (spelstopp, slutomsättning), nyast först. `before` = bara omgångar som
    stängde före den tiden; `settled` = redan hämtad `_settled_turnover_all`."""
    settled = settled if settled is not None else _settled_turnover_all(store, product)
    return [(close_at, sale) for at, close_at, sale in settled
            if before is None or at < before][:_TURNOVER_ROWS]


def _sale_at(store: Storage, product: str, draw_number: int,
             close: dt.datetime, minutes: float) -> float | None:
    """Omsättningen `minutes` före spelstopp i en avgjord omgång, interpolerad
    mellan avläsningarna på var sida. None när närmaste tidigare avläsning är
    för gammal (insamlingen stod still)."""
    target = close - dt.timedelta(minutes=minutes)
    iso = [t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
           for t in (target, close)]
    before = store.conn.execute(
        "SELECT fetched_at, net_sale FROM pool_draw_snapshot WHERE product=? "
        "AND draw_number=? AND net_sale > 0 AND fetched_at <= ? "
        "ORDER BY fetched_at DESC LIMIT 1", (product, draw_number, iso[0])).fetchone()
    if not before:
        return None
    age = (target - _parse_close(before[0])).total_seconds() / 60.0
    if age > max(20.0, 0.15 * minutes):
        return None
    after = store.conn.execute(
        "SELECT fetched_at, net_sale FROM pool_draw_snapshot WHERE product=? "
        "AND draw_number=? AND net_sale > 0 AND fetched_at > ? AND fetched_at <= ? "
        "ORDER BY fetched_at LIMIT 1", (product, draw_number, *iso)).fetchone()
    low = float(before[1])
    if not after or age <= 0:
        return low
    span = (_parse_close(after[0]) - _parse_close(before[0])).total_seconds() / 60.0
    return low * (float(after[1]) / low) ** (age / span)


def _pace_projection(store: Storage, product: str, minutes: float,
                     close: dt.datetime, before: dt.datetime) -> dict | None:
    """tp3: slutomsättning ÷ omsättning så här långt före stopp, som median av
    jämförbara omgångar avgjorda före `before`. Helst samma dagtyp och stopptid,
    annars samma dagtyp, annars alla. None utan minst `_PACE_MIN_N` omgångar."""
    if not 0 < minutes <= _PACE_MAX_MIN:
        return None
    from zoneinfo import ZoneInfo
    local = ZoneInfo("Europe/Stockholm")

    def clock(at: dt.datetime) -> float:
        at = at.astimezone(local)
        return at.hour + at.minute / 60.0

    daytype = _day_type(close.astimezone(local).weekday())
    groups: dict[str, list[float]] = {"stopptid": [], "dagtyp": [], "alla": []}
    for number, close_at, final in store.conn.execute(
            "SELECT draw_number, reg_close_time, net_sale FROM pool_draw_settlement "
            "WHERE product=? AND net_sale > 0 AND reg_close_time IS NOT NULL "
            "ORDER BY draw_number DESC LIMIT ?", (product, 4 * _PACE_SCAN)).fetchall():
        at = _parse_close(close_at)
        if at is None or at >= before:
            continue
        sale = _sale_at(store, product, number, at, minutes)
        if not sale:
            continue
        ratio = max(1.0, float(final) / sale)
        groups["alla"].append(ratio)
        if _day_type(at.astimezone(local).weekday()) == daytype:
            groups["dagtyp"].append(ratio)
            gap = abs(clock(at) - clock(close))
            if min(gap, 24.0 - gap) <= _PACE_CLOSE_H:
                groups["stopptid"].append(ratio)
        if len(groups["stopptid"]) >= _PACE_N or len(groups["alla"]) >= _PACE_SCAN:
            break
    for scope, ratios in groups.items():
        if len(ratios) >= _PACE_MIN_N:
            used = ratios[:_PACE_N]
            return {"mode": "takt", "scope": scope, "daytype": daytype,
                    "n": len(used), "ratio": round(_true_median(used), 4),
                    "minutes": round(minutes), "version": TURNOVER_PROJECTION_VERSION}
    return None


def _projection_basis(product: str, close_iso: str | None,
                      store: Storage | None = None) -> dict | None:
    """Medianprognosens grund (veckodag, n, läge) — läser cachen som
    _turnover_forecast just skrev; None om ingen medianprognos gjorts."""
    import json as _json
    own = store is None
    store = store or Storage()
    try:
        cached = store.meta_get(
            _finalturn_key(product, _close_weekday(close_iso)))
        return _json.loads(cached) if cached else None
    except (ValueError, TypeError):
        return None
    finally:
        if own:
            store.close()


def _projected_turnover(product: str, current: float,
                        close_iso: str | None = None, *,
                        store: Storage | None = None,
                        now: dt.datetime | None = None) -> float | None:
    """Förväntad SLUTomsättning (tp3). Se `_turnover_forecast`."""
    return _turnover_forecast(product, current, close_iso, store=store, now=now)[0]


def _turnover_forecast(product: str, current: float,
                       close_iso: str | None = None, *,
                       store: Storage | None = None,
                       now: dt.datetime | None = None
                       ) -> tuple[float | None, dict | None]:
    """(slutomsättning, grund) ur lokal data, utan nätverk.

    Sista dygnet: takten (`_pace_projection`). Annars, eller när avläsningar
    saknas, medianen av tidigare omgångar (`_median_turnover`)."""
    own = store is None
    store = store or Storage()
    now = now or dt.datetime.now(dt.timezone.utc)
    try:
        close = _parse_close(close_iso)
        if close is not None and current > 0:
            pace = _pace_projection(
                store, product, (close - now).total_seconds() / 60.0, close, now)
            if pace:
                return current * pace["ratio"], pace
        value = _median_turnover(product, current, close_iso, store=store, now=now)
        return value, (_projection_basis(product, close_iso, store=store)
                       if value is not None else None)
    finally:
        if own:
            store.close()


def _median_turnover(product: str, current: float,
                     close_iso: str | None = None, *,
                     store: Storage | None = None,
                     now: dt.datetime | None = None) -> float | None:
    """Medianprognosen ur det LOKALA settlementlagret (P4 2026-07-28,
    tp2 2026-09-24): SANN median av de senaste jämförbara avgjorda omgångarna,
    där jämförbar väljs per produkt av en rullande backtest mellan samma
    spelstoppsveckodag (8), samma dagtyp vardag/helg (8) och senaste 6
    oavsett dag — se `_turnover_projection`. Noll nätverk. Recency bär
    säsongseffekten (sommar ~12 M mot årsmedel ~24 M för Stryk) utan egen
    modell. Jackpotläget är MEDVETET utelämnat: `jackpot_close` samlas
    sedan 2026-09-02 och prövas först vid `JACKPOT_MODEL_MIN_N` omgångar per
    produkt — `/api/pool/turnover-prognos` visar prognos mot utfall per
    jackpotomgång tills dess. Tidig låg omsättning ger annars glädje-EV: både
    potter och medvinnare skalar med omsättningen.

    `store` (valfri) används och stängs INTE; utan den öppnas en egen som
    förut. `now` injicerar klockan för cachens ålder (regel 9)."""
    import json as _json

    weekday = _close_weekday(close_iso)
    now = now or dt.datetime.now(dt.timezone.utc)
    own = store is None
    store = store or Storage()
    try:
        key = _finalturn_key(product, weekday)
        cached = store.meta_get(key)
        if cached:
            try:
                c = _json.loads(cached)
                age = (now - dt.datetime.fromisoformat(c["ts"])).total_seconds()
                if (0 <= age < _TURNOVER_CACHE_S and c.get("median")
                        and c.get("version") == TURNOVER_PROJECTION_VERSION):
                    return max(current, float(c["median"]))
            except (ValueError, KeyError, TypeError):
                pass
        proj = _turnover_projection(_settled_turnover_rows(store, product),
                                    weekday)
        if proj is None:
            return None
        err = proj["errors"]
        store.meta_set(key, _json.dumps(
            {"ts": now.isoformat(), "version": TURNOVER_PROJECTION_VERSION,
             "median": proj["median"], "weekday": weekday,
             "daytype": _day_type(weekday), "n": proj["n"],
             "mode": proj["mode"],
             "backtest_fel": {
                 "veckodag": (None if err["weekday"] is None
                              else round(err["weekday"], 4)),
                 "dagtyp": (None if err["dagtyp"] is None
                            else round(err["dagtyp"], 4)),
                 "blandad": (None if err["blandad"] is None
                             else round(err["blandad"], 4))},
             "backtest_n": proj["n_backtest"]}))
        return max(current, proj["median"])
    finally:
        if own:
            store.close()


def _history_products(product: str, family: bool) -> list[str]:
    """Produkterna en historikfråga omfattar.

    `family=1` expanderar via svenskaspel.GAME_GROUPS — samma lista som
    Poolspel-fliken redan grupperar på, aldrig en parallell. Topptipset
    Dagens/Stryk/Extra är samma spel (åtta matcher, samma vinstplan), bara
    olika omgångsserier, och slås ihop till en historik. Produktidentiteten i
    settlementlagret är oförändrad: varje omgång bär kvar sin egen slug och
    varje rad i svaret säger vilken den är.
    """
    from .svenskaspel import GAME_GROUPS
    if not family:
        return [product]
    return list(GAME_GROUPS.get(product, [product]))


@app.get("/api/pool/history")
def pool_history(product: str = "stryktipset",
                 limit: int = Query(400, ge=1, le=1000),
                 draw: int | None = None,
                 family: bool = False):
    """PH1-settlementlagret (läser bara DB): avgjorda omgångar med utfall,
    slutstreck, slutomsättning och full utdelning per nivå. `final_only`-
    bakfyllda och framåtriktade omgångar — INGA rörelser härifrån (de finns
    bara i snapshot-kohorten). draw=<nr> ger full detalj inkl. matchfacit."""
    store = _read_store()
    try:
        if draw is not None:
            head = store.conn.execute(
                "SELECT draw_number, draw_state, reg_close_time, net_sale, "
                "row_price, n_events, n_cancelled, product_name, fetched_at "
                "FROM pool_draw_settlement WHERE product=? AND draw_number=?",
                (product, draw)).fetchone()
            if not head:
                return {"available": False}
            events = store.conn.execute(
                "SELECT event_number, description, home, away, outcome, "
                "cancelled, streck_one, streck_x, streck_two "
                "FROM pool_event_settlement WHERE product=? AND draw_number=? "
                "ORDER BY event_number", (product, draw)).fetchall()
            tiers = store.conn.execute(
                "SELECT tier_name, correct, winners, amount FROM pool_payout_tier "
                "WHERE product=? AND draw_number=? ORDER BY correct DESC",
                (product, draw)).fetchall()
            return {"available": True, "draw": {
                "draw_number": head[0], "state": head[1], "close": head[2],
                "turnover": head[3], "row_price": head[4], "n_events": head[5],
                "n_cancelled": head[6], "product_name": head[7],
                "events": [{"event_number": e[0], "description": e[1],
                            "home": e[2], "away": e[3], "outcome": e[4],
                            "cancelled": bool(e[5]),
                            "streck": {"1": e[6], "X": e[7], "2": e[8]}}
                           for e in events],
                "tiers": [{"name": t[0], "correct": t[1], "winners": t[2],
                           "amount": t[3]} for t in tiers]}}
        products = _history_products(product, family)
        marks_p = ",".join("?" * len(products))
        # Inställda omgångar bevaras i arkivet och kan fortfarande hämtas via
        # draw=<nr>, men de är inga spelade observationer. Tar man med dem här
        # blir framför allt "utan toppvinnare" grovt fel: SvS publicerar noll
        # vinnare på alla nivåer när hela omgången ställs in.
        from .pool_settlement import CANCELLED_STATE
        valid = f"product IN ({marks_p}) AND draw_state<>?"
        valid_args = (*products, CANCELLED_STATE)
        archive_total, cancelled_count = store.conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN draw_state=? THEN 1 ELSE 0 END) "
            f"FROM pool_draw_settlement WHERE product IN ({marks_p})",
            (CANCELLED_STATE, *products)).fetchone()
        total, first_close, last_close = store.conn.execute(
            "SELECT COUNT(*), MIN(reg_close_time), MAX(reg_close_time) "
            f"FROM pool_draw_settlement WHERE {valid}", valid_args).fetchone()
        mean_turnover = store.conn.execute(
            "SELECT AVG(net_sale) FROM pool_draw_settlement "
            f"WHERE {valid} AND net_sale>0", valid_args).fetchone()[0]
        top_rows = store.conn.execute(
            "SELECT p.winners, p.amount FROM pool_payout_tier p "
            f"WHERE p.product IN ({marks_p}) AND p.correct=("
            " SELECT MAX(p2.correct) FROM pool_payout_tier p2 "
            " WHERE p2.product=p.product AND p2.draw_number=p.draw_number) "
            "AND EXISTS (SELECT 1 FROM pool_draw_settlement s "
            "WHERE s.product=p.product AND s.draw_number=p.draw_number "
            "AND s.draw_state<>?)",
            (*products, CANCELLED_STATE)).fetchall()
        paid_top = sorted(
            float(r[1]) for r in top_rows
            if (r[0] or 0) > 0 and r[1] is not None and r[1] > 0)
        median_top = statistics.median(paid_top) if paid_top else None
        rollovers = sum(1 for r in top_rows if r[0] == 0)
        # Kronologisk ordning, inte draw_number: en familj har tre oberoende
        # nummerserier (4262 / 1856 / 975) som annars flätas ihop till en
        # obegriplig lista. Sparkline-etiketten lovar dessutom "äldst → nyast",
        # vilket bara stämmer om listan är sorterad på tid. Draw_number är
        # tiebreak — omgångar kan dela stängningstid.
        rows = store.conn.execute(
            "SELECT draw_number, reg_close_time, net_sale, row_price, "
            f"n_cancelled, product FROM pool_draw_settlement WHERE {valid} "
            "ORDER BY reg_close_time DESC, draw_number DESC LIMIT ?",
            (*valid_args, limit)).fetchall()
        # Nyckeln är (produkt, omgång) — draw_number ensamt räcker inte när
        # flera produkter ingår.
        tiers_by_draw: dict[tuple[str, int], list] = {}
        if rows:
            marks = ",".join("?" * len(rows))
            for t in store.conn.execute(
                    f"SELECT draw_number, tier_name, correct, winners, amount, product "
                    f"FROM pool_payout_tier WHERE product IN ({marks_p}) "
                    f"AND draw_number IN ({marks})",
                    (*products, *[r[0] for r in rows])):
                tiers_by_draw.setdefault((t[5], t[0]), []).append(
                    {"name": t[1], "correct": t[2], "winners": t[3],
                     "amount": t[4]})
        draws = []
        for r in rows:
            tiers = sorted(tiers_by_draw.get((r[5], r[0]), []),
                           key=lambda t: -(t["correct"] or 0))
            top = tiers[0] if tiers else None
            draws.append({
                "draw_number": r[0], "close": r[1], "turnover": r[2],
                "row_price": r[3], "n_cancelled": r[4], "tiers": tiers,
                # Varje rad bär sin EGEN produkt: detaljuppslaget och
                # djuplänken måste veta vilken slug omgången tillhör.
                "product": r[5],
                "top_winners": top and top["winners"],
                "top_amount": top and top["amount"]})
        return {"available": total > 0, "product": product,
                "products": products, "total": total,
                "archive_total": archive_total,
                "cancelled_count": cancelled_count or 0,
                "first_close": first_close, "last_close": last_close,
                "sample_size": len(draws),
                "stats": {
                    "scope": "all_settled",
                    "median_top_amount": median_top,
                    "rollovers": rollovers,
                    "rollover_rate": (rollovers / total if total else None),
                    "mean_turnover": mean_turnover,
                },
                "draws": draws}
    finally:
        store.close()


@app.get("/api/pool/systems")
def pool_systems():
    """PH3-systemledgern, rent läsande.

    Settlement sker i snapshotjobbet; ett GET-anrop får aldrig skriva DB.
    """
    from . import pool_system_ledger
    store = _read_store()
    try:
        return pool_system_ledger.summary(store)
    finally:
        store.close()


@app.get("/api/pool/tests")
def pool_tests_catalog():
    """Testkatalogen (Historik → Tester): en rad per experiment, byggd av
    gater-raderna. Rent läsande; beslut fattas i respektive dokument."""
    from . import pool_tests
    store = _read_store()
    try:
        return pool_tests.catalog(store)
    finally:
        store.close()


@app.get("/api/pool/strength-shadow")
def pool_strength_shadow_report(product: str | None = None,
                                family: bool = False):
    """Pinnacle mot 90/10- och 80/20-styrkeblend; påverkar inga system."""
    from . import pool_strength_shadow
    if product is not None and product not in PRODUCTS:
        raise HTTPException(400, f"okänd poolprodukt: {product}")
    products = (_history_products(product, True)
                if product is not None and family else None)
    store = _read_store()
    try:
        return pool_strength_shadow.report(
            store, product=product if products is None else None,
            products=products)
    finally:
        store.close()


@app.get("/api/pool/systems/detail")
def pool_system_detail(product: str, draw: int, horizon: str, config: str):
    """Ett fryst system mot facit, match för match — för mänsklig granskning.

    Visar vilka tecken systemet täckte, vad som gick in, och folkets streck
    både vid frysningen och vid spelstopp. Rent läsande; ingen ny insamling
    (raderna finns i ledgern, utfallet i settlementlagret, strecken i
    `snapshots`).
    """
    from . import pool_system_ledger
    store = _read_store()
    try:
        return pool_system_ledger.system_detail(
            store, product, int(draw), horizon, config)
    finally:
        store.close()


@app.get("/api/pool/systems/live")
def pool_system_live(product: str, draw: int, horizon: str, config: str):
    """Liverätta ett fryst researchsystem utan att skapa nytt facit.

    Samma statusmotor som för en manuellt spelad kupong används. Resultatet är
    ett ögonblicksläge; officiellt facit kommer fortsatt enbart från
    settlementlagret. Oddsbaserad chans och enskilda levande rader hoppas över
    eftersom de inte behövs för rättningen och stora system annars blir tunga.
    """
    from . import pool_played, pool_system_ledger
    store = _read_store()
    try:
        coupon = pool_system_ledger.system_live_coupon(
            store, product, int(draw), horizon, config)
        if coupon is None:
            return {"available": False}
        if coupon["settled"]:
            return {"available": True, "settled": True}
        key = (product, int(draw))
        states_by_draw, errors_by_draw = _pool_live_states(
            store, [key], include_odds=False)
        if key in errors_by_draw:
            raise errors_by_draw[key]
        states = states_by_draw.get(key)
        if states is None:
            raise RuntimeError("omgångens livestatus saknas")
        status = pool_played.live_status(
            coupon, states, include_chance=False,
            include_row_details=False)
        forecast = _draw_forecast(
            store, product, int(draw), states,
            float(coupon.get("row_price") or 1.0))
        if forecast is not None:      # utan underlag: inget fält, ingen gissning
            status["forecast"] = forecast
        return {
            "available": True, "settled": False,
            "observed_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "live": status,
        }
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 — källfel ska bli begripligt 503
        logger.warning(
            "Liverättning misslyckades för %s %s %s %s",
            product, draw, horizon, config, exc_info=True)
        raise HTTPException(
            status_code=503,
            detail="Liverättningen är tillfälligt otillgänglig") from exc
    finally:
        store.close()


def _svs_float(value) -> float | None:
    """Svensk decimalsträng ("10103415,00") → float, annars None."""
    try:
        return float(str(value).replace(" ", "").replace(",", ".")) if value not in (None, "") else None
    except ValueError:
        return None


def _draw_pots(store: Storage, product: str, draw: int) -> dict | None:
    """Omgångens POTT per nivå ur senaste snapshot (omsättning × vinstplan,
    jackpot på toppnivån). Ingen utdelning — hur många som delar vet ingen."""
    plan = PRIZE_PLANS.get(product)
    row = store.conn.execute(
        "SELECT net_sale, jackpot, fetched_at FROM pool_draw_snapshot "
        "WHERE product=? AND draw_number=? ORDER BY fetched_at DESC LIMIT 1",
        (product, int(draw))).fetchone()
    if not plan or not row or not row[0]:
        return None
    turnover, jackpot = float(row[0] or 0), float(row[1] or 0)
    # Livepayloadens slutomsättning slår en äldre snapshot (uppmätt 2026-09-13:
    # 9,05 Mkr i sista snapshot mot 10,1 Mkr vid stopp för Europatipset 2607).
    live_sale = _pool_live_sale.get((product, int(draw)))
    if live_sale and live_sale > turnover:
        turnover = live_sale
    per_level = {int(c): round(v) for c, v in
                 _prize_pools(turnover, plan, jackpot).items()}
    return {"turnover": turnover, "jackpot": jackpot, "observed_at": row[2],
            "per_level": per_level, "plan": plan}


def _draw_guarantees(product: str, draw: int) -> list[dict]:
    """Omgångens garantier (t.ex. ensamvinnargaranti) ur API-lagrets delade
    /jackpots-cache — samma payload som /api/payouts, högst en hämtning per
    `_JACKPOTS_TTL_S`. Fel eller saknad payload ⇒ tom lista; en garanti
    gissas aldrig. Garantin går ALDRIG in i prognosen eller EV."""
    try:
        with SvenskaSpel() as ss:
            data = _jackpots_for_ui(ss)
            if not isinstance(data, dict):
                return []
            out = ss.get_guarantees(product, int(draw), data)
    except Exception:  # noqa: BLE001 — källfel får inte fälla liverättningen
        logger.warning("Garantier kunde inte läsas för %s %s", product, draw,
                       exc_info=True)
        return []
    return out if isinstance(out, list) else []


def _draw_forecast(store: Storage, product: str, draw: int,
                   states: list[dict] | None, row_price: float = 1.0) -> dict | None:
    """Utdelningsprognos per nivå (pool_played.payout_forecast) — vår egen
    skattning om omgången slutar som nu, aldrig SvS siffra. Garantierna
    följer med som egna rader, utanför prognosen."""
    pots = _draw_pots(store, product, draw)
    if not pots or not states:
        return None
    from . import pool_played
    return pool_played.payout_forecast(
        product, pots["plan"], states, pots["turnover"], pots["jackpot"],
        row_price or 1.0, guarantees=_draw_guarantees(product, draw))


@app.get("/api/pool/systems/live-overview")
def pool_systems_live_overview(family: str):
    """Liveläge för alla öppna testkuponger i en researchfamilj — i listan,
    utan att öppna dem. Samma statusmotor och 20-sekunderslivebild som
    detaljkortet; en omgång hämtas en gång oavsett antal armar.

    `pots` är omgångens POTT per vinstnivå ur senaste snapshot (omsättning ×
    vinstplan, jackpot på toppnivån) — inte en utdelning: hur många som delar
    den vet ingen förrän SvS publicerat. Etiketten i UI:t måste säga pott.
    """
    from . import pool_system_ledger
    if family not in pool_system_ledger.RESEARCH_FAMILY_CONFIGS:
        raise HTTPException(400, f"okänd researchfamilj: {family}")
    store = _read_store()
    try:
        report = pool_system_ledger.research_live_overview(
            store, family,
            lambda keys: _pool_live_states(store, keys, include_odds=False))
        pots, forecasts = {}, {}
        keys = [(entry.rsplit(":", 1)[0], int(entry.rsplit(":", 1)[1]))
                for entry in report["draws"]]
        # Samma nyckelmängd som översikten nyss bad om ⇒ cacheträff, inga
        # nya källanrop.
        states_by_draw, _ = (_pool_live_states(store, keys, include_odds=False)
                             if keys else ({}, {}))
        for entry, key in zip(report["draws"], keys):
            pot = _draw_pots(store, *key)
            if not pot:
                continue
            pots[entry] = {k: v for k, v in pot.items() if k != "plan"}
            forecast = _draw_forecast(store, *key, states_by_draw.get(key))
            if forecast:
                forecasts[entry] = forecast
        report["pots"] = pots
        report["forecasts"] = forecasts
        report["observed_at"] = dt.datetime.now(dt.timezone.utc).isoformat()
        return report
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001 — källfel ska bli begripligt 503
        logger.warning("Liveöversikt misslyckades för %s", family, exc_info=True)
        raise HTTPException(
            status_code=503,
            detail="Liverättningen är tillfälligt otillgänglig") from exc
    finally:
        store.close()


@app.get("/api/pool/ph5")
def pool_ph5_overview():
    """Separat, lätt översikt för researchtestet med exakt 5 000 rader."""
    from . import pool_system_ledger
    store = _read_store()
    try:
        return pool_system_ledger.ph5_overview(store)
    finally:
        store.close()


@app.get("/api/pool/max40")
def pool_max40_overview():
    """Historisk, lätt översikt för den avslutade 40 000-piloten."""
    from . import pool_system_ledger
    store = _read_store()
    try:
        return pool_system_ledger.max40_overview(store)
    finally:
        store.close()


@app.get("/api/pool/mathmax")
def pool_mathmax_overview():
    """Översikt för matematiskt max v2: 3 spik + 1 halv + 9 hel."""
    from . import pool_system_ledger
    store = _read_store()
    try:
        return pool_system_ledger.mathmax_overview(store)
    finally:
        store.close()


@app.get("/api/pool/poolopt")
def pool_poolopt_overview():
    """Pooloptimerare v1 forward: tre research-only-armar på 256 rader
    (docs/poolopt-v1-forward-2026-09-02.md). Läser bara ledgern."""
    from . import pool_system_ledger
    store = _read_store()
    try:
        return pool_system_ledger.poolopt_overview(store)
    finally:
        store.close()


@app.get("/api/pool/reducedmax")
def pool_reducedmax_overview():
    """Översikt för det reducerade 20 000-raderstestet."""
    from . import pool_system_ledger
    store = _read_store()
    try:
        return pool_system_ledger.reducedmax_overview(store)
    finally:
        store.close()


@app.post("/api/pool/played", dependencies=[Depends(require_admin)])
async def pool_played_record(request: Request):
    """Bokför att användaren SJÄLV har lämnat in kupongen. Lägger inga spel."""
    from . import pool_played
    payload = await request.json()
    store = Storage()
    try:
        return {"coupon": pool_played.record(store, payload)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        store.close()


@app.post("/api/pool/played/import/preview", dependencies=[Depends(require_admin)])
async def pool_played_import_preview(request: Request):
    """Kontrollera en sparad Egna rader-fil utan att bokföra den."""
    from . import pool_played
    payload = await request.json()
    store = Storage()
    try:
        return {"preview": pool_played.saved_rows_preview(store, payload)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        store.close()


@app.post("/api/pool/played/import", dependencies=[Depends(require_admin)])
async def pool_played_import(request: Request):
    """Bokför en bekräftad radfil i efterhand. Lägger och betalar inget spel."""
    from . import pool_played
    payload = await request.json()
    store = Storage()
    try:
        return pool_played.import_saved_rows(store, payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        store.close()


@app.delete("/api/pool/played/{coupon_id}", dependencies=[Depends(require_admin)])
def pool_played_forget(coupon_id: int):
    from . import pool_played
    store = Storage()
    try:
        if not pool_played.forget(store, coupon_id):
            raise HTTPException(
                status_code=409,
                detail="kupongen finns inte eller är redan settlad")
        return {"ok": True}
    finally:
        store.close()


@app.get("/api/pool/played/{coupon_id}")
def pool_played_detail(coupon_id: int):
    """En sparad kupongs exakta rader mot settlementlagrets officiella facit."""
    from . import pool_played
    store = _read_store()
    try:
        detail = pool_played.coupon_detail(store, coupon_id)
        if detail is None:
            raise HTTPException(status_code=404, detail="kupongen finns inte")
        return detail
    finally:
        store.close()


# Livesidan (2026-10-15, app/pool_live_view.py): livebilden räknas i bakgrunden
# var 20:e s när något pågår och delas av /api/pool/live, Idag och Mina
# kuponger. Tråden startar vid första läsningen, inte vid uppstart, så att
# tester och kommandon som importerar appen aldrig startar källanrop.
def _build_pool_live() -> dict:
    from . import pool_live_view
    store = Storage()
    try:
        return pool_live_view.bygg(
            store, dt.datetime.now(dt.timezone.utc),
            states_fn=lambda st, keys: _pool_live_states(st, keys),
            forecast_fn=_draw_forecast,
            row_price_fn=lambda p, n: _pool_live_row_price.get((p, int(n))))
    finally:
        store.close()


def _live_hub():
    global _pool_live_hub
    if _pool_live_hub is None:
        from .pool_live_view import LiveHub
        _pool_live_hub = LiveHub(_build_pool_live)
    _pool_live_hub.start()
    return _pool_live_hub


_pool_live_hub = None
# Mina kuponger återanvänder hubbens kupongbild bara när den är färskare än så.
_POOL_LIVE_REUSE_S = 45.0


@app.get("/api/pool/live")
def pool_live():
    """Livesidan: alla pågående poolomgångar med ställning, prognos och egna
    kuponger (levande rader per nivå, chans, krav för alla rätt). Läser bara
    hubbens senaste bygge; LIVEBILD, aldrig facit."""
    hub = _live_hub()
    payload = hub.snapshot() or {"draws": [], "active": False}
    out = {k: v for k, v in payload.items() if k != "coupon_live"}
    age = hub.age_s()
    out["age_s"] = round(age, 1) if age is not None else None
    return out


@app.get("/api/pool/played")
def pool_played_list(live: bool = True, chance: bool = True):
    """Spelade kuponger med LIVESTATUS för öppna omgångar.

    Livestatusen läses ur SvS egen draw-payload (`match.result` +
    `statusId`), så reducerade system kan följas medan omgången pågår utan
    någon extra datakälla. Settlement sker i insamlingsjobbet — ett GET får
    aldrig skriva DB.
    """
    from . import pool_played
    store = _read_store()
    try:
        coupons = pool_played.all_coupons(store)
        out = [dict(coupon) for coupon in coupons]
        if live:
            # Flera sparade kuponger kan höra till samma omgång. Draw-data,
            # ordinarie tid och livepriser är då identiska. Draw-data hämtas
            # per unik omgång; Flashscore- och liveprislistorna hämtas en gång
            # för samtliga öppna omgångar i samma request. 1X2-kedjan frågar
            # Kambi först och tar Pinnacle bara för kvarvarande luckor.
            # Hubbens färska kupongbild (samma live_status, med chans och
            # prognos) går före; bara kuponger den inte täcker räknas här.
            reused: dict = {}
            hub = _pool_live_hub
            if hub is not None and (hub.age_s() or 1e9) <= _POOL_LIVE_REUSE_S:
                reused = (hub.snapshot() or {}).get("coupon_live") or {}
            for item in out:
                if not item["settled_at"] and item["id"] in reused:
                    item["live"] = dict(reused[item["id"]])
            keys = list(dict.fromkeys(
                (item["product"], item["draw_number"])
                for item in out if not item["settled_at"] and "live" not in item))
            states_by_draw, errors_by_draw = (
                _pool_live_states(store, keys) if keys else ({}, {}))
            forecasts: dict[tuple, dict | None] = {}

            for item in out:
                if item["settled_at"] or "live" in item:
                    continue
                key = (item["product"], item["draw_number"])
                try:
                    if key in errors_by_draw:
                        raise errors_by_draw[key]
                    item["live"] = pool_played.live_status(
                        item, states_by_draw[key], include_chance=chance)
                    # Prognosen är per omgång: räkna en gång, dela mellan
                    # kuponger på samma omgång.
                    if key not in forecasts:
                        forecasts[key] = _draw_forecast(
                            store, *key, states_by_draw[key],
                            float(item.get("row_price") or 1.0))
                    if forecasts[key] is not None:
                        item["live"]["forecast"] = forecasts[key]
                except Exception as exc:      # noqa: BLE001
                    item["live_error"] = f"{type(exc).__name__}"
                    logger.warning(
                        "Livestatus misslyckades för %s %s",
                        item["product"], item["draw_number"],
                        exc_info=True)
        # Exakta rader kan vara 5 000 × 13 tecken per kupong. De behövs bara
        # internt ovan och i den nya detaljendpointen — aldrig i summerings-
        # listan. Historikens första svar förblir därför litet även när många
        # testkuponger har sparats.
        for item in out:
            item.pop("rows_text", None)
            item.pop("events_order", None)
        return {"coupons": out, "summary": pool_played.summary(store),
                "live_included": live,
                "chance_included": bool(live and chance)}
    finally:
        store.close()


# Idag frågar /api/payouts för varje spelform vid varje laddning, och varje svar
# hämtade omgången från Svenska Spel (~0,5 s). Omsättningen ändras inte på
# sekunder: svaret delas i `_PAYOUTS_TTL_S` (2026-10-15). Insamlingsvarven går
# aldrig hit, så ingen cachad siffra bokförs som en observation.
_PAYOUTS_TTL_S = 60.0
_payouts_cache: dict[tuple, tuple[float, dict]] = {}


@app.get("/api/payouts")
def payouts(product: str = "stryktipset", draw: int | None = None):
    """Prispott per vinstnivå beräknad från AKTUELL omsättning och Svenska Spels
    officiella vinstplan. Antal vinnare (och därmed kr/vinnare) räknar frontend
    ut från nuvarande streck. EV blir då rätt — inte baserat på förra omgången."""
    key = (product, draw)
    hit = _payouts_cache.get(key)
    if hit and _time.monotonic() - hit[0] < _PAYOUTS_TTL_S:
        return hit[1]
    result = _payouts_uncached(product, draw)
    if draw is not None:
        if len(_payouts_cache) > 64:
            _payouts_cache.clear()
        _payouts_cache[key] = (_time.monotonic(), result)
    return result


def _payouts_uncached(product: str, draw: int | None) -> dict:
    plan = PRIZE_PLANS.get(product)
    if not plan:
        return {"available": False}
    d = _get_draw(product, draw)
    turnover = d.net_sale or 0.0
    row_price = d.row_price or 1.0
    tiers = [{"correct": c, "share": s, "pool": round(turnover * plan["ratio"] * s, 2)}
             for c, s in sorted(plan["splits"].items(), reverse=True)]
    # spelvärde = total återbetalning inkl jackpot/rullpott; > ratio => extra bra omgång
    with SvenskaSpel() as ss:
        jp_data = _jackpots_for_ui(ss)      # EN hämtning, delad av båda
        jackpot = ss.get_jackpot(product, d.draw_number, jp_data) \
            or d.jackpot or 0.0
        # Garantier (t.ex. ensamvinnargaranti) redovisas SEPARAT och räknas
        # medvetet inte in i spelvärdet — semantiken är overifierad.
        guarantees = ss.get_guarantees(product, d.draw_number, jp_data)
    # Spelvärdet ska bygga på det som FAKTISKT betalas ut i omgången, inte på
    # bruttoandelen: Stryktipsets splits summerar till 0,92 så rubriken visade
    # 65 % när verklig utbetalning är 59,7 % (uppmätt, se _payout_ratio).
    payout_ratio = _payout_ratio(plan)
    spelvarde = _spelvarde(plan, turnover, jackpot)
    projected, basis = _turnover_forecast(
        product, turnover, close_iso=d.reg_close_time)
    projected = projected or turnover
    spelvarde_proj = _spelvarde(plan, projected, jackpot)
    return {"available": turnover > 0, "draw_number": d.draw_number,
            "product": product,   # frontend behöver den för κ-korrektionen
            "turnover": turnover, "row_price": row_price,
            "ratio": plan["ratio"], "payout_ratio": round(payout_ratio, 4),
            # break-even: så mycket bättre än fältet måste radvalet vara
            "hurdle": round(1.0 / payout_ratio - 1.0, 4) if payout_ratio else None,
            "jackpot": jackpot, "guarantees": guarantees,
            "extra_info": d.extra_info,
            "spelvarde": round(spelvarde, 4),
            "projected_turnover": projected,
            "projection_basis": basis,
            "spelvarde_proj": round(spelvarde_proj, 4),
            "tiers": tiers}


@app.get("/api/analysis")
def analysis(product: str = "stryktipset", draw: int | None = None):
    from . import pool_v5
    from .pool_input_health import report
    a = _analyze(product, draw)
    health = report(a)
    if product in PRIZE_PLANS:
        pool_v5.annotate(a)
    return {**analysis_to_dict(a), "input_health": health}


_rad_cache: dict[tuple, tuple[float, dict]] = {}


@app.get("/api/pool/rad")
def pool_rad(product: str = "topptipset", draw: int | None = None):
    """Spelrådet för en omgång: spela, spela litet, för nöjes skull eller
    hoppa över (app/pool_rad.py). Räknas om högst en gång i minuten per omgång."""
    from . import pool_rad as rad_mod
    plan = PRIZE_PLANS.get(product)
    if not plan:
        raise HTTPException(404, f"Inget spelråd för {product}")
    key = (product, draw)
    hit = _rad_cache.get(key)
    if hit and _time.monotonic() - hit[0] < 60:
        return hit[1]
    a = _analyze(product, draw)
    jackpot = 0.0
    try:
        with SvenskaSpel() as ss:
            jackpot = ss.get_jackpot(product, a.draw_number) or 0.0
    except Exception:  # noqa: BLE001 — rådet blir försiktigare utan jackpot
        logger.warning("Jackpot saknas i rådet för %s", product, exc_info=True)
    turnover = _valuation_turnover(product, a)
    out = {**rad_mod.advise(a, plan, turnover, jackpot),
           "jackpot": jackpot, "turnover": turnover,
           "reg_close_time": a.reg_close_time,
           "spelvarde": round(_spelvarde(plan, turnover, jackpot), 4)}
    if len(_rad_cache) > 32:
        _rad_cache.clear()
    _rad_cache[key] = (_time.monotonic(), out)
    return out


@app.get("/api/pool/mandag")
def pool_mandag_senaste():
    """Senaste måndagsrundan: rapporten och analysen (app/pool_mandag.py)."""
    from . import pool_mandag
    store = _read_store()
    try:
        return pool_mandag.latest(store)
    finally:
        store.close()


def _valuation_turnover(product: str, a) -> float:
    """Väntad SLUTomsättning, aldrig under den aktuella."""
    current = a.turnover or 0.0
    if current <= 0:
        return 0.0
    try:
        return max(current, _projected_turnover(
            product, current, close_iso=a.reg_close_time) or current)
    except Exception:  # noqa: BLE001 — prognosfel ska inte blockera bygget
        return current


@app.get("/api/spikar")
def spikar(product: str = "stryktipset", draw: int | None = None):
    a = _analyze(product, draw)
    return {"draw_number": a.draw_number,
            "spikar": [asdict(m) for m in a.spikar]}


@app.get("/api/system")
def system(product: str = "stryktipset",
           draw: int | None = None,
           strategy: str = Query("medel", pattern="^(säker|medel|tuff)$"),
           budget: float = 100.0,
           reduced: bool = False,
           guarantee: int = 0,
           sv_rsystem: str = "",
           ev: bool = False,
           ev_math: bool = False,
           color: bool = False,
           colors: str = "",
           bounds: str = "",
           jackpot: float | None = Query(None, ge=0),
           value_weight: float = 0.75,
           row_model: str = Query(
               "standard", pattern="^(standard|hit|row_shape_v1|portfolio_v1)$"),
           complementary: bool = False,
           spread: bool = False):
    """spread=true (bara värderader på 13 matcher): två rader skiljer sig alltid i
    minst tre matcher, så att kupongen inte hänger på några få spikar.
    value_weight 0..1 = EV-/värdeskala: 0 = lågoddsare/favoriter (hög träffchans),
    högre = mer värde/skräll (lägre chans, högre EV). sv_rsystem ger SvS R-system.
    ev=true rankar konkreta rader efter popularitetsjusterad EV (poolspels-optimal).
    complementary=true bygger dessutom en lika stor Kupong B med andra spikmatcher.
    row_model=hit låser värdevikten till 0; row_shape_v1 använder den
    förregistrerade Topptipsmodellen och låser värdevikten till 0,5."""
    a = _analyze(product, draw)
    if spread and not (ev and row_model == "standard" and not complementary
                       and len(a.matches) == 13):
        raise HTTPException(400, "Spridda rader finns bara för 13 matcher.")
    if row_model != "standard" and not ev:
        raise HTTPException(400, "Radprofil kan bara användas med Värderader.")
    if row_model == "portfolio_v1" and (complementary or not 1 <= budget <= 512):
        raise HTTPException(400, "Täckningstest v1 stöder en kupong på högst 512 kr.")
    if row_model == "row_shape_v1" and complementary:
        raise HTTPException(
            400, "Radform v1 kan ännu inte kombineras med två kuponger.")
    if row_model == "row_shape_v1" and abs(budget - 384.0) > 1e-9:
        raise HTTPException(
            400, "Radform v1 är bara historiskt validerad för 384 kr.")
    if complementary and not ev:
        raise HTTPException(
            400, "Kompletterande kuponger stöds för Värderader (EV × träffchans).")
    vw = max(0.0, min(1.0, value_weight))
    if row_model == "hit":
        vw = 0.0
    elif row_model == "row_shape_v1":
        vw = 0.5
    plan = PRIZE_PLANS.get(product)
    jp = jackpot
    if (ev or ev_math or color) and jp is None:
        try:
            with SvenskaSpel() as ss:
                jp = ss.get_jackpot(product, a.draw_number) or 0.0
        except Exception:  # jackpotfel ska inte blockera radbygget
            jp = 0.0
    jp = max(0.0, jp or 0.0)
    # Radvalet för EV/färg och WP6-portföljvärderingen räknar mot förväntad
    # SLUTomsättning. Tidig låg omsättning gör annars +1:an i medvinnarformeln
    # dominant och skapar glädje-EV. Övriga byggare använder inte omsättningen
    # för själva teckenvalet men får samma ärliga värderingshorisont efteråt.
    current_turnover = a.turnover or 0.0
    valuation_turnover = (_valuation_turnover(product, a) if plan
                          else current_turnover)
    turnover_basis = "projected" if valuation_turnover > current_turnover else "live"
    if (ev or ev_math or color) and valuation_turnover > (a.turnover or 0.0):
        a.turnover = valuation_turnover
    # Poolmodell x5: alla byggare och all värdering läser kalibrerade
    # sannolikheter och väntat slutstreck. Undantag: de två låsta experimenten,
    # som ska räkna precis som när de registrerades.
    from . import pool_rad as rad_mod, pool_v5
    market = a
    if plan and a.matches and row_model in ("standard", "hit"):
        a = pool_v5.prepare(a)
    row_shape_kappa = None
    complementary_system = None
    complementary_meta = None
    experiment_audit = None
    try:
        if sv_rsystem and sv_rsystem in SVS_R12:
            s = build_svs_rsystem(a, sv_rsystem, strategy, value_weight=vw)
        elif ev:
            if row_model == "portfolio_v1":
                from .pool_portfolio import build_manual_test, MANUAL_LOCK
                if not MANUAL_LOCK.acquire(blocking=False):
                    raise HTTPException(409, "Ett täckningstest byggs redan. Försök igen när det är klart.")
                try:
                    s, experiment_audit = build_manual_test(
                        a, strategy, budget, a.row_price or 1.0, vw, plan, jp)
                finally:
                    MANUAL_LOCK.release()
            elif row_model == "row_shape_v1":
                row_shape_kappa = topptips_row_shape_kappa(product)
                s = build_topptips_row_shape_system(
                    a, row_shape_kappa, strategy, budget,
                    row_price=a.row_price or 1.0, value_weight=vw,
                    plan=plan, jackpot=jp)
            elif complementary:
                s, complementary_system, complementary_meta = (
                    build_complementary_ev_systems(
                        a, strategy, budget, row_price=a.row_price or 1.0,
                        value_weight=vw, plan=plan, jackpot=jp, draw_risk=False))
            else:
                s = pool_v5.build_system(
                    a, strategy, budget, plan, jp,
                    row_price=a.row_price or 1.0, value_weight=vw,
                    min_distance=pool_v5.SPREAD_DISTANCE if spread else 1)
        elif ev_math:
            s = build_ev_math_system(
                a, strategy, budget, row_price=a.row_price or 1.0,
                value_weight=vw, jackpot=jp)
        elif color:
            # manuella overrides: colors="1:X:b,5:2:g" (b=blå, g=gul), bounds="0-2,0-1"
            co = None
            if colors:
                co = {}
                for part in colors.split(","):
                    bits = part.split(":")
                    if len(bits) == 3 and bits[1] in ("1", "X", "2") and bits[2] in ("b", "g"):
                        try:
                            co[(int(bits[0]), bits[1])] = "blå" if bits[2] == "b" else "gul"
                        except ValueError:
                            pass
            bo = None
            if bounds:
                try:
                    b, g = bounds.split(",")
                    blo, bhi = (int(x) for x in b.split("-"))
                    glo, ghi = (int(x) for x in g.split("-"))
                    bo = (blo, bhi, glo, ghi)
                except ValueError:
                    bo = None
            s = build_color_system(a, strategy, budget, row_price=a.row_price or 1.0,
                                   value_weight=vw, plan=plan,
                                   colors_override=co, bounds_override=bo, jackpot=jp)
        elif reduced and guarantee:
            s = build_guarantee_system(a, strategy, budget, guarantee=guarantee, value_weight=vw)
        elif reduced:
            s = build_reduced_system(a, strategy, budget, value_weight=vw)
        else:
            s = build_math_system(a, strategy, budget, value_weight=vw)
    except ValueError as e:
        raise HTTPException(400, str(e))

    def attach_portfolio(system, use_row_shape: bool = False):
        if not plan or valuation_turnover <= 0 or system is None:
            return
        if system.prognos is None:
            known = materialize_system_rows(system, cap=50_000)
            if known:
                system.prognos = pool_v5.system_forecast(
                    a, known, plan, valuation_turnover, jp, a.row_price or 1.0)
        concrete_rows = materialize_system_rows(system)
        if concrete_rows is None:
            system.portfolio_mc = {
                "available": False,
                "reason": "Systemet är större än portföljsimuleringens 5 000-radersgräns.",
            }
        else:
            system.portfolio_mc = simulate_pool_portfolio(
                a, concrete_rows, plan, turnover=valuation_turnover,
                row_price=a.row_price or 1.0, jackpot=jp,
                turnover_basis=turnover_basis,
                # PH4-κ per nivå — samma tabell som radvalets EV, så
                # portföljvärderingen och byggaren berättar samma sanning
                kappa_by_tier={int(c): kappa_for(product, int(c))
                               for c in plan["splits"]},
                top_tier_kappa_by_x=(row_shape_kappa
                                     if use_row_shape else None),
            )

    attach_portfolio(s, row_model == "row_shape_v1")
    attach_portfolio(complementary_system)
    response = system_to_dict(s)
    # Bygganropet hämtar en egen analys. Märk just dess input, inte ett
    # äldre/nyare analyssvar som råkar visas i webbläsaren.
    from .pool_input_health import report
    response["input_health"] = report(market)
    response["row_model"] = row_model
    # Provet på gamla omgångar gäller radvalet, inte system byggda av hela tecken.
    # Det är gjort med Standard (värdevikt 0,75) och säger inget om andra vikter.
    if spread:
        response["history"] = rad_mod.spread_history_for(vw, response["num_rows"])
    elif (plan and response.get("num_rows") and s.system_type == "värderader"
            and abs(vw - pool_v5.DEFAULT_VALUE_WEIGHT) < 1e-9):
        response["history"] = rad_mod.history_for(
            len(market.matches), response["num_rows"])
    if experiment_audit:
        response["experiment_audit"] = experiment_audit
    response["row_model_label"] = {
        "standard": "Standard",
        "hit": "Träffsäkrare",
        "row_shape_v1": "Radform v1 · test",
        "portfolio_v1": "Täckningstest v1 · experiment",
    }[row_model]
    response["effective_value_weight"] = vw
    if complementary:
        complementary_meta = complementary_meta or {
            "available": False,
            "reason": "Den kompletterande kupongen kunde inte byggas.",
        }
        complementary_dict = (system_to_dict(complementary_system)
                              if complementary_system is not None else None)
        if complementary_dict is not None:
            complementary_dict.update({
                "row_model": row_model,
                "row_model_label": response["row_model_label"],
                "effective_value_weight": vw,
            })
        response["complementary"] = {
            **complementary_meta,
            "system": complementary_dict,
        }
    return response


@app.get("/api/rsystems")
def rsystems():
    """Lista Svenska Spels 12-rättsgaranti-R-system."""
    return {"systems": [{"name": k, **v} for k, v in SVS_R12.items()]}


@app.get("/api/pool/turnover-prognos")
def turnover_prognos():
    """Modellhälsa (2026-07-28, tp2 2026-09-24): (a) SAMMA rullande backtest
    som `_projected_turnover` väljer läge med — medianabsolutfel per läge
    (veckodag, dagtyp, blandad) över senaste ~20 avgjorda omgångarna per
    produkt, räknat enbart på data som fanns FÖRE respektive omgång, med sann
    median; (b) PH4-gatens OOT-räknare (avgjorda omgångar efter 2026-07-24,
    krav ≥ 40 innan nya κ-varianter föreslås)."""
    store = _read_store()
    try:
        return turnover_prognos_for(store)
    finally:
        store.close()


def _pace_backtest(store: Storage, product: str, minutes: float) -> dict:
    """Taktens medianfel så här långt före stopp på de senaste avgjorda
    omgångarna, varje omgång räknad bara på omgångar som stängde före den."""
    errors = []
    for number, close_at, final in store.conn.execute(
            "SELECT draw_number, reg_close_time, net_sale FROM pool_draw_settlement "
            "WHERE product=? AND net_sale > 0 AND reg_close_time IS NOT NULL "
            "ORDER BY draw_number DESC LIMIT ?",
            (product, _TURNOVER_BACKTEST_N)).fetchall():
        close = _parse_close(close_at)
        sale = _sale_at(store, product, number, close, minutes) if close else None
        pace = (_pace_projection(store, product, minutes, close,
                                 close - dt.timedelta(minutes=minutes)) if sale else None)
        if pace:
            errors.append(abs(sale * pace["ratio"] / float(final) - 1.0))
    return {"n": len(errors), "medianfel": round(_true_median(errors), 4) if errors else None}


def turnover_prognos_for(store: Storage) -> dict:
    """Samma svar som `/api/pool/turnover-prognos`, mot en given databas.

    `gater._ph4_oot(store)` anropar den här med SIN store — förut öppnade den
    alltid DEFAULT_DB, så test_gater läste produktionsdatabasen (WP-B)."""
    if True:
        out = {}
        for product in PRIZE_PLANS:
            settled = _settled_turnover_all(store, product)
            proj = _turnover_projection(
                _settled_turnover_rows(store, product, settled=settled), None)
            err = proj["errors"] if proj else {m: None for m in TURNOVER_MODES}
            n_bt = proj["n_backtest"] if proj else {m: 0 for m in TURNOVER_MODES}
            oot = store.conn.execute(
                "SELECT COUNT(*) FROM pool_draw_settlement WHERE product=? "
                "AND reg_close_time > '2026-07-24T23:59:59Z'",
                (product,)).fetchone()[0]
            # Jackpotdimensionen (2026-09-02): `jackpot_close` är senast
            # VERIFIERADE jackpotobservation före spelstopp (settlement +
            # scripts/migrera_jackpot_close.py). Prognosen är MEDVETET
            # jackpotblind tills JACKPOT_MODEL_MIN_N omgångar bär värdet;
            # här visas prognos mot utfall per omgång som underlag, aldrig en
            # jackpotjusterad modell. Prognosen per rad räknas EXAKT som
            # _projected_turnover hade gjort vid stängning: samma fönster,
            # samma backtest och samma lägesval på de omgångar som var
            # avgjorda före stängningen.
            jackpot_rows = []
            for close_at, sale, jackpot, seen in store.conn.execute(
                    "SELECT reg_close_time, net_sale, jackpot_close, "
                    "jackpot_close_observed_at FROM pool_draw_settlement "
                    "WHERE product=? AND jackpot_close IS NOT NULL "
                    "AND net_sale > 0 ORDER BY reg_close_time DESC LIMIT 20",
                    (product,)):
                close_dt = _parse_close(close_at)
                hist_proj = (_turnover_projection(
                    _settled_turnover_rows(store, product, before=close_dt,
                                           settled=settled),
                    _close_weekday(close_at)) if close_dt else None)
                prognos = hist_proj["median"] if hist_proj else None
                jackpot_rows.append({
                    "close": close_at, "jackpot_close": jackpot,
                    "observed_at": seen, "net_sale": float(sale),
                    "prognos": prognos,
                    "mode": hist_proj["mode"] if hist_proj else None,
                    "fel": (round((prognos - float(sale)) / float(sale), 4)
                            if prognos and sale else None),
                })

            def _pct(value):
                return None if value is None else round(value, 4)
            out[product] = {
                "metod": TURNOVER_PROJECTION_VERSION,
                "n_backtest": n_bt["weekday"],
                "n_backtest_per_lage": n_bt,
                "medianfel_veckodag": _pct(err["weekday"]),
                "medianfel_dagtyp": _pct(err["dagtyp"]),
                "medianfel_blandad": _pct(err["blandad"]),
                "takt": {str(minutes): _pace_backtest(store, product, minutes)
                         for minutes in (180, 20)},
                "ph4_oot": oot, "ph4_oot_krav": 40,
                "jackpot_close_n": store.conn.execute(
                    "SELECT COUNT(*) FROM pool_draw_settlement WHERE "
                    "product=? AND jackpot_close IS NOT NULL",
                    (product,)).fetchone()[0],
                "jackpot_close_krav": JACKPOT_MODEL_MIN_N,
                "jackpot_rader": jackpot_rows,
            }
        return out


@app.get("/api/oddset/matches")
def oddset_matches(light: bool = False, compact: bool = False,
                   movement: bool = True,
                   limit: int | None = Query(default=None, ge=1, le=250)):
    """Oddset-fliken: matcher i tidsordning med senaste odds (Pinnacle + Svenska Spel)
    och rörelseserier. Läser bara DB — insamlingen sker via /api/oddset/refresh
    eller launchd-jobbet."""
    from . import oddset as oddset_mod
    store = _read_store()
    try:
        return oddset_mod.matches_payload(
            store, light=light, compact_movement=compact,
            include_movement=movement, limit=limit,
            hide_sources=oddset_mod.UI_HIDDEN_SOURCES)
    finally:
        store.close()


@app.get("/api/oddset/movement")
def oddset_movement(match_id: str):
    """Råa rörelsepunkter för en öppnad matchdetalj, aldrig hela listan."""
    store = _read_store()
    try:
        return {"match_id": match_id,
                "movement": store.oddset_movement([match_id]).get(match_id, {})}
    finally:
        store.close()


@app.get("/api/dashboard/oddset")
def dashboard_oddset():
    """Kompakt Oddset-underlag för Idag; fulla prisserier hör till Oddset-vyn."""
    from . import oddset as oddset_mod
    store = _read_store()
    try:
        return oddset_mod.dashboard_payload(store)
    finally:
        store.close()


@app.get("/api/oddset/clv")
def oddset_clv():
    """Signal-facit för Oddset: loggade sharp-edges vs devigad Pinnacle-stängning."""
    import json as _json
    from . import oddset_value
    store = _read_store()
    try:
        oddset_value.resolve_closings(store)
        # utfalls-facitet settlas opportunistiskt här precis som stängningarna
        oddset_value.resolve_outcomes(store)
        report = oddset_value.clv_report(store)
        # kalibreringsläsning (P6): senaste `oddsetcalibrate`-körningen per
        # liga (modelltemperatur mot football-data-backtesten). Display-only;
        # tom tills CLI-körningen gjorts.
        cal = {}
        for lg in ("allsvenskan", "eliteserien"):
            raw = store.meta_get(f"oddset_cal:{lg}")
            if raw:
                try:
                    cal[lg] = _json.loads(raw)
                except ValueError:
                    pass
        report["calibration"] = cal or None
        return report
    finally:
        store.close()


@app.get("/api/oddset/powerrank")
def oddset_powerrank(league: str = "allsvenskan", season: str | None = None):
    """Lagstyrka (att/def ur modellens EGEN fit) + xPts-avvikelse per lag.

    AMBER: en visning av modellens syn, aldrig ett beslutsunderlag. Uppmätt
    förutsäger modellen inte Pinnacles drift till stängning
    (r = −0,120, 90 % KI [−0,252, +0,034]), så ranken får inte ge stödchip
    eller påverka edge, urval eller notiser.
    """
    from . import oddset_data, oddset_model
    store = _read_store()
    try:
        if league == "all":
            # Hela uppsättningen i ETT anrop — uppmätt 0,5 s för fem ligor,
            # så matchlistan slipper ett anrop per liga. Bara MODEL_LEAGUES:
            # utan resultatdata finns ingen styrka att skatta.
            out = {}
            for lg in sorted(oddset_data.MODEL_LEAGUES):
                pool = oddset_model.FIT_POOLS.get(lg, (lg,))
                rows, names = [], []
                for plg in pool:
                    rows.extend(oddset_model.cached_results(store, plg))
                    names.extend(store.oddset_team_names(plg))
                # Fitten ur den DELADE cachen — elva egna fits i ett anrop tog
                # 2,2 s och låg parallellt med matchhämtningen.
                out[lg] = oddset_model.powerrank(
                    rows, fit=oddset_model.cached_fit(store, pool),
                    league=lg, odds_names=names)
            return {"league": "all", "tier": "amber",
                    "version": oddset_model.POWERRANK_VERSION,
                    "by_league": out}
        pool = oddset_model.FIT_POOLS.get(league, (league,))
        rows: list[dict] = []
        names: list[str] = []
        for plg in pool:
            rows.extend(oddset_model.cached_results(store, plg))
            names.extend(store.oddset_team_names(plg))
        # Bara säsonger som HAR xG kan väljas: tabellen räknar uteslutande på
        # xG-täckta matcher, så en säsong utan xG skulle ge en tom vy och se
        # ut som ett fel i stället för som frånvaro av mätning.
        seasons = sorted({
            s for r in rows
            if r.get("league") == league
            and r.get("xg_h") is not None and r.get("xg_a") is not None
            and (s := oddset_model.season_of(r.get("date") or "", league))
        }, reverse=True)
        if season and season not in seasons:
            season = None
        rank = oddset_model.powerrank(rows, fit=oddset_model.cached_fit(store, pool),
                                      league=league, season=season,
                                      odds_names=names)
        return {
            "league": league,
            "version": oddset_model.POWERRANK_VERSION,
            "tier": "amber",
            "pool": list(pool),
            "n_results": len(rows),
            "seasons": seasons,
            "season": season,
            # UI:t förklarar formeln för Saman. Talen skickas med i stället
            # för att skrivas in i texten, så förklaringen inte kan glida
            # ifrån koden när en parameter ändras.
            "params": {
                "iters": oddset_model.FIT_ITER,
                "xg_weight": oddset_model.XG_WEIGHT,
                "half_life_d": round(oddset_model.DECAY_DAYS * math.log(2)),
                "ridge": 0.98,
            },
            "teams": rank,
            "disclaimer": (
                "Modellens egen styrkeskattning. Den förutsäger inte "
                "marknadens rörelse och påverkar inga tips, notiser eller "
                "CLV."),
        }
    finally:
        store.close()


@app.get("/api/oddset/predictions")
def oddset_predictions():
    """WP5-ledger: alla fasta horisontprediktioner och v3-status per grupp."""
    from . import oddset_ledger
    store = _read_store()
    try:
        oddset_ledger.resolve_closings(store)
        return oddset_ledger.prediction_report(store)
    finally:
        store.close()


@app.get("/api/oddset/predictions/summary")
def oddset_predictions_summary():
    """Kompakt, read-only ledgerstatus för Idag-vyn."""
    from . import oddset_ledger
    store = _read_store()
    try:
        return oddset_ledger.dashboard_summary(store)
    finally:
        store.close()


@app.get("/api/oddset/v2-shadow")
def oddset_v2_shadow():
    """Forskningsstatus för isolerad V2.2; inga tips eller notifieringar."""
    from . import oddset_v22
    store = _read_store()
    try:
        return oddset_v22.audit(store)
    finally:
        store.close()


@app.get("/api/oddset/live-radar")
def oddset_live_radar():
    """Observerad chansradar för pågående matcher; shadow, aldrig speltips."""
    from . import live_radar
    store = _read_store()
    try:
        return live_radar.payload(store)
    finally:
        store.close()


@app.get("/api/oddset/radar-facit")
def oddset_radar_facit():
    """Radar-facit (mode=shadow): rå-providerögonblick mot villkorad basrate
    plus framåtriktad signaljournal med UI:ts exakta signalbasis, live-Ö/U och
    slutresultat. Läser bara DB — settlement sker i live-tick-varvet, aldrig i
    ett GET-anrop."""
    from . import live_settlement
    store = _read_store()
    try:
        return live_settlement.facit(store)
    finally:
        store.close()


@app.get("/api/oddset/match-flags")
def oddset_match_flags(match_id: str):
    """Rek-historiken för EN match: alla loggade värdeflaggor med utfall.
    Läser bara value_log — inga nya flaggor skapas av ett GET-anrop."""
    store = _read_store()
    try:
        rows = [dict(r) for r in store.conn.execute(
            "SELECT market, sign, line, book, tier, first_at, first_odds, "
            "first_edge, best_edge, closing_fair, closing_odds, closing_note, "
            "anchor2_edge, model_version FROM oddset_value_log "
            "WHERE match_id=? ORDER BY first_at DESC", (match_id,))]
        for r in rows:
            # close-EV med samma definition som facitet: fair vid stängning ×
            # oddset vi kunde ta − 1. Saknas stängning redovisas det öppet.
            if r["closing_fair"] is not None and r["first_odds"]:
                r["close_ev"] = round(
                    r["closing_fair"] * r["first_odds"] - 1, 4)
            else:
                r["close_ev"] = None
        return {"match_id": match_id, "flags": rows}
    finally:
        store.close()


@app.get("/api/oddset/notices")
def oddset_notices():
    """Notis-historik: alla triggade värde-/steam-larm (skickade OCH torrkörda
    utan NTFY_TOPIC) ur meta-tabellens dedup-nycklar."""
    import json as _json
    store = _read_store()
    try:
        rows = store.meta_like("oddset_ntfy_")
    finally:
        store.close()
    out = []
    for k, v in rows:
        try:
            d = _json.loads(v)
        except ValueError:   # gammalt format: bara tidsstämpel
            d = {"at": v, "title": k.split(":", 1)[-1], "msg": "", "sent": True}
        d["kind"] = "steam" if "steam" in k else "värde"
        out.append(d)
    out.sort(key=lambda x: x.get("at") or "", reverse=True)
    return {"notices": out[:50]}


@app.post("/api/oddset/refresh", dependencies=[Depends(require_admin)])
def oddset_refresh():
    """Hämta färska odds från Pinnacle + Kambi för alla Oddset-ligor (tar ~10-30 s)."""
    from . import oddset as oddset_mod
    store = Storage()
    try:
        return oddset_mod.collect(store)
    finally:
        store.close()


@app.post("/api/snapshot", dependencies=[Depends(require_admin)])
def snapshot(product: str = "stryktipset", draw: int | None = None):
    d = _get_draw(product, draw)
    store = Storage()
    try:
        rows = store.save_snapshot(d)
    finally:
        store.close()
    return {"draw_number": d.draw_number, "rows_saved": rows,
            "fetched_at": d.fetched_at}


@app.get("/api/movement")
def movement(product: str = "stryktipset", draw: int | None = None):
    """Hela oddsserien (SvS + Pinnacle) per utfall för rörelse-tooltipen.
    Slår inte mot SvS-API:t när draw anges — läser bara våra snapshots."""
    dn = draw or _get_draw(product, None).draw_number
    store = _read_store()
    try:
        ser = store.odds_series(product, dn)
    finally:
        store.close()
    events: dict[str, dict] = {}
    for (ev, sign), data in ser.items():
        events.setdefault(str(ev), {})[sign] = data
    return {"draw_number": dn, "events": events}


@app.get("/api/steam")
def steam(product: str = "stryktipset", draw: int | None = None):
    """Devigade sannolikhetsskift per tecken (6/24/72 h) — 'steam' = marknaden
    flyttar sig på riktigt, jämförbart mellan favoriter och skrällar.

    Samma färskhetsregel som analysen (pool-sharp-freshness-v1): en match vars
    sharp-serie stannade när länken tappades eller priset blev för gammalt
    visas inte som 'nu'. Spelstoppet läses ur lokala `draws`, inget nätanrop."""
    from . import pool_sharp_freshness as freshness
    dn = draw or _get_draw(product, None).draw_number
    store = _read_store()
    try:
        close = store.conn.execute(
            "SELECT reg_close_time FROM draws WHERE product=? AND draw_number=?",
            (product, dn)).fetchone()
        at = freshness.as_of(close[0] if close else None,
                             dt.datetime.now(dt.timezone.utc))
        _, stale = freshness.fresh_sharp(store, product, dn, at)
        rows = steam_mod.steam_table(store, product, dn, exclude=stale)
    finally:
        store.close()
    return {"draw_number": dn, "rows": rows}


@app.get("/api/clv")
def clv_facit(product: str | None = None):
    """Signal-facit: flaggade värdetecken vs devigad Pinnacle-stängning (CLV)
    + träffprocent mot facit. Positiv snitt-CLV = signalerna är äkta."""
    from . import clv as clv_mod
    store = _read_store()
    try:
        clv_mod.resolve(store)        # sätt stängningar som hunnit passera (lokalt, billigt)
        slugs = GAME_GROUPS.get(product, [product]) if product else [None]
        if len(slugs) == 1:
            return clv_mod.report(store, slugs[0])
        # gruppflik (topptipset) = slå ihop varianterna
        rows = []
        for s in slugs:
            rows.extend(store.clv_rows(s))
        rows.sort(key=lambda r: r["first_at"] or "", reverse=True)
        scored = [r for r in rows if r["closing_prob"] is not None and r["first_prob"]]
        for r in scored:
            r["clv_pp"] = round((r["closing_prob"] - r["first_prob"]) * 100, 2)
        beat = [r for r in scored if r["clv_pp"] > 0]
        judged = [r for r in rows if r["outcome"] is not None]
        return {"n_flagged": len(rows), "n_scored": len(scored),
                "beat_pct": round(len(beat) / len(scored), 3) if scored else None,
                "avg_clv_pp": round(sum(r["clv_pp"] for r in scored) / len(scored), 2) if scored else None,
                "n_judged": len(judged),
                "hit_pct": round(sum(r["outcome"] for r in judged) / len(judged), 3) if judged else None,
                "avg_streck": None, "rows": rows[:120]}
    finally:
        store.close()


@app.get("/api/history")
def history(draw: int, event: int, sign: str | None = None,
            product: str = "stryktipset"):
    """Oddshistorik för grafen. Pinnacle (sharp) i första hand — snabbare/sharpare
    rörelse — annars Svenska Spels egna snapshots."""
    store = _read_store()
    try:
        sharp = store.sharp_history(product, draw, event)
        if sharp:
            return {"history": sharp, "source": "pinnacle"}
        return {"history": store.history(product, draw, event, sign), "source": "svenskaspel"}
    finally:
        store.close()


# ---- insamlare (start/stopp från UI) ----

# ---- bakgrundsinsamling via launchd (den som körs även när appen är stängd) ----

LAUNCHD_LABEL = "com.saman.spelkompisen.snapshot"
LAUNCHD_PLIST = Path.home() / "Library" / "LaunchAgents" / f"{LAUNCHD_LABEL}.plist"


def _launchd_loaded() -> bool:
    try:
        r = subprocess.run(["launchctl", "list"], capture_output=True, text=True, timeout=10)
        return LAUNCHD_LABEL in r.stdout
    except Exception:  # noqa: BLE001
        return False


@app.get("/api/collection/status")
def collection_status():
    store = _read_store()
    try:
        last, count = store.last_snapshot(), store.snapshot_count()
    finally:
        store.close()
    return {"active": _launchd_loaded(), "installed": LAUNCHD_PLIST.exists(),
            "last_snapshot": last, "snapshot_count": count}


@app.post("/api/collection/start", dependencies=[Depends(require_admin)])
def collection_start():
    """Installerar plisten från backend/scripts/ vid behov och laddar den.
    Returnerar status + ev. felmeddelande (tidigare no-op:ades tyst utan plist)."""
    error = None
    if not LAUNCHD_PLIST.exists():
        src = Path(__file__).resolve().parent.parent / "scripts" / f"{LAUNCHD_LABEL}.plist"
        if src.exists():
            try:
                LAUNCHD_PLIST.parent.mkdir(parents=True, exist_ok=True)
                LAUNCHD_PLIST.write_bytes(src.read_bytes())
            except OSError as e:
                error = f"kunde inte installera plist: {e}"
        else:
            error = f"plist-mallen saknas: {src}"
    if LAUNCHD_PLIST.exists():
        r = subprocess.run(["launchctl", "load", str(LAUNCHD_PLIST)],
                           capture_output=True, text=True, timeout=10)
        if r.returncode != 0 and r.stderr.strip():
            error = f"launchctl: {r.stderr.strip()}"
    st = collection_status()
    if error:
        st["error"] = error
    return st


@app.post("/api/collection/stop", dependencies=[Depends(require_admin)])
def collection_stop():
    if LAUNCHD_PLIST.exists():
        subprocess.run(["launchctl", "unload", str(LAUNCHD_PLIST)],
                       capture_output=True, text=True, timeout=10)
    return collection_status()


@app.get("/api/collector/status")
def collector_status():
    return collector.status()


@app.post("/api/collector/start", dependencies=[Depends(require_admin)])
def collector_start(interval: int = 1800, product: str = "stryktipset"):
    """Avstängd sedan 2026-09-24. Trådinsamlaren skrev sharp-priser utan
    närvarorad, satte dubbeltrafikspärren och kunde köra parallellt med
    launchd-jobben — "kör aldrig samma datainsamlare samtidigt". Insamlingen
    sköts av launchd (`tools/tjanster.sh`); status och stopp finns kvar så
    att en redan startad tråd kan stoppas."""
    raise HTTPException(409, "Insamlingen sköts av launchd-jobben på servern "
                             "(tools/tjanster.sh). Trådinsamlaren startas inte.")


@app.post("/api/collector/stop", dependencies=[Depends(require_admin)])
def collector_stop():
    return collector.stop()


# ---- sharp-odds (Pinnacle, gratis) ----

def _local_open_draw(store: Storage, product: str,
                     now: dt.datetime) -> int | None:
    """Aktuell omgång ur LOKALA `draws`, utan nätanrop: den öppna omgång som
    stänger först (spelstopp ≥ now), annars den senast kända."""
    from . import pool_sharp_freshness as freshness
    rows = store.conn.execute(
        "SELECT draw_number, state, reg_close_time FROM draws WHERE product=?",
        (product,)).fetchall()
    open_draws = []
    for number, state, close in rows:
        at = freshness._parse(close)
        if state == "Open" and at is not None and at >= now:
            open_draws.append((at, int(number)))
    if open_draws:
        return min(open_draws)[1]
    return max((int(row[0]) for row in rows), default=None)


def _latest_captures(store: Storage, product: str, draw_number: int,
                     source: str, at: dt.datetime) -> dict[int, tuple]:
    """{event: (tid, status, odds_complete, rå_tid)} för senaste capture ≤ at."""
    from . import pool_sharp_freshness as freshness
    out: dict[int, tuple] = {}
    for event, fetched_at, status, complete in store.conn.execute(
            "SELECT event_number, fetched_at, status, odds_complete "
            "FROM pool_market_capture WHERE product=? AND draw_number=? "
            "AND source=?", (product, draw_number, source)):
        seen = freshness._parse(fetched_at)
        if seen is None or seen > at:
            continue
        if int(event) not in out or seen >= out[int(event)][0]:
            out[int(event)] = (seen, str(status), bool(complete), fetched_at)
    return out


def _external_odds_view(store: Storage, product: str, draw_number: int,
                        now: dt.datetime) -> dict:
    """Poolens Pinnacle-läge så som INSAMLINGEN senast observerade det.

    Ren läsning (2026-09-24). Endpointen anropade tidigare
    `collect_pinnacle(cache=True)`: den hämtade Pinnacle, skrev `sharp_odds`
    och `sharp_snapshots` och satte dubbeltrafikspärrens meta-nyckel, men
    utan närvarorad. En sidvisning kunde alltså ändra poolens prisserie och
    färskhetsregelns underlag och få poolvarvet att hoppa över Pinnacle.
    Nu: inget nätanrop och inga skrivningar.

    Per match: länkstatus ur senaste sharp-capture ≤ as-of, pris och
    observationstid ur `sharp_odds`, färskhet enligt pool-sharp-freshness-v1
    (en stängd omgång bedöms vid spelstoppet) och, för avvisade matcher,
    närmaste kandidat ur `pool_match_diagnostic`.
    """
    from . import pool_sharp_freshness as freshness
    close = store.conn.execute(
        "SELECT reg_close_time FROM draws WHERE product=? AND draw_number=?",
        (product, draw_number)).fetchone()
    at = freshness.as_of(close[0] if close else None, now)
    raw = store.get_sharp(product, draw_number)
    fresh, stale = freshness.fresh_sharp(store, product, draw_number, at)
    sharp_caps = _latest_captures(store, product, draw_number, "sharp", at)
    svs_caps = _latest_captures(store, product, draw_number, "svs", at)

    descriptions: dict[int, str] = {}
    candidates: dict[int, dict] = {}
    for (event, svs_home, svs_away, cand_home, cand_away, cand_start, score,
         side_home, side_away, swapped, first_seen, last_seen, n_seen) in \
            store.conn.execute(
                "SELECT event_number, svs_home, svs_away, cand_home, cand_away, "
                "cand_start, score, side_home, side_away, swapped, "
                "first_seen_at, last_seen_at, n_seen FROM pool_match_diagnostic "
                "WHERE product=? AND draw_number=?", (product, draw_number)):
        seen = freshness._parse(first_seen)
        if seen is None or seen > at:
            continue
        event = int(event)
        if svs_home and svs_away:
            descriptions.setdefault(event, f"{svs_home} - {svs_away}")
        best = candidates.get(event)
        # Närmast = högst likhet; lika likhet avgörs av senaste observation
        # (som tid, aldrig som sträng).
        key = (score if score is not None else -1.0,
               freshness._parse(last_seen) or seen)
        if best is None or key > best["_key"]:
            candidates[event] = {
                "_key": key, "home": cand_home, "away": cand_away,
                "start": cand_start, "score": score, "side_home": side_home,
                "side_away": side_away, "swapped": bool(swapped),
                "last_seen_at": last_seen, "n_seen": n_seen}
    for event, description, home, away in store.conn.execute(
            "SELECT event_number, description, home, away FROM "
            "pool_event_settlement WHERE product=? AND draw_number=?",
            (product, draw_number)):
        text = description or (f"{home} - {away}" if home and away else None)
        if text:
            descriptions[int(event)] = text

    events = sorted(
        set(raw) | set(sharp_caps) | set(svs_caps)
        | {int(row[0]) for row in store.conn.execute(
            "SELECT DISTINCT event_number FROM snapshots "
            "WHERE product=? AND draw_number=?", (product, draw_number))})
    out = []
    for event in events:
        price = raw.get(event)
        latest = sharp_caps.get(event)
        status = latest[1] if latest else "never_observed"
        entry = stale.get(event)
        candidate = candidates.get(event) if status in ("not_listed", "ambiguous") else None
        out.append({
            "event_number": event,
            "description": descriptions.get(event),
            "ss_has_odds": svs_caps[event][2] if event in svs_caps else None,
            "status": status,
            "status_at": latest[3] if latest else None,
            "fresh": event in fresh,
            "external": ({
                "source": "pinnacle", "bookmaker": price.get("bookmaker"),
                "matched": price.get("matched"),
                "confidence": price.get("confidence"),
                "odds": price.get("odds"),
                "observed_at": price.get("fetched_at")} if price else None),
            "stale": ({**entry, "text": freshness.explain(entry, at)}
                      if entry else None),
            "candidate": ({k: v for k, v in candidate.items() if k != "_key"}
                          if candidate else None),
        })
    observed = [capture[0] for capture in sharp_caps.values()]
    last = max(sharp_caps.values(), key=lambda capture: capture[0])[3] \
        if observed else None
    return {"enabled": True, "read_only": True, "version": freshness.VERSION,
            "product": product, "draw_number": draw_number,
            "as_of": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "closed": at < freshness._clock(now),
            "last_observed_at": last,
            "n_fresh": sum(1 for m in out if m["fresh"]),
            "n_cached": sum(1 for m in out if m["external"]),
            "matches": out}


@app.get("/api/external-odds")
def external_odds(product: str = "stryktipset", draw: int | None = None):
    """Insamlingens senaste Pinnacle-observation för poolomgången — ren läsning.

    Hämtar ALDRIG Pinnacle eller Svenska Spel och skriver ingenting (se
    `_external_odds_view`). Pinnacle hämtas bara av insamlingsvarven."""
    now = dt.datetime.now(dt.timezone.utc)
    store = _read_store()
    try:
        number = draw or _local_open_draw(store, product, now)
        if number is None:
            raise HTTPException(404, f"Ingen känd omgång för {product}")
        return _external_odds_view(store, product, int(number), now)
    finally:
        store.close()


# ── Big 9 (ATG) i appen (beslut 2026-11-04-big9-i-byggaren, app/big9_view.py) ─
# Rena läsningar av ATG-insamlingens tabeller; byggaren lägger inga spel.

@app.get("/api/big9/rounds")
def big9_rounds():
    from . import big9_view
    store = _read_store()
    try:
        return big9_view.rounds(store.conn, now=dt.datetime.now(dt.timezone.utc))
    finally:
        store.close()


@app.get("/api/big9/round")
def big9_round(product: str = "sp96", serial: int = Query(..., ge=1)):
    from . import big9_view
    store = _read_store()
    try:
        found = big9_view.round_view(store.conn, product, serial,
                                     now=dt.datetime.now(dt.timezone.utc))
    finally:
        store.close()
    if found is None:
        raise HTTPException(404, f"Big 9-omgång {serial} finns inte")
    return found


@app.get("/api/big9/system")
def big9_system(product: str = "sp96", serial: int = Query(..., ge=1),
                budget: int = 256, strategy: str = "medel"):
    from . import big9_view
    store = _read_store()
    try:
        return big9_view.build_system(store.conn, product, serial, budget=budget,
                                      strategy=strategy,
                                      now=dt.datetime.now(dt.timezone.utc))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except big9_view.Stangd as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        store.close()


# ── spel-ai-kompisen: facitsidan (docs/spelai-facit.md) ──────────────────
# GET är rena läsningar och svarar tomt när spelai-tabellerna saknas.
# POST skriver bara nya rader (append-only) och lägger aldrig några spel.

def _spelai_klient(request: Request) -> dict:
    return {"user_agent": request.headers.get("user-agent"),
            "forwarded_for": request.headers.get("x-forwarded-for"),
            "client_host": request.client.host if request.client else None}


def _spelai_skrivbar(store: Storage) -> None:
    from .spelai import schema as spelai_schema
    if not spelai_schema.tables_exist(store.conn):
        raise HTTPException(503, "spelai-tabellerna saknas — kör "
                                 "scripts/migrera_spelai.py")


@app.get("/api/spelai/pool")
def spelai_pool(product: str | None = None, limit: int = Query(30, ge=1, le=200)):
    from .spelai import api as spelai_api, tillstand as spelai_tid
    store = _read_store()
    try:
        return spelai_api.pool(store.conn, now=spelai_tid.now_utc(),
                               product=product, limit=limit)
    finally:
        store.close()


@app.get("/api/spelai/pool/forslag/{proposal_id}")
def spelai_pool_forslag(proposal_id: int, rader: bool = False):
    """Ett fryst förslag: andelar per tecken och match, matchnamn, jämförelser.
    `rader=true` lämnar ut raderna för export (Egna rader)."""
    from .spelai import api as spelai_api
    store = _read_store()
    try:
        found = spelai_api.forslag(store.conn, proposal_id, med_rader=rader)
    finally:
        store.close()
    if found is None:
        raise HTTPException(404, "förslaget finns inte")
    return found


@app.get("/api/spelai/notiser")
def spelai_notiser():
    """Prenumerationslänken för agentens notiser (ntfy). Ämnet är en delad
    hemlighet; den visas i appen (LAN/Tailscale) i stället för i chatten."""
    from .spelai import notis as spelai_notis
    topic = spelai_notis.topic()
    return {"aktiv": bool(topic),
            "prenumerera": f"https://ntfy.sh/{topic}" if topic else None,
            "tysta_timmar": f"{spelai_notis.QUIET_FROM:02d}–{spelai_notis.QUIET_TO:02d}"}


@app.get("/api/spelai/inbox")
def spelai_inbox():
    from .spelai import api as spelai_api, tillstand as spelai_tid
    store = _read_store()
    try:
        return spelai_api.inbox(store.conn, now=spelai_tid.now_utc())
    finally:
        store.close()


@app.post("/api/spelai/inbox/{inbox_id}/svar", dependencies=[Depends(require_admin)])
async def spelai_inbox_svar(inbox_id: int, request: Request):
    """Samans svar på ett beslut eller förslag. Klient och webbläsare sparas;
    ett svar utan webbläsar-User-Agent märks misstänkt och räknas inte."""
    from .spelai import inkorg as spelai_inkorg, tillstand as spelai_tid
    if not spelai_inkorg.tillaten_origin(request.headers.get("origin")):
        raise HTTPException(403, "svar tas bara emot från Spelkompisens beslutssida")
    payload = await request.json()
    if not isinstance(payload, dict):
        raise HTTPException(400, "förväntade ett JSON-objekt")
    store = Storage()
    try:
        _spelai_skrivbar(store)
        return spelai_inkorg.svara(
            store.conn, inbox_id, payload.get("val"), payload.get("kommentar"),
            now=spelai_tid.now_utc(), **_spelai_klient(request))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        store.close()


@app.post("/api/spelai/spelat", dependencies=[Depends(require_admin)])
async def spelai_spelat(request: Request):
    """"Jag spelade detta" — bokför bara. Lägger och betalar inget spel."""
    from .spelai import api as spelai_api, tillstand as spelai_tid
    payload = await request.json()
    store = Storage()
    try:
        _spelai_skrivbar(store)
        return spelai_api.spelat(store.conn, payload, now=spelai_tid.now_utc(),
                                 **_spelai_klient(request))
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        store.close()


@app.post("/api/spelai/paus")
async def spelai_paus(request: Request):
    """Pausa/återuppta poolförslag (och senare roll- och livekörningar)."""
    from .spelai import api as spelai_api, tillstand as spelai_tid
    payload = await request.json()
    store = Storage()
    try:
        _spelai_skrivbar(store)
        return spelai_api.paus(store.conn, payload, now=spelai_tid.now_utc(),
                               user_agent=request.headers.get("user-agent"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        store.close()


@app.get("/api/spelai/live")
def spelai_live():
    """Livekassan (fas E): kassa, graf, öppna och avgjorda spel, per marknad.
    Bara läsning; agentens app (5176) visar den under Live."""
    from .spelai import livekassa as spelai_live_mod, schema as spelai_schema
    from .spelai import tillstand as spelai_tid
    store = _read_store()
    try:
        if not spelai_schema.tables_exist(store.conn):
            raise HTTPException(status_code=404, detail="spelai-tabellerna saknas")
        return spelai_live_mod.payload(store.conn, now=spelai_tid.now_utc())
    finally:
        store.close()


@app.get("/api/spelai/korningar")
def spelai_korningar(limit: int = Query(100, ge=1, le=500)):
    from .spelai import api as spelai_api, tillstand as spelai_tid
    store = _read_store()
    try:
        return spelai_api.korningar(store.conn, now=spelai_tid.now_utc(), limit=limit)
    finally:
        store.close()
