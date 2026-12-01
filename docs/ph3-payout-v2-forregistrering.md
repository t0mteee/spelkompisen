# PH3-utmanare `pool-payout-v2` — förregistrering

**Status: byggstenarna finns och är testade (2026-12-01, nattpasset WP-E). Utmanaren är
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
