"""CLI för datainsamling och snabb analys utan att starta webservern.

Användning (från backend/ med aktiverat venv):
    python cli.py show              # visa analyserad aktuell omgång
    python cli.py spikar            # topp-spikar sorterade
    python cli.py snapshot          # hämta + spara snapshot i SQLite
    python cli.py smart             # launchd-passet för Oddset + snabbvarv
    python cli.py pool-tick         # poolkadens: 30 min / 5 min nära stopp
    python cli.py atg [--tvinga]    # ATG Big 9/SP96-insamlingen (körs i pool-tick)
    python cli.py live-tick         # shadow-radar för pågående matcher
    python cli.py radar-settle      # settla radarögonblick (DB-only, shadow)
    python cli.py radar-facit       # signalfacit mot villkorad basrate (shadow)
    python cli.py oddset [light]    # ett oddset-varv (light = snabbvarvet)
    python cli.py teamdata [backfill|force] [liga] # lagtävlingar/vila/resor
    python cli.py v2audit [backfill] # PIT-dataset/coverage; backfill är ej promotion
    python cli.py v2backtest [proxy] # nested ridge; proxy kan aldrig promovera
    python cli.py v22audit          # ny Allsv-shadow; identitetskontroll/gate
    python cli.py betexplorer-matning [--sedan ISO]  # Betfair Ex/BetInAsia mot Smarkets/SBOBET
    python cli.py vakt [--tester-nu] # driftvakten (docs/vakt.md), launchd var 30:e min
    python cli.py mandag            # måndagsrundan: testsystemen mot facit + analys
    python cli.py mandag-omspel --spel 8 --k 0.5,0.75  # gamla omgångar, andra reglage
    python cli.py spelai-tick       # facitsidan för spel-ai-kompisen (docs/spelai-facit.md)
    python cli.py spelai-roller     # agentens rollkörningar, spegel, skärmbilder (fas F)
    python cli.py spelai-genomfor   # genomför besvarade beslut automatiskt (2026-10-15)
    python cli.py spelai-testnotis [inbox-id]  # testnotis med beslutssidans länk
    python cli.py history 4956 1 1  # oddshistorik draw=4956 event=1 sign=1
    python cli.py backtest 25 stryktipset  # kalibrera modellen mot facit

Launchd kör `smart` på :00/:30 och `pool-tick` var femte minut.
"""
from __future__ import annotations

import datetime as dt
import sys
import time
from typing import Optional

from app.analysis import analyze_draw
from app.builder import (build_math_system, build_reduced_system,
                         build_guarantee_system, STRATEGIES)
from app import sharp_service
from app.storage import Storage
from app.svenskaspel import SvenskaSpel, PRODUCTS


def _fmt_odds(o):
    return f"{o:.2f}" if o is not None else "  -  "


def cmd_show(product: str) -> None:
    with SvenskaSpel() as ss:
        draw = ss.get_current_draw(product)
    if not draw:
        print("Ingen öppen omgång.")
        return
    a = analyze_draw(draw)
    print(f"\n{product.capitalize()} omgång {a.draw_number}  ({a.state})  "
          f"stänger {a.reg_close_time}\n")
    print(f"{'#':>2} {'Match':<28} {'1':>14} {'X':>14} {'2':>14}  Rekommendation")
    print("-" * 110)
    for m in a.matches:
        cells = []
        for s in ("1", "X", "2"):
            o = m.outcomes[s]
            mark = ""
            if "fallande_odds" in o.tags:
                mark += "↓"
            if "värdestreck" in o.tags:
                mark += "★"
            cells.append(f"{_fmt_odds(o.odds)}/{(str(o.streck)+'%') if o.streck is not None else '-'}{mark}")
        print(f"{m.event_number:>2} {m.description[:28]:<28} "
              f"{cells[0]:>14} {cells[1]:>14} {cells[2]:>14}  {m.recommendation}")
    print("\n★ = värdestreck   ↓ = fallande odds (stärks)\n")


def cmd_spikar(product: str) -> None:
    with SvenskaSpel() as ss:
        draw = ss.get_current_draw(product)
    a = analyze_draw(draw)
    print(f"\nSpik-ranking (omgång {a.draw_number}):\n")
    for m in a.spikar:
        fav = m.favourite or "?"
        p = f"{m.favourite_prob*100:.0f}%" if m.favourite_prob else "-"
        print(f"  spik {m.spik_score:5.1f} | öppen {m.open_score:5.1f} | "
              f"M{m.event_number:>2} {m.description[:30]:<30} fav {fav} ({p})")
    print()


def cmd_snapshot(product: str,
                 varv: "sharp_service.VarvIndex | None" = None) -> float | None:
    """Snapshotta ALLA öppna omgångar för spelet (topptipset kan ha flera) +
    cacha Pinnacle sharp + pusha ev. 🔥-notiser. Returnerar timmar till
    närmaste spelstopp (för den smarta förtätningen).

    `varv` delar Pinnacle-indexet mellan produktens omgångar (och mellan
    produkterna när `_snapshot_all_pools` skickar samma objekt)."""
    import datetime as dt
    from app import notify, clv
    min_hrs: float | None = None
    owns_varv = varv is None
    varv = varv or sharp_service.VarvIndex()
    with SvenskaSpel() as ss:
        # Scanhintet, inte kodens statiska seed. Topptipset saknar
        # listnings-API och hittas genom nummerscanning 80 nummer framåt; med
        # seed 4177 låg Dagens omgångar 4256+ utanför fönstret och varvet
        # slutade tyst samla dem 2026-08-04 medan appen visade dem. Varvet
        # skriver också tillbaka hintet, så det håller sig färskt av sig självt.
        store = Storage()
        try:
            listed = ss.list_draws(product, start_hint=store.seed_hint(product))
            store.store_seed(product, listed)
            # Tillståndet för ALLA listade omgångar, inte bara de öppna vi
            # snapshottar nedan. Annars fastnar en omgång som stängt utanför
            # scanfönstret som `Open` och pinnar ankaret för alltid.
            store.sync_draw_states(product, listed)
            # Dela listningen med API:t. Varvet har ändå betalat scanningen;
            # utan det här gjorde varje appstart om den (1,6 s för topptipset)
            # mitt på kritiska vägen till första skärmen.
            store.draws_cache_put(product, listed)
        finally:
            store.close()
        opens = [d for d in listed if d["state"] == "Open"]
        if not opens:
            # inga öppna omgångar — men lös ev. väntande CLV-facit för avgjorda
            store = Storage()
            try:
                clv.resolve(store, ss)
                _settle_recent(store, ss, product)
            finally:
                store.close()
            print(f"{product}: ingen öppen omgång — hoppar över.")
            return None
        for summ in opens:
            dn = summ["draw_number"]
            draw = ss.get_draw(dn, product)
            store = Storage()
            try:
                rows = store.save_snapshot_if_changed(draw)
                sharp_n = 0
                sharp_result = None
                try:
                    # En horisont kan bara observeras EN gång och får aldrig
                    # bakfyllas — där, och bara där, går poolen före
                    # dubbeltrafikspärren mot Pinnacle.
                    from app import pool_dataset as _pd
                    horizon = _pd.horizon_window_open(draw.reg_close_time)
                    sharp_result = sharp_service.collect_pinnacle(
                        product, draw=draw, cache=True, force=bool(horizon),
                        varv=varv)
                    if sharp_result and sharp_result.get("pinnacle_error"):
                        print(f"{product} omg {dn}: sharp KÄLLFEL: {sharp_result['pinnacle_error']}")
                    elif sharp_result and sharp_result.get("skipped"):
                        print(f"{product} omg {dn}: sharp överhoppad: {sharp_result['skipped']}")
                    elif horizon and sharp_result:
                        print(f"{product} omg {dn}: sharp tvingad för "
                              f"{horizon}; pristid {sharp_result.get('fetched_at')}, "
                              f"hämtad {sharp_result.get('retrieved_at')}, "
                              f"Age {sharp_result.get('cache_age_s')} s.")
                    sharp_n = len(sharp_result["hits"]) if sharp_result else 0
                    from app import pool_capture_refresh
                    refresh = pool_capture_refresh.capture_missing(
                        store, product, draw, sharp_result, varv)
                    if any(refresh.values()):
                        summary = {k: v for k, v in refresh.items() if k != "log"}
                        print(f"{product} omg {dn}: m20-reserv {summary}")
                        # En rad per prövat svar: meta-nyckeln per id skrivs
                        # över, den append-only loggen är journalen (D3).
                        for line in pool_capture_refresh.log_lines(refresh):
                            print(f"{product} omg {dn}: {line}")
                except Exception as exc:  # noqa: BLE001
                    print(f"{product} omg {dn}: sharp/reserv FEL {type(exc).__name__}: {exc}")
                    sharp_n = -1
                # Bokför varvets sharp-capture DIREKT efter hämtningen (samma
                # rader, samma observationstid; _pool_pit_freeze gör om anropet
                # utan effekt — INSERT OR IGNORE). pool-sharp-freshness-v1
                # läser länkstatusen ur captures, och Ö/U-reserven, notiserna
                # och CLV-loggen nedan körs FÖRE frysningen: annars såg de en
                # tappad länk först ett varv senare.
                if sharp_result:
                    try:
                        from app import pool_dataset as _pd_capture
                        _pd_capture.record_sharp_capture(
                            store, product, draw, sharp_result)
                    except Exception as exc:  # noqa: BLE001 — frysningen försöker igen
                        print(f"{product} omg {dn}: sharp-capture FEL "
                              f"{type(exc).__name__}: {exc}")
                try:
                    # Bara kandidater här — anropen görs gemensamt för hela
                    # varvet efter produktloopen (`_run_reserve_queue`).
                    from app import pool_reserve
                    pool_reserve.register(store, product, draw, varv)
                except Exception as exc:
                    print(f"{product} omg {dn}: Ö/U-reserv FEL {type(exc).__name__}: {exc}")
                pushed = notify.check_movers(product, draw, store)
                clv.log_flags(product, draw, store)   # CLV-facit: logga gröna/sharp-flaggor
                clv.resolve(store, ss)                # + sätt stängning/facit där det går
                _pool_pit_freeze(
                    store, ss, product, draw,
                    sharp_result=sharp_result,
                    varv=varv)   # PH2-serie + PH3-frysning
            finally:
                store.close()
            if draw.reg_close_time:
                try:
                    close = dt.datetime.fromisoformat(draw.reg_close_time.replace("Z", "+00:00"))
                    if close.tzinfo is None:
                        close = close.replace(tzinfo=dt.timezone.utc)
                    hrs = (close - dt.datetime.now(dt.timezone.utc)).total_seconds() / 3600
                    if hrs >= 0:
                        min_hrs = hrs if min_hrs is None else min(min_hrs, hrs)
                except (ValueError, TypeError):
                    pass
            extra = f", {pushed} notis(er)" if pushed else ""
            print(f"{product} omg {dn}: {rows} ändrade rader, sharp {sharp_n} matcher{extra}.")
        store = Storage()
        try:
            _settle_recent(store, ss, product)
        finally:
            store.close()
    if owns_varv:
        _run_reserve_queue(varv)
    return min_hrs


