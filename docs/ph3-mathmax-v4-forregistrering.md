# Maxtest-utmanaren `mathmax-v4-x3-b39366-ev80` — förregistrering

**AVSLUTAD 2026-12-22, startades aldrig.** Hela max-serien lades ner när poolmodell x5 infördes
(`docs/poolmodell-x5.md`).

**Status 2026-12-10: förregistrerad, VÄNTAR PÅ GRANSKAREN, fryser inget.**
Beslut forskaren-2026-12-10-mathmax-v3-dubblett (Saman, val 1): "Ersätt ev80 med en
ny versionerad utmanare där värdevikten faktiskt påverkar valet (till exempel
halvgarderingens andra tecken). Den kräver förregistrering och Granskarens prövning
först."

Byggregeln finns och är testad (`builder.build_max_math_system(..., value_half=True)`,
`builder.MATHMAX_VALUE_HALF_VERSION = "mathmax-halv-varde-v1"`). Konfigurationen står i
`pool_system_ledger.MATHMAX_PENDING_CONFIGS` och ligger INTE i
`MATHMAX_FORWARD_CONFIGS`, så `research_families_for` schemalägger den inte. Tills
aktiveringen fryses `mathmax-v3-x3-b39366-ev80` som förut.

## Problemet

I `mathmax-v3` (`model_v3=True`, 2026-12-04) väljs spikar, halvgardering och tecken
bara på `_selection_probability` (skarp, annars rättvis sannolikhet). `value_weight`
och `strategy` läses aldrig i den vägen. Det följer av designbeslutet 2026-12-04 (inga
värdeskrällar som spik, `docs/pool-modell-v3-2026-12-04.md`) men gör `-ev80` till en
exakt kopia av standarden `-ev50`:

- Granskaren 2026-12-10: samma `rows_hash` i alla 6 frysningar (Stryk 4982, Europa
  2631 och 2632; h3 och m20).
- Strukturprovet nedan: samma rader i 60 av 60 sparade indatapaket.
- Testet `MathmaxValueHalfTests.test_v3_lasar_inte_vardevikten_dubbletten_ar_belagd`
  låser det.

Paret ger alltid Δ 0, och vid grinden (n ≥ 40) blir det ett test utan information.
39 366 kr har alltså i praktiken ingen utmanare.

## Utmanaren (frusen regel)

- **Nyckel:** `mathmax-v4-x3-b39366-ev80`, etikett "EV högt · värdehalv", budget
  39 366, strategi `tuff`, värdevikt 0,8, `draw_risk`, `model_v3`, `value_half`.
- **Form:** oförändrad, 3 spikar + 1 halv + 9 hela = 39 366 rader.
- **Oförändrat mot standarden:** spikarna och deras tecken (sannolikhet först, skyddade
  X-matcher spikas inte), VILKEN match som halvgarderas och halvgarderingens FÖRSTA
  tecken (matchens mest sannolika).
- **Det enda som ändras:** halvgarderingens ANDRA tecken väljs som det av de två
  återstående tecknen som har högst `_sign_score(match, tecken, 0,8)` (sannolikhet ×
  (sannolikhet ÷ streck)^2,4, med marknadstaggarnas bonusar och straff), i stället för
  det näst mest sannolika.
- **X-regeln står kvar och går före värdet:** har matchen P(X) ≥ 0,26 eller är den
  skyddad (`draw_risk_context_v3`) och saknas X bland de två, byts andra tecknet mot X,
  exakt som i standarden.
- Värdevikt 0 ger standardens rader (testat), så värdevikten är det som skiljer.
- En ändring av regeln, vikten eller formen är en NY version, aldrig en ändring av
  nyckeln.

## Strukturprov (bara rader, inga utfall)

Gjort 2026-12-10 på de 60 sparade spel-ai-indatapaketen för Stryktipset (4973–4982)
och Europatipset (2613–2632), 6 h och 30 min. Inga resultat, utdelningar eller facit
lästes.

| | antal |
|---|---|
| `-ev80` = `-ev50` (v3) | 60 av 60 |
| utmanaren ≠ standarden | 39 av 60 (65 %) |
| varav halvgarderingens X byts mot outsidern (1X → 12 eller X2 → 12) | 39 |
| halvgarderingen redan 12, eller X kvar via X-regeln/värdet | 21 |

**Känd strukturegenskap som Granskaren ska väga:** utmanaren skiljer sig i praktiken
bara genom att släppa X i halvgarderingen när P(X) < 0,26 och folket understräcker
outsidern. Då faller förväntat antal X per rad med 0,5 i den kolumnen (en tredjedel av
raderna byter tecken där). Det rör samma krysskalibrering som omgångsanalysen
(`scripts/omgangsanalys.py`) bevakar; den ska redovisa utmanaren men inte behandla
egenskapen som ett byggarfel.

## Mätning (oförändrad grind)

- Familj `mathmax`, research-only: kan nominera, aldrig promovera eller påverka
  standarden, förslag, notiser eller CLV.
- Parat mot `mathmax-v3-x3-b39366-ev50` på samma produkt × omgång × frystid (h3, m20),
  samma indata, tidsriktig frysning och komplett utdelning
  (`RESEARCH_GATES["mathmax"]`, `pair: all_active`, enhet produkt).
- **≥ 40 parade omgångar per produkt** innan något kallas skillnad; preliminär
  avläsning från 10 är beskrivande. BH-FDR 10 % över familjens alla par.
- Ingen förbättring påstås i förväg; hypotesen är tvåsidig.
- Kohorten börjar på första h3-fönstret efter aktiveringscommiten. Ingen retrofrysning,
  ingen bakfyllning, och raderna från `-ev80` (v3) blandas aldrig in.

## Aktivering (efter Granskarens `godkänd`)

I EN commit, med Granskarens dom och tid i meddelandet:

1. Flytta konfigurationen från `MATHMAX_PENDING_CONFIGS` till
   `MATHMAX_FORWARD_CONFIGS` och lägg nyckeln i `HIDDEN_KEYS` (dold som föregångaren).
2. Lägg `mathmax-v3-x3-b39366-ev80` i en ny `RETIRED_2026_12_xx`-tuppel i
   `RETIRED_KEYS` och ta bort den ur `HIDDEN_KEYS`. Raderna ligger kvar orörda.
3. Uppdatera testerna (`test_mathmax_v4_vantar_pa_granskaren_och_fryses_inte` vänds,
   `test_gater` om versionsetiketten ändras), statusraden här och STATUS i
   `docs/plan.md`.

`underkänd` ⇒ ingen aktivering; `-ev80` (v3) fortsätter, och en ny utmanare är ett
nytt beslut. `för tidigt` ⇒ inget ändras.
