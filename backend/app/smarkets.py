"""Smarkets — betting exchange, publikt REST-API utan auth eller nyckel.

Verifierat 2026-07-24. Fyra anrop räcker för en hel liga (allt batchbart):

  GET /v3/events/?type=football_match&state=upcoming&limit=1000
        -> alla kommande fotbollsevent; ligan ligger i `full_slug`
           (t.ex. /sport/football/sweden-allsvenskan/2026/07/25/...).
           SIDINDELAT sedan 2026-09-19 (mellan 16:00Z och 16:14Z): Smarkets
           ger högst 50 event per svar, sorterade på id, oavsett `limit`, och
           pekar vidare med `pagination.next_page`. Utan bläddring såg vi bara
           de 50 äldsta eventen, och från 2026-09-22 gav nästan alla ligor
           0 rader med ok-status. upcoming_events() följer därför sidorna.
  GET /v3/events/{id1,id2,...}/markets/     -> marknader, 1X2 = "Full-time result"
  GET /v3/markets/{m1,m2,...}/contracts/    -> kontrakt, slug home/draw/away
  GET /v3/markets/{m1,m2,...}/quotes/       -> orderboken per kontrakt

ANROPSGRÄNSER (uppmätta 2026-12-22 ur svarshuvudet `x-ratelimit-*`): 60 per
minut för /events/ och bara 20 per minut för /quotes/; marknader och kontrakt
visar ingen gräns. Sedan Ö/U kom till (2026-11-06) gjorde ett helt varv omkring
40 quotes-anrop, så de sista ligorna fick 429: 28 % av kontrollerna minst sedan
2026-11-22, Ligue 1 och Nations League i varje varv 19–22/12. Därför läses 1X2 och Ö/U i
gemensamma quotes-satser (omkring 14 per varv) och klienten väntar in nästa
minut när kvoten är slut (`_get`, `_reservera`).

PRISFORMAT: `price` är sannolikhet × 100 (2041 = 20,41 %), alltså
decimalodds = 10000 / price. `bids` är order att köpa kontraktet, `offers`
order att sälja det. Den som vill BACKA ett utfall köper till bästa (lägsta)
offer; bästa bid är vad man kan lägga emot till.

VARFÖR VI HAR DEN: Smarkets är en BÖRS, inte en bok att slå. Uppmätt
overround ~2,2 % mot Svenska Spels 2,6 % — den är alltså skarpare än allt
mjukt vi når. Nyttan är metodisk: `mid` (mittpunkten mellan bästa bid och
bästa offer) är ett fair-pris som knappt behöver devigas, och fungerar som
ETT ANDRA SHARP-ANKARE vid sidan av Pinnacle. Idag mäts varje edge bara mot
vår egen power-devigning av Pinnacle, och metodvalet rör ~3 pp medan
flaggtröskeln är 2 pp — ett börspris låter oss kontrollera devigen i stället
för att lita på den. Se docs/forbattringar.md.
"""
from __future__ import annotations

import datetime as dt
import re
import time
import urllib.parse
from typing import Optional

import httpx

BASE = "https://api.smarkets.com/v3"
HEADERS = {"User-Agent": "spelkompisen/1.0 (personligt analysverktyg)",
           "Accept": "application/json"}
MARKET_1X2 = "Full-time result"
SIGN_BY_SLUG = {"home": "1", "draw": "X", "away": "2"}
# Ö/U (2026-11-06): fulltidens målmarknader heter exakt "Over/under N.5"
# (slug over-under-N.5; hörnor/halvlek/lag har andra namn). Kontrakten heter
# over/under. Börsen har BARA halva linor. En lina används bara när båda
# kontrakten har tvåsidig bok med spread ≤ OU_MAX_SPREAD_BP (pris i
# baspunkter sannolikhet: 1429 = 14,29 %) — en tunn bok ger inget mittpris.
OU_NAME_RE = re.compile(r"^Over/under (\d+\.5)$")
OU_SIGN_BY_SLUG = {"over": "O", "under": "U"}
OU_MAX_SPREAD_BP = 400
EVENT_LIMIT = 1000  # begärd sidstorlek; Smarkets ger högst 50 sedan 2026-09-19
MAX_PAGES = 60      # tak för bläddringen; 2026-10-03 räckte 19 sidor (916 event)
BATCH = 40          # max event-id:n per marknadsanrop — håll URL:en rimlig
# Uppmätt 2026-12-22: kontrakt svarar på 100 marknader men ger 404 på 120;
# quotes svarar på 200 men ger 404 på 300.
CONTRACT_BATCH = 100
QUOTE_BATCH = 150
# Kvoten nollställs varje minut. Taket gäller hela klientens livstid (ett varv):
# därefter blir ett nekat anrop ett fel som förut, så att varvet aldrig fastnar.
MAX_WAIT_S = 180.0
WINDOW_S = 60.0     # väntan när svaret saknar x-ratelimit-reset