def _run_reserve_queue(varv: "sharp_service.VarvIndex") -> None:
    """Ö/U-reservens anrop, EN gång per basvarv efter produktloopen.

    Produkterna registrerar bara kandidater; kön väljer högst tre anrop för
    hela varvet (aldrig kontrollerad → äldst kontroll → närmast spelstopp).
    När varje produkt anropade själv tog stryktipset/europatipset hela
    budgeten och senare Topptipset-omgångar stängde utan en enda kontroll
    (statusauditen 2026-09-24, fynd C3). Reserven är presentation och får
    aldrig fälla varvet."""
    try:
        from app import pool_reserve
        store = Storage()
        try:
            report = pool_reserve.run_queue(store, varv)
        finally:
            store.close()
    except Exception as exc:  # noqa: BLE001
        print(f"Ö/U-reserv FEL {type(exc).__name__}: {exc}")
        return
    if report["candidates"]:
        print(pool_reserve.summary_line(report))


def _settle_recent(store: Storage, ss: SvenskaSpel, product: str,
                   max_draws: int = 5) -> None:
    """PH1: framåtriktad settlement — nyss avgjorda omgångar skrivs till det
    immutabla facitlagret i samma varv (budgeterat; får aldrig fälla varvet).
    Därefter PH3-settling av frysta system + PH2-features för närtidsomgångar."""
    try:
        from app import pool_settlement
        rep = pool_settlement.settle_recent(store, ss, product,
                                            max_draws=max_draws)
        if rep.get("ok"):
            print(f"{product}: settlement för {rep['ok']} avgjord(a) omgång(ar).")
    except Exception as e:  # noqa: BLE001
        print(f"{product}: settlement hoppade över ({e})")
    try:
        from app import pool_dataset, pool_system_ledger
        srep = pool_system_ledger.settle_pending(store)
        if srep.get("settled"):
            print(f"{product}: {srep['settled']} systemfacit satta (PH3).")
        pool_dataset.build_recent(store, product)
    except Exception as e:  # noqa: BLE001
        print(f"{product}: PH2/PH3-efterarbete hoppade över ({e})")
    try:
        n = _settle_played(store, product)
        if n:
            print(f"{product}: {n} spelad(e) kupong(er) settlade.")
    except Exception as e:  # noqa: BLE001
        print(f"{product}: kupongfacit hoppade över ({e})")


def _settle_played(store: Storage, product: str) -> int:
    """Sätt facit på VERKLIGT spelade kuponger vars omgång är färdigsettlad.

    Facit = settlementlagrets officiella utfall per eventNumber (samma kanon
    som PH3 — körs EFTER settle_recent i samma varv, inget extra SvS-anrop).
    Utdelningen tas ur publicerade belopp per vinnare (`pool_payout_tier`) —
    kupongen låg i potten, så beloppen inkluderar den redan. Ingen
    utspädningskorrigering; den hör till PH3:s kontrafaktiska system.
    """
    from app import pool_played
    n = 0
    for coupon in pool_played.open_coupons(store):
        if coupon["product"] != product:
            continue
        tiers = {int(c): (w, a) for c, w, a in store.conn.execute(
            "SELECT correct, winners, amount FROM pool_payout_tier "
            "WHERE product=? AND draw_number=? AND correct IS NOT NULL",
            (product, coupon["draw_number"]))}
        if not tiers:
            continue          # vinstplanen är inte publicerad än — vänta
        if pool_played.settle(store, coupon, tiers).get("settled"):
            n += 1
    return n


def _pool_pit_freeze(store: Storage, ss: SvenskaSpel, product: str, draw,
                     sharp_result: Optional[dict] = None,
                     now: Optional[dt.datetime] = None,
                     varv=None) -> None:
    """PH2: omsättnings-/jackpottserie. PH3: frys benchmarksystem när ett
    horisontfönster (T−3 h / T−20 min) öppnats. Får aldrig fälla varvet.

    `now` injiceras bara av tester; i drift läser frysningen väggklockan på
    samma ställe som tidigare (direkt före bygget)."""
    try:
        from app import pool_dataset, pool_settlement, pool_system_ledger
        from app import pool_sharp_freshness
        from app import steam as steam_mod
        pool_dataset.record_svs_capture(store, draw)
        if sharp_result:
            # Idempotent (INSERT OR IGNORE på PK med fetched_at): cmd_snapshot
            # har normalt redan bokfört samma capture direkt efter hämtningen.
            pool_dataset.record_sharp_capture(
                store, product, draw, sharp_result)
        # Shadowspåret får ALDRIG stoppa den ordinarie PIT-/systemfrysningen.
        # Import, modellfit och skrivning isoleras därför från PH2/PH3-flödet.
        try:
            from app import pool_strength_shadow
            strength = pool_strength_shadow.capture_due(
                store, product, draw, sharp_result, now=now)
            if strength.get("captured"):
                print(f"{product} omg {draw.draw_number}: "
                      f"{strength['captured']} styrke-shadowrader "
                      f"({strength['horizon']}, "
                      f"{strength['eligible']} eligible).")
        except Exception as e:  # noqa: BLE001 — shadow får aldrig fälla system
            print(f"{product}: styrke-shadow hoppade över ({e})")
        jackpot_source = "missing"
        jackpot = None
        try:
            jackpot = ss.get_jackpot(product, draw.draw_number)
            if jackpot is not None:
                jackpot_source = "verified_endpoint"
        except Exception:  # noqa: BLE001 — jackpotfel får inte stoppa frysningen
            jackpot_source = "endpoint_error"
        pool_dataset.record_draw_snapshot(
            store, product, draw.draw_number, draw.net_sale, jackpot,
            jackpot_source=jackpot_source)
        # pool-draw-risk-v2: väntar en frysning (PH3 eller spelai) hämtas
        # Kambis Ö/U för matcherna utan Pinnacle-total FÖRE frysningens klocka,
        # så att observationen ligger före as-of. Egen try: reserven får
        # aldrig stoppa frysningen (den bygger då med 32 %-gränsen).
        try:
            from app import pool_reserve
            from app import spelai
            from app.spelai import indata as spelai_pending
            pre_now = now or dt.datetime.now(dt.timezone.utc)
            if (pool_system_ledger.freeze_pending(store, product, draw, pre_now)
                    or (spelai.AKTIV
                        and spelai_pending.capture_pending(store, product, draw))):
                pre_sharp, _ = pool_sharp_freshness.fresh_sharp(
                    store, product, draw.draw_number, pre_now)
                refreshed = pool_reserve.refresh_for_build(
                    store, product, draw, pre_sharp, varv=varv, now=pre_now)
                if refreshed["calls"] or refreshed["unserved"]:
                    print(f"{product} omg {draw.draw_number}: Ö/U inför bygget "
                          f"{refreshed}")
        except Exception as e:  # noqa: BLE001
            print(f"{product} omg {draw.draw_number}: Ö/U inför bygget FEL "
                  f"{type(e).__name__}: {e}")
        # Frysningens klocka: SAMMA tid bedömer sharp-färskheten och stämplar
        # frysningen (frozen_at/lag). Läses där freeze_due tidigare läste den.
        freeze_now = now or dt.datetime.now(dt.timezone.utc)
        # pool-sharp-freshness-v1: ett för gammalt pris eller ett vars länk
        # observerats tappad efter priset får inte in i PH3-bygget.
        sharp, stale = pool_sharp_freshness.fresh_sharp(
            store, product, draw.draw_number, freeze_now)
        try:
            from app import pool_reserve
            reserve_totals = pool_reserve.build_totals(
                store, product, draw.draw_number, freeze_now)
        except Exception as e:  # noqa: BLE001
            print(f"{product}: Ö/U-reserven kunde inte läsas ({e})")
            reserve_totals = {}
        movement = steam_mod.movement_with_steam(
            store, product, draw.draw_number, stale=stale)
        # spel-ai-kompisen: spara indatapaketet (samma färska draw, sharp,
        # movement och jackpot som PH3) när en spelai-horisont är due. Inga
        # byggen och inga subprocesser — spelai-tick gör resten. FÖRE PH3:s
        # byggen, så att 30m-paketet når tabellen sekunder efter
        # observationen; egen try, så det aldrig kan fälla PH3-frysningen.
        try:
            from app import spelai
            from app.spelai import indata as spelai_indata
            got = spelai_indata.capture_due(
                store, product, draw, sharp, movement, jackpot=jackpot,
                jackpot_source=jackpot_source, now=freeze_now,
                sharp_stale=stale, reserve_totals=reserve_totals) if spelai.AKTIV else {}
            if got.get("captured"):
                print(f"{product} omg {draw.draw_number}: spelai-indata "
                      f"{', '.join(got['captured'])}.")
        except Exception as e:  # noqa: BLE001
            print(f"{product}: spelai-indata hoppade över "
                  f"({type(e).__name__}: {e})")
        rep = pool_system_ledger.freeze_due(
            store, product, draw, sharp, movement, jackpot=jackpot,
            jackpot_source=jackpot_source, now=freeze_now,
            sharp_stale=stale, reserve_totals=reserve_totals,
            code_version=pool_settlement._git_hash())  # noqa: SLF001
        if rep.get("frozen"):
            print(f"{product} omg {draw.draw_number}: "
                  f"{rep['frozen']} systemfrysning(ar) (PH3).")
    except Exception as e:  # noqa: BLE001
        print(f"{product}: systemfrysning hoppade över "
              f"({type(e).__name__}: {e})")


# förtätning: när spelstopp närmar sig är sena oddsrörelser guld — snapshotta
# var 5:e minut i stället för launchd-intervallets var 30:e
DENSE_WITHIN_H = 2.0      # börja förtäta när någon omgång stänger inom 2 h
DENSE_SLEEP_S = 300       # 5 min mellan varven i tätläget
DENSE_BUDGET_S = 1500     # håll på i max 25 min, sedan tar nästa launchd-körning vid
POOL_BASE_INTERVAL_MIN = 30


def _any_horizon_window_open(now=None, store=None) -> bool:
    """Är något horisontfönster öppet för NÅGON öppen omgång?

    Avgör om varvets enda Pinnacle-hämtning får förbigå dubbeltrafikspärren.
    Beslutet tas FÖRE första produkten: annars hann produkt 1 bli överhoppad
    medan produkt 3 tvingade fram hämtningen, och bara den fick captures.
    Läser `draws`-tabellen (synkad av föregående varv) — fönstren är minst
    20 minuter breda, så ett varv gammalt tillstånd räcker."""
    from app import pool_dataset
    owned = store is None
    store = store if store is not None else Storage()
    try:
        rows = store.conn.execute(
            "SELECT reg_close_time FROM draws WHERE state='Open' "
            "AND reg_close_time IS NOT NULL").fetchall()
    finally:
        if owned:
            store.close()
    return any(pool_dataset.horizon_window_open(row[0], now) for row in rows)


def _spelai_pending(now: dt.datetime, store: Storage | None = None,
                    product: str | None = None) -> list[dict]:
    """Facitsidans öppna fönster utan indatapaket (`indata.pending_windows`).
    Får aldrig fälla poolvarvet: ett fel ger en tom lista."""
    from app import spelai
    if not spelai.AKTIV:
        return []
    owned = store is None
    try:
        from app.spelai import indata as spelai_indata
        store = store if store is not None else Storage()
        try:
            return spelai_indata.pending_windows(store, now, product)
        finally:
            if owned:
                store.close()
    except Exception as exc:  # noqa: BLE001
        print(f"spelai-fönster: kontrollen misslyckades ({type(exc).__name__}: {exc})")
        return []


