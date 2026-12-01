# anchor-v2 — förregistrering (Spår A, 0 kr/mån)

**Status: AKTIVERAD 2026-12-01T07:00:00Z (ny `signal_version`, skild kohort från anchor-v1).**
Förregistrerad under nattpasset 2026-11-30 (WP-D) och aktiverad direkt efter Samans beslut
2026-12-01: reglerna har noll inlärda parametrar (rena mikrostrukturfixar verifierade mot
421 matcher i `betexplorer-matning-v1`), så en 8 veckors vänteperiod tillför inget värde
när `signal_version` ändå isolerar nya flaggor från `anchor-v1`.
Parametrarna nedan ändras aldrig inne i versionen; en ändring = anchor-v3.

Samans val (2026-11-30): Spår A, inte The Odds API. Ingen bakfyllning av priser.

## 1. Underlaget: betexplorer-matning-v1 (körd 2026-12-01 00:2xZ, mode=ro)

Hela fönstret sedan 2026-11-06. Paren är inte oberoende; `matcher` är underlaget.

| Bok | Marknad | Mot | Par | Matcher | \|Δ\| pp | Max pp | Marginal bok | Marginal ref | Prisålder (median) |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| Betfair Exchange | 1X2 | Smarkets | 4 935 | 421 | 0,83 | 54,56 | 9,8 % | 0,2 % | 8 min |
| Betfair Exchange | Ö/U 2,5 | Smarkets | 1 548 | 269 | 0,20 | 3,67 | 3,5 % | 0,0 % | 8 min |
| Betfair Exchange | AH | SBOBET | 2 749 | 350 | 0,58 | 2,65 | 4,0 % | 3,8 % | 14 min |
| BetInAsia | 1X2 | Smarkets | 4 491 | 397 | 0,90 | 15,25 | 3,3 % | 0,2 % | **2 224 min** |
| BetInAsia | Ö/U 2,5 | Smarkets | 1 422 | 250 | 1,44 | 18,73 | 3,2 % | 0,0 % | **2 898 min** |
| BetInAsia | AH | SBOBET | 3 134 | 337 | 0,75 | 15,79 | 2,0 % | 3,9 % | **1 463 min** |

Slutsatser:
- **Betfair Exchange följer Smarkets tätt** (Ö/U 0,20 pp, 1X2 0,83 pp i medel) och är färskt
  (8 min). Den duger som andra börs i en konsensusregel. Marginalen 9,8 % på 1X2 är
  Betexplorers visning av back-priser, inte börsens verkliga overround; därför devigas den.
- **BetInAsia på Betexplorer är gammalt** (median 1–2 dygn mellan prisändring och vår
  observation). Det är aggregatets visning som släpar, inte nödvändigtvis mäklaren. Den
  används INTE som ankare.
- Max-avvikelsen 54,56 pp (Betfair 1X2) är enstaka par med suspenderad/tunn bok: skälet
  till spread-taket och konsensuskravet nedan.

## 2. Reglerna (kod: `backend/app/anchor_v2.py`)

**1X2**
1. Smarkets ger ankare bara när varje tecken har tvåsidig bok med **spread ≤ 200 bp**
   (2,00 procentenheter sannolikhet). Annars inget ankare — aldrig ett mittpris ur tunn bok.
2. Priset per tecken är **microprice** `(bid·Q_offer + offer·Q_bid)/(Q_bid + Q_offer)` på
   bokens topp, normerat över 1/X/2 (mid när volym saknas).
3. Finns ett Betfair Exchange-pris ≤ 45 min gammalt vid observationstiden: båda börserna
   måste stämma **inom 2,0 pp per tecken**; ankaret är medelvärdet. Annars avstår ankaret
   (ingen flagga, inget "värde"). Utan Betfair-pris: Smarkets ensam.

**Ö/U:** Smarkets huvudlina (redan insamlad sedan 2026-11-06, samma spread-krav som
insamlingen, `OU_MAX_SPREAD_BP`) blir Ö/U-ankare. Idag har `ANCHOR_BY_MARKET` inget Ö/U.

**AH:** SBOBET som i anchor-v1. Nytt: **alla AH-linor med `max_bet`** sparas
(`oddset_anchor_v2_quote`), så att CLV på en annan lina än huvudlinan kan mätas i stället
för att censureras.

**Härledd 1X2 (`derive-dc2d-v1`, `derive.dc_invert`)**: 2D Dixon-Coles-invertering ur EN
AH-lina (SBOBET) och EN Ö/U-lina (Smarkets) → (μ_h, μ_a) → 1X2 och Bombens målmodell.
Rättar den gamla vägens fel (balanserad lina = median, inte medel; Poisson är skev).
ρ = −0,01 (`oddset_model.DC_RHO_CLUB`). Den gamla `derive_1x2` står kvar orörd.

## 3. Insamling (börjar 2026-12-01, ingen bakfyllning)

Tabell `oddset_anchor_v2_quote` (ändringspunkter: nytt värde = ny rad, samma värde flyttar
`last_seen_at`; volymer rundade till hela enheter):
- Smarkets 1X2: bid, offer, bid_qty, offer_qty per tecken vid varje Oddset-varv.
- SBOBET AH: odds och max_bet per lina och sida.

Fel i insamlingen loggas i varvets rapport och fäller aldrig anchor-v1.

## 4. Utvärdering före aktivering (förregistrerad)

- **Låst holdout:** de första 4 veckornas insamling (2026-12-01 → 2026-12-28) är
  utvecklingsdata; utvärderingen görs på de **följande 4 veckorna** (2026-12-29 →
  2027-01-25), låst innan den läses.
- **Primärt mått:** stängningslinje (CLV) för värdemotorns flaggor med anchor-v2 mot
  anchor-v1 på samma matcher, walk-forward (varje flagga bara med priser ≤ dess
  observationstid). Sekundärt: andel avstående och falska flaggor (|Δ| > 2 pp mot
  Betfair efter 15 min).
- **Grind:** anchor-v2 aktiveras bara om CLV är minst lika bra (undre KI90 för skillnaden
  > −0,5 pp) OCH andelen falska flaggor sjunker. Annars stannar anchor-v1.
- Inga kohorter blandas: flaggor före aktiveringen bär anchor-v1, efter bär anchor-v2.

## 5. Inte gjort i natt (medvetet)

Granskningens modellfixar i `oddset_model.py` (L2-MLE + ClubElo-prior, ta bort
13×13-tempereringen, säsongsbrott), `oddset_backtest.py`, alpha-spending/e-värden i
`oddset_ledger.py` och rullande 15-min-takt i `live_radar.py` ändrar körande versioner
och kräver var sin ny förregistrerad version med egen holdout. De är inte påbörjade; se
nattloggen.