# Våra ligor → Smarkets ligasegment i full_slug (verifierat 2026-07-24;
# alla tio hade kommande event, club-friendlies hela 102).
LEAGUE_SLUGS = {
    "allsvenskan": "sweden-allsvenskan",
    "superettan": "sweden-superettan",
    "eliteserien": "norway-premier-league",
    "obosligaen": "norway-first-division",
    "mls": "us-major-league-soccer",
    "friendlies": "club-friendlies",
    "premier_league": "england-premier-league",
    # Avläst ur aktuella, bettable full_slug-rader 2026-09-02.
    "championship": "england-championship",
    "serie_a": "italy-serie-a",
    "la_liga": "spain-la-liga",
    "bundesliga": "germany-bundesliga",
    # Observerade i upcoming-listan 2026-08-09 med riktiga, bettable event.
    "danish_superliga": "denmark-superliga",
    "belgian_pro_league": "belgium-first-division-a",
    "primeira_liga": "portugal-primeira-liga",
    "bolivian_primera": "bolivia-primera-division",
    # Avläst ur Smarkets egna full_slug 2026-08-21 (8 kommande event), inte
    # mönsterhärledd: /sport/football/france-ligue-1/...
    "ligue_1": "france-ligue-1",
    # Smarkets kör TVÅ aktiva slugs för Besta deild (uppmätt 2026-07-27:
    # en bettable match under vardera) — värdet får därför vara en tupel.
    "bestadeild": ("iceland-premier-league", "iceland-besta-deild"),
    # Europacuperna. Ligafasens slugs avlästa 2026-10-03 ur Smarkets egna
    # full_slug i den sidbläddrade upcoming-listan (18 event vardera) och ur
    # kompetitionsnoderna under /sport/football: uefa-champions-league
    # (25363462), uefa-europa-league (25502999), uefa-europa-conference-league
    # (42371743). Kvalnoderna *-qualification (41813154/41813166/42279468) är
    # fortfarande aktiva; kvalslugsen observerades 2026-07-28 och gav rader
    # till 2026-08-27 (CL 39, EL 51, Conference 145 matcher), men listar inga
    # event förrän nästa kval. De tidigare huvudslugsen
    # `international-clubs-uefa-*` (CL/EL mönsterhärledda ur en Conference-
    # slug från juli) finns inte bland noderna, och Europa Leagues första
    # ligafasomgång 16–17/9, före sidindelningen, fick inga Smarkets-rader.
    "champions_league": ("uefa-champions-league",
                         "uefa-champions-league-qualification"),
    "europa_league": ("uefa-europa-league",
                      "uefa-europa-league-qualification"),
    "conference_league": ("uefa-europa-conference-league",
                          "uefa-europa-conference-league-qualification"),
    # Landslagen, avlästa 2026-10-03 ur den sidbläddrade listan: Nations
    # League A–D 10/8/8/2 event och `international-friendlies` 9 event. Den
    # tidigare noteringen "0 av 50" byggde på första sidan ensam. Noderna
    # uefa-nations-league-finals och -promotion-relegation finns men saknar
    # event och ligger utanför Pinnacle-scopet A–D. Landslag kopplas på
    # landskod (oddset._resolve_landslag), aldrig fuzzy; alla 69 landsnamn
    # i listan gav en FIFA-kod.
    "nations_league": ("uefa-nations-league-a", "uefa-nations-league-b",
                       "uefa-nations-league-c", "uefa-nations-league-d"),
    "landskamper": "international-friendlies",
}