# OMFÖRSÖK FÖR FACITFÖNSTER (beslut driften-2026-12-17-missat-topptipset).
# 30m-fönstret [T−35, T−30] rymmer EN femminuterstick, och ett missat paket
# bakfylls aldrig. Topptipset-familjen saknar listnings-API och scannar ~12
# omgångsnummer per varv (Stryk/Europa: ett anrop), så ett kort nätavbrott
# fäller den oftare — Extra 1893 missades 2026-12-16 när ticken 18:57Z fick
# DNS-fel. En produkt som föll görs därför om inom samma tick, bara medan ett
# av dess facitfönster är öppet och saknar paket. Fönster- och frysregeln är
# oförändrade (capture_due prövar observationstiden). Budgeten är kort: radarn
# efter pool-ticken är räknad mot ungefär en minut, och omförsöket kostar
# bara när en produkt redan fallit inne i ett fönster.
FACIT_RETRY_PAUSE_S = 15
FACIT_RETRY_BUDGET_S = 60


def _retry_for_facit(failed: list[str], varv, *, clock=None,
                     sleep=None) -> dict[str, float | None]:
    """Gör om fallna produkter med öppet facitfönster; {produkt: timmar}."""
    clock = clock or (lambda: dt.datetime.now(dt.timezone.utc))
    sleep = sleep or time.sleep
    started = clock()
    remaining = list(failed)
    done: dict[str, float | None] = {}
    while remaining:
        windows = [w for w in _spelai_pending(clock())
                   if w["product"] in remaining]
        if not windows:
            break
        deadline = min(started + dt.timedelta(seconds=FACIT_RETRY_BUDGET_S),
                       max(w["end"] for w in windows))
        if clock() + dt.timedelta(seconds=FACIT_RETRY_PAUSE_S) > deadline:
            break
        sleep(FACIT_RETRY_PAUSE_S)
        for product in sorted({w["product"] for w in windows},
                              key=remaining.index):
            try:
                done[product] = cmd_snapshot(product, varv=varv)
                remaining.remove(product)
                print(f"{product}: omförsök för facitfönster lyckades.")
            except Exception as exc:  # noqa: BLE001
                print(f"{product}: omförsök för facitfönster FEL {exc}")
    return done


def _snapshot_all_pools() -> tuple[float | None, int]:
    """Ett komplett poolvarv; returnera närmaste stopp och antal lyckade spel."""
    min_hrs: float | None = None
    succeeded = 0
    failed: list[str] = []
    varv = sharp_service.VarvIndex(force=_any_horizon_window_open())
    for product in PRODUCTS:
        try:
            hrs = cmd_snapshot(product, varv=varv)
            succeeded += 1
        except Exception as exc:  # noqa: BLE001
            print(f"{product}: FEL {exc}")
            failed.append(product)
            hrs = None
        if hrs is not None:
            min_hrs = hrs if min_hrs is None else min(min_hrs, hrs)
    if failed:
        for hrs in _retry_for_facit(failed, varv).values():
            succeeded += 1
            if hrs is not None:
                min_hrs = hrs if min_hrs is None else min(min_hrs, hrs)
    _run_reserve_queue(varv)
    return min_hrs, succeeded


SETTLE_PASS_MAX_DRAWS = 2


def _settle_pass() -> None:
    """Billigt settlementvarv UTAN insamling — körs på varje femminuterstick.

    Ett basvarv kostar odds, streck, sharp och PIT-frysning för varje öppen
    omgång och är därför budgeterat till 30 minuter. Att settla en avgjord
    omgång kostar ett draw-anrop, och bara när den faktiskt är klar också ett
    result-anrop — och `settle_recent` frågar inte alls förrän radens egen
    `retry_after` passerats. Den kadensen har inget att göra med insamlingens,
    och det var att koppla ihop dem som gjorde facit segt: kvällens omgångar
    låg färdiga hos SvS medan vi väntade på nästa basvarv OCH på en
    6-timmarsbackoff.

    BUDGET: radarns 180 s är räknad mot att `pool-tick` tar upp till en minut
    före den. I tyst läge kostar det här varvet noll anrop (varje kandidats
    `retry_after` ligger i framtiden) och mäts till ~0,2 s. Taket är därför
    `SETTLE_PASS_MAX_DRAWS` per produkt i stället för basvarvets fem: fem
    produkter × två omgångar × ett draw-anrop ryms med marginal även när allt
    förfaller samtidigt. Höj det inte utan att räkna om marginalen.
    """
    with SvenskaSpel() as ss:
        store = Storage()
        try:
            for product in PRODUCTS:
                try:
                    _settle_recent(store, ss, product,
                                   max_draws=SETTLE_PASS_MAX_DRAWS)
                except Exception as exc:  # noqa: BLE001 — får aldrig fälla varvet
                    print(f"{product}: settlementvarv FEL {exc}")
        finally:
            store.close()


def pool_tick_due(last_run: Optional[dt.datetime],
                  next_close_h: Optional[float], *,
                  now: Optional[dt.datetime] = None, horizon_open: bool = False,
                  facit_pending: bool = False) -> bool:
    """Basvarv var 30:e minut, men varje 5-min tick inom två timmar.

    `facit_pending`: ett facitfönster (spelai 6h/30m) är öppet och saknar
    paket. 6h-fönstret är 30 min brett och rymde bara ETT basvarv; föll
    produkten i det varvet medan de andra lyckades flyttades basintervallet
    ändå fram och fönstret gick förlorat."""
    now = now or dt.datetime.now(dt.timezone.utc)
    if horizon_open or facit_pending:
        return True
    if next_close_h is not None and 0 <= next_close_h <= DENSE_WITHIN_H:
        return True
    if last_run is None:
        return True
    return (now - last_run).total_seconds() >= POOL_BASE_INTERVAL_MIN * 60


def _hours_to_next_pool_close(store: Storage,
                              now: Optional[dt.datetime] = None) -> Optional[float]:
    now = now or dt.datetime.now(dt.timezone.utc)
    hours = []
    for row in store.conn.execute(
            "SELECT reg_close_time FROM draws WHERE reg_close_time IS NOT NULL"):
        try:
            close = dt.datetime.fromisoformat(
                str(row[0]).replace("Z", "+00:00"))
            if close.tzinfo is None:
                close = close.replace(tzinfo=dt.timezone.utc)
        except (TypeError, ValueError):
            continue
        delta = (close.astimezone(dt.timezone.utc) - now).total_seconds() / 3600
        if delta >= 0:
            hours.append(delta)
    return min(hours) if hours else None


def _atg_pass(force: bool = False) -> dict:
    """ATG:s Big 9/SP96 (beslut driften-2026-10-24-big9-atg): eget varv med egen
    kadens (`atg.fetch_due`) och eget skyddsnät — får aldrig fälla poolvarvet.
    Big 9-omgångar inne i ett facitfönster lämnas till facitsidans paket."""
    from app import atg, spelai
    from app.spelai import big9 as spelai_big9
    try:
        store = Storage()
    except Exception as exc:  # noqa: BLE001
        print(f"atg: databasen gick inte att öppna ({exc})")
        return {"fel": str(exc)}
    try:
        report = atg.run_pass(
            store.conn, clock=lambda: dt.datetime.now(dt.timezone.utc), force=force,
            on_round=lambda conn, product, obs, now: spelai_big9.capture_due(
                conn, product, obs, now=now) if spelai.AKTIV else {})
    except Exception as exc:  # noqa: BLE001
        report = {"fel": f"{type(exc).__name__}: {exc}"}
    finally:
        store.close()
    if "skipped" in report:
        print(f"atg: {report['skipped']}")
    elif "fel" in report:
        print(f"atg: hämtningen misslyckades ({report['fel']})")
    else:
        captured = [f"{f['product']} {f['serial']} {','.join(f['facit']['captured'])}"
                    for f in report.get("facit", [])
                    if (f.get("facit") or {}).get("captured")]
        print(f"atg: {report['rounds']} omgångar ({report['open']} öppna), "
              f"{len(report['written'])} observationer ({report['reason']})"
              + (f"; spelai-indata {'; '.join(captured)}" if captured else ""))
    return report


def cmd_pool_tick() -> None:
    """Kort launchd-jobb som inte blockeras av Oddsets långa insamlingspass."""
    _atg_pass()
    now = dt.datetime.now(dt.timezone.utc)
    store = Storage()
    try:
        next_close_h = _hours_to_next_pool_close(store, now)
        raw_last = store.meta_get("pool_tick_last_run")
        try:
            last_run = (dt.datetime.fromisoformat(raw_last.replace("Z", "+00:00"))
                        if raw_last else None)
            if last_run is not None and last_run.tzinfo is None:
                last_run = last_run.replace(tzinfo=dt.timezone.utc)
        except (AttributeError, ValueError):
            last_run = None
        due = pool_tick_due(last_run, next_close_h, now=now,
                            horizon_open=_any_horizon_window_open(now, store),
                            facit_pending=bool(_spelai_pending(now, store)))
    finally:
        store.close()
    if not due:
        # Inget BASvarv — men facit väntar inte på insamlingen.
        print("pool: inget basvarv behövs denna tick — settlement körs ändå.")
        _settle_pass()
        return
    _, succeeded = _snapshot_all_pools()
    if not succeeded:
        print("pool: alla produkter misslyckades — nästa tick försöker igen.")
        return
    store = Storage()
    try:
        store.meta_set(
            # Väggklockans femminutersslot, inte jobbets sluttid. Därmed
            # driver ett 20-sekundersvarv inte basintervallet från 30 till 35.
            "pool_tick_last_run", now.replace(second=0, microsecond=0)
            .strftime("%Y-%m-%dT%H:%M:%SZ"))
    finally:
        store.close()


# FÖRTÄTNING INOM FEMMINUTERSJOBBET (2026-07-25). Budgeten är räknad, inte
# gissad: jobbet kör `pool-tick` FÖRE radarn, och det tar 0,3 s i strypt läge
# men kan ta upp mot en minut när ett basvarv behövs eller ett horisontfönster
# tvingar fram Pinnacle. 180 s ger två radarvarv (0 s och 120 s) som är klara
# efter ~122 s — med en minuts poolvarv framför slutar jobbet ~182 s in, alltså
# med två minuters marginal till nästa tick. 240 s hade gett tre varv men
# riskerat att krocka i värsta fallet.
# Effektiv radarkadens: ~2 min inne i jobbet, 3 min över jobbgränsen.
LIVE_DENSE_BUDGET_S = 180
LIVE_DENSE_INTERVAL_S = 120


