"""anchor-v2 — förregistrerat skarpt ankare utan Pinnacle (Spår A, 0 kr/mån).

Nattpasset 2026-11-30, WP-D. Förregistrering: docs/anchor-v2-forregistrering.md.
INTE AKTIVT: värdemotorn kör anchor-v1 (`oddset_value.ANCHOR_BY_MARKET`) oförändrat.
Den här modulen är reglerna i ren form plus insamlingen av det underlag reglerna
behöver (orderbokens topp hos Smarkets och SBOBET:s alla AH-linor med max_bet), som
börjar NU — ingen bakfyllning. Att slå på anchor-v2 är Samans beslut och en ny
`signal_version`; parametrarna nedan ändras aldrig inne i versionen.

Regler (1X2):
  1. Smarkets ger ett ankare bara när varje tecken har tvåsidig bok med spread
     ≤ SPREAD_MAX_BP (sannolikhetsbaspunkter). Bredare bok = inget ankare, aldrig mid.
  2. Priset per tecken är MICROPRICE (mid vägd med bokens obalans), normerat över 1/X/2.
  3. Finns Betfair Exchange (via Betexplorer, `betfair_ex`) med ett pris ≤ 45 min
     gammalt vid observationstiden måste båda börserna stämma inom CONSENSUS_TOL_PP på
     varje tecken; då är ankaret medelvärdet. Annars avstår ankaret (ingen flagga).
     BetInAsia används inte: dess pris på Betexplorer är i median 37–48 h gammalt
     (betexplorer-matning-v1, 2026-12-01).
Ö/U: Smarkets huvudlina (redan insamlad) blir Ö/U-ankare, med samma spread-tak.
AH: SBOBET som i anchor-v1, men alla linor och max_bet sparas (censurering av CLV).
"""
from __future__ import annotations

from typing import Optional

VERSION = "anchor-v2"
SPREAD_MAX_BP = 200          # 2,00 procentenheter mellan bästa bid och offer
CONSENSUS_TOL_PP = 2.0       # Smarkets mot Betfair Exchange, per tecken
BETFAIR_MAX_AGE_MIN = 45     # = oddset_value.PRICE_MAX_AGE_MIN
SIGNS_1X2 = ("1", "X", "2")
EXCLUDED_BOOKS = ("betinasia",)


def microprice(bid: float, offer: float, bid_qty: Optional[float],
               offer_qty: Optional[float]) -> float:
    """Sannolikhet mellan bid och offer, vägd mot den tunnare sidan.

    Mycket köpintresse (stor bid-volym) drar priset mot offer: P = (bid·Q_offer +
    offer·Q_bid) / (Q_bid + Q_offer). Utan volymer: mid."""
    if not bid_qty or not offer_qty or bid_qty <= 0 or offer_qty <= 0:
        return (bid + offer) / 2.0
    return (bid * offer_qty + offer * bid_qty) / (bid_qty + offer_qty)


def smarkets_1x2(book: dict) -> Optional[dict[str, float]]:
    """{tecken: {bid, offer, bid_qty, offer_qty}} (sannolikheter 0–1) → normerade
    sannolikheter, eller None om något tecken saknar tvåsidig bok inom spread-taket."""
    probs = {}
    for sign in SIGNS_1X2:
        side = book.get(sign) or {}
        bid, offer = side.get("bid"), side.get("offer")
        if not bid or not offer or offer < bid:
            return None
        if (offer - bid) * 10000 > SPREAD_MAX_BP + 1e-9:
            return None
        probs[sign] = microprice(bid, offer, side.get("bid_qty"), side.get("offer_qty"))
    total = sum(probs.values())
    if total <= 0:
        return None
    return {sign: p / total for sign, p in probs.items()}


def consensus(a: dict[str, float], b: dict[str, float],
              tol_pp: float = CONSENSUS_TOL_PP) -> Optional[dict[str, float]]:
    """Medelvärdet om varje tecken skiljer högst tol_pp procentenheter, annars None."""
    if set(a) != set(b):
        return None
    if any(abs(a[s] - b[s]) * 100 > tol_pp + 1e-9 for s in a):
        return None
    return {s: (a[s] + b[s]) / 2 for s in a}


def devig_multiplicative(odds: dict[str, float]) -> Optional[dict[str, float]]:
    """Börspriser har nästan ingen marginal; enkel normering räcker för jämförelsen."""
    if not odds or any(not o or o <= 1.0 for o in odds.values()):
        return None
    inv = {s: 1.0 / o for s, o in odds.items()}
    total = sum(inv.values())
    return {s: v / total for s, v in inv.items()}


def anchor_1x2(smarkets_book: dict, betfair_odds: Optional[dict[str, float]] = None) -> dict:
    """Ankaret enligt reglerna → {probs | None, basis, reason}.

    basis: "smarkets" (bara Smarkets), "konsensus" (Smarkets + Betfair inom tol),
    None (avstår). reason förklarar ett avstående."""
    sm = smarkets_1x2(smarkets_book)
    if sm is None:
        return {"probs": None, "basis": None, "reason": "smarkets_bok_saknas_eller_for_bred"}
    if not betfair_odds:
        return {"probs": sm, "basis": "smarkets", "reason": None}
    bf = devig_multiplicative(betfair_odds)
    if bf is None:
        return {"probs": sm, "basis": "smarkets", "reason": None}
    both = consensus(sm, bf)
    if both is None:
        return {"probs": None, "basis": None, "reason": "borserna_oense"}
    return {"probs": both, "basis": "konsensus", "reason": None}


def smarkets_depth(book: dict) -> Optional[dict]:
    """Smarkets orderbok för ETT kontrakt (`/quotes/`) → bästa bid/offer som
    sannolikheter (pris/10000) med volym på bästa nivån. None utan någon sida."""
    bids = book.get("bids") or []
    offers = book.get("offers") or []
    best_bid = max(bids, key=lambda b: b.get("price") or 0, default=None)
    best_offer = min(offers, key=lambda o: o.get("price") or 10 ** 9, default=None)
    if best_bid is None and best_offer is None:
        return None
    return {
        "bid": best_bid["price"] / 10000.0 if best_bid and best_bid.get("price") else None,
        "offer": best_offer["price"] / 10000.0 if best_offer and best_offer.get("price") else None,
        "bid_qty": best_bid.get("quantity") if best_bid else None,
        "offer_qty": best_offer.get("quantity") if best_offer else None,
    }
