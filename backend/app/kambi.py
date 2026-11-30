"""Svenska Spels sportsbok (Oddset) drivs av **Kambi** — publikt offering-API utan auth.

  GET /offering/v2018/svenskaspel/listView/{ligaväg}.json   -> events + 1X2 ("Fulltid")
  GET /offering/v2018/svenskaspel/betoffer/event/{id}.json  -> alla marknader per match

Odds i milliodds (1420 = 1.42), linjer i milli (2500 = 2.5). Lagnamn på svenska.
Portad från vm-projektet (world_cup_2026) men generaliserad till ligavägar.
Inofficiellt CDN-API — kan ändras utan förvarning.
"""
from __future__ import annotations

from typing import Optional

import httpx

BASE_TPL = "https://eu-offering-api.kambicdn.com/offering/v2018/{op}"
BASE = BASE_TPL.format(op="svenskaspel")   # bakåtkompatibelt default
HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
PARAMS = {"lang": "sv_SE", "market": "SE"}

# HTTP `Age` ur senaste lyckade svar (0 = huvudet saknas). Uppmätt 2026-07-26:
# Kambi skickar inget Age-huvud i dag — fältet är defensivt (samma mönster som
# Pinnacles last_age_s) så observationstiden förblir ärlig om CDN-beteendet ändras.
last_age_s = 0


def _age_s(r) -> int:
    try:
        return max(0, int(r.headers.get("age") or 0))
    except (TypeError, ValueError):
        return 0
# Fler svenska Kambi-operatörer (verifierade 2026-07-12): expektse (Expekt), atg (ATG).
# Kambis event-id:n är globala — samma match har samma id hos alla operatörer.


def _milli(o: Optional[float]) -> Optional[float]:
    return round(o / 1000, 2) if o else None


def _main_pair(pairs: list[tuple]) -> Optional[dict]:
    """pairs: [(dec_a, dec_b, line_a)] -> huvudlinan (båda oddsen närmast jämnt 2.0)."""
    best, best_score = None, 1e9
    for da, db, line in pairs:
        if da is None or db is None:
            continue
        score = abs(da - 2) + abs(db - 2)
        if score < best_score:
            best, best_score = {"a": da, "b": db, "line": line}, score
    return best