def _live_pass(store) -> tuple[dict, dict]:
    from app import flashscore, fotmob
    # FLASHSCORE ÄR RADARNS ANKARE (Samans beslut 2026-08-01, mätt samma dag:
    # xG där FotMob bara hade skott eller ingenting). FotMob är andra ögat.
    # SOFASCORE ÄR URKOPPLAD UR RADARN sedan 2026-08-06 — den rapporterade
    # xG som 0.0 i stället för att utelämna det, vilket är värre än att sakna
    # data: nollan ser ut som en mätning. Uppmätt Paide–SK Rapid samma kväll:
    # Sofascore 0.0/0.0 mot Flashscores 0.09/0.81. Sofascore samlar
    # OFÖRÄNDRAT resultat, modellstatistik och frånvaro på sina egna vägar.
    # Källorna är helt separerade: egna klienter, egna tabeller, xG blandas
    # aldrig — och ingen får fälla den andras varv, därav var sitt skyddsnät.
    try:
        fs = flashscore.collect(store)
    except Exception as e:  # noqa: BLE001
        fs = {"error": f"{type(e).__name__}: {str(e)[:60]}"}
    if fs.get("error"):
        print(f"flashscore: hoppade över ({fs['error']})")
    else:
        print(f"flashscore: {fs['live']} matcher i våra ligor · "
              f"{fs['saved']} captures med statistik"
              + (f" · {fs['skipped']} över taket" if fs.get("skipped") else "")
              + (f" · {len(fs['partial_errors'])} matchfel"
                 if fs.get("partial_errors") else ""))
    if not fotmob.is_enabled():
        fm = {"live": 0, "saved": 0, "skipped": 0, "disabled": True}
        print("fotmob: avstängd (401 sedan 2026-12-01; FOTMOB_ENABLED=1 slår på)")
    else:
        try:
            fm = fotmob.collect(store)
        except Exception as e:  # noqa: BLE001
            fm = {"error": f"{type(e).__name__}: {str(e)[:60]}"}
        if fm.get("error"):
            print(f"fotmob: hoppade över ({fm['error']})")
        else:
            print(f"fotmob: {fm['live']} matcher i våra ligor · "
                  f"{fm['saved']} captures med statistik"
                  + (f" · {fm['skipped']} över taket" if fm.get("skipped") else ""))
    # Spara bara FÖRSTA förekomsten per match × signaltyp × nivå. Eventuellt
    # live-Ö/U hämtas här, medan matchen fortfarande är öppen, och ligger i ett
    # eget shadowlager — aldrig i prematch-tabellen oddset_odds.
    try:
        from app.live_signal_ledger import capture_signals
        signals = capture_signals(store)
        if signals["saved"] or signals["errors"]:
            print(f"radar-ledger: {signals['saved']} nya signalnivåer · "
                  f"{signals['priced']} med live-Ö/U"
                  # per-rad-fel får ALDRIG vara tysta: en kandidat som felar
                  # deterministiskt skulle annars tappas varv efter varv
                  # utan ett enda spår i launchd-loggen
                  + (f" · {len(signals['errors'])} fel: "
                     + ", ".join(signals["errors"][:3])
                     if signals["errors"] else ""))
    except Exception as e:  # noqa: BLE001 — ledgern får aldrig fälla radarn
        print(f"radar-ledger: hoppade över "
              f"({type(e).__name__}: {str(e)[:60]})")
    # Settla stängda serier EFTER varvets captures (DB-only, shadow, append-
    # once — omkörningar är no-ops). Ett settlefel får ALDRIG fälla
    # insamlingen, därav try/except. Steget ligger INNE i _live_pass så att
    # tester som mockar varvet aldrig kan nå produktions-DB:n av misstag.
    try:
        from app.live_settlement import settle_moments
        settle = settle_moments(store)
        if settle["settled"]:
            print(f"radar-settle: {settle['settled']} ögonblick settlade · "
                  f"{settle['open_series']} öppna serier väntar")
    except Exception as e:  # noqa: BLE001 — shadow fäller inget spelbart
        print(f"radar-settle: hoppade över "
              f"({type(e).__name__}: {str(e)[:60]})")
    try:
        from app.live_signal_ledger import settle_signals
        signal_settle = settle_signals(store, refresh_recent=True)
        if signal_settle["settled"]:
            print(f"radar-ledger: {signal_settle['settled']} signaler fick "
                  "slutresultat")
    except Exception as e:  # noqa: BLE001 — shadow fäller inget spelbart
        print(f"radar-ledger-settle: hoppade över "
              f"({type(e).__name__}: {str(e)[:60]})")
    return fs, fm


def cmd_live_tick(dense_seconds: int = LIVE_DENSE_BUDGET_S,
                  interval: int = LIVE_DENSE_INTERVAL_S,
                  sleep=time.sleep) -> None:
    """Shadow-varv för live-radarn, med EGEN förtätning inom femminutersjobbet.

    Varför bara radarn förtätas (uppmätt 2026-07-25):
    * Radarns källor är färska — FotMob svarar `max-age=10` och Sofascore live
      är sekundfärsk. Här ger tätare pollning verkligen ny information.
    * Pinnacle gör det INTE: bulk-endpointen är CDN-cachad `max-age=905`, så
      anrop oftare än ~15 min returnerar exakt samma objekt. Att förtäta
      poolvarvet eller Oddset-varvet till 2 minuter hade alltså kostat trafik
      utan att ge en enda ny prispunkt.
    * Streck rör sig långsamt och PIT-horisonterna har 45/45/10 minuters
      tolerans — de behöver inte tätare klocka, de behöver rätt tidsstämpel.

    Förtätningen sker INNE i jobbet (samma mönster som `snapshot-smart`) i
    stället för genom ett tätare launchd-intervall: ingen plist behöver ändras,
    och budgeten garanterar att vi slutar före nästa tick.

    Den upphör direkt när det inte finns någon match värd att visa — annars
    hade vi bränt 30 anrop varannan minut på matcher som ändå döljs.
    """
    from app import live_radar
    started = time.monotonic()
    # Antalet varv räknas ur budgeten i stället för att bara läsas av
    # väggklockan: en loop som ENBART termineras av att tiden går är omöjlig
    # att testa och snurrar för evigt om klockan står still. Väggklockan finns
    # kvar som backstopp om ett varv drar över.
    max_varv = 1 + (dense_seconds // interval if interval > 0 else 0)
    varv = 0
    while varv < max_varv:
        varv += 1
        store = Storage()
        try:
            _live_pass(store)
            visible = len(live_radar.payload(store).get("matches") or [])
        finally:
            store.close()
        if visible == 0:
            print("live-radar: inga matcher med chansdata — ingen förtätning.")
            return
        elapsed = time.monotonic() - started
        if varv >= max_varv or elapsed + interval > dense_seconds:
            print(f"live-radar: {varv} varv på {int(elapsed)}s "
                  f"(budget {dense_seconds}s, intervall {interval}s).")
            return
        sleep(interval)


# Sofascore står kvar i den HISTORISKA dubblettjakten trots att den kopplats ur:
# `oddset_live_capture` bär historiken, och rapporten är retrospektiv. Den
# skriver inga nya rader och kan alltså inte återinföra källan i visningen.
LIVE_CAPTURE_TABLES = {"flashscore": "oddset_live_flashscore",
                       "fotmob": "oddset_live_fotmob",
                       "sofascore": "oddset_live_capture"}


def format_link_gaps(store, hours: int = 24, limit: int = 30) -> str:
    """Providerpar som SANNOLIKT är samma match men inte länkar.

    Fem namnfall upptäcktes på ett dygn genom att Saman såg dubbletter i UI:t
    (LAFC/Galaxy, IFK, KFUM, PSV, Lyon m.fl.). Det är fel ordning: en dubblett
    kostar inte bara ett extra kort, den delar odds och facit mellan två rader
    så matchen bidrar med NOLL till blindkohorten.

    TVÅ regler sedan 2026-08-05, båda med samma hink (liga + avspark):

    1. NAMNLIKHET på båda sidor. Likheten mäts nu på `live_norm_team`, alltså
       samma normaliserade namn som länken använder. Tidigare mättes den på rå
       `norm_team`, så Flashscores landsetikett sänkte likheten under tröskeln
       och plockade bort just de par regeln fanns för: `Mjällby (Swe)` ↔
       `Mjällby AIF` fick 0,70 mot tröskeln 0,72 fast namnen är identiska.
    2. FÖRÄLDRALÖSA rader. En rad som inte länkar till NÅGON rad hos den andra
       providern i samma hink är misstänkt oavsett hur namnen ser ut. Det är
       den enda regel som fångar `Lyon` ↔ `Olympique Lyonnais` (likhet 0,36) —
       namnlikhet kan aldrig hitta ett par som inte liknar varandra.
       Hinken måste vara SMÅ på båda sidor: en träningsmatchtimme där
       Flashscore har en match och Sofascore 48 säger ingenting.
    """
    import collections
    import difflib
    from app import live_radar
    from app.live_radar import live_norm_team

    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    tables = (("flashscore", "oddset_live_flashscore", "flashscore_id"),
              ("fotmob", "oddset_live_fotmob", "fotmob_id"),
              ("sofascore", "oddset_live_capture", "event_id"))
    series: dict[str, list[dict]] = {}
    for label, table, id_key in tables:
        rows = store.conn.execute(
            f"SELECT {id_key} id, home, away, league, start_at, "
            f"MAX(captured_at) last FROM {table} WHERE captured_at >= ? "
            "GROUP BY 1", (since,)).fetchall()
        series[label] = [dict(r) for r in rows]

    def kickoff(row: dict) -> str:
        return (row.get("start_at") or "").replace("Z", "")[:16]

    def near(a: str, b: str) -> float:
        return difflib.SequenceMatcher(
            None, live_norm_team(a), live_norm_team(b)).ratio()

    def linked(a: dict, b: dict) -> bool:
        """Anropar radarns EGEN länkning i stället för att härma den.

        Detektorn speglade tidigare reglerna för hand och hamnade efter varje
        gång länkningen fick ett steg till: först körde den bara strikta
        `_same_team`, sedan bara kontextregeln — och listade båda gångerna par
        som i verkligheten länkade utmärkt. Rapporten blev brus som skickade
        Saman på aliasjakt efter par som redan fungerade.

        Med `_linked_series` kan de inte glida isär. `b` skickas som enda
        kandidat, vilket är precis frågan rapporten ställer: skulle de här två
        raderna länkas? Liga och avspark är redan lika inom hinken.
        """
        return live_radar._linked_series(a, [[b]]) is not None

    def similarity(a: dict, b: dict) -> float:
        return max(min(near(a["home"], b["home"]), near(a["away"], b["away"])),
                   min(near(a["home"], b["away"]), near(a["away"], b["home"])))

    gaps = []
    labels = list(series)
    for i, left in enumerate(labels):
        for right in labels[i + 1:]:
            buckets = collections.defaultdict(lambda: ([], []))
            for row in series[left]:
                if kickoff(row):
                    buckets[(row["league"], kickoff(row))][0].append(row)
            for row in series[right]:
                if kickoff(row):
                    buckets[(row["league"], kickoff(row))][1].append(row)
            for lefts, rights in buckets.values():
                if not lefts or not rights:
                    continue
                # Bara rader UTAN motpart är dubblettkandidater. En rad som
                # redan länkar syns som ett kort, inte som två.
                orphan_l = [a for a in lefts
                            if not any(linked(a, b) for b in rights)]
                orphan_r = [b for b in rights
                            if not any(linked(a, b) for a in lefts)]
                # Ensamhet är bevis bara i en hink som ANNARS länkar. Att båda
                # providrarna täcker samma slate vid samma avspark är det som
                # gör "en kvar på varje sida" till samma match. Utan en enda
                # bekräftad länk är hinken lika gärna två skilda matcher som
                # råkar starta samtidigt (Lyn–Sogndal vs Egersund–Sandnes Ulf).
                corroborated = len(lefts) > len(orphan_l)
                small = (corroborated
                         and len(orphan_l) <= 2 and len(orphan_r) <= 2)
                for a in orphan_l:
                    for b in orphan_r:
                        score = similarity(a, b)
                        if score >= 0.72:
                            gaps.append((score, "likhet", left, right, a, b))
                        elif small:
                            gaps.append(
                                (score, "ensam", left, right, a, b))
    gaps.sort(reverse=True, key=lambda item: item[0])
    out = [f"OLÄNKADE PROVIDERPAR — senaste {hours} h "
           "(samma liga + avspark: hög namnlikhet ELLER ensam utan motpart)",
           ""]
    if not gaps:
        return "\n".join(out + ["  inga — alla samtidiga matcher länkar."])
    for score, reason, left, right, a, b in gaps[:limit]:
        out.append(f"  {score:.2f} {reason:7} [{a['league']} {kickoff(a)}]")
        out.append(f"        {left:11} {a['home']!r} – {a['away']!r}")
        out.append(f"        {right:11} {b['home']!r} – {b['away']!r}")
    out += ["", f"  {len(gaps)} par. Lägg bekräftade i LIVE_TEAM_ALIASES "
                "(kanonisk form = den i oddset_results),",
            "  bekräftat OLIKA klubbar i LIVE_TEAM_REJECTED."]
    return "\n".join(out)


def format_source_health(store, hours: int = 6) -> str:
    """Läs kontrollhistoriken: kördes källan, vad såg den, sparade den något?

    Latest-state-tabellen kan inte svara på det (den skriver över sig själv),
    därav `oddset_source_health_log`. Varvkolumnen gör en utebliven kontroll
    synlig som ett hål i stället för som tystnad.
    """
    from app.live_radar import LIVE_SOURCES

    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)) \
        .strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = store.oddset_source_health_history(scope="live", since=since, limit=5000)
    out = [f"KÄLLHÄLSA live — senaste {hours} h (append-only kontrollhistorik)", ""]
    if not rows:
        return "\n".join(out + ["  inga kontroller registrerade i fönstret."])

    per_varv: dict[str, dict[str, dict]] = {}
    for r in rows:
        per_varv.setdefault(r["checked_at"][:16] + "Z", {})[r["source"]] = r
    out.append(f"  {'varv (UTC)':18} " + " ".join(f"{s:>12}" for s in LIVE_SOURCES))
    for varv in sorted(per_varv)[-24:]:
        cells = []
        for src in LIVE_SOURCES:
            r = per_varv[varv].get(src)
            cells.append("           —" if r is None
                         else f"{r['event_count']:>10}{' ✓' if r['ok'] else ' ✗'}")
        out.append(f"  {varv:18} " + " ".join(cells))
    out.append("")
    for src in LIVE_SOURCES:
        mine = [r for r in rows if r["source"] == src]
        if not mine:
            out.append(f"  {src:11} INGA kontroller — kördes aldrig i fönstret")
            continue
        fel = [r for r in mine if not r["ok"]]
        saved = store.conn.execute(
            f"SELECT COUNT(*) FROM {LIVE_CAPTURE_TABLES[src]} "
            "WHERE captured_at >= ?", (since,)).fetchone()[0]
        out.append(f"  {src:11} {len(mine):3} kontroller · {len(fel)} med fel · "
                   f"max {max(r['event_count'] for r in mine)} livematcher · "
                   f"{saved} captures sparade")
    fel_rader = [r for r in rows if not r["ok"]][:8]
    if fel_rader:
        out += ["", "  senaste fel:"]
        out += [f"    {r['checked_at']} {r['source']}: {r['error']}" for r in fel_rader]
    return "\n".join(out)


