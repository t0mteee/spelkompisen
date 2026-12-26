"""Spelråd per poolomgång: spela, spela litet eller hoppa över (2026-12-22).

Rådet bygger på EN siffra: vad poolmodell x5 väntar sig tillbaka per 100 kr på
Samans vanliga insats i just den här omgången. Trösklarna är prövade i
efterhand på Topptipset. Utfall per 100 kr (antal omgångar):

    väntat      tidiga odds    odds vid avspark   20 min före, 2026
    under 90    79 (2 984)     90 (346)           91 (231)
    90–105      83 (391)       101 (200)          128 (86)
    över 105    141 (194)      99 (219)           38 (72)

Vägt ihop ger det LEVEL_HISTORY. "Spela" betyder alltså "ungefär jämnt ut",
inte vinst, och bygger på få fullträffar. Måndagsrundan följer facit.

Trettonmatchsspelen får aldrig mer än "spela litet": med några hundra rader är
chansen till full pott runt en procent, hur bra omgången än är.

poolrad-v2 (2026-12-26): en stor jackpot gör omgången klart bättre än en vanlig
vecka även när vår kupong väntas förlora. Då säger rådet det, som "för nöjes
skull", i stället för samma "hoppa över" som en vanlig lördag. `round_value` är
vad hela fältet får tillbaka per 100 kr (potterna delat med omsättningen), alltså
snittspelarens väntade återbetalning. Trösklarna för vår egen kupong är orörda.
"""
from __future__ import annotations

import datetime as dt
import math
from typing import Optional

from . import pool_v5

VERSION = "poolrad-v2"
PLAY_PER_100 = 105.0
SMALL_PER_100 = 90.0
STANDARD_BUDGET = {"8": 256.0, "13": 512.0}
PRELIMINARY_MIN = 24 * 60
BUILD_WINDOW_MIN = 60
# Så många kronor per 100 måste jackpotten lyfta omgången för "för nöjes skull".
# 25 juli–19 december 2026 nådde 3 av 22 Stryktipsomgångar dit (jackpot 12 till 34 Mkr).
JACKPOT_LIFT = 20.0

LEVEL_HISTORY = {"spela": {"per_100": 105, "rounds": 485},
                 "litet": {"per_100": 94, "rounds": 677},
                 "avsta": {"per_100": 81, "rounds": 3561}}

LEVELS = {
    "spela": "Spela",
    "litet": "Spela litet",
    "noje": "För nöjes skull",
    "avsta": "Hoppa över",
    "vanta": "Vänta",
    "saknas": "Går inte att bedöma än",
}
# Matcher utan odds räknas som rätt streckade; fler än var fjärde är för många.
MAX_UNPRICED = 0.25

# Samma radval (k = 0,5) prövat i efterhand på avgjorda omgångar. Första talet
# är med tidiga odds (3 569 resp. 791 omgångar), andra med odds vid avspark
# (765 resp. 329). `utan_topp3` = utan de tre bästa omgångarna, eftersom
# enstaka storvinster annars avgör hela snittet.
HISTORY = {
    "8": {"n": (3569, 765), "sizes": {
        64: {"per_100": (78, 105), "utan_topp3": (73, 82), "traff": (12.6, 11.9), "vinst": (245, 377)},
        128: {"per_100": (84, 93), "utan_topp3": (76, 77), "traff": (18.9, 17.5), "vinst": (342, 423)},
        256: {"per_100": (83, 96), "utan_topp3": (78, 87), "traff": (28.8, 25.2), "vinst": (469, 535)},
        512: {"per_100": (81, 95), "utan_topp3": (79, 88), "traff": (41.0, 37.3), "vinst": (643, 723)},
        1024: {"per_100": (84, 94), "utan_topp3": (82, 90), "traff": (56.7, 52.8), "vinst": (983, 1014)}}},
    "13": {"n": (791, 329), "sizes": {
        256: {"per_100": (40, 53), "utan_topp3": (29, 34), "traff": (0.9, 0.3), "vinst": (1757, 4504)},
        512: {"per_100": (60, 175), "utan_topp3": (33, 46), "traff": (1.8, 0.9), "vinst": (2823, 4504)},
        1024: {"per_100": (60, 124), "utan_topp3": (43, 53), "traff": (2.9, 1.8), "vinst": (4407, 7660)},
        5000: {"per_100": (72, 121), "utan_topp3": (61, 81), "traff": (10.0, 7.0), "vinst": (7722, 17266)},
        20000: {"per_100": (78, 105), "utan_topp3": (65, 91), "traff": (21.4, 15.5), "vinst": (13624, 29133)},
        39366: {"per_100": (77, 107), "utan_topp3": (68, 95), "traff": (29.5, 22.8), "vinst": (20073, 38384)}}},
}


def history_for(n_matches: int, rows: int) -> Optional[dict]:
    """Närmaste prövade systemstorlek (på log-skala), eller None."""
    if rows <= 0:
        return None
    fam = pool_v5.family(n_matches)
    table = HISTORY[fam]
    size = min(table["sizes"], key=lambda s: abs(math.log(s / rows)))
    return {"rows": size, "rounds": list(table["n"]),
            **{key: list(value) for key, value in table["sizes"][size].items()}}