def league_events(path: str, timeout: float = 25.0,
                  operator: str = "svenskaspel", strict: bool = False) -> list[dict]:
    """Matcher + 1X2 för en ligaväg (t.ex. 'football/sweden/allsvenskan').
    Returnerar [{id, home, away, start, odds{'1','X','2'}, suspended}]. Tom lista vid fel.

    `suspended` (2026-10-13, beslut granskaren-2026-10-11-kambi-suspended): True
    när Fulltid-erbjudandet är suspenderat eller något 1X2-utfall SYNS med en
    annan status än OPEN — samma två nivåer som `live_1x2`/`live_total`. Ett
    synligt men stängt pris är en observerad stängning, inget bekräftat pris.
    Oddsen följer med oförändrade (diagnostik); insamlingen avgör vad som sparas.
    """
    global last_age_s
    try:
        r = httpx.get(f"{BASE_TPL.format(op=operator)}/listView/{path}.json", params=PARAMS,
                      headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        last_age_s = _age_s(r)
        data = r.json()
    except Exception:  # noqa: BLE001 — best-effort för gamla direktanrop
        if strict:
            raise
        return []

    out: list[dict] = []
    for ev in data.get("events") or []:
        e = ev.get("event") or {}
        home, away = e.get("homeName"), e.get("awayName")
        if not home or not away:
            continue
        odds = {"1": None, "X": None, "2": None}
        suspended = False
        for bo in ev.get("betOffers") or []:
            if (bo.get("criterion") or {}).get("label") != "Fulltid":
                continue
            suspended = bool(bo.get("suspended"))
            for o in bo.get("outcomes") or []:
                t = o.get("type")
                if (t in ("OT_ONE", "OT_CROSS", "OT_TWO")
                        and o.get("status") not in (None, "OPEN")):
                    suspended = True
                if t == "OT_ONE":
                    odds["1"] = _milli(o.get("odds"))
                elif t == "OT_CROSS":
                    odds["X"] = _milli(o.get("odds"))
                elif t == "OT_TWO":
                    odds["2"] = _milli(o.get("odds"))
            break
        out.append({"id": str(e.get("id")), "home": home, "away": away,
                    "start": e.get("start"), "odds": odds, "suspended": suspended})
    return out


def _side(label: Optional[str], home: str, away: str) -> Optional[str]:
    """Klassa outcome-label som hemma/borta. Klubbnamn: exakt casefold först,
    sedan prefix-match (Kambi kortar ibland, 'Hammarby' vs 'Hammarby IF')."""
    if not label:
        return None
    lbl = label.strip().casefold()
    h, a = home.strip().casefold(), away.strip().casefold()
    # Exakt på BÅDA sidor före prefix (nattpasset 2026-11-30, B4): förut
    # prövades hemmalagets prefix före bortalagets exakta namn, så "Inter Turku"
    # borta mot "Inter" hemma klassades som hemma och handikappet vändes.
    if lbl == h and lbl != a:
        return "H"
    if lbl == a and lbl != h:
        return "A"
    if lbl == h == a:
        return None
    home_prefix = h.startswith(lbl) or lbl.startswith(h)
    away_prefix = a.startswith(lbl) or lbl.startswith(a)
    if home_prefix and away_prefix:
        return None                    # tvetydigt — gissa aldrig sidan
    if home_prefix:
        return "H"
    if away_prefix:
        return "A"
    return None


def event_markets(event_id: str, home: str, away: str, timeout: float = 25.0,
                  strict: bool = False, operator: str = "svenskaspel") -> dict:
    """Asian handicap + asiatisk total + hörnor (huvudlinan) för ett event.
    -> {'ah': {H,A,line}, 'ou': {O,U,line}} (nycklar bara när kompletta). Tom vid fel.

    `operator` (2026-07-25): basen var HÅRDKODAD till svenskaspel, så
    sidoböckerna hämtades bara på 1X2 — vi jämförde i praktiken SvS mot Pinnacle
    på mål och hörnor, vilket inte är mer än man gör manuellt. Kambi-operatörer
    delar event-id, och Expekt visade sig ge 141 betOffers på samma match som
    SvS 147, med identisk marknadsstruktur (Asian totalt, Asian handicap, Antal
    hörnor). Deep-marknader per bok är alltså bara en fråga om att fråga."""
    base = BASE_TPL.format(op=operator)
    global last_age_s
    try:
        r = httpx.get(f"{base}/betoffer/event/{event_id}.json", params=PARAMS,
                      headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        last_age_s = _age_s(r)
        bos = (r.json() or {}).get("betOffers") or []
    except Exception:  # noqa: BLE001
        if strict:
            raise
        return {}

    ah_pairs, ou_pairs = [], []
    cor: dict[float, dict] = {}                 # {linje: {'O': odds, 'U': odds}}
    for bo in bos:
        label = ((bo.get("criterion") or {}).get("label") or "").strip()
        # Ett suspenderat erbjudande eller ett icke-OPEN utfall är en observerad
        # stängning, aldrig ett pris att spara (nattpasset 2026-11-30, B4;
        # samma regel som 1X2 i league_events sedan 2026-10-13).
        if bo.get("suspended"):
            continue
        outs = [o for o in (bo.get("outcomes") or [])
                if o.get("status") in (None, "OPEN")]
        if label == "Antal hörnor":             # totala hörnor, alla linjer
            for o in outs:
                ln, od = o.get("line"), _milli(o.get("odds"))
                if ln is None or not od:
                    continue
                side = ("O" if o.get("type") == "OT_OVER"
                        else "U" if o.get("type") == "OT_UNDER" else None)
                if side:
                    cor.setdefault(ln / 1000, {})[side] = od
        elif label == "Asian handicap":
            by_line: dict[float, dict] = {}
            for o in outs:
                if o.get("line") is None:
                    continue
                side = _side(o.get("label"), home, away)
                if side:
                    # Gruppera på HEMMALAGETS signerade lina (B3): abs(line)
                    # blandade "Hemma −0,5" med "Hemma +0,5" i jämna matcher.
                    home_line = o["line"] if side == "H" else -o["line"]
                    by_line.setdefault(home_line, {})[side] = o
            for _, g in by_line.items():
                h, a = g.get("H"), g.get("A")
                if h and a:
                    ah_pairs.append((_milli(h.get("odds")), _milli(a.get("odds")),
                                     h.get("line") / 1000))
        elif label == "Asian totalt":
            by_line = {}
            for o in outs:
                if o.get("line") is None:
                    continue
                by_line.setdefault(o["line"], {})[o.get("type")] = o
            for line, g in by_line.items():
                ov, un = g.get("OT_OVER"), g.get("OT_UNDER")
                if ov and un:
                    ou_pairs.append((_milli(ov.get("odds")), _milli(un.get("odds")),
                                     line / 1000))

    res = {}
    ah = _main_pair(ah_pairs)
    ou = _main_pair(ou_pairs)
    co = _main_pair([(v["O"], v["U"], ln) for ln, v in cor.items()
                     if v.get("O") and v.get("U")])
    if ah:
        res["ah"] = {"H": ah["a"], "A": ah["b"], "line": ah["line"]}
    if ou:
        res["ou"] = {"O": ou["a"], "U": ou["b"], "line": ou["line"]}
    if co:
        res["cor"] = {"O": co["a"], "U": co["b"], "line": co["line"]}
    return res


def live_total(event_id: str, timeout: float = 8.0,
               strict: bool = False, operator: str = "svenskaspel") -> dict:
    """Öppen huvudlina för live Ö/U på fulltid.

    Kambi använder INTE prematchetiketten ``Asian totalt`` när matchen pågår.
    Liveflödet heter ``Antal mål`` / ``Total Goals`` och huvudlinan märks med
    taggen ``MAIN_LINE``. Suspension finns på TVÅ nivåer och båda spärras:
    betOffer-nivåns ``suspended``-flagga (verifierat i drift 2026-07-31 att
    utfallen kan stå kvar som ``OPEN`` under den) och utfallens ``status``.
    Ett synligt men suspenderat pris får aldrig bokföras som möjligt att rygga.

    Retur: ``{"ou": {...}}`` vid öppet pris; ``{"reason": "suspended"}`` när
    en stängning faktiskt OBSERVERADES (suspenderad offer eller icke-OPEN
    utfall) utan något spelbart par; ``{}`` när marknaden saknas eller bara
    är ofullständig — det är ingen observerad stängning.
    """
    base = BASE_TPL.format(op=operator)
    global last_age_s
    try:
        r = httpx.get(f"{base}/betoffer/event/{event_id}.json", params=PARAMS,
                      headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        last_age_s = _age_s(r)
        bos = (r.json() or {}).get("betOffers") or []
    except Exception:  # noqa: BLE001 — samma best-effort-kontrakt som övriga
        if strict:
            raise
        return {}

    pairs: list[tuple[float, float, float, bool]] = []
    saw_closed = False
    for offer in bos:
        criterion = offer.get("criterion") or {}
        label = (criterion.get("label") or "").strip()
        english = (criterion.get("englishLabel") or "").strip()
        tags = set(offer.get("tags") or [])
        if ((label != "Antal mål" and english != "Total Goals") or
                criterion.get("lifetime") != "FULL_TIME" or
                "OFFERED_LIVE" not in tags):
            continue
        # betOffer-nivåns suspension: utfallen kan ligga kvar som OPEN medan
        # hela erbjudandet är suspenderat (observerat live 2026-07-31) — ett
        # sådant pris går inte att rygga och får aldrig bli "captured".
        if offer.get("suspended"):
            saw_closed = True
            continue
        by_line: dict[float, dict] = {}
        for outcome in offer.get("outcomes") or []:
            line = outcome.get("line")
            if outcome.get("type") not in {"OT_OVER", "OT_UNDER"}:
                continue
            if line is None or outcome.get("status") != "OPEN":
                # ett Ö/U-utfall som SYNS men inte är OPEN är en observerad
                # stängning; en marknad som bara saknar par är det inte
                if outcome.get("status") not in (None, "OPEN"):
                    saw_closed = True
                continue
            side = outcome.get("type")
            by_line.setdefault(float(line) / 1000, {})[side] = outcome
        for line, sides in by_line.items():
            over, under = sides.get("OT_OVER"), sides.get("OT_UNDER")
            if not over or not under:
                continue
            over_odds = _milli(over.get("odds"))
            under_odds = _milli(under.get("odds"))
            if over_odds and under_odds:
                pairs.append((over_odds, under_odds, line,
                              "MAIN_LINE" in tags))
    if not pairs:
        # Suspenderad = en OBSERVERAD stängning (suspenderad offer eller ett
        # icke-OPEN Ö/U-utfall). En marknad som bara saknar ett komplett par
        # är inte en observerad stängning — den bokförs som not_offered
        # (M20-lärdomen: fabricera aldrig en observation).
        return {"reason": "suspended"} if saw_closed else {}
    main = [pair for pair in pairs if pair[3]] or pairs
    over, under, line, _tag = min(
        main, key=lambda pair: abs(pair[0] - 2) + abs(pair[1] - 2))
    return {"ou": {"O": over, "U": under, "line": line}}


def live_1x2(event_id: str, timeout: float = 8.0,
             operator: str = "svenskaspel") -> dict:
    """Öppet 1X2 på FULLTID — under matchen är det ett LIVEpris.

    Poolkupongens chansberäkning använder annars SvS statiska prematch-odds.
    De blir grovt fel så snart en match rullar: AIK–Örgryte låg 0–2 i halvtid
    med prematch 1,55 på AIK (≈60 %) medan Kambis livepris stod i 9,00 (≈10 %).

    Kriteriet är `Fulltid`/`Full Time` med `lifetime == FULL_TIME` — aldrig
    "Andra halvlek", "Nästa mål" eller 3-vägshandicap, som alla också har
    utfallen 1/X/2. Suspension spärras på båda nivåerna precis som i
    `live_total`: ett synligt men stängt pris är inget pris.

    Retur: ``{"1": odds, "X": odds, "2": odds}`` eller ``{}``.
    """
    base = BASE_TPL.format(op=operator)
    global last_age_s
    try:
        r = httpx.get(f"{base}/betoffer/event/{event_id}.json", params=PARAMS,
                      headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        last_age_s = _age_s(r)
        offers = (r.json() or {}).get("betOffers") or []
    except Exception:  # noqa: BLE001 — best-effort, som övriga klienter
        return {}

    want = {"OT_ONE": "1", "OT_CROSS": "X", "OT_TWO": "2"}
    for offer in offers:
        criterion = offer.get("criterion") or {}
        label = (criterion.get("label") or "").strip()
        english = (criterion.get("englishLabel") or "").strip()
        if ((label != "Fulltid" and english != "Full Time")
                or criterion.get("lifetime") != "FULL_TIME"
                or (offer.get("betOfferType") or {}).get("name") != "Match"):
            continue
        if offer.get("suspended"):
            continue
        prices: dict[str, float] = {}
        for outcome in offer.get("outcomes") or []:
            sign = want.get(outcome.get("type"))
            odds = outcome.get("odds")
            if sign and odds and outcome.get("status") == "OPEN":
                prices[sign] = odds / 1000
        if len(prices) == 3:
            return prices
    return {}


def live_events(timeout: float = 15.0, operator: str = "svenskaspel") -> list[dict]:
    """Alla pågående matcher: ``[{id, home, away, start, group}]``.

    Poolkupongernas matcher ligger till stor del UTANFÖR Oddsets tio ligor, så
    en slagning via `oddset_matches` täcker bara en bråkdel. Live-listan är ett
    enda anrop och når alla — Ettan, Elitettan, utländska serier.
    """
    base = BASE_TPL.format(op=operator)
    global last_age_s
    try:
        r = httpx.get(f"{base}/event/live/open.json", params=PARAMS,
                      headers=HEADERS, timeout=timeout)
        r.raise_for_status()
        last_age_s = _age_s(r)
        rows = (r.json() or {}).get("liveEvents") or []
    except Exception:  # noqa: BLE001
        return []
    out = []
    for row in rows:
        event = row.get("event") or {}
        if event.get("id") and event.get("homeName") and event.get("awayName"):
            out.append({"id": str(event["id"]), "home": event["homeName"],
                        "away": event["awayName"], "start": event.get("start"),
                        "group": event.get("group")})
    return out


def _heltal(value) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def live_lagen(timeout: float = 15.0, operator: str = "svenskaspel") -> dict[str, dict]:
    """Pågående fotbollsmatcher med Svenska Spels EGET matchläge (livekassan).

    Ett anrop: ``{event_id: {"minut", "period", "hemma_mal", "borta_mal"}}`` ur
    ``liveData``. Facitsidan skickar läget till agenten, som jämför det med
    Flashscores och avstår när ställningarna skiljer sig. Fel bubblar upp: utan
    en lyckad livelista läggs inga spel. Medvetet skild från `live_events`,
    som radarns versionerade prisprocess använder.
    """
    base = BASE_TPL.format(op=operator)
    global last_age_s
    r = httpx.get(f"{base}/event/live/open.json", params=PARAMS,
                  headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    last_age_s = _age_s(r)
    out: dict[str, dict] = {}
    for row in (r.json() or {}).get("liveEvents") or []:
        event = row.get("event") or {}
        if event.get("sport") != "FOOTBALL" or not event.get("id"):
            continue
        live = row.get("liveData") or {}
        clock = live.get("matchClock") or {}
        score = live.get("score") or {}
        out[str(event["id"])] = {"minut": _heltal(clock.get("minute")),
                                 "period": clock.get("periodId"),
                                 "hemma_mal": _heltal(score.get("home")),
                                 "borta_mal": _heltal(score.get("away"))}
    return out


def live_ou_lines(event_id: str, timeout: float = 8.0,
                  operator: str = "svenskaspel") -> list[dict]:
    """ALLA fulltidslinor för live Ö/U, öppna och stängda (livekassan).

    ``[{"line", "main", "O": {"odds", "open"}, "U": {"odds", "open"}}]``. Ett
    tecken är öppet bara när erbjudandet inte är suspenderat OCH utfallet är
    OPEN — samma två nivåer som `live_total`. Fel bubblar upp: livekassan
    bokför aldrig ett pris den inte observerat. Skild från `live_total`, som
    bara ger huvudlinan och ingår i radarns versionerade prisprocess.
    """
    base = BASE_TPL.format(op=operator)
    global last_age_s
    r = httpx.get(f"{base}/betoffer/event/{event_id}.json", params=PARAMS,
                  headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    last_age_s = _age_s(r)
    out: list[dict] = []
    for offer in (r.json() or {}).get("betOffers") or []:
        criterion = offer.get("criterion") or {}
        label = (criterion.get("label") or "").strip()
        english = (criterion.get("englishLabel") or "").strip()
        tags = set(offer.get("tags") or [])
        if ((label != "Antal mål" and english != "Total Goals") or
                criterion.get("lifetime") != "FULL_TIME" or
                "OFFERED_LIVE" not in tags):
            continue
        by_line: dict[float, dict] = {}
        for outcome in offer.get("outcomes") or []:
            if outcome.get("type") not in {"OT_OVER", "OT_UNDER"} or outcome.get("line") is None:
                continue
            by_line.setdefault(float(outcome["line"]) / 1000, {})[outcome["type"]] = outcome
        for line, sides in sorted(by_line.items()):
            entry = {"line": line, "main": "MAIN_LINE" in tags}
            for key, side in (("O", "OT_OVER"), ("U", "OT_UNDER")):
                outcome = sides.get(side)
                odds = _milli(outcome.get("odds")) if outcome else None
                if odds:
                    entry[key] = {"odds": odds,
                                  "open": (not offer.get("suspended") and
                                           outcome.get("status") == "OPEN")}
            if "O" in entry or "U" in entry:
                out.append(entry)
    return out