def cmd_snapshot_smart(max_seconds: int = DENSE_BUDGET_S) -> None:
    """Snapshotta alla produkter; om någon öppen omgång stänger inom
    DENSE_WITHIN_H timmar: fortsätt var 5:e minut tills tidsbudgeten är slut."""
    import time
    start = time.time()
    while True:
        min_hrs, _ = _snapshot_all_pools()
        if min_hrs is None or min_hrs > DENSE_WITHIN_H:
            break
        if time.time() - start + DENSE_SLEEP_S > max_seconds:
            break
        print(f"-- spelstopp om {min_hrs:.1f} h -> tätläge, ny mätning om {DENSE_SLEEP_S // 60} min --")
        time.sleep(DENSE_SLEEP_S)


def cmd_history(args: list[str]) -> None:
    draw_n, event_n = int(args[0]), int(args[1])
    sign = args[2] if len(args) > 2 else None
    store = Storage()
    try:
        rows = store.history("stryktipset", draw_n, event_n, sign)
    finally:
        store.close()
    if not rows:
        print("Ingen historik ännu — kör 'snapshot' några gånger först.")
        return
    for r in rows:
        print(f"  {r['fetched_at']}  {r['sign']}  odds {_fmt_odds(r['odds'])}  "
              f"streck {r['streck']}%")


def _print_system(s) -> None:
    print(f"\n{s.system_type.capitalize()} system | strategi: {s.strategy} | "
          f"budget {s.budget:.0f} kr")
    print(f"  Rader: {s.num_rows}   Kostnad: {s.cost:.0f} kr   ({s.note or ''})")
    if s.rule:
        print(f"  Reduceringsvillkor: {s.rule}")
    print(f"\n  {'#':>2} {'Match':<26} {'Roll':<14} Tecken")
    print("  " + "-" * 60)
    for p in s.picks:
        print(f"  {p.event_number:>2} {p.description[:26]:<26} {p.role:<14} "
              f"{'  '.join(p.signs)}   ({p.reason})")
    print()


def cmd_system(args: list[str], product: str) -> None:
    # rad <strategi> <budget> [reducerat]
    strategy = next((a for a in args if a in STRATEGIES), "medel")
    budget = next((float(a) for a in args if a.replace('.', '', 1).isdigit()), 100.0)
    reduced = "reducerat" in args or "red" in args
    # garanti: arg som "g12" eller "g11"
    guarantee = next((int(a[1:]) for a in args if a.startswith("g") and a[1:].isdigit()), 0)
    with SvenskaSpel() as ss:
        draw = ss.get_current_draw(product)
    if not draw:
        print("Ingen öppen omgång.")
        return
    from app import pool_sharp_freshness
    now = dt.datetime.now(dt.timezone.utc)
    store = Storage()
    try:
        # Rätt produkt (tidigare hårdkodat "stryktipset" även för Europa/
        # Topptipset) och samma färskhetsregel som appens bygge.
        sharp, stale = pool_sharp_freshness.fresh_sharp(
            store, product, draw.draw_number, now)
        movement = store.movement(product, draw.draw_number)
    finally:
        store.close()
    for event in sorted(stale):
        print(f"  Match {event}: {pool_sharp_freshness.explain(stale[event], now)}"
              " — priset används inte.")
    a = analyze_draw(draw, sharp, movement)
    if reduced and guarantee:
        s = build_guarantee_system(a, strategy, budget, guarantee=guarantee)
    elif reduced:
        s = build_reduced_system(a, strategy, budget)
    else:
        s = build_math_system(a, strategy, budget)
    _print_system(s)


def _winner_kappa(samples: list[tuple[int, float, float]],
                  confidence: float = 0.90,
                  bootstrap: int = 10_000,
                  seed: int = 20260716) -> tuple[float, float, float]:
    """Skatta faktisk/prognostiserad vinnartäthet med omgången som block.

    Under W_i ~ Poisson(kappa * lambda_i) är sum(W)/sum(lambda) MLE. En
    icke-parametrisk bootstrap över hela omgångar ger ett robustare intervall
    än Poisson-standardfel när poolspelarnas rader är överdispersa/klustrade.
    """
    import random

    valid = [(float(actual), float(predicted))
             for _, actual, predicted in samples
             if actual is not None and actual >= 0 and predicted > 0]
    if not valid:
        raise ValueError("κ kräver minst en omgång med positiv prognos.")
    estimate = sum(a for a, _ in valid) / sum(p for _, p in valid)
    if len(valid) == 1 or bootstrap <= 0:
        return estimate, estimate, estimate

    rng = random.Random(seed)
    n = len(valid)
    draws = []
    for _ in range(bootstrap):
        sample = [valid[rng.randrange(n)] for _ in range(n)]
        denom = sum(p for _, p in sample)
        if denom > 0:
            draws.append(sum(a for a, _ in sample) / denom)
    draws.sort()
    alpha = (1.0 - confidence) / 2.0
    lo = draws[max(0, int(alpha * len(draws)))]
    hi = draws[min(len(draws) - 1, int((1.0 - alpha) * len(draws)))]
    return estimate, lo, hi