def level_for(per_100: Optional[float], fam: str) -> str:
    if per_100 is None:
        return "saknas"
    if per_100 >= PLAY_PER_100:
        return "spela" if fam == "8" else "litet"
    if per_100 >= SMALL_PER_100 and fam == "8":
        return "litet"
    return "avsta"


def round_values(plan: Optional[dict], turnover: float,
                 jackpot: float = 0.0) -> tuple[Optional[float], Optional[float]]:
    """(omgångens värde, en vanlig veckas värde) i kronor per 100 kr för fältet."""
    if not plan or turnover <= 0:
        return None, None
    from .builder import _prize_pools
    return (100.0 * sum(_prize_pools(turnover, plan, jackpot).values()) / turnover,
            100.0 * plan["ratio"] * sum(plan["splits"].values()))


def _jackpot_text(value: float, normal: float) -> str:
    return (f"Jackpoten gör omgången bättre än vanligt: snittspelaren väntas få {value:.0f} kr "
            f"tillbaka per 100 kr, mot {normal:.0f} en vanlig vecka")


def _text(level: str, forecast: Optional[dict], fam: str, jackpot: float) -> str:
    if level == "saknas" or not forecast:
        return "Odds eller omsättning saknas för omgången."
    back = f"Modellen väntar sig {forecast['per_100']:.0f} kr tillbaka per 100 kr"
    chance = 100.0 * forecast["p_full"]
    if fam == "8":
        why = {"spela": "folket har streckat ovanligt fel",
               "litet": "strecken ger lite extra, håll nere insatsen",
               "avsta": "strecken ligger för nära oddsen för att ge något extra"}[level]
        past = LEVEL_HISTORY[level]["per_100"]
        return (f"{back}: {why}. Liknande omgångar har gett {past} kr per 100 kr. "
                f"Chans till 8 rätt med 256 kr: {chance:.0f} %.")
    why = ("jackpoten gör omgången värd en liten insats"
           if level == "litet" and jackpot > 0 else
           "strecken ligger ovanligt fel" if level == "litet" else
           "för lite för spelets låga återbetalning")
    odds = f"{chance:.1f}".replace(".", ",")
    return (f"{back}: {why}. Chans till 13 rätt med 512 kr: {odds} %, "
            "alltså för nöjes skull eller i ett andelsspel.")


def advise(analysis, plan: Optional[dict], turnover: float, jackpot: float = 0.0,
           now: Optional[dt.datetime] = None) -> dict:
    """Rådet för en omgång. `analysis` är marknadens analys (inte förberedd)."""
    n = len(analysis.matches)
    fam = pool_v5.family(n)
    minutes = pool_v5.minutes_left(analysis.reg_close_time, now)
    budget = STANDARD_BUDGET[fam]
    row_price = analysis.row_price or 1.0
    forecast = None
    unpriced = sum(m.prob_source not in ("odds", "sharp") for m in analysis.matches)
    if plan and turnover > 0 and n and unpriced <= MAX_UNPRICED * n:
        prepared = pool_v5.prepare(analysis, minutes)
        prepared.turnover = turnover
        forecast = pool_v5.build_system(
            prepared, "medel", budget, plan, jackpot, row_price).prognos
    level = level_for(forecast["per_100"] if forecast else None, fam)
    text = _text(level, forecast, fam, jackpot)
    value, normal = round_values(plan, turnover, jackpot)
    lifted = fam == "13" and value is not None and value - normal >= JACKPOT_LIFT
    if lifted and level == "avsta":
        level = "noje"
        chance = f"{100.0 * forecast['p_full']:.1f}".replace(".", ",")
        text = (f"{_jackpot_text(value, normal)}. Vår kupong väntas ge "
                f"{forecast['per_100']:.0f} kr, så räkna med att förlora i längden och håll "
                f"insatsen liten. Chans till 13 rätt med 512 kr: {chance} %.")
    leaning = level
    preliminary = minutes > PRELIMINARY_MIN
    if preliminary and level != "saknas":
        # Strecken säger nästan ingenting flera dygn i förväg (docs/poolmodell-x5.md).
        level = "vanta"
        text = ("Strecken går inte att lita på förrän sista dygnet. Just nu lutar det åt "
                f"\u201d{LEVELS[leaning].lower()}\u201d.")
        if lifted:
            text += f" {_jackpot_text(value, normal)}."
    return {
        "version": VERSION, "model_version": pool_v5.MODEL_VERSION,
        "product": analysis.product, "draw_number": analysis.draw_number,
        "level": level, "label": LEVELS[level], "leaning": leaning, "text": text,
        "unpriced": unpriced,
        "round_value": round(value, 1) if value is not None else None,
        "normal_value": round(normal, 1) if normal is not None else None,
        "jackpot_lift": lifted,
        "budget": budget, "minutes_left": round(minutes),
        "preliminary": preliminary,
        "build_now": 0 < minutes <= BUILD_WINDOW_MIN,
        "thresholds": {"spela": PLAY_PER_100, "litet": SMALL_PER_100},
        "prognos": forecast, "history": history_for(n, int(budget / row_price)),
    }
