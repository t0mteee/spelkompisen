# PH3-utmanare `pool-payout-v2` — förregistrering

**AVSLUTAD 2026-12-22.** payout-v2 och payout-v3 är pensionerade och ersatta av poolmodell x5
(`docs/poolmodell-x5.md`). Frysta rader ligger kvar orörda.

**Status 2026-12-09: payout-v2 körs bara på 8 matcher; 13 matcher mäts av payout-v3 (avsnittet sist).**

**Ursprunglig status: byggstenarna finns och är testade (2026-12-01, nattpasset WP-E). Utmanaren är
INTE registrerad i `pool_system_ledger` och fryser inga system ännu.** Standarden
(PH3-championen) och alla körande utmanare räknar exakt som förut. Enligt
regeländringen 2026-12-01 får rena matematikfel rättas direkt i en NY versionerad
byggare/utmanare; PIT-regeln står kvar (ingen prisbakfyllning, inga ändrade historiska
rader, inga blandade kohorter).

## Felen som rättas (granskningen 2026-11-30, spår 3.1)

| # | Fel i körande byggare | Rättat i `app/pool_payout_v2.py` |
|---|---|---|
| a | Fältträff på lägre nivåer räknas mot VÅR rad (`builder.py` ~1109, `big9_builder.py` ~259). Missade matcher är oftast favoriter ⇒ medvinnarna underskattas 10–100×. | `q_miss`: q̄ = Σ_{s≠r} p(s)q(s) / (1 − p(r)); `field_hits_given_misses` |
| b | Jensen: `pool/(λ+1)` i stället för E[pool/(W+1)] (−21 % till −23 % vid λ ∈ [1, 3]). | `share_exact` = pool·(1 − e^−λ)/λ |
| c | Svenska Spels 15 kr-golv saknas. | `share_with_floor` |
| d | Heltalsstreck tas bokstavligt (vinnarens förbannelse på 0–1 %). | `shrink_streck`, α = 0,10 |
| e | Två sannolikhetsbaser i samma bygge (`_rank_ev_rows` kör SvS, resten skarpt först). | Utmanaren använder EN bas: `_selection_probability` (skarpt först, annars SvS fair). |
| – | Devig vid underround (börspris) stannar tyst vid proportionell normering. | `analysis.power_probs_v2` (körande `_power_probs` orörd) |

Rättat direkt (visning, ingen version): `pool_system_ledger.system_detail` visade
X-skyddet som `protected = False` för varje omgång utan Pinnacle. Granskningen räknar nu
på samma bas som byggaren (skarpt först, annars SvS fair). Ingen lagrad rad ändras.

## Utmanaren (förregistrerad, ej startad)

- **Nyckel:** `ph3-payout-v2-<produkt>-b<budget>-medel` (en per nivå som championen).
- **Byggare:** championens kandidatgenerering oförändrad; rangordningen byts från
  P(r)^k·EV(r) till utdelningsmodellen ovan (a–e) och **Lazy Greedy** över en konkav
  portföljnytta J(S) = Σ_m w_m·log(B − C + X_m(S)) (exakt alla 3^8 utfall för
  Topptipset, scenario-MC för 13-matchsspelen), egen utspädning k·E[1/(W+k)] och 15 kr-
  golvet med. En parameter: effektiv bankrulle B = 20 × budget (förregistrerat).
- **Mätning:** parat mot championen, samma frysminut och samma indatapaket,
  **≥ 40 parade omgångar per spel och BH-FDR 10 %** innan något kallas förbättring.
- **Retroaktiv PIT-ablation (före start, bara historik före 2026-12-01):** bygg om de
  frysta indatapaketen med v2 och jämför förväntad och utfallen utdelning per nivå mot
  championen. Beskrivande — den får inte användas för att välja α eller B.

## Inte gjort i natt

- Registreringen i `pool_system_ledger` (nyckel, frysning) och Lazy Greedy-byggaren.
- Dixon-Coles ρ i Big 9-starttabellen (`big9_builder.py`, ny versionerad byggare) och i
  Bomben (som dessutom ska mata (μ_h, μ_a) ur `derive.dc_invert`, se anchor-v2).
- X-skydd på implicerad måltotal μ̂ ≤ 2,30 (ny version av `pool-draw-risk`).
- Den retroaktiva ablationen ovan.

## Beslut 2026-12-09: payout-v3 på 13 matcher (forskaren-2026-12-09-payout-v2-krysskollaps, val 0)

Forskarens strukturprov (`forskning/payout_v2_struktur.py` i agentens repo, bara rader,
inga utfall) på Europa 2630, 2631 och Stryk 4982: `payout-v2-b256-medel` hade i snitt
1,15 X per rad mot marknadens E[#X] 3,09 och 23 % rader med 0 X (marknaden: 0 X i
2,9 % av omgångarna); 512 kr 1,19 X och 22 %. Orsak: 13-matchsvägen i
`build_payout_v2_rows` byggde egna kandidater (`ev_candidate_signs` utan model_v3 och
X-kvot), medan förregistreringen ovan kräver championens kandidatgenerering — och
championen är `x4-b256-medel` sedan 2026-12-06. Jämförelsen blev därför också en
jämförelse av kryssprofil. Inget utfall har lästs; ingen förbättring påstås.

- **payout-v2 på 13 matcher STOPPAD** från driftsättningen 2026-12-09
  (`pool_system_ledger.PAYOUT_V2_STOPPED_PRODUCTS` = Stryktipset, Europatipset).
  Raderna ligger kvar orörda och redovisas som pensionerade för de produkterna
  (`retired_for`); championrapporten jämför dem inte längre. På 8-matchsspelen
  (Topptipset-familjen) fortsätter payout-v2 oförändrad.
- **Ny utmanare `pool-payout-v3`** (`app/pool_payout_v3.py`), nycklar
  `payout-v3-b256-medel` och `payout-v3-b512-medel`, bara 13-matchsspel:
  - kandidater = exakt x4:s (`builder._rank_ev_rows(..., value_weight=0,5,
    full_universe, draw_risk, model_v3, x_quota)`, samma anrop som `x4-b*-medel`);
  - X-kvot = x4:s (`_largest_remainder_quotas` över `_x_quota_weights_13`, 1–6 X) som
    partitionsmatroid i Lazy Greedy: högst kvoten rader per antal kryss;
  - allt annat oförändrat från payout-v2: utdelningsmodellen (a–e), log-nyttan med
    B = 20 × budget, 800 deterministiska scenarier seedade på omgångsnumret. Lazy
    Greedy-kärnan är delad (`pool_payout_v2.lazy_greedy_select`); utan kvoter är den
    byte-identisk med payout-v2:s tidigare väg (kontrollerat mot main före commit).
  - X-skyddets golv per skyddad match är inte ett eget villkor i v3 (som i v2); x4:s
    kandidatpool bär redan de X-skyddade raderna.
- **Mätning:** som payout-v2 — parat mot championen på samma frysminut och indatapaket,
  ≥ 40 parade omgångar per spel och BH-FDR 10 %. Kohorterna blandas aldrig: payout-v2:s
  13-matchsrader är en egen, avslutad serie.