def cmd_backtest(rest: list[str], product: str) -> None:
    """Kalibrera modellen mot avgjorda omgångar: backtest [antal] [produkt].

    Mäter (a) träffsäkerhet per värde-bucket (slår 'värdestreck' folkets streck?),
    (b) kryss-bias, (c) vinnar-kalibrering: faktiska vinnare på toppnivån vs
    oberoende-antagandets prognos (fält × Π folk-streck på facit-raden)."""
    import httpx
    from app.analysis import _fair_probs
    count = next((int(a) for a in rest if a.isdigit()), 25)
    SIGNS = ("1", "X", "2")
    BUCKETS = (("värde (kvot ≥1.08)", 1.08, 99.0),
               ("neutral (0.92–1.08)", 0.92, 1.08),
               ("överspelat (≤0.92)", 0.0, 0.92))
    rows: dict[str, list] = {b[0]: [] for b in BUCKETS}
    xs, kappas, done = [], [], 0
    odds_matches = calibration_matches = 0

    with SvenskaSpel() as ss:
        ds = ss.list_draws(product)
        nr = (min(d["draw_number"] for d in ds) - 1) if ds else None
        tried = 0
        while nr and done < count and tried < count * 3:
            tried += 1
            try:
                res = ss.get_result(product, nr)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (429, 509):
                    print(f"\n  Källans hastighetsgräns nådd efter {done} omgångar; "
                          "rapporterar delurvalet utan fler anrop.")
                    break
                raise
            this = nr
            nr -= 1
            if not res or not res.get("outcomes"):
                continue
            try:
                d = ss.get_draw(this, product)
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in (429, 509):
                    print(f"\n  Källans hastighetsgräns nådd efter {done} omgångar; "
                          "rapporterar delurvalet utan fler anrop.")
                    break
                continue
            except Exception:  # noqa: BLE001 — enstaka 500 från SvS, hoppa
                continue
            facit, skip = res["outcomes"], set(res.get("cancelled") or [])
            row_q, kappa_ok = 1.0, True
            for m in d.matches:
                if m.event_number in skip or m.event_number not in facit:
                    kappa_ok = False
                    continue
                f = facit[m.event_number]
                probs, src = _fair_probs(m.outcomes)
                calibration_matches += 1
                # bucket-statistik bara där riktiga odds finns (alla matcher har streck,
                # men SvS sätter inte odds på alla — hoppa över de odds-lösa)
                if src == "odds":
                    odds_matches += 1
                    for s in SIGNS:
                        p, st = probs[s], m.outcomes[s].streck
                        if p is None or not st:
                            continue
                        ratio = p / (st / 100.0)
                        for name, lo, hi in BUCKETS:
                            if lo <= ratio < hi:
                                rows[name].append((p, st / 100.0, 1.0 if s == f else 0.0))
                                break
                        if s == "X":
                            xs.append((p, st / 100.0, 1.0 if s == f else 0.0))
                qf = m.outcomes[f].streck
                if qf is None or qf <= 0:
                    kappa_ok = False
                else:
                    row_q *= qf / 100.0
            top = next((t for t in res["tiers"] if t["correct"] == len(d.matches)), None)
            turn = res.get("turnover") or d.net_sale
            if kappa_ok and top and turn and top.get("winners") is not None:
                pred = (turn / (d.row_price or 1.0)) * row_q
                kappas.append((this, top["winners"], pred))
            done += 1
            print(f"  omg {this} klar ({done}/{count})", end="\r")

    print(f"\n=== Backtest {product}: {done} avgjorda omgångar ===")
    coverage = odds_matches / calibration_matches if calibration_matches else 0.0
    print(f"Historisk odds-täckning: {odds_matches}/{calibration_matches} matcher "
          f"({coverage:.1%}).")
    if coverage < 0.80:
        print("  OBS: värde-/X-tabellen är endast diagnostik vid denna täckning; "
              "κ använder separata slutstreck och påverkas inte.")
    print(f"{'bucket':22} {'n':>6} {'modell-P':>9} {'folk-Q':>8} {'träff%':>8}")
    for name, *_ in BUCKETS:
        r = rows[name]
        if not r:
            continue
        n = len(r)
        print(f"{name:22} {n:6d} {sum(x[0] for x in r)/n*100:8.1f}% "
              f"{sum(x[1] for x in r)/n*100:7.1f}% {sum(x[2] for x in r)/n*100:7.1f}%")
    if xs:
        n = len(xs)
        print(f"\nKryss (X): modell {sum(x[0] for x in xs)/n*100:.1f}% · "
              f"folket {sum(x[1] for x in xs)/n*100:.1f}% · träffade {sum(x[2] for x in xs)/n*100:.1f}% (n={n})")
    if kappas:
        kappa, lo, hi = _winner_kappa(kappas)
        actual_total = sum(a for _, a, _ in kappas)
        predicted_total = sum(p for _, _, p in kappas)
        print(f"\nVinnar-kalibrering toppnivån (n={len(kappas)}): "
              f"κ̂={kappa:.2f}, 90 % blockbootstrap [{lo:.2f}..{hi:.2f}].")
        print(f"  Summa faktiska vinnare {actual_total:.0f} mot prognos "
              f"{predicted_total:.1f}; κ̂ = Σ faktiska / Σ prognos.")
        if len(kappas) < 30:
            print("  Under 30 kompletta omgångar ⇒ endast diagnostik, inget runtime-beslut.")
        elif lo <= 1.0 <= hi:
            print("  Intervallet innehåller 1,00 ⇒ ingen säker produktkorrektion ännu.")
        else:
            direction = "underskattar" if kappa > 1 else "överskattar"
            print(f"  Oberoendemodellen {direction} vinnartätheten systematiskt.")
        worst = sorted(kappas, key=lambda t: abs(t[1] - t[2]) / max(1.0, t[2]), reverse=True)[:3]
        for nr_, a, p in worst:
            print(f"  omg {nr_}: faktiskt {a} vinnare vs prognos {p:.1f}")


def cmd_fdbacktest(rest: list[str]) -> None:
    """Backtesta BESLUTSREGELN (grön kvot ≥1.08 / röd ≤0.92) mot football-data.co.uk.

    Översättning till fasta odds: Pinnacle (sharp, devigad med power) spelar
    rollen som 'marknaden' och B365 (soft, rekreationspengar) som 'folket'.
    Kvot = P_sharp / P_soft. Mäter träff% och ROI om man satsar 1 enhet till
    soft-oddset på gröna tecken — exakt analogen till att spela värdetecken."""
    import csv
    import io
    from pathlib import Path
    import httpx
    from app.analysis import _power_probs

    seasons = [a for a in rest if a.isdigit() and len(a) == 4] or ["2324", "2425"]
    divs = ("E0", "E1", "D1", "SP1", "I1", "F1")
    cache = Path("data/fd")
    cache.mkdir(parents=True, exist_ok=True)
    SIGNMAP = {"1": "H", "X": "D", "2": "A"}
    BUCKETS = (("grön (kvot ≥1.08)", 1.08, 99.0),
               ("neutral (0.92–1.08)", 0.92, 1.08),
               ("röd (≤0.92)", 0.0, 0.92))
    stats = {b[0]: {"n": 0, "hit": 0, "pnl": 0.0, "ps": 0.0, "pb": 0.0} for b in BUCKETS}
    matches = 0

    with httpx.Client(timeout=30, headers={"User-Agent": "Mozilla/5.0"},
                      follow_redirects=True) as client:
        for se in seasons:
            for dv in divs:
                f = cache / f"{se}_{dv}.csv"
                if not f.exists():
                    r = client.get(f"https://www.football-data.co.uk/mmz4281/{se}/{dv}.csv")
                    if r.status_code != 200:
                        print(f"  {se}/{dv}: kunde inte hämtas ({r.status_code})")
                        continue
                    f.write_bytes(r.content)
                for row in csv.DictReader(io.StringIO(f.read_text(errors="replace"))):
                    ftr = (row.get("FTR") or "").strip()
                    if ftr not in ("H", "D", "A"):
                        continue
                    # stängning mot stängning i första hand, annars pre-close-paret
                    def _odds(pre, close):
                        try:
                            o = {s: float(row.get(close.replace("?", k)) or 0)
                                 for s, k in SIGNMAP.items()}
                            if all(v > 1 for v in o.values()):
                                return o
                            o = {s: float(row.get(pre.replace("?", k)) or 0)
                                 for s, k in SIGNMAP.items()}
                            return o if all(v > 1 for v in o.values()) else None
                        except (ValueError, TypeError):
                            return None
                    sharp = _odds("PS?", "PSC?")
                    soft = _odds("B365?", "B365C?")
                    if not sharp or not soft:
                        continue
                    matches += 1
                    p_sharp = _power_probs({s: 1.0 / o for s, o in sharp.items()})
                    p_soft = _power_probs({s: 1.0 / o for s, o in soft.items()})
                    for s in ("1", "X", "2"):
                        ratio = p_sharp[s] / p_soft[s] if p_soft[s] else None
                        if not ratio:
                            continue
                        for name, lo, hi in BUCKETS:
                            if lo <= ratio < hi:
                                st = stats[name]
                                won = SIGNMAP[s] == ftr
                                st["n"] += 1
                                st["hit"] += won
                                st["pnl"] += (soft[s] - 1.0) if won else -1.0
                                st["ps"] += p_sharp[s]
                                st["pb"] += p_soft[s]
                                break

    print(f"\n=== football-data-backtest: {matches} matcher "
          f"({', '.join(seasons)} · {', '.join(divs)}) ===")
    print("Satsar 1 enhet till SOFT-oddset (B365) på varje tecken i bucketen:")
    print(f"{'bucket':22} {'n':>6} {'sharp-P':>8} {'soft-P':>8} {'träff%':>7} {'ROI':>8}")
    for name, *_ in BUCKETS:
        st = stats[name]
        if not st["n"]:
            continue
        print(f"{name:22} {st['n']:6d} {st['ps']/st['n']*100:7.1f}% "
              f"{st['pb']/st['n']*100:7.1f}% {st['hit']/st['n']*100:6.1f}% "
              f"{st['pnl']/st['n']*100:+7.1f}%")
    print("\nTolkning: neutral-bucketens ROI ≈ bokens marginal (baslinjen, ca −5 till −7 %)."
          "\nGrön klart över baslinjen + träff% över soft-P = beslutsregeln hittar riktigt"
          "\nvärde; röd klart under = överspelade tecken är gift. I poolspel finns ingen"
          "\nbokmarginal att äta upp — där räcker det att slå folket.")


def cmd_modeldata() -> None:
    """Tvinga uppdatering av modellens dataunderlag (resultat/xG/Elo) + visa fit
    och identitets-granskningen (namn som inte kanoniserats, kvarvarande
    datum-dubbletter) — förslag i stället för tysta beslut."""
    from app import oddset_data, oddset_model
    store = Storage()
    try:
        rep = oddset_data.refresh_all(store, force=True)
        print("data:", rep)
        for lg in sorted(oddset_data.MODEL_LEAGUES):
            audit: dict = {}
            res = oddset_data.merged_results(store, lg, audit=audit)
            n_xg = sum(1 for r in res if r.get("xg_h") is not None)
            fit = oddset_model.fit_league(res)
            print(f"{lg}: {len(res)} resultat ({n_xg} med xG)", end="")
            if fit:
                top = sorted(fit["teams"].items(),
                             key=lambda kv: -kv[1]["att"] / kv[1]["def"])[:3]
                print(f" · hemmafördel {fit['home_adv']} · bäst: "
                      + ", ".join(f"{t} (a{v['att']}/f{v['def']})" for t, v in top))
            else:
                print(" · för lite data för fit")
            for link in audit.get("fuzzy_links", []):
                print(f"    ⚠ overifierad fuzzy-länk: '{link['source_name']}' → "
                      f"'{link['target_name']}' (likhet {link['sim']}, "
                      f"{link['matches']} matcher, verified={link['verified']}) "
                      f"→ lägg i TEAM_ALIAS/meta oddset_alias:{lg} efter kontroll")
            for link in audit.get("rejected_links", []):
                print(f"    ✗ verifierat skilda lag: '{link['source_name']}' ≠ "
                      f"'{link['target_name']}' (likhet {link['sim']}, "
                      f"{link['matches']} matcher, verified={link['verified']})")
            for u in audit.get("unmatched", []):
                print(f"    ⚠ okopplat namn: '{u['name']}' — förslag '{u['suggestion']}' "
                      f"(likhet {u['sim']}, {u.get('matches', 1)} matcher) "
                      f"→ lägg i TEAM_ALIAS/meta oddset_alias:{lg} efter kontroll")
            for d in audit.get("date_dups", []):
                print(f"    ⚠ datum-dubblett kvar: {d['pair']} {d['dates']} ({d['note']})")
    finally:
        store.close()


def _print_oddset_report(rep: dict) -> None:
    for key, st in rep["leagues"].items():
        age = st.get("pinnacle_cache_age_s")
        age_text = f" p-age={age / 60:.1f}m" if age is not None else " p-age=?"
        print(f"{key:14} pinnacle={st['pinnacle']:3d} kambi={st['kambi']:3d} "
              f"nya rader={st['saved_rows']}{age_text}")
    v = rep.get("value")
    if v:
        gated = f", {v['gated']} stoppade av notisvakten" if v.get("gated") else ""
        print(f"värde: {v.get('logged', 0)} loggade, {v.get('pushed', 0)} pushade, "
              f"{v.get('closings', 0)} stängda{gated}")
    be = rep.get("betexplorer")
    if be:
        stop = f", stopp: {be['stopped']}" if be.get("stopped") else ""
        listed = ", ".join(f"{k} {n}" for k, n in (be.get("listed") or {}).items())
        print(f"Betexplorer: {be['matches']} av {be['due']} matcher, "
              f"{be['fixtures']} fixtursidor, {be['calls']} anrop{stop}"
              + (f" (1X2 listad: {listed})" if listed else ""))
    for err in rep["errors"]:
        print(f"  ⚠ {err}")