def _decimal(price: Optional[float]) -> Optional[float]:
    """Smarkets-pris (sannolikhet × 100) → decimalodds."""
    if not price or price <= 0:
        return None
    return round(10000.0 / float(price), 4)


def _depth(book: dict) -> Optional[dict]:
    try:
        from .anchor_v2 import smarkets_depth
        return smarkets_depth(book)
    except Exception:  # noqa: BLE001 — underlaget får aldrig fälla 1X2-ankaret
        return None


def _split_name(name: str) -> tuple[str, str]:
    for sep in (" vs ", " v ", " - "):
        if sep in name:
            home, away = name.split(sep, 1)
            return home.strip(), away.strip()
    return name.strip(), ""


def _kvotgrupp(path: str) -> str:
    """Smarkets räknar kvoten per anropstyp: events, markets, contracts, quotes."""
    return path.rstrip("/").rsplit("/", 1)[-1]


def _tal(value: Optional[str]) -> Optional[float]:
    try:
        return max(0.0, float(value))
    except (TypeError, ValueError):
        return None


class Smarkets:
    def __init__(self, timeout: float = 25.0, *, sleep=time.sleep,
                 clock=time.monotonic):
        self._client = httpx.Client(timeout=timeout, headers=HEADERS)
        self._sleep, self._clock = sleep, clock
        self._kvot: dict[str, tuple[float, float]] = {}  # grupp -> (kvar, nollställs)
        self.waited_s = 0.0

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "Smarkets":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _vanta(self, seconds: float) -> bool:
        """Vänta in nästa kvotfönster. False = varvets väntetid är slut."""
        if seconds <= 0:
            return True
        if self.waited_s + seconds > MAX_WAIT_S:
            return False
        self.waited_s += seconds
        self._sleep(seconds)
        return True

    def _reservera(self, grupp: str, antal: int) -> None:
        """Vänta FÖRE en följd av anrop som måste rymmas i samma kvotfönster."""
        kvar, nollstalls = self._kvot.get(grupp, (float("inf"), 0.0))
        rest = nollstalls - self._clock()
        if kvar < antal and rest > 0:
            self._vanta(rest)

    def _las_kvot(self, grupp: str, headers) -> float:
        """Spara svarets kvot. Returnerar sekunder tills den nollställs."""
        reset = _tal(headers.get("retry-after"))
        if reset is None:
            reset = _tal(headers.get("x-ratelimit-reset"))
        rest = (WINDOW_S if reset is None else reset) + 1.0
        kvar = _tal(headers.get("x-ratelimit-remaining"))
        if kvar is not None:
            self._kvot[grupp] = (kvar, self._clock() + rest)
        return rest

    def _get(self, path: str,
             params: Optional[dict | list[tuple[str, str]]] = None,
             vanta: bool = True) -> dict:
        """`vanta=False`: ett nekat anrop (429) blir ett fel direkt i stället
        för att väntas ut."""
        grupp = _kvotgrupp(path)
        if vanta:
            self._reservera(grupp, 1)
        r = self._client.get(f"{BASE}{path}", params=params)
        rest = self._las_kvot(grupp, r.headers)
        if r.status_code == 429 and vanta and self._vanta(rest):
            r = self._client.get(f"{BASE}{path}", params=params)
            self._las_kvot(grupp, r.headers)
        r.raise_for_status()
        return r.json()

    def _batched(self, path_fmt: str, ids: list[str], key: str,
                 size: int = BATCH) -> list[dict]:
        out: list[dict] = []
        for i in range(0, len(ids), size):
            chunk = ",".join(ids[i:i + size])
            out.extend(self._get(path_fmt.format(ids=chunk)).get(key) or [])
        return out

    def _quotes(self, market_ids: list[str], ou_ids: list[str]) -> tuple[dict, bool]:
        """Orderböckerna för 1X2 och Ö/U i gemensamma satser, 1X2 först.

        Returnerar (böcker, om alla Ö/U-böcker lästes). En sats som bär 1X2
        låter felet bubbla upp; en senare sats med bara Ö/U fäller aldrig 1X2.
        Väntan på kvoten sker FÖRE första satsen: raderna stämplas med tiden
        efter sista svaret (observationstidsregeln 3), så en minuts väntan
        mellan satserna hade gjort 1X2-priset äldre än sin stämpel."""
        ids = market_ids + ou_ids
        starter = range(0, len(ids), QUOTE_BATCH)
        self._reservera("quotes", len(starter))
        out: dict = {}
        for i in starter:
            path = f"/markets/{','.join(ids[i:i + QUOTE_BATCH])}/quotes/"
            try:
                out.update((self._get(path) if i == 0
                            else self._get(path, vanta=False)) or {})
            except Exception:  # noqa: BLE001 — Ö/U får aldrig fälla 1X2
                if i < len(market_ids):
                    raise
                return out, False
        return out, True

    def _ou_contracts(self, markets: list[dict]) -> Optional[tuple[dict, list[dict]]]:
        """Fulltidens öppna Ö/U-linor {market_id: (event_id, lina)} och deras
        kontrakt. None = anropet föll (Ö/U får aldrig fälla 1X2)."""
        try:
            ou = {}
            for m in markets:
                hit = OU_NAME_RE.match(m.get("name") or "")
                if hit and m.get("state") == "open":
                    ou[m["id"]] = (m.get("event_id"), float(hit.group(1)))
            return ou, self._batched("/markets/{ids}/contracts/", list(ou),
                                     "contracts", CONTRACT_BATCH)
        except Exception:  # noqa: BLE001
            return None

    @staticmethod
    def _ou_main_lines(ou: dict, contracts: list[dict], quotes: dict) -> Optional[dict]:
        """Huvudlinan per event för fulltidens Ö/U: {event_id: {line, O, U}}.

        Huvudlina = den mest balanserade (Överns mittsannolikhet närmast 50 %)
        bland linorna med smal tvåsidig bok på båda kontrakten. Ett fel här
        returnerar None i stället för att fälla 1X2 (som har egen hälsa)."""
        try:
            by_market: dict[str, dict] = {}
            for contract in contracts:
                sign = OU_SIGN_BY_SLUG.get(contract.get("slug"))
                if sign:
                    by_market.setdefault(contract["market_id"], {})[sign] = contract["id"]
            best: dict[str, tuple] = {}
            for market_id, (event_id, line) in ou.items():
                signs = by_market.get(market_id) or {}
                if set(signs) != {"O", "U"}:
                    continue
                mids = {}
                for sign, contract_id in signs.items():
                    book = quotes.get(str(contract_id)) or {}
                    bid = max((b["price"] for b in book.get("bids") or []), default=None)
                    offer = min((o["price"] for o in book.get("offers") or []), default=None)
                    if not bid or not offer or offer - bid > OU_MAX_SPREAD_BP:
                        break
                    mids[sign] = (bid + offer) / 2.0
                if len(mids) != 2:
                    continue
                balance = abs(mids["O"] / 10000.0 - 0.5)
                row = {"line": line, "O": _decimal(mids["O"]), "U": _decimal(mids["U"])}
                if event_id not in best or (balance, line) < best[event_id][0]:
                    best[event_id] = ((balance, line), row)
            return {event_id: row for event_id, (_key, row) in best.items()}
        except Exception:  # noqa: BLE001 — Ö/U får aldrig fälla 1X2
            return None

    def upcoming_events(self) -> list[dict]:
        """Alla kommande fotbollsevent, sida för sida (delas mellan ligorna).

        `next_page` följs ordagrant: det är Smarkets egen fråga för nästa sida
        (samma filter + `pagination_last_id`). Tar listan inte slut inom
        MAX_PAGES är det ett FEL, aldrig en kortare lista — collect() markerar
        varje kandidat som saknas i svaret `unavailable`, och en sida vi aldrig
        läste är ingen observation (observationstidsregeln 6).
        """
        params: dict | list[tuple[str, str]] = {
            "type": "football_match", "state": "upcoming", "limit": EVENT_LIMIT}
        events: list[dict] = []
        for _ in range(MAX_PAGES):
            data = self._get("/events/", params)
            events.extend(data.get("events") or [])
            next_page = (data.get("pagination") or {}).get("next_page")
            if not next_page:
                return events
            params = urllib.parse.parse_qsl(
                urllib.parse.urlsplit(next_page).query)
        raise RuntimeError(
            f"smarkets: listan tog inte slut på {MAX_PAGES} sidor "
            f"({len(events)} event) — en ofullständig lista används inte")

    def league_events(self, league: str, strict: bool = False,
                      events: Optional[list[dict]] = None) -> list[dict]:
        """Normaliserade 1X2-rader för en av VÅRA ligenycklar.

        Skicka in `events` från upcoming_events() för att dela bläddringen
        mellan flera ligor. Returnerar per match:
          {id, home, away, start, odds{1,X,2}, back{1,X,2}, lay{1,X,2}}
        där `odds` är MID (fair-ankaret) och `back` är det man faktiskt kan
        ta. strict=True låter fel bubbla upp; annars tom lista.
        """
        try:
            slugs = LEAGUE_SLUGS.get(league)
            if not slugs:
                return []
            if isinstance(slugs, str):
                slugs = (slugs,)
            evs = events if events is not None else self.upcoming_events()
            mine = [e for e in evs
                    if any(f"/{s}/" in (e.get("full_slug") or "")
                           for s in slugs)
                    and e.get("bettable")]
            if not mine:
                return []
            by_event = {e["id"]: e for e in mine}
            markets = self._batched("/events/{ids}/markets/",
                                    list(by_event), "markets")
            ftr = [m for m in markets
                   if m.get("name") == MARKET_1X2 and m.get("state") == "open"]
            if not ftr:
                return []
            ou = self._ou_contracts(markets)
            market_ids = [m["id"] for m in ftr]
            contracts = self._batched("/markets/{ids}/contracts/",
                                      market_ids, "contracts", CONTRACT_BATCH)
            quotes, ou_ok = self._quotes(market_ids, list(ou[0]) if ou else [])
            ou_by_event = (self._ou_main_lines(*ou, quotes)
                           if ou and ou_ok else None)

            by_market: dict[str, dict] = {}
            for contract in contracts:
                sign = SIGN_BY_SLUG.get(contract.get("slug"))
                if sign:
                    by_market.setdefault(contract["market_id"], {})[sign] = \
                        contract["id"]

            out = []
            for market in ftr:
                signs = by_market.get(market["id"]) or {}
                event = by_event.get(market.get("event_id"))
                if not event or len(signs) != 3:
                    continue
                mid, back, lay, depth = {}, {}, {}, {}
                for sign, contract_id in signs.items():
                    book = quotes.get(str(contract_id)) or {}
                    # anchor-v2-underlag (förregistrerat, inte aktivt): bokens topp
                    # med volym, för spread-tak och microprice.
                    depth[sign] = _depth(book)
                    bids = book.get("bids") or []
                    offers = book.get("offers") or []
                    # bästa bid = högsta pris; bästa offer = lägsta pris
                    best_bid = max((b["price"] for b in bids), default=None)
                    best_offer = min((o["price"] for o in offers), default=None)
                    lay[sign] = _decimal(best_bid)
                    back[sign] = _decimal(best_offer)
                    if best_bid and best_offer:
                        mid[sign] = _decimal((best_bid + best_offer) / 2.0)
                if len(mid) != 3:
                    continue    # ofullständig orderbok — ingen halv rad
                home, away = _split_name(event.get("name") or "")
                out.append({
                    "id": event["id"], "home": home, "away": away,
                    "start": _iso(event.get("start_datetime")),
                    "odds": mid, "back": back, "lay": lay, "depth": depth,
                    # None = ingen läsbar Ö/U-bok; "error" = Ö/U-anropet föll
                    # (1X2 står kvar, frånvaro får då inte markeras).
                    "ou": (ou_by_event.get(event["id"])
                           if isinstance(ou_by_event, dict) else None),
                    "ou_error": not isinstance(ou_by_event, dict),
                })
            out.sort(key=lambda r: r.get("start") or "9")
            return out
        except Exception:
            if strict:
                raise
            return []


def _iso(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return value
    return parsed.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def league_events(league: str, strict: bool = False) -> list[dict]:
    """Bekvämlighet: en liga, egen klient (som kambi.league_events)."""
    with Smarkets() as client:
        return client.league_events(league, strict=strict)