def cmd_oddset(deep: bool = True) -> float | None:
    """Hämta odds för Oddset-ligorna (Pinnacle + Kambi + sidoböcker).
    deep=False = snabbvarv (A1): bara ligor med avspark inom snabbfönstret,
    Pinnacle + böckernas 1X2 + SvS-deep för 3h-matcherna. Returnerar timmar
    till nästa avspark."""
    from app import oddset
    store = Storage()
    try:
        leagues = None if deep else oddset.fast_leagues(store)
        if not deep and not leagues:
            return oddset.hours_to_next_start(store)
        rep = oddset.collect(store, leagues=leagues, deep=deep)
        _print_oddset_report(rep)
        return oddset.hours_to_next_start(store)
    finally:
        store.close()


def cmd_smart(max_seconds: int = DENSE_BUDGET_S) -> None:
    """Ett Oddset-pass: fullt varv, därefter lätta 4-minutersvarv nära avspark.

    Poolspelen ägs av det separata `pool-tick`-jobbet. Ett tungt Oddset-varv
    kan därmed inte skapa det återkommande 31-minutershål som tappade m20.
    """
    import time
    from app import oddset
    start = time.time()
    try:
        odd_h = cmd_oddset(deep=True)
    except Exception as e:  # noqa: BLE001
        print(f"oddset: FEL {e}")
        odd_h = None
    odd_at = time.time()

    while True:
        # klockan tickar mellan varven — räkna ner utan nya anrop
        odd_left = None if odd_h is None else odd_h - (time.time() - odd_at) / 3600
        odd_hot = odd_left is not None and odd_left <= oddset.FAST_WITHIN_H
        if not odd_hot:
            break
        sleep_s = oddset.FAST_SLEEP_S
        if time.time() - start + sleep_s > max_seconds:
            break
        why = "avspark om %.1f h" % odd_left
        print(f"-- {why} -> nytt varv om {sleep_s // 60} min --")
        time.sleep(sleep_s)
        try:
            odd_h = cmd_oddset(deep=False)
        except Exception as e:  # noqa: BLE001
            print(f"oddset: FEL {e}")
        odd_at = time.time()



def cmd_spelai_tick() -> int:
    """Facitsidans schemaläggare (launchd com.saman.spelai.schema, var 60:e s).

    Läser in agentens utkorg, fryser standard och agentens förslag ur
    poolvarvets indatapaket (agenten i sandbox), markerar missade fönster,
    rättar, skickar notiser, lägger och rättar livekassans fiktiva spel (fas E),
    lämnar rapporterna i agentens chatt och kör godkända driftsättningar.
    Kör aldrig parallellt med sig själv."""
    import fcntl
    import json as _json
    from app import pool_settlement
    from app.spelai import chattbud, driftsattning, notis, sandbox, schemalaggare, tillstand
    store = Storage()
    lock_path = store.db_path.parent / "spelai-tick.lock"
    try:
        with open(lock_path, "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("spelai-tick: föregående tick kör fortfarande — hoppar över.")
                return 0
            cfg = sandbox.AgentConfig.from_env(store.db_path)
            report = schemalaggare.tick(
                store, runner=sandbox.runner_for(cfg), clock=tillstand.now_utc,
                sender=None, topic_name=notis.topic(),
                code_version=pool_settlement._git_hash(),  # noqa: SLF001
                chatt_runner=chattbud.claude_runner(),
                live_runner=sandbox.live_runner_for(cfg),
                drift_miljo=driftsattning.Miljo())
    finally:
        store.close()
    if report.get("fel"):
        print(f"spelai-tick: {report['fel']}")
        return 1

    def _nagot(value) -> bool:
        if isinstance(value, dict):
            return any(_nagot(v) for k, v in value.items() if k != "pausad")
        if isinstance(value, (list, tuple)):
            return bool(value)
        if isinstance(value, bool):
            return False
        if isinstance(value, (int, float)):
            return value > 0
        return value is not None

    # Varje minut i launchd-loggen: skriv bara när något hänt.
    if _nagot(report):
        stamp = tillstand.iso(tillstand.now_utc())
        print(f"[{stamp}] spelai-tick: "
              + _json.dumps(report, ensure_ascii=False, default=str))
    return 0


def cmd_spelai_roller() -> int:
    """Rollkörningar (fas F, launchd com.saman.spelai.roller var 5:e min).

    1. Speglar agentens repo till GitHub (högst var 10:e min, eget lås).
       launchd startar ingen ny instans medan en körs, så under en lång
       rollkörning (upp till 40 min) väntar spegeln till nästa varv.
    2. Med rollåset: städar avbrutna körningar och kör HÖGST EN due-körning
       (`claude -p` som rollen, inom taket); före en veckogenomgång tas
       skärmbilderna. Skriver i loggen bara när något hänt."""
    import fcntl
    import json as _json
    from app import vakt as _vakt
    from app.spelai import roller, schema as spelai_schema, skarmbilder, spegel, tillstand
    store = Storage()
    data = store.db_path.parent
    report: dict = {}
    try:
        conn = store.conn
        if not spelai_schema.tables_exist(conn):
            print("spelai-roller: spelai-tabellerna saknas — kör scripts/migrera_spelai.py")
            return 1
        with open(data / "spelai-spegel.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass
            else:
                try:
                    got = spegel.spegla(conn, now=tillstand.now_utc())
                except Exception as exc:  # noqa: BLE001 — spegeln får inte stoppa rollerna
                    got = {"fel": f"{type(exc).__name__}: {exc}"[:300]}
                if got:
                    report["spegel"] = got
        with open(data / "spelai-roller.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                pass       # en rollkörning pågår — tyst, den syns när den slutat
            else:
                got = roller.tick(conn, now_fn=tillstand.now_utc,
                                  runner=roller.claude_runner(),
                                  vakt_path=_vakt.default_status_path(),
                                  skarmbild_fn=skarmbilder.ta)
                if got:
                    report["roller"] = got
    finally:
        store.close()
    if report:
        stamp = tillstand.iso(tillstand.now_utc())
        print(f"[{stamp}] spelai-roller: "
              + _json.dumps(report, ensure_ascii=False, default=str))
    return 0


def cmd_spelai_testnotis(rest: list) -> int:
    """Skicka en testnotis med beslutssidans länk och bokför den i journalen
    (beslut koordinatorn-2026-10-16-notislank). `inbox-id` länkar till posten."""
    import json as _json
    from app.spelai import notis, tillstand
    inbox_id = int(rest[0]) if rest else None
    store = Storage()
    try:
        detail = notis.testnotis(store.conn, now=tillstand.now_utc(),
                                 topic_name=notis.topic(), inbox_id=inbox_id)
    finally:
        store.close()
    print(_json.dumps(detail, ensure_ascii=False))
    return 0 if detail["skickad"] else 1


def cmd_spelai_genomfor() -> int:
    """Besvarade beslut genomförs automatiskt (app/spelai/genomforande.py,
    launchd com.saman.spelai.genomfor var 2:a min). En session åt gången:
    fil-låset hålls hela sessionen, och launchd startar ingen ny instans medan
    en körs. Skriver i loggen bara när något hänt."""
    import fcntl
    import json as _json
    from app.spelai import genomforande, schema as spelai_schema, tillstand
    store = Storage()
    data = store.db_path.parent
    report: dict = {}
    try:
        conn = store.conn
        if not spelai_schema.tables_exist(conn):
            return 0
        with open(data / "spelai-genomfor.lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 0
            stadade = genomforande.stada_avbrutna(conn, now=tillstand.now_utc())
            if stadade:
                report["stadade"] = stadade
            got = genomforande.kor(conn, now=tillstand.now_utc)
            if got:
                report["genomforande"] = got
    finally:
        store.close()
    if report:
        stamp = tillstand.iso(tillstand.now_utc())
        print(f"[{stamp}] spelai-genomfor: "
              + _json.dumps(report, ensure_ascii=False, default=str))
    return 0


def cmd_mandag(rest: list[str]) -> int:
    """Måndagsrundan (docs/poolmodell-x5.md): rapport ur databasen och därefter en
    Claude-session som bara får läsa. launchd: måndagar 08:00."""
    import argparse
    import fcntl
    from app import mandag_analys, pool_mandag
    parser = argparse.ArgumentParser(prog="cli.py mandag")
    parser.add_argument("--utan-analys", action="store_true", help="bara rapporten")
    parser.add_argument("--utan-omspel", action="store_true", help="hoppa över omspelet")
    args = parser.parse_args(rest)
    store = Storage(read_only=True)
    try:
        katalog = pool_mandag.folder(store)
        katalog.mkdir(parents=True, exist_ok=True)
        with open(katalog / ".lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                print("mandag: en runda pågår redan.")
                return 0
            rapport = pool_mandag.save(
                store, pool_mandag.build(store, with_replay=not args.utan_omspel))
            print(f"mandag: rapport {rapport}")
            if args.utan_analys:
                return 0
            svar = mandag_analys.kor(rapport)
            print(f"mandag: analys {svar}")
            return 0 if svar["status"] == "klar" else 1
    finally:
        store.close()


def cmd_mandag_sql(rest: list[str]) -> int:
    """Läsfråga för måndagsanalysen. Skrivningar nekas av SQLite."""
    import sqlite3
    from app import mandag_analys
    store = Storage(read_only=True)
    try:
        print(mandag_analys.sql(store.conn, " ".join(rest)))
        return 0
    except (sqlite3.Error, sqlite3.Warning) as exc:
        print(f"fel: {exc}")
        return 1
    finally:
        store.close()


def cmd_mandag_omspel(rest: list[str]) -> int:
    """Spela om avgjorda omgångar med andra reglage, för måndagsanalysen."""
    import argparse
    import itertools
    from app import pool_mandag
    tal = lambda text: [float(v) for v in text.split(",") if v.strip()]
    parser = argparse.ArgumentParser(prog="cli.py mandag-omspel")
    parser.add_argument("--spel", choices=("8", "13"), default="8")
    parser.add_argument("--k", type=tal, default=[0.5])
    parser.add_argument("--krympning", type=tal, default=[None])
    parser.add_argument("--kryss", type=tal, default=[None])
    parser.add_argument("--rader", type=int)
    parser.add_argument("--dagar", type=int, default=pool_mandag.REPLAY_DAYS)
    parser.add_argument("--minuter", type=float, default=pool_mandag.REPLAY_MINUTES)
    args = parser.parse_args(rest)
    arms = [pool_mandag.arm(k, w, x, args.rader)
            for k, w, x in itertools.product(args.k, args.krympning, args.kryss)]
    store = Storage(read_only=True)
    try:
        rows = pool_mandag.replay(store, dt.datetime.now(dt.timezone.utc), args.dagar,
                                  arms=arms, minutes=args.minuter, families=(args.spel,))
    finally:
        store.close()
    std = lambda v: "std" if v is None else v
    print("k\tkrympning\tkryss\trader\tomg\tlovat\tvart\tutfall\tfulla\tvantat\tskillnad_vart\tt")
    for r in rows:
        print("\t".join(str(v) for v in (
            r["k"], std(r["w"]), std(r["kryss"]), r["rows"], r["rounds"], r["promised"], r["worth"],
            r["actual"], r["full"], r["full_expected"], r["worth_diff"], r["worth_t"])))
    return 0


def cmd_vakt(rest: list[str]) -> int:
    """Driftvakten (app/vakt.py, docs/vakt.md): deterministiska kontroller av
    källprov, jobb, backendloggar, driftkopia, tester, disk och experiment.
    Inga anrop till datakällor; databasen öppnas skrivskyddad. Skriver
    <data>/vakt/vakt.json + en rad i vakt-logg.jsonl. launchd: var 30:e min."""
    import argparse
    import fcntl
    from pathlib import Path
    from app import vakt
    parser = argparse.ArgumentParser(prog="cli.py vakt")
    parser.add_argument("--tester-nu", action="store_true",
                        help="kör testsviten nu i stället för en gång per natt")
    parser.add_argument("--utan-tester", action="store_true",
                        help="kör aldrig testsviten i den här körningen")
    parser.add_argument("--utan-fetch", action="store_true",
                        help="ingen git fetch (jämför mot befintlig origin/main)")
    parser.add_argument("--data", type=Path, help="datakatalog (loggar, källprov)")
    parser.add_argument("--db", type=Path, help="databas (öppnas skrivskyddad)")
    parser.add_argument("--repo", type=Path, help="driftkopians rot (git, dist)")
    parser.add_argument("--status-dir", type=Path,
                        help="var vakt.json skrivs (standard <data>/vakt)")
    args = parser.parse_args(rest)
    data_dir = args.data or vakt.DATA_DIR
    status_dir = args.status_dir or (data_dir / "vakt" if args.data
                                     else vakt.default_status_dir())
    status_dir.mkdir(parents=True, exist_ok=True)
    # En körning åt gången: launchd överlappar inte, men en manuell
    # `--tester-nu` kan krocka med schemat.
    with open(status_dir / ".vakt.lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("vakten kör redan — hoppar över")
            return 0
        status = vakt.run(data_dir=data_dir, db_path=args.db, repo=args.repo,
                          status_dir=status_dir, fetch=not args.utan_fetch,
                          tests=True if args.tester_nu else
                          False if args.utan_tester else None)
        vakt.write_status(status, status_dir)
    print(vakt.format_status(status, verbose=sys.stdout.isatty()))
    return 0


def main() -> None:
    args = sys.argv[1:]
    cmd = args[0] if args else "show"
    valid = set(PRODUCTS)   # alla slugs inkl topptipsetstryk/-extra
    product = next((a for a in args[1:] if a in valid), "stryktipset")
    rest = [a for a in args[1:] if a not in valid]
    if cmd == "show":
        cmd_show(product)
    elif cmd == "spikar":
        cmd_spikar(product)
    elif cmd == "snapshot":
        cmd_snapshot(product)
    elif cmd == "snapshot-smart":
        secs = next((int(a) for a in rest if a.isdigit()), None)
        cmd_snapshot_smart(secs if secs is not None else 1500)
    elif cmd == "pool-tick":
        cmd_pool_tick()
    elif cmd == "atg":
        report = _atg_pass(force="--tvinga" in rest)
        sys.exit(1 if "fel" in report else 0)
    elif cmd == "live-tick":
        # live-tick [budget_s] [intervall_s]; budget 0 = ett enda varv
        nums = [int(a) for a in rest if a.isdigit()]
        cmd_live_tick(nums[0] if nums else LIVE_DENSE_BUDGET_S,
                      nums[1] if len(nums) > 1 else LIVE_DENSE_INTERVAL_S)
    elif cmd == "radar-settle":
        from app.live_settlement import format_settle, settle_moments
        store = Storage()
        try:
            print(format_settle(settle_moments(store)))
        finally:
            store.close()
    elif cmd == "radar-facit":
        from app.live_settlement import facit, format_facit
        store = Storage()
        try:
            print(format_facit(facit(store)))
        finally:
            store.close()
    elif cmd == "history":
        cmd_history(rest)
    elif cmd in ("rad", "system"):
        cmd_system(rest, product)
    elif cmd == "backtest":
        cmd_backtest(rest, product)
    elif cmd == "fdbacktest":
        cmd_fdbacktest(rest)
    elif cmd == "oddset":
        cmd_oddset(deep="light" not in rest)
    elif cmd == "smart":
        secs = next((int(a) for a in rest if a.isdigit()), None)
        cmd_smart(secs if secs is not None else DENSE_BUDGET_S)
    elif cmd == "modeldata":
        cmd_modeldata()
    elif cmd == "teamdata":
        from app import oddset_data, oddset_schedule
        store = Storage()
        try:
            if "backfill" in rest or "force" in rest:
                leagues = {arg for arg in rest if arg in oddset_data.SOFA_UT} or None
                print("team-events:", oddset_schedule.refresh(
                    store, force="force" in rest, backfill="backfill" in rest,
                    leagues=leagues))
            print(oddset_schedule.format_coverage(oddset_schedule.coverage(store)))
        finally:
            store.close()
    elif cmd == "v2audit":
        from app import oddset_v2
        store = Storage()
        try:
            if "backfill" in rest:
                print("features:", oddset_v2.backfill_features(store))
            print(oddset_v2.format_audit(oddset_v2.audit(store)))
        finally:
            store.close()
    elif cmd == "v2backtest":
        from app import oddset_v2, oddset_v2_model
        store = Storage()
        try:
            if "proxy" in rest:
                from app import oddset_v2_proxy
                proxy = oddset_v2_proxy.build_historical_proxy(store)
                print("proxy coverage:", proxy["coverage"])
                walk = oddset_v2_model.nested_walk_forward(
                    proxy["rows"], horizon="proxy_close")
                print(oddset_v2_model.format_report(
                    oddset_v2_model.evaluation_report(
                        walk, "historical_closing_upper_bound")))
            else:
                dataset = oddset_v2.build_dataset(store)["rows"]
                for horizon in ("h24", "h3", "m20"):
                    rows = [row for row in dataset
                            if row["split"] == "development" and
                            row["research_ready"]]
                    walk = oddset_v2_model.nested_walk_forward(rows, horizon=horizon)
                    print(oddset_v2_model.format_report(
                        oddset_v2_model.evaluation_report(
                            walk, "live_development")))
        finally:
            store.close()
    elif cmd == "gater":
        from app import gater
        store = Storage()
        try:
            print(gater.format_report(gater.report(store)))
        finally:
            store.close()
    elif cmd == "kallhalsa":
        from app import oddset_health
        from app.pool_health import format_report as format_pool_health
        from app.pool_health import report as pool_health_report
        store = Storage()
        try:
            timmar = next((int(a) for a in rest if a.isdigit()), 6)
            print(format_source_health(store, hours=timmar))
            print("\n" + oddset_health.format_report(oddset_health.report(store)))
            from app.pool_health import BACKUP_STATUS_PATH, VAKT_STATUS_PATH
            print("\n" + format_pool_health(pool_health_report(
                store, backup_status_path=BACKUP_STATUS_PATH,
                vakt_status_path=VAKT_STATUS_PATH)))
        finally:
            store.close()
    elif cmd == "lanklucka":
        store = Storage()
        try:
            timmar = next((int(a) for a in rest if a.isdigit()), 24)
            print(format_link_gaps(store, hours=timmar))
        finally:
            store.close()
    elif cmd == "betexplorer-matning":
        # Beslut driften-2026-11-06-betexplorer-per-bok: beskrivande mätning,
        # läser bara (mode=ro), beslutar inget.
        from app import betexplorer_matning
        since = next((rest[i + 1] for i, a in enumerate(rest[:-1]) if a == "--sedan"), None)
        store = Storage(read_only=True)
        try:
            print(betexplorer_matning.format_report(
                betexplorer_matning.compare(store, since=since)))
        finally:
            store.close()
    elif cmd == "v22audit":
        from app import oddset_v22
        store = Storage()
        try:
            print(oddset_v22.format_audit(oddset_v22.audit(store)))
        finally:
            store.close()
    elif cmd == "oddsetbacktest":
        import json as _json
        from app import oddset_backtest
        use_xg = "xg" in rest
        pool = "pool" in rest
        lgs = [a for a in (rest or []) if a not in ("xg", "pool")] \
            or ["allsvenskan", "eliteserien"]
        store = Storage()
        try:
            temperatures = {}
            for lg in lgs:
                try:
                    temperatures[lg] = float(_json.loads(
                        store.meta_get(f"oddset_cal:{lg}") or "{}"
                    ).get("t") or 1.0)
                except (ValueError, TypeError):
                    temperatures[lg] = 1.0
        finally:
            store.close()
        for lg in lgs:
            extra = ("superettan",) if pool and lg == "allsvenskan" else ()
            preds = oddset_backtest.run_league(lg, use_store_xg=use_xg,
                                               pool_extra=extra)
            tag = (" +xG" if use_xg else "") + (" +pool" if extra else "")
            oddset_backtest.print_report(
                lg + tag, oddset_backtest.report(
                    preds, temperature=temperatures[lg]))
    elif cmd == "oddsetcalibrate":
        import datetime as _dt
        import json as _json
        from app import oddset_backtest
        store = Storage()
        try:
            # MLS tillagd 2026-08-07: den är vår MEST lönsamma marknad
            # (+5,13 % close-EV på 117 flaggor) men ärvde Allsvenskans
            # temperatur. Superettan och OBOS kan INTE kalibreras — `FD_URLS`
            # har inga stängningsodds för dem, så de ärver poolens huvudliga
            # (`FIT_POOLS`) med flit. Det är designen, inte en lucka.
            #
            # Europaligorna tillagda 2026-08-07 när de kom in i MODEL_LEAGUES.
            # De kan kalibreras: de klassiska säsongsfilerna bär samma
            # stängningsodds (PSCH/MaxCH/AvgCH) som landsfilerna — backtestet
            # kunde bara inte läsa formatet förrän `_fetch_texts` fanns. De
            # körs UTAN matarliga: poolning försämrade logloss i alla fyra.
            for lg, extra in (("allsvenskan", ("superettan",)),
                              ("eliteserien", ()),
                              ("mls", ()),
                              ("premier_league", ()),
                              ("serie_a", ()),
                              ("la_liga", ()),
                              ("bundesliga", ())):
                preds = oddset_backtest.run_league(lg, use_store_xg=True,
                                                   pool_extra=extra)
                t, ll, ll1 = oddset_backtest.fit_temperature(preds)
                store.meta_set(f"oddset_cal:{lg}", _json.dumps(
                    {"t": t, "logloss": ll, "logloss_t1": ll1, "n": len(preds),
                     "at": _dt.datetime.now(_dt.timezone.utc)
                     .strftime("%Y-%m-%dT%H:%M:%SZ")}))
                print(f"{lg}: T={t} (logloss {ll} vs {ll1} vid T=1, n={len(preds)}) — sparad")
        finally:
            store.close()
    elif cmd == "spelai-tick":
        sys.exit(cmd_spelai_tick())
    elif cmd == "spelai-roller":
        sys.exit(cmd_spelai_roller())
    elif cmd == "spelai-genomfor":
        sys.exit(cmd_spelai_genomfor())
    elif cmd == "spelai-testnotis":
        sys.exit(cmd_spelai_testnotis(rest))
    elif cmd == "vakt":
        cmd_vakt(rest)
    elif cmd == "mandag":
        sys.exit(cmd_mandag(rest))
    elif cmd == "mandag-sql":
        sys.exit(cmd_mandag_sql(rest))
    elif cmd == "mandag-omspel":
        sys.exit(cmd_mandag_omspel(rest))
    elif cmd == "xgbackfill":
        from app import oddset_data
        store = Storage()
        try:
            print("backfill:", oddset_data.xg_backfill(store))
        finally:
            store.close()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
