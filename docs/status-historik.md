# Statushistorik — daterade statusblock ur `docs/plan.md`

## STATUS (2026-12-17 — facitsidans fönster: omförsök inom poolvarvet när en produkt faller i ett öppet fönster; 2026-12-10 — maxtest-utmanaren mathmax-v4 (värdehalv) förregistrerad, väntar på Granskaren; 2026-12-09 — PH3-utmanaren payout-v3 ersätter payout-v2 på 13 matcher; 2026-12-04 — poolmodell v3 `pool-x3-v1`: borttaget 4-helgarderingslås/12-klipp, full 3^13 beam-search, X-balansering, draw_risk_v3 och fixad mathmax v3 med nya nycklar `x3-*`/`ph5-v5`/`reducedmax-v3`/`mathmax-v3` och all `dr1`-historik pensionerad orörd; 2026-12-01 — slutpass: ntfy-digest & nattfrid på driftsättning, anchor-v2 aktiv direkt (Smarkets 1X2/ÖU + SBOBET AH), radar v15 med FotMob MLS/OBOS + tempo/proxy-fix, oddset_model MAP-krympning & 1X2-only temperering, oddset_ledger 30 nya matcher + e-värde + BH-FDR på alla grupper, PH3-utmanare payout-v2 + Lazy Greedy, Dixon-Coles ρ i Big 9 & Bomben, X-skydd v3 på implied μ̂ ≤ 2,30, återstående WP-F UI/A11y; 2026-12-01 — nattpasset: Pinnacle avstängd i koden, admintoken på skrivande API, live-ou-v0.3 nödstopp, agentflödet upplåst; 2026-11-27 — livespel 275 rättat manuellt på 2–0 ur öppna källor; 2026-11-26 — livespel 257 rättat manuellt på Samans verifierade 2–0; 2026-11-23 — livekassan rättar på råa providernamn; 2026-11-08 — pool-name-v14 apostrofer och Instituto mot Newell's; 2026-11-07 pool-name-v13 Sarmiento mot Tigre; 2026-11-06 V2.2 v10 och poolstyrkan avslutade per 2026-11-05 09:30Z; Betfair Exchange och BetInAsia via Betexplorer som mätta referensböcker; bet365 via Betexplorer som referensbok i Oddset-vyn; Pinnacle spärrar Sverige; Smarkets och SBOBET ankrar värdemotorn (anchor-v1); SBOBET ny referenskälla och Smarkets synlig igen; 2026-11-05 Big 9: valet hög EV i appen; egen kupong i appen; Big 9 mäts även på 512 kr från SP96 554; 2026-11-04 Big 9 bara fulla system (ATG:s enskilda utfall) från SP96 554; Big 9 i appen (Poolspel → Big 9); pool-name-v12 LD Alajuelense; pool-name-v11 Slavia/Sparta Prag; livekassans alias Sporting Lissabon och Manchester United/Roma; 2026-11-02 Altenar borttagen som källa; 2026-10-25 livekassans resultat för matcher över svensk midnatt; 2026-10-24 Big 9 från ATG på facitsidan, SP96 mäts som Big 9; 2026-10-18 livekassan till 0 kr, byggaren och poolvarianterna städade, pool-name-v10; 2026-10-16 färre poolnotiser; 2026-10-15 livesidan för poolspelen)

Projektets aktuella kontrakt står här; historiska statusblock finns i
`docs/status-historik.md`. Senaste överlämning:
`docs/overlamningar/overlamning-2026-11-06-v22-poolstyrka-avslutade.md`.

**Nytt 2026-12-17:**
- **Omförsök för facitsidans fönster** (beslut driften-2026-12-17-missat-topptipset,
  val 0). Topptipset Extra 1893 blev `missat` vid 30m: fönstret [T−35, T−30] rymmer
  EN femminuterstick, och den (18:57Z) fick timeout/DNS-fel för Stryk och Extra.
  Topptipset-familjen scannar ~12 omgångsnummer per varv (ingen listning), så den
  fälls oftare av korta avbrott. Nu görs en fallen produkt om i samma tick (15 s
  paus, ≤ 60 s) när ett av dess fönster är öppet och saknar paket
  (`indata.pending_windows`, `cli._retry_for_facit`), och ett sådant fönster ger
  basvarv på varje tick (`pool_tick_due(facit_pending=)`). Fönster, frister och
  missat-regeln oförändrade. 4400 6h (totalt DNS-avbrott > 45 min) och 4410
  (inställd omgång) gick inte att rädda. `docs/spelai-facit.md` § indatapaketet.

**Nytt 2026-12-10:**
- **mathmax-v4 förregistrerad, väntar på Granskaren** (beslut
  forskaren-2026-12-10-mathmax-v3-dubblett, val 1). `mathmax-v3-x3-b39366-ev80` är en
  exakt kopia av standarden `-ev50`: v3-vägen läser aldrig värdevikten (samma
  `rows_hash` i alla 6 frysningar, samma rader i 60 av 60 sparade indatapaket).
  Ersättaren `mathmax-v4-x3-b39366-ev80` (`builder.MATHMAX_VALUE_HALF_VERSION` =
  `mathmax-halv-varde-v1`) väljer bara halvgarderingens andra tecken på värde
  (`_sign_score`, vikt 0,8); spikar, halvgarderad match, favorittecknet och X-regeln
  är standardens. Strukturprov (bara rader): skiljer i 39 av 60, alltid genom att X i
  halvgarderingen byts mot outsidern. Står i `MATHMAX_PENDING_CONFIGS` och **fryses
  inte** förrän Granskaren godkänt; då byts den in och v3-ev80 pensioneras i samma
  commit. Tills dess fryses v3-ev80 som förut. `docs/ph3-mathmax-v4-forregistrering.md`.

**Nytt 2026-12-09:**
- **payout-v3 ersätter payout-v2 på 13 matcher** (beslut
  forskaren-2026-12-09-payout-v2-krysskollaps, val 0). Forskarens strukturprov (bara
  rader, inga utfall): payout-v2 på Stryk/Europa gav 1,15 X per rad mot marknadens
  E[#X] 3,09 och 23 % rader med 0 X — samma krysskollaps som x3 — eftersom
  13-matchsvägen byggde egna kandidater utan x4:s X-kvot. Nya PH3-utmanare
  `payout-v3-b256-medel`/`payout-v3-b512-medel` (`app/pool_payout_v3.py`, bara
  13-matchsspel): exakt x4:s kandidater (`_rank_ev_rows`, fullt 3^13, värdevikt 0,5)
  och x4:s X-kvot (1–6 X) som partitionsmatroid i payout-v2:s Lazy Greedy;
  utdelningsmodellen, B = 20 × budget och scenarierna är payout-v2:s (delad
  `pool_payout_v2.lazy_greedy_select`, byte-identisk för v2). payout-v2 fryses inte
  längre för Stryk/Europa (`PAYOUT_V2_STOPPED_PRODUCTS`, pensionerad per produkt via
  `retired_for`, aldrig i `RETIRED_KEYS`) men fortsätter oförändrad på 8-matchsspelen.
  Gamla payout-v2-rader orörda. Mätning som förut: parat mot `x4-b256-medel`,
  ≥ 40 parade omgångar, BH-FDR 10 %. `docs/ph3-payout-v2-forregistrering.md`.

**Nytt 2026-12-01 (nattpasset 2026-11-30, logg: `docs/nattpass-2026-11-30-logg.md`):**
- **Pinnacle avstängd** (`pinnacle.ENABLED`, env `PINNACLE_ENABLED=1` slår på): inga
  anrop, inga falska frånvarorader eller gula varningar; tyst veckoprov
  (`data/pinnacle-veckoprov.jsonl`, vaktens `pinnacle_veckoprov` varnar när den svarar).
  CLAUDE.md: "Pinnacle" som krav läses "aktivt marknadsankare".
- **Skrivande API kräver admintoken** (`X-Spelkompisen-Token`, `backend/.env`), vite-proxyn
  på 5175 lägger på den; GET öppnar databasen `mode=ro`. `Storage` har
  `PRAGMA user_version`-fingeravtryck.
- **Backupen** pushar med IPv4 + 443-reserv + omförsök, gc före push.
- **Live:** `live-ou-v0.3` aktiv som nödstopp (avstår alltid) efter −2 461 kr på 300 spel.
- **Agentflödet:** Granskaren har trigger, godkända förbättringsförslag genomförs (utan
  självdriftsättning), inkorgens klartext/följd bevaras (spelai-schema-v2, migrerad med
  backup), besvarade beslut ger ingen notis, insats i 50-kronorssteg. Kors-repo-
  kontraktstest mot agentens riktiga kod.
- **anchor-v2** **AKTIV fr.o.m. 2026-12-01T07:00:00Z** (`docs/anchor-v2-forregistrering.md`):
  Smarkets spread-tak (≤ 200 bp) + microprice + Betfair Exchange-konsensus (≤ 2 pp),
  BetInAsia utesluten (pris 1–2 dygn gammalt), Smarkets Ö/U som Ö/U-ankare, SBOBET alla
  AH-linor + `max_bet` (alt-linor i CLV-stängning). `derive.dc_invert` (`derive-dc2d-v1`)
  driver även Bombens marknadsankring + Dixon-Coles ρ = −0,06.
- **Modell, ledger & radar v15:** `oddset_model` (Gamma-Poisson MAP-krympning,
  säsongsbrott >180 d × 0,65, xG-tak 3,8, 1X2-only temperering, Smarkets Ö/U-ankring),
  `oddset_ledger` (30 nya matcher för grönt, lika matchklustervikt i bootstrap, alltid
  giltigt e-värde, BH-FDR på alla testbara grupper), `live_radar` **chance-gap-shadow-v15**
  (FotMob MLS/OBOS, `recent_xg` tempo-filter, tidsnormaliserad `rate_gap`, dedupad proxy,
  matchklustrad KI90 i `live_settlement`).
- **pool-payout-v2 & WP-E:** PH3-utmanare (`payout-v2-b256-medel`, `payout-v2-b512-medel`)
  registrerade i `pool_system_ledger` (exakt 3⁸ för 8 matcher, beam + Lazy Greedy för 13),
  `big9_builder.cell_probabilities_dc` (ρ = −0,08), `builder.draw_risk_values_v3`
  (implied μ̂ ≤ 2,30), retroaktiv PIT-ablation körd utan framåtblick.
- **Notis & WP-F UI/UX:** `notis.py` respekterar tysta timmar för `driftsattning` och
  buntar ≥3 rutinhändelser till ett sammandrag; `FORSLAG_START` framflyttad till
  `2026-12-01T07:00:00Z`. Oddset-vyn (`DetailChart`/`ModelCompare` lyfta till modulnivå,
  `+ Referenser`-toggle), `Big9View` (byggaren ovanför egen kupong + `buildSeq`),
  `CouponPanel` (egen kupong kan bokföras som spelad, inline-fel i stället för `alert()`,
  smidig omsättningsinmatning), native `<dialog>` på kupongdetalj, tangentbords-a11y,
  visibility-pausad polling och kollapsad forskningskö i `spel-ai-kompisen`.

**Nytt 2026-11-27:**
- **Livespel 275 rättat manuellt** (beslut driften-2026-11-27-livespel-275-saknar-resultat,
  val 1: rätta med resultatet från en öppen källa). Inter Club d'Escaldes–FC Köpenhamn
  (Conference League 2026-11-26 20:00Z, under 2,5 @ 1,91, 50 kr) saknades i
  `oddset_results` (17 av dagens 18 CL-resultat fanns) och vakten larmade
  `livespel_orattat`. Slutresultatet 2–0 enligt ESPN, Flashscores matchrapport och
  365scores, i linje med Kambis sista livepris. Rättat med den befintliga
  `scripts/ratta_livespel_manuellt.py` 2026-11-27T01:08:24Z: vinst +45,50 kr, 0 öppna
  livespel. Ingen kodändring; `oddset_results` orörd. Varför Flashscore-hämtningen missar
  enstaka europacupmatcher (andra gången på två dygn) är fortfarande inte utrett (val 0
  valdes inte). `docs/db-atgarder.md`, `docs/spelai-facit.md` § 16.

**Nytt 2026-11-26:**
- **Livespel 257 rättat manuellt** (beslut driften-2026-11-26-livespel-257-orattat,
  val 2: Saman verifierar slutresultatet, kommentar "2-0"). Atlético Madrid–Viking
  Stavanger (Champions League 2026-11-25 20:00Z, över 4,5 @ 2,65, 50 kr) låg orättat och
  vakten larmade `livespel_orattat`: Flashscore-hämtningen gav aldrig matchens resultat
  (8 andra CL-resultat samma kväll fanns). Ny väg `livekassa.ratta_manuellt` +
  `scripts/ratta_livespel_manuellt.py` (torrkörning som standard, backup före `--skarp`):
  samma `ou_utfall`/`_nasta_pris` som `ratta`, journalen `live_rattat` bär
  `kalla: manuellt` och beslutets id. `oddset_results` rörs INTE (ett manuellt resultat är
  ingen källobservation). Kört 2026-11-26T06:23:00Z: förlust −50 kr, 0 öppna livespel.
  Varför insamlingen missade matchen är inte utrett (val 0 valdes inte).
  `docs/db-atgarder.md`, `docs/spelai-facit.md` § 16.

**Nytt 2026-11-23:**
- **Livekassan rättar på råa providernamn** (beslut
  driften-2026-11-23-livespel-245-orattat, val 0). Spel 245 (Racing Santander–Real
  Sociedad, 2026-11-22) låg orättat och vakten larmade `livespel_orattat`: resultatet
  fanns (Flashscore 3–2, samma namn som Oddset), men `oddset_data.merged_results`
  kanoniserade raden till "santander"/"sociedad". `livekassa._resultat` prövar nu sist
  radens `home_raw`/`away_raw` med samma `_result_for`; spelet rättas till förlust −50 kr
  av nästa `ratta`. Bara livekassan; radarns namnregel och `TEAM_ALIASES` orörda.
  `docs/spelai-facit.md` § 16.

**Nytt 2026-11-08:**
- **pool-name-v14** (beslut driften-2026-11-07-topptipset-4436-instituto-newells-alias,
  val 0): poolmatcharen tar bort apostroferna ´ (U+00B4) och ’ (U+2019) före
  jämförelsen, som ' redan togs bort (`odds_provider._POOL_APOSTROPHES`, bara i
  `_norm_team`; Oddsets globala `norm_team` är orörd), plus kontextaliaset Instituto de
  Cordoba → Instituto, BARA när SvS-motparten är Newells Old Boys. Topptipset 4436 match 8
  (Instituto de Cordoba–Newell´s Old Boys, 2026-11-08 01:00Z) fick ingen Pinnacle och
  vakten larmade `pool_pinnacle_saknas`: "Instituto – Newells Old Boys" vid exakt avspark
  gav sidopoäng 0,0/0,97 (SvS skriver "Newell´s"). Med ändringen länkas paret på nivå A.
  Instituto mot andra motparter prövas som förut (v8:s nivå D kräver exakt motpart).
  Pinnacle spärrar Sverige, så ändringen verkar först när Pinnacle svarar igen; larmet
  kan återkomma av spärren. Inget bakfyllt.

**Nytt 2026-11-07:**
- **pool-name-v13** (beslut driften-2026-11-07-topptipset-4433-sarmiento-alias, val 0):
  kontextaliaset Sarmiento → Sarmiento de Junin, BARA när SvS-motparten är Tigre.
  Topptipset 4433 match 2 (Tigre–Sarmiento, 2026-11-07 01:00Z) fick ingen Pinnacle och
  vakten larmade `pool_pinnacle_saknas`: "CA Tigre – Sarmiento de Junin" vid exakt avspark
  gav sidopoäng 0,0/0,0. Sarmiento ensamt är tvetydigt (Junín och Resistencia), därför
  inget globalt alias. Pinnacle skriver motparten "CA Tigre", så kontextaliaset bär
  Pinnacles egen motpartsform (`_POOL_CONTEXT_OPPONENTS`, bara för paret); med det länkas
  paret på nivå D (Tigre-sidan är ett icke-generiskt delnamn). Ingen ny regel i övrigt;
  4418 Sarmiento–Rosario länkas fortfarande inte. Omgång 4433 är stängd och Pinnacle
  spärrar Sverige, så ändringen verkar först när Pinnacle svarar igen. Inget bakfyllt.

**Nytt 2026-11-06:**
- **V2.2 v10 och poolstyrkans manifest v2 AVSLUTADE per 2026-11-05 09:30Z** (beslut
  2026-11-06-v22-manifest-pinnacle, val 0). Båda var frysta mot Pinnacle, som spärrar
  Sverige; missat är missat. `ENDED_COHORTS` i `oddset_v22`/`pool_strength_shadow`
  (nyckel = shadow_version `v22-fed39cbd`/`ps-8cbcf320`; manifestfilerna orörda): ingen
  ny capture, inga rader ändrade (V2.2 1 611 rader/1 250 eligible med träningsgrinden
  NÅDD — `underlag klart` står kvar, en skörd är ett eget beslut; poolstyrkan 2 419
  captures/545 eligible, under grinden, senaste 2026-11-04 22:02Z). Idag larmar inte längre för V2.2
  (`/api/health` → `v22.status = ended`) eller styrkeshadowen; `cli.py gater` och
  Tester visar `avslutad`, Poolstyrka ligger i testarkivet, Labb visar V2.2 som avslutad.
  Ny kohort mot anchor-v1 bara efter ett eget förregistrerat beslut. "För lite färsk
  Pinnacle" på poolomgångarna står kvar — poolens sharp är ett eget beslut.
- **Betfair Exchange och BetInAsia som referensböcker** (beslut
  driften-2026-11-06-betexplorer-per-bok, val 0; `app/betexplorer.py`). Samma
  Betexplorer-svar som bet365 bär båda böckerna, så de kostar inga egna anrop: 1X2,
  Ö/U exakt 2,5 och handikappets huvudlina, källor `betfair_ex`/`betinasia` i
  `oddset_odds` och presence-ledgern. Takten är gemensam och högst ett anrop per match
  och marknad och timme (bet365:s 25 min inom 3 h blev 60 min). I `REFERENCE_BOOKS`
  (aldrig bok att slå, aldrig ankare, signalversionerna oförändrade); Oddset-vyn visar
  raderna `BFX`/`BIA`. **Mätningen:** `cli.py betexplorer-matning [--sedan ISO]` parar
  varje capture med Smarkets (1X2, Ö/U 2,5) och SBOBET (handikapp, samma lina) som de
  var vid observationen (≤ 45 min bekräftelse, inget senare pris) och visar avvikelse,
  snedhet, marginal och bokens prisålder. Beskrivande — ett ankarbyte är ett eget beslut.
- **bet365 som referensbok** (beslut 2026-11-06-betexplorer-bet365, val 0;
  `app/betexplorer.py`). Betexplorers publika fixtursidor och sidans egen
  `/match-odds/`-JSON ger bet365:s 1X2, Ö/U och handikapp (huvudlinan = mest balanserad)
  med bokens egen ändringstid per tecken. Femton belagda ligor (14 ligor 130/130 matcher
  parade, Champions League 18/18), matcher inom 7 dygn, sist i djupvarvet med ≤ 240 s och
  3 s mellan anropen (~22 matcher per varv i provkörningen). Oddset-vyn visar raden `365`
  bredvid Sm/SBO och tooltipen när bet365 senast ändrade priset. I `ANCHOR_SOURCES` via
  `REFERENCE_BOOKS`: aldrig bok att slå, aldrig ankare; signalversionerna oförändrade.
  Europa/Conference League beläggs när vi har matcher där. Betfair Exchange/BetInAsia
  läses sedan samma dag ur samma svar (punkten ovan).
- **Pinnacle spärrar Sverige** sedan 2026-11-05 09:30Z (Cloudflare 403 på allt, även
  www.pinnacle.com). Ingen väg runt (källgränsen). Värdemotorn, CLV, steam, poolens
  sharp-underlag och liveblindtestets Pinnacle-del står still. Betfair lämnade Sverige
  2025-07-16 och är stängd av samma skäl.
- **SBOBET** (`app/sbobet.py`, i drift 2026-11-06T00:17:05Z, första djupvarv 00:30Z) samlar
  1X2 och handikappets huvudlina ur de publika datumsidorna, sex dagar framåt, för fjorton
  ligor med belagda liga-id:n (127 matcher i första varvet). Referenskälla i
  `ANCHOR_SOURCES`, aldrig en bok att slå. 1X2-marginal ~15 %, handikapp ~4,7 %.
- **Smarkets** visas igen (`UI_HIDDEN_SOURCES` tom); Smarkets och SBOBET står som
  referensrader i Oddset-vyns matchrad. Källprovet har båda som stödkällor och Pinnacle som
  stödkälla.
- **anchor-v1** (Samans beslut 2026-11-06, i drift 00:52:15Z, `ANCHOR_SWITCH_AT`
  00:48Z): Smarkets ankrar 1X2 och SBOBET handikappets huvudlina i värdemotorn, steam,
  notisvakten, CLV-stängningen och WP5-ledgern. Ö/U och hörnor har inget ankare. Ingen
  driftjustering (band-v8 är Pinnacle-kalibrerad). Ny sharp-version `s-2bd0ddd1` och
  modellversion `m-d3d8e5d0` — facitet börjar om. Första API-svaret: 462 1X2-poster mot
  Smarkets, 144 handikapp mot SBOBET. **Står kvar på Pinnacle (stilla):** poolens sharp
  (bygge, PH3, pit-v4, X-skyddets total, m20-reserven), modellens totalankring och
  Ö/U-sharp. V2.2 v10 och `pool-strength-blend` manifest v2 (ingen capture sedan
  2026-11-04 22:02Z, baslinjen är Pinnacle) är avslutade (punkten överst). Poolens
  ankare är ett eget beslut.
- **pool-reference-v1** (Samans val "bara visning" 2026-11-06): poolanalysen visar
  Smarkets (`Sm`) eller SBOBET (`SBO`) där Pinnacle-raden stod, kopplat exakt på Kambi-id.
  Underlagsvarningen blir `info` ("Pinnacle spärrad — Smarkets/SBOBET som referens i N/M")
  när varje match utan Pinnacle har referens. Bygget, PH3, PIT, X-skyddet och CLV orörda.
- **pool-draw-risk-v2** (Samans val "X-skydd via Kambi" 2026-11-06): där Pinnacle-totalen
  saknas styr Svenska Spels/Kambis Ö/U-lina X-skyddet (samma ≤ 2,25-regel) i appen, PH3
  och spelai-standarden. Inför varje frysning hämtas omgångens linor direkt (~0,1 s/anrop);
  läsningen är as-of med 90 min färskhet. Datumnot i PH3, nycklarna oförändrade. SBOBET:s
  publika sidor saknar Ö/U; Smarkets Ö/U (bara halva linor) blir visning.

**Nytt 2026-11-05:**
- **Big 9: valet hög EV** (beslut 2026-11-04-big9-hog-ev-i-appen-omforsok, val 0).
  Byggaren i Poolspel → Big 9 har ett tredje val, **hög EV** = värdevikt 1,0 (celler på
  p/q, max EV, samma `build_full_system`), märkt "färre rätt, sällsynta stora vinster".
  Medel förblir standard; ett hög EV-bygge bär aldrig `standard_key`. Facitsidan mäter
  inte hög EV (ingen ny nyckel eller frysning) — skuggan per SP96-omgång följer
  Forskaren i agentens repo. `docs/spelai-facit.md` § 19.4.
- **Big 9: egen kupong** (beslut 2026-11-04-big9-lagg-till-i-kupong-omforsok, val 0).
  Poolspel → Big 9 har sektionen **Egen kupong** (öppna omgångar utan Wild Card): tryck
  på en ruta (1 Ö … 2 U) per match för att lägga till eller ta bort; varje ruta visar
  folkets streck och modellens % (ATG:s odds utan marginal), en vald ruta även kvoten
  modell/streck (grön över 1, röd under 1). Kupongen visar form (4·2·1…), rader,
  kostnad, chans för 9 rätt enligt modellen (produkten av valda rutors sannolikhet,
  struken match = rätt) och folkets andel för samma rader (produkten av strecken,
  matcherna oberoende); saknas modell eller streck visas `–`, aldrig en gissning.
  Byggarens system läses in som start ("Läs in byggarens system"/"Ändra i egen kupong")
  och sparas per öppen omgång i `localStorage` (`big9_kupong`). Ren frontend
  (`lib/big9.js`: `couponStats`, `toggleCell`, `couponFromSystem`), samma API-svar som
  förut; backend, insamling, standard och facitsidans mätning orörda. Inga spel läggs.
- **Big 9 på 512 kr** (beslut 2026-11-04-big9-niva-512-omforsok, val 0). Facitsidan
  mäter SP96 även på 512 kr = högst 1 024 rader, från omgång **554** (samma som fulla
  system; `nivaer.ATG_NIVAER_FRAN`, `nivaer_for(produkt, omgång)`). Standard
  `big9-fullsystem-v1-sp96-b512-medel` (samma `build_full_system`, medel), agenten
  får `nivaer: [256, 512]` och svarar på båda; facit per nivå i `per_niva_atg`.
  Omgångarna före 554 behåller bara 256 kr, inget bakfyllt. `docs/spelai-facit.md` § 19.3.

**Nytt 2026-11-04:**
- **Big 9: bara fulla system** (beslut 2026-11-04-big9-fullt-system, val 0). ATG tar
  inga reducerade urval och ingen radfil, bara "Spela enskilda utfall": valfria av de
  sex cellerna per match. Från **SP96 omgång 554** (`nivaer.FULLT_SYSTEM_FRAN`) gäller:
  standarden är `big9-fullsystem-v1-sp96-b256-medel`
  (`big9_builder.build_full_system`: en cellmängd per match, rader = korsprodukten ≤
  512), och agentens rader godtas bara som exakt hela korsprodukten (annars
  `ogiltigt`). Paketet säger det (`rader.fullt_system`, schema
  `spelai-indata-big9-v3`). Appens byggare bygger samma fulla system och visar
  **kupongen att markera hos ATG** (sex rutor per match, formel a × b × … = N rader).
  Omgång 546 (6h-fönstret 13:45Z, minuter efter driftsättningen) körs helt under de gamla reglerna;
  frysta rader är orörda och rättningen är oförändrad. Serierna `big9-varderader-v1-*`
  och `big9-fullsystem-v1-*` jämförs aldrig som en serie. `docs/spelai-facit.md` § 19.2.
- **Big 9 i appen** (beslut 2026-11-04-big9-i-byggaren, val 0): Poolspel har fliken
  **Big 9** (`src/big9/Big9View.jsx`, `POOL_TABS`) med ATG-omgångarna (öppna först,
  annars de senaste stängda), matcherna med ATG:s odds (1X2 + Ö/U 2,5), vår sannolikhet
  och folkets streck för de sex cellerna (värdefärg 1,08/0,92) och byggaren:
  `big9_builder` via facitsidans paket (`app/big9_view.py`, `/api/big9/system`), strategi
  medel/säker (värdevikt 0,5/0,2), budget 16–1 024 kr. Raderna visas som kupongbild
  (täckning per match + rad för rad) eller text (kopiera/ladda ned .txt) med länk till
  atg.se/sport/big9 — ATG:s radfilsformat är overifierat, inga spel läggs. Bara rena
  läsningar av ATG-tabellerna; insamling, standard och facitsidans mätning orörda
  (`build_payload` tar `horizon=None` för appen, facitsidans paket byte-identiska).
- **pool-name-v12** (beslut drift-2026-11-04-topptipset-4429-alajuelense-alias, val 0):
  poolaliaset LD Alajuelense → Alajuelense. Topptipset 4429 match 8 (CD Escorpiones
  Belen–LD Alajuelense, 2026-11-05 02:00Z) fick ingen Pinnacle och vakten larmade
  `pool_pinnacle_saknas:topptipset:4429`: `pool_match_diagnostic` gav "Escorpiones Belen
  – Alajuelense" vid exakt avspark sidopoäng 0,0/0,0. Med aliaset länkas paret på nivå D
  (Escorpiones-sidan är ett icke-generiskt delnamn). Krockprov mot 2 379 namn i
  diagnostiken: bara LD Alajuelense fick ny nyckel. Frysta kuponger orörda, inget bakfyllt.
- **pool-name-v11** (beslut 2026-11-04-europa-2622-slavia, val 0): poolaliasen Slavia
  Prag/Slavia Prague → Slavia Praha och Sparta Prag/Sparta Prague → Sparta Praha.
  Europatipset 2622 match 1 (Slavia Prag–Arsenal, 20:00Z) fick ingen Pinnacle:
  `pool_match_diagnostic` gav "Slavia Prague – Arsenal" vid exakt avspark sidopoäng
  0,0/1,0. Krockprov mot 2 378 namn i diagnostiken: bara Slavia Prag, Slavia Prague och
  Sparta Prague fick ny nyckel. Frysta kuponger orörda, inget bakfyllt.
- **Livekassans resultatalias Sporting Lissabon** (beslut
  drift-2026-11-03-alias-sporting-lissabon, val 0): spel 173 (Shakhtar Donetsk–Sporting
  Lissabon, CL 2026-11-03) låg orättat eftersom Flashscores resultat heter "Sporting CP".
  `livekassa.RESULTAT_ALIAS` fick `sporting lissabon` → `sporting cp`; nästa `ratta`
  rättar spelet och släcker `livespel_orattat:livekassa`. `docs/spelai-facit.md` § 16.
- **Livekassans resultatalias Manchester United och Roma** (beslut
  drift-2026-11-04-alias-manchester-united, val 0): spel 174 (Manchester United–Roma,
  CL 2026-11-03) låg orättat eftersom Flashscores resultat heter "Manchester Utd"–"AS
  Roma" (3–2). `RESULTAT_ALIAS` fick `manchester united` → `manchester utd` och `roma` →
  `as roma`; nästa `ratta` rättar spelet. Serie A:s `roma` träffar på de råa namnen och
  når aldrig aliaset. Inga historiska rader ändras. `docs/spelai-facit.md` § 16.

**Nytt 2026-11-02:**
- **Altenar borttagen som källa helt** (beslut 2026-11-02-altenar-pausa, val 1). Hela
  Altenar-värden har svarat 403 sedan 2026-10-21 — Betinia i källprovet (larmet
  `kalla_nere:altenar` rött i 12 dygn) och Ninja Casino (`ninjacasinose`) i
  Oddset-insamlingen, livejournalen och poolens liverättning; att runda skyddet är
  stängt. Borta: `app/altenar.py`, `ninjacasino` ur `oddset.BOOKS` och ligornas
  `altenar`-id, Ninja ur `live_signal_ledger` (prisval nu färsk Pinnacle → Kambi) och ur
  `pool_played.attach_live_odds` (Kambi → Pinnacle), `check_altenar` ur källprovet (inget
  veckoprov), N-raden och Ninja-källhälsan i Oddset-vyn. Larmet släcks vid nästa
  källprov. Historiska `ninjacasino`-/`ninja`-rader orörda och visas som historik.
  Iakttagelse (ej ändrad): radarns löpande kohort `chance-gap-shadow-v14` (från
  2026-10-15T22:00Z) har 31 signaler prissatta av Ninja 16–20/10; från 2026-10-21 gav
  Ninja bara `source_error`, så prisvalet efter borttagningen är detsamma som de senaste
  tolv dygnen. Ingen ny radarversion — det är ett eget beslut om någon vill ha det.

**Nytt 2026-10-25:**
- **Flashscore-resultat för matcher över svensk midnatt** (beslut
  livekassa-saknat-resultat-nyrb-miami-2026-10-25, val 0): spel 111 (New York Red
  Bulls–Inter Miami CF) rättades inte eftersom matchen låg i både dagsfeed −1 och 0
  med samma id, och två kopior bröt entydighetskravet i `refresh_recent_results`.
  `flashscore_data._unique_finished` slår ihop identiska kopior (samma id, lag,
  avspark, stadium, ställning); motstridiga kopior avvisas som förut. Gäller
  livekassan och radarns signaljournal (facit). xG-/frånvarovägarna orörda
  (iakttagelse). `docs/spelai-facit.md` § 16.

**Nytt 2026-10-24:**
- **Big 9 från ATG på facitsidan** (beslut driften-2026-10-24-big9-atg, val 0).
  `app/atg.py` samlar in ATG:s publika offering-lista (BIG9 och SP96) append-only
  med egen kadens först i pool-tick; `app/big9_builder.py` är standarden
  (`big9-varderader-v1-b256-medel`: värderader medel, sex celler 1X2 × Ö/U 2,5,
  Wild Card, 7–9 rätt, 512 rader à 0,50 kr); `app/spelai/big9.py` fryser 6h/30m
  ur samma fönster som poolspelen och rättar mot ATG:s publicerade potter (regeln
  återger alla 101 avgjorda omgångars belopp exakt). Big 9 räknas separat
  (`per_niva_atg`). `docs/spelai-facit.md` § 19.
- **SP96 mäts som Big 9** (beslut 2026-10-24-sp96-ar-big9, val 0): `atg.MEASURED`
  = `("sp96",)`; gamla BIG9 samlas in om den dyker upp igen men mäts inte. Standard
  `big9-varderader-v1-sp96-b256-medel` = samma byggare utan Wild Card, 6–9 rätt
  (35/15/15/35 %), 512 rader à 0,50 kr, strategi medel, frysning 6h/30m.
  Återbetalningsandelen läses ur omgångens publicerade potter (omgång 517: 72,75 %,
  inte uttagets 75 %), annars 1 − uttag; paketschema `spelai-indata-big9-v2`.
  `W` är ogiltigt i SP96. Rättningen oförändrad; att den stämmer för SP96 prövas
  vid första rättningen (`payout_kr` mot `published_payout_kr`). Omgång 517:s
  6h-fönster öppnade före `facit_start_big9` och räknas inte. `docs/spelai-facit.md`
  § 19.1.
- **Tidskänsligt CDN-Age-test rättat** (beslut 2026-10-23-tester-roda-cdn-age, val 0):
  `test_book_cdn_age_backdates_confirmation` fällde nattkörningen 2026-10-23. Orsaken var
  den UNDRE gränsen: `report["at"]` sätts när `collect()` startar, så avdraget är 120 s
  minus tiden fram till bokanropet, och gränsen 119 s föll så fort det tog över en sekund
  (uppspelat med fördröjning: 114 s). Gränserna är nu `120 − elapsed − 1 ≤ avdrag ≤ 121`
  med `elapsed < 60 s`. Bara testet ändrat; insamlingen orörd.

**Nytt 2026-10-21:**
- **Livekassans resultatalias för spel 80** (beslut livekassa-alias-sabah-dortmund-2026-10-20,
  val 0): `RESULTAT_ALIAS` översätter Sabah FK → Sabah Baku och Borussia Dortmund →
  Dortmund (Flashscores namn), så spel 80 rättas av nästa `ratta`. Inget bakfyllt
  utöver settlat resultat; radarns och Oddsets alias orörda. `docs/spelai-facit.md` § 16.

**Nytt 2026-10-18:**
- **Livekassan spelar till 0 kr** (beslut koordinatorn-2026-10-18-livekassa-till-noll, val 0): `livekassa.SPARR_KR`
  = 0, så ett fiktivt livespel godkänns så länge tillgänglig kassa efter spelet är
  minst 0 kr; avslagsskälet heter nu "kassan skulle hamna under 0 kr". Spärren låg
  vid 7 500 kr. Historiska rader och tidigare nekade spel orörda; agentens egen
  spärr vid 8 500 kr och livegränserna för en förbättring (≥ 200 spel, ≥ 60 dagar,
  undre KI90 > 0) påverkas inte. `docs/spelai-facit.md` § 16.
- **Byggaren städad** (beslut koordinatorn-2026-10-18-stada-byggaren-2, val 0; underlag
  spel-ai-kompisens P3, Granskarens dom 2072939). Poolspelets byggare erbjuder bara
  Värderader (förval), Reducerat och Matematiskt; Färgreducering, Egen reducering,
  Svenska Spels R-system, radprofilerna Träffsäkrare/Radform v1/Täckningstest v1 och Två
  kompletterande kuponger är gömda. Värdevikten är låst på 50 % och reglaget gömt — även
  vid säker (PH3:s säker-nycklar mäts med 0,2, så säker i appen motsvarar ingen mätt
  nyckel). Ett sparat dolt val börjar om på Värderader. `builder.py`, API:t, PH3 och
  historiska kuponger med sina etiketter orörda. Iakttagelse (ej ändrad): R 3-3-24 byggs
  med `_greedy_cover`, som inte är optimal och bryter lika lägen i mängdens
  iterationsordning — 36–41 rader beroende på `PYTHONHASHSEED` (uppmätt 12 frön), aldrig
  Svenska Spels 24; Forskarens 39 och CLAUDE.md:s 38 är två dragningar av samma slump.
- **pool-name-v10** (beslut drift-2026-10-18-pool-perez-zeledon-alias, val 0):
  poolaliasen Perez Zeledon → Municipal Perez Zeledon och CS Herediano → Herediano
  (Topptipset 4394 match 8 fick `not_listed`, sidopoäng 0,0/0,0 i
  `pool_match_diagnostic`). Krockprov mot 2 025 namn i diagnostiken: bara de två
  avsedda namnen fick ny nyckel. Frysta kuponger orörda, inget bakfyllt.
- **Poolvarianterna städade** (beslut koordinatorn-2026-10-18-stada-poolvarianter,
  val 0; underlag spel-ai-kompisens P2-granskning). PENSIONERADE (fryses inte
  längre, historiken kvar som pensionerad, inga nycklar ändrade): tuff på alla
  budgetar, `dr1-b144-*`, `dr1-b1024-*`, `dr1-b512-saker`, `dr1-b256-medel-sharp`
  och de tre `poolopt-v1`-armarna (grinden `avslutad`, ingen sista avläsning vid
  120). DOLDA men frysta: `dr1-b256-saker`, PH5:s byggarslump/favoritrad/maxev,
  `reducedmax-v2-…-ev80` och `mathmax-v2-…-ev80` — `hidden` i API-svaren, borta ur
  Tester/Autopool, prövas igen vid n ≥ 40 (kring mitten av december). SYNLIGA:
  standarderna `dr1-b256-medel`, `dr1-b512-medel`, `ph5-v4-dr1-b5000-medel`,
  `reducedmax-v2-dr1-b20000-ev50`, `mathmax-v2-dr1-b39366-ev50`. Byggaren erbjuder
  bara säker/medel (ett sparat tuff-läge börjar om på medel). Championens
  utmanarfamilj är nu 256 säker och 512 medel, så FDR-familjen är mindre än förr;
  pensionerade utmanares historik ingår inte i rapporten. Facitsidan, standarden
  per nivå och historiska rader orörda. Ingen förbättring påstås.

**Nytt 2026-10-16:**
- **Notislänken öppnar beslutssidan** (beslut koordinatorn-2026-10-16-notislank,
  val 0): `SPELAI_NOTIS_LANK` = `http://100.106.151.124:5175/` (Tailscale-IP,
  Tailscale måste vara på i telefonen). `notis.lank_for`: beslut → `#/beslut/<id>`,
  övriga notiser → agentens app på 5176. Testnotis: `cli.py spelai-testnotis`
  (journalen `notis_test`). `docs/spelai-facit.md` § 9.
- **Färre poolnotiser** (beslut koordinatorn-2026-10-16-notiser-pool, val 0):
  `notis.aviseras` i `notis.kandidater` styr både ntfy och chattbudet. 6 h-
  versionen ger ingen notis; Topptipset-familjen aviseras bara när spelstoppet
  ligger 12:00–22:00 svensk tid (inklusive); Stryktipset/Europatipset som förut;
  missade och ogiltiga förslag alltid. Frysning, facit och mätning orörda
  (`docs/spelai-facit.md` § 9 och § 15).

**Nytt 2026-10-14/15:**
- **Livesidan `#/live`** (Samans önskemål 2026-10-15): alla pågående poolomgångar
  sida vid sida med ställning, klocka, livepris, prognos per rad, folkets andel med
  allt rätt och för egna kuponger levande rader per nivå, chans och vad som krävs
  för alla rätt. `app/pool_live_view.py` räknar i bakgrunden var 20:e s;
  `GET /api/pool/live` läser bara. Idag visar "Live nu" ur samma svar och räknar
  inte längre liverättning själv; Mina kuponger återanvänder hubbens kupongbild;
  `/api/payouts` cachas 60 s.
- **vakt-v5** (beslut koordinatorn-2026-10-14-sofascore-larm, val 0): Sofascore
  ur källprovet, tyst veckoprov i egen logg som bara säger till när källan svarar
  igen. `KANDA_FEL` är tom.
- **pool-name-v9** (beslut koordinatorn-2026-10-15-pinnacle-alias, val 0): svenska
  klubbnamn jämförs utan IF/BoIS/FK/BK och utan genitiv-s på ordet framför formen
  (Topptipset 4390 Sandviken–Östersund, 4395 Varberg–Helsingborg), plus poolaliaset
  SC Delhi → Sporting Club Delhi (4386). Krockprov mot 2 011 namn i
  `pool_match_diagnostic`: bara de tre avsedda namnen fick ny nyckel.
- **pool-name-v8** fick aliaset Sheffield U → Sheffield United (beslut
  driften-2026-10-14-sheffield-u-alias, val 0; Europatipset 2616 gick utan
  Pinnacle för matchen innan det var på plats).
- **Livekassan** länkar Flashscores färdigresultat ensidigt (samma liga, avspark
  ≤ 15 min, ett lag lika, en kandidat): "Derby County"/"Lincoln City" mot
  "Derby"/"Lincoln" rättades annars först av nattens modelldata.
- **Automatiskt genomförande av besvarade beslut** (beslut koordinatorn-2026-10-14-
  genomfor-beslut-automatiskt, val 1) är på main sedan 2026-10-15 (`3d0bbfb`):
  `app/spelai/genomforande.py` kör `claude -p` per besvarat beslut efter
  2026-10-14T23:00Z, status på beslutssidan och i chatten (facit § 18). Jobbet
  `spelai-genomfor` aktiveras när plisten ligger i `~/Library/LaunchAgents/` och
  `tools/tjanster.sh start spelai-genomfor` körts; tills dess larmar vakten om jobbet.
- **Resultat för alla livematcher** (beslut forskaren-2026-10-15-resultat-alla-
  livematcher, val 0): steget `liveresultat` i spelai-tick skickar högst en gång i
  timmen alla matcher med livepriser (avspark 100 min–36 h bakåt) till samma
  Flashscore-hämtning som livekassans spel. Bara `oddset_results`; rättningen orörd.
  Landskamper kan missa när engelska och svenska namn skiljer (facit § 16).
- **Liveradarn v14, Europacupernas ligafas hos Flashscore** (beslut
  koordinatorn-2026-10-15-flashscore-cuper, val 0): Flashscores rubrik är
  `EUROPE: Champions League - League phase` (EL/ECL likadant), inte det antagna
  nakna cupnamnet, så cuperna saknades i `oddset_live_flashscore` och i
  resultatsteget sedan kvalet (livekassan avstod alla cupmatcher). Ändrat
  källval ⇒ `chance-gap-shadow-v14`, ren start 2026-10-15T22:00:00Z. Prov mot
  54 kommande cupmatcher: 51 får Flashscores resultat (24 strikt, 27 ensidigt).
  `docs/radar-scope-v14-2026-10-15.md`.
- Väntar medvetet: granskaren-2026-10-08-v8-utanfor-1x2 (Samans val: vänta).

**Drift:** endast MacBook-servern 192.168.50.100, backend 8002 och byggd
frontend 5175. Launchd och `tools/tjanster.sh` gäller; ny tjänst `backup`
(04:15). Full kontroll via `tools/kontroll.sh`, som sätter `SPELKOMPISEN_DB`
till en temporär fil så att testerna aldrig öppnar produktionsdatabasen.

**Kontrakt oförändrade:** live-radar chance-gap-shadow-v14 (cupernas ligafas hos Flashscore, 2026-10-15T22:00Z), V2.2 manifest
v10/sharp s-2f14f9a6 (AVSLUTAD per 2026-11-05 09:30Z, ingen ny kohort), amber-modell, powerrank-v2. Poolens champion
dr1-b256-medel, radprofiler, pool-draw-risk-v1, matematiskt max v2 och
reducerat max v2 oförändrade (PH3-utmanarna städade 2026-10-18, se ovan).
Inga modellpromotioner.

**Nytt 2026-10-01, driftvakten vakt-v1 (i drift 14:40:28Z):** `cli.py vakt` körs var
30:e minut (launchd `com.saman.spelkompisen.vakt`) och kontrollerar källprovet, jobben,
insamlingens livstecken i append-only-tabellerna, backendloggarna, driftkopian mot GitHub,
testsviten varje natt i en temporär worktree, disken och testernas avläsningspunkter —
utan AI, utan källanrop och med databasen `mode=ro`. Fel och varningar visas under
"Driften behöver tillsyn" och "Drift att se över" på Idag; trösklar i `docs/vakt.md`.
Första fyndet: **Sofascore svarar 403 med antibot-utmaning sedan 2026-09-25T10:43Z** och är
stängd enligt källgränsen. Sedan dess saknas Sofascores resultat, xG/statistik och frånvaro
(veckan 18–24/9: 111 resultatrader i 15 ligor och 96 statistikrader). Flashscore täcker
frånvaron och en del statistik. Landslagsuppehållet gör att bara träningsmatcherna hittills
saknar resultat (3 av 18); från nästa ligaomgång saknar ligor utan football-data resultat.
⚖ ersättning i backlog 21. **spel-ai-kompisen godkänd av Saman 2026-10-01:** en självständig agent
i ett privat sidoprojekt, mätt av en betrodd facitsida i Spelkompisen. Kontraktet och byggordningen
står i `docs/spel-ai-kompisen-design.md`.

**spel-ai-kompisen i drift 2026-10-01T19:34:31Z (fas B och D, delar av G):** facitsidan (`app/spelai/`, tabellerna `spelai_*` via migrering med backup) fryser agentens och standardens poolförslag 6 h och 30 min före spelstopp på alla nivåer (256 alla poolspel; 512/5 000/20 000/39 366 Stryktipset och Europatipset) och rättar dem som PH3. Agentens startstrategi `standard-v1` ger exakt standardens rader (provat i sandboxen på Stryktipset 4973, alla fem nivåer). Beslutssidan `#/beslut` och raden "N beslut väntar" på Idag; agentens app (5176) och agent-API (8003) kör i Spelkompisens sandbox. **Fas F i drift 2026-10-01T21:17Z:** `com.saman.spelai.roller` (var 5:e min) startar agentens rollkörningar (`claude -p --agent <roll>` i agentrepot, ren miljö, högst en åt gången, tak 8/dygn och absolut 12) — morgonrunda 07, forskningspass 10, motiveringar när agenten avviker från standarden, larm från vakten och söndagens UI-genomgång med skärmbilder som facitsidan tar — och speglar agentrepot till GitHub via en betrodd bar spegel. Gränsprovet av Claude-sandboxen (19 prov) nekade alla förbjudna försök. Chattservern (`com.saman.spelai.chatt`, Remote Control) är i drift sedan 2026-10-02 00:14. Sedan 2026-10-02 lämnar facitsidans chattbud beslut, officiella poolförslag och rollkörningar i chatten i Claude-appen (`docs/spelai-facit.md` avsnitt 15); pushen till telefonen går via ntfy, som Saman prenumererar på sedan samma dag. **Fas E (livekassan) i drift 2026-10-03** (Samans beslut 3): facitsidan lägger agentens fiktiva livespel mot Svenska Spels liveodds för över/under. Reglerna: 10 000 kr, 50–200 kr, högst 3 spel och 600 kr per match, spärr vid 0 kr sedan 2026-10-18 (7 500 kr före), priset högst 60 s gammalt. Spelen rättas mot radarns resultatkälla och visas under Live i agentens app (`docs/spelai-facit.md` avsnitt 14 och 16).

**Landslag i Oddset 2026-10-03 (Samans beställning under landslagsuppehållet):** Nations League (Pinnacle A–D 200719/200721/200726/200727, Kambi `football/uefa_nations_league`) och landskamper (Pinnacle 2117, Kambi `football/international_friendly_matches`) samlas som ren sharp-väg utan modell, med egna utforskande facitgrupper. Svenska Spels svenska och Pinnacles engelska namn kopplas på FIFA-landskod (`app/landslag.py`, 202 landslag), aldrig på namnlikhet; okända namn rapporteras som `okanda_landslag`. Prov mot tom databas 2026-10-03 cirka 10:00: 26 av 31 matcher kopplade till båda källorna. De övriga fem saknades hos en källa (Ryssland och Belarus utan Svenska Spel-utbud, Sri Lanka–Djibouti, två matcher 6/10 som Pinnacle inte listat än). Liveradarn följer med sedan v13, ren start 2026-10-03T08:45Z, med landskodsidentitet i `_same_team` och landskamper bakom samma Oddset-spärr som träningsmatcherna (`docs/radar-scope-v13-2026-10-03.md`).

**Smarkets-skuggan lagad 2026-10-03:** Smarkets ger sedan 2026-09-19 (mellan 16:00Z och 16:14Z) högst 50 event per svar och pekar vidare med `pagination.next_page`. Klienten läste bara första sidan, alltså de 50 äldsta eventen. Från 22/9 gav nästan alla ligor 0 rader med ok-status (tyst fel), och kandidater utan rad märktes `unavailable` fast deras sida aldrig lästes. `smarkets.upcoming_events()` bläddrar nu till slutet (19 sidor, 918 event, 1,5 s). Om sidtaket nås blir det ett fel, aldrig en kortare lista. Cupernas ligafas (`uefa-champions-league`, `uefa-europa-league`, `uefa-europa-conference-league`, kvalslugsen behållna) och landslagen (Nations League A–D, `international-friendlies`) är avlästa ur Smarkets egna `full_slug`. Skuggserien har ett hål från 2026-09-19T16:00Z till driftsättningen; Smarkets-frånvaro i det fönstret bevisar ingenting. Andra ankaret är fortfarande bortkopplat från värderingen, och `ANCHOR_SOURCES`-spärren står kvar.

**Oddsets delade identiteter 2026-10-03 (rättelse i drift 2026-10-03T20:45:28Z, datumnot):** `collect()` länkade bara mot listfönstret (10 d). Matcher som Pinnacle och Svenska Spel listade tidigare, i olika varv, fick en `pin:`- och en `svs:`-rad som de write-once käll-id:na höll isär: 30–33 % av matcherna 7–20/9 och 71–100 % efter landslagsuppehållet (301 av 308 par sedan juli). Svenska Spels odds låg då utan Pinnacle-ankare. Nu länkas mot ligans alla kommande rader (`link_cands`) med oförändrade regler. De 170 kommande paren slogs ihop 2026-10-03T20:46:40Z efter Samans godkännande (`scripts/migrera_oddset_identitetspar.py`, backup före, `integrity_check` ok, 0 identitetskonflikter); 138 passerade par lämnas. 2026-10-04 (Samans beslut): datumnoten gäller utan versionsbyte; PSG kopplas via källkopplingens eget alias (`ODDS_LINK_ALIASES`, inte `TEAM_ALIASES`, som hade ändrat radarns v13-länk), och de tre PSG-paren är sammanslagna; driftvakten vakt-v3 larmar med `oddset_delad_identitet` när en kommande match får två rader. `docs/overlamningar/overlamning-2026-10-03-oddset-identitet.md`, backlog 22.

**Nytt 2026-09-24 (statusauditen och Samans beslut samma dag):**
- **pool-sharp-freshness-v1** (i drift 14:11:09Z): ett cachat Pinnacle-pris
  används bara om det är högst 90 min gammalt och ingen observation efter
  priset sagt att länken tappats. Gäller analys, bygge, PH3-frysningar,
  rörelser/steam, poolens CLV-logg, notiser och Ö/U-reserven. Oddsvarningen
  visar orsaken; poolhälsan varnar när under 70 % av en omgångs matcher har
  färsk Pinnacle inom 48 h före stopp. CLV-stängningen kräver en bekräftad
  länk högst 90 min före avspark eller spelstopp.
- **pool-name-v5** (i drift 14:30:53Z, beslut 1A): tidsankare ±15 min,
  nivåer A/B/C/F, landsnamn bara för landslag och bara exakt. De öppna
  omgångarna gick från 62 till 94 av 106 länkade matcher (Stryktipset 4972
  från 0 till 13) utan ändrade eller förlorade länkar, bekräftat i drift i
  basvarvet 14:57Z. m20-reserven
  använder redan hämtade svar när budgeten är slut. pit-v4 och pit-total-v1
  fortsätter med datumnot.
- **Styrkeshadowen**: manifest v2 (`ps-8cbcf320`, fryst 14:13:13Z, beslut 3A)
  efter tyst stopp 2026-08-21. Stopp syns nu i rapport, gater och poolhälsa.
- **Pooloptimeraren** avläst vid 40 parade omgångar (beslut 5aA): ingen cell
  passerad, ingen utmanare. Sista avläsning vid 120 framåtomgångar.
- **Sharp-utmanaren** fortsätter med samma nyckel (beslut 5bA). Primär
  jämförelse utesluter omgångar frysta med inaktuellt Pinnacle före
  färskhetsregeln: 8 av 49 vid 180 min och 6 av 49 vid 20 min.
- **Backup** (beslut "backup ja"): nattlig onlinekopia 04:15, 14 dagar lokalt
  och senaste kopian i det privata repot `spelkompisen-backup`.
  Återställningen är verifierad, och poolhälsan varnar om kopian blir äldre
  än 36 h eller inte når GitHub. `docs/backup.md`.
- Småfel rättade: settlementurvalet tolkar spelstopp som tid (facit för
  ospelade omgångar två timmar tidigare), κ-texten i portföljkortet och
  teckenandelar för spelade reducerade kuponger.

**Kväll 2026-09-24 ("fixa det också"), i drift 2026-09-24T19:51:01Z:** matcharen **pool-name-v6**
(truppmarkörer ur Pinnacles liganamn; inga av dagens länkar ändrade), omsättnings-
prognosen **tp2** (sann median, dagtypsläge, svensk veckodag; Europatipset 2610 gick
från 9,0 till 4,5 Mkr), utdelningsprognosen med minimiutdelning 15 kr och garanti på
egen rad, oddsrörelse per match (SvS-serie för olänkade matcher), Ö/U-reservens
gemensamma kö (pool-reserve-ou-v2), m20-reservens avslagsorsaker, kupongdetaljens
markering av inaktuella priser, ren läsning i `/api/external-odds`, avstängd
trådinsamlare och tidsjämförelser i sharp-serien. tp2 och rörelsen ändrar PH3:s
radval (datumnot).

**Nytt 2026-09-30, pool-name-v7 (i drift 2026-09-29T23:47:34Z, Samans beslut):** ligans
dammarkör är veto för landslag (SvS skriver alltid Dam) men bara skiljeregel för omärkta
klubbnamn — en damrad länkas när ingen herrrad kvalificerar inom ankaret, annars vinner
herrraden som i v6. SvS egna damformer (Dam, WFC, LFC, Ladies) är truppmarkörer som
gäller båda lagen. Alias: Sporting Jax, Junior de Barranquilla, Estudiantes mot Platense.
Bakgrund: damernas Champions League i Topptipset 4359 hade 2 av 8 länkade i v6 fastän fyra
rader fanns i Pinnacles index med exakt avspark. Första basvarvet med v7 (23:57:43Z):
4359 från 2 till 6 av 8, 4360 från 5 till 7 av 8, 4361 från 4 till 5 av 8; 38 av 45 matcher
i de öppna omgångarna oförändrade och de sju ändrade exakt de avsedda, ingen länk tappad.
Kvar olistade hos Pinnacle: Malmö FF–St. Pölten, Rangers LFC–Hammarby, Panama–Nya Zeeland
och tre landskamper 2/10.
`docs/overlamningar/overlamning-2026-09-30-poolnamn-v7.md`.

**PIT:** pit-v4 + pit-total-v1 med datumnoter 14/9, 15/9, 21/9, 24/9 och 30/9.
Redovisa regimerna vid skörd. Systemjämförelsens nycklar är oförändrade;
färskhetsregeln är en datumnot från 14:11:09Z.

**Grindar avlästa 2026-09-24:** poolopt 47/40 par, avläst vid 40 (ej
passerad). Sharp-utmanaren 49/40 par (41/43 efter uteslutning). PH3
Topptipset "ingen utmanare" 52/53. PH4 out-of-time Stryk 9/40, Europa 17/40.

**Nästa steg:** följ första dygnet med v5 i poolhälsan och
`pool_match_diagnostic`, och kör täckningsrapporten `--sedan 2026-09-24`
omkring 2026-10-01 som egen regim. Kvarvarande fynd står i backloggen
(punkt 19).

---

## STATUS (2026-10-13 — agentbesluten: poolnamn v8, vakt-v4, driftsättning) (nytt-avsnittet)

**Nytt 2026-10-13 (Samans svar på sex agentbeslut, alla val 0):**
- **pool-name-v8** (i drift från poolticken 2026-10-13T20:11:47Z): nivå D = ena
  sidan exakt/alias och andra ett icke-generiskt delnamn inom avsparksankaret,
  rankad efter F, så ingen v7-länk ändras. Dammarkören blir skiljeregel även för
  landslag, och Århus → AGF får alias. Topptipset 4383 gick från 5 till 8 av 8
  länkade (USA–Spanien var damlandskampen), och 4382:s Inter och PSV länkas
  framåt. Uppspelning mot `pool_match_diagnostic` gav bara rätt klubbar. PH3,
  pit-v4 och pit-total-v1 fortsätter med datumnot, som vid v5–v7.
- **vakt-v4**: `pool_pinnacle_saknas` (poolmatch utan Pinnacle 6 h före stopp
  trots kandidat vid samma avspark), `roll_fel_i_rad` (två misslyckade körningar
  i rad för samma roll) och `livespel_orattat` (öppet 3 h efter förväntat slut),
  alla röda. `docs/vakt.md` I–K.
- **Livekassan**: `RESULTAT_ALIAS` (bara livekassan; radarns namnregel orörd).
  Spel 13 och 26 rättas i efterhand; spel 9 rättades redan 13/10 09:03Z.
- **Kambi 1X2 före match**: suspended eller ett icke-OPEN utfall är en observerad
  stängning (unavailable), aldrig ett bekräftat pris. Pinnacles Age sparas per ny
  rad (`oddset_odds.cache_age_s`, additiv kolumn). Facitsidan fryser inga
  oddsflaggor åt agenten.
- **Driftsättning via beslutssidan**: agentens begäran (`typ: driftsattning`,
  `docs/spelai-facit.md` § 17) får fasta knappar Godkänn/Avvisa. Efter Godkänn
  kör spelai-ticken commitkontroll via spegeln, bygge ur `git archive` i
  `bygg.sb`, omstart, hälsa, skärmbild 390×844, återställning vid rött och push
  via spegeln.
- Väntar medvetet: granskaren-2026-10-08-v8-utanfor-1x2 (Samans val: vänta).

## STATUS (2026-10-01 — driftvakten, Sofascore stängd, plan för agent)

Projektets aktuella kontrakt står här; historiska statusblock finns i
`docs/status-historik.md`. Överlämning:
`docs/overlamningar/overlamning-2026-09-24-status-och-beslut.md`.

**Drift:** endast MacBook-servern 192.168.50.100, backend 8002 och byggd
frontend 5175. Launchd och `tools/tjanster.sh` gäller; ny tjänst `backup`
(04:15). Full kontroll via `tools/kontroll.sh`, som sätter `SPELKOMPISEN_DB`
till en temporär fil så att testerna aldrig öppnar produktionsdatabasen.

**Kontrakt oförändrade:** live-radar chance-gap-shadow-v13 (landslag, 2026-10-03), V2.2 manifest
v10/sharp s-2f14f9a6, amber-modell, powerrank-v2. Poolens champion
dr1-b256-medel, radprofiler, pool-draw-risk-v1, matematiskt max v2 och
reducerat max v2 oförändrade. Inga modellpromotioner.

**Nytt 2026-10-01, driftvakten vakt-v1 (i drift 14:40:28Z):** `cli.py vakt` körs var
30:e minut (launchd `com.saman.spelkompisen.vakt`) och kontrollerar källprovet, jobben,
insamlingens livstecken i append-only-tabellerna, backendloggarna, driftkopian mot GitHub,
testsviten varje natt i en temporär worktree, disken och testernas avläsningspunkter —
utan AI, utan källanrop och med databasen `mode=ro`. Fel och varningar visas under
"Driften behöver tillsyn" och "Drift att se över" på Idag; trösklar i `docs/vakt.md`.
Första fyndet: **Sofascore svarar 403 med antibot-utmaning sedan 2026-09-25T10:43Z** och är
stängd enligt källgränsen. Sedan dess saknas Sofascores resultat, xG/statistik och frånvaro
(veckan 18–24/9: 111 resultatrader i 15 ligor och 96 statistikrader). Flashscore täcker
frånvaron och en del statistik. Landslagsuppehållet gör att bara träningsmatcherna hittills
saknar resultat (3 av 18); från nästa ligaomgång saknar ligor utan football-data resultat.
⚖ ersättning i backlog 21. **spel-ai-kompisen godkänd av Saman 2026-10-01:** en självständig agent
i ett privat sidoprojekt, mätt av en betrodd facitsida i Spelkompisen. Kontraktet och byggordningen
står i `docs/spel-ai-kompisen-design.md`.

**spel-ai-kompisen i drift 2026-10-01T19:34:31Z (fas B och D, delar av G):** facitsidan (`app/spelai/`, tabellerna `spelai_*` via migrering med backup) fryser agentens och standardens poolförslag 6 h och 30 min före spelstopp på alla nivåer (256 alla poolspel; 512/5 000/20 000/39 366 Stryktipset och Europatipset) och rättar dem som PH3. Agentens startstrategi `standard-v1` ger exakt standardens rader (provat i sandboxen på Stryktipset 4973, alla fem nivåer). Beslutssidan `#/beslut` och raden "N beslut väntar" på Idag; agentens app (5176) och agent-API (8003) kör i Spelkompisens sandbox. **Fas F i drift 2026-10-01T21:17Z:** `com.saman.spelai.roller` (var 5:e min) startar agentens rollkörningar (`claude -p --agent <roll>` i agentrepot, ren miljö, högst en åt gången, tak 8/dygn och absolut 12) — morgonrunda 07, forskningspass 10, motiveringar när agenten avviker från standarden, larm från vakten och söndagens UI-genomgång med skärmbilder som facitsidan tar — och speglar agentrepot till GitHub via en betrodd bar spegel. Gränsprovet av Claude-sandboxen (19 prov) nekade alla förbjudna försök. Chattservern (`com.saman.spelai.chatt`, Remote Control) är i drift sedan 2026-10-02 00:14. Sedan 2026-10-02 lämnar facitsidans chattbud beslut, officiella poolförslag och rollkörningar i chatten i Claude-appen (`docs/spelai-facit.md` avsnitt 15); pushen till telefonen går via ntfy, som Saman prenumererar på sedan samma dag. **Fas E (livekassan) i drift 2026-10-03** (Samans beslut 3): facitsidan lägger agentens fiktiva livespel mot Svenska Spels liveodds för över/under. Reglerna: 10 000 kr, 50–200 kr, högst 3 spel och 600 kr per match, spärr vid 7 500 kr, priset högst 60 s gammalt. Spelen rättas mot radarns resultatkälla och visas under Live i agentens app (`docs/spelai-facit.md` avsnitt 14 och 16).

**Landslag i Oddset 2026-10-03 (Samans beställning under landslagsuppehållet):** Nations League (Pinnacle A–D 200719/200721/200726/200727, Kambi `football/uefa_nations_league`) och landskamper (Pinnacle 2117, Kambi `football/international_friendly_matches`) samlas som ren sharp-väg utan modell, med egna utforskande facitgrupper. Svenska Spels svenska och Pinnacles engelska namn kopplas på FIFA-landskod (`app/landslag.py`, 202 landslag), aldrig på namnlikhet; okända namn rapporteras som `okanda_landslag`. Prov mot tom databas 2026-10-03 cirka 10:00: 26 av 31 matcher kopplade till båda källorna. De övriga fem saknades hos en källa (Ryssland och Belarus utan Svenska Spel-utbud, Sri Lanka–Djibouti, två matcher 6/10 som Pinnacle inte listat än). Liveradarn följer med sedan v13, ren start 2026-10-03T08:45Z, med landskodsidentitet i `_same_team` och landskamper bakom samma Oddset-spärr som träningsmatcherna (`docs/radar-scope-v13-2026-10-03.md`).

**Smarkets-skuggan lagad 2026-10-03:** Smarkets ger sedan 2026-09-19 (mellan 16:00Z och 16:14Z) högst 50 event per svar och pekar vidare med `pagination.next_page`. Klienten läste bara första sidan, alltså de 50 äldsta eventen. Från 22/9 gav nästan alla ligor 0 rader med ok-status (tyst fel), och kandidater utan rad märktes `unavailable` fast deras sida aldrig lästes. `smarkets.upcoming_events()` bläddrar nu till slutet (19 sidor, 918 event, 1,5 s). Om sidtaket nås blir det ett fel, aldrig en kortare lista. Cupernas ligafas (`uefa-champions-league`, `uefa-europa-league`, `uefa-europa-conference-league`, kvalslugsen behållna) och landslagen (Nations League A–D, `international-friendlies`) är avlästa ur Smarkets egna `full_slug`. Skuggserien har ett hål från 2026-09-19T16:00Z till driftsättningen; Smarkets-frånvaro i det fönstret bevisar ingenting. Andra ankaret är fortfarande bortkopplat från värderingen, och `ANCHOR_SOURCES`-spärren står kvar.

**Oddsets delade identiteter 2026-10-03 (rättelse i drift 2026-10-03T20:45:28Z, datumnot):** `collect()` länkade bara mot listfönstret (10 d). Matcher som Pinnacle och Svenska Spel listade tidigare, i olika varv, fick en `pin:`- och en `svs:`-rad som de write-once käll-id:na höll isär: 30–33 % av matcherna 7–20/9 och 71–100 % efter landslagsuppehållet (301 av 308 par sedan juli). Svenska Spels odds låg då utan Pinnacle-ankare. Nu länkas mot ligans alla kommande rader (`link_cands`) med oförändrade regler. De 170 kommande paren slogs ihop 2026-10-03T20:46:40Z efter Samans godkännande (`scripts/migrera_oddset_identitetspar.py`, backup före, `integrity_check` ok, 0 identitetskonflikter); 138 passerade par lämnas. 2026-10-04 (Samans beslut): datumnoten gäller utan versionsbyte; PSG kopplas via källkopplingens eget alias (`ODDS_LINK_ALIASES`, inte `TEAM_ALIASES`, som hade ändrat radarns v13-länk), och de tre PSG-paren är sammanslagna; driftvakten vakt-v3 larmar med `oddset_delad_identitet` när en kommande match får två rader. `docs/overlamningar/overlamning-2026-10-03-oddset-identitet.md`, backlog 22.

**Nytt 2026-09-24 (statusauditen och Samans beslut samma dag):**
- **pool-sharp-freshness-v1** (i drift 14:11:09Z): ett cachat Pinnacle-pris
  används bara om det är högst 90 min gammalt och ingen observation efter
  priset sagt att länken tappats. Gäller analys, bygge, PH3-frysningar,
  rörelser/steam, poolens CLV-logg, notiser och Ö/U-reserven. Oddsvarningen
  visar orsaken; poolhälsan varnar när under 70 % av en omgångs matcher har
  färsk Pinnacle inom 48 h före stopp. CLV-stängningen kräver en bekräftad
  länk högst 90 min före avspark eller spelstopp.
- **pool-name-v5** (i drift 14:30:53Z, beslut 1A): tidsankare ±15 min,
  nivåer A/B/C/F, landsnamn bara för landslag och bara exakt. De öppna
  omgångarna gick från 62 till 94 av 106 länkade matcher (Stryktipset 4972
  från 0 till 13) utan ändrade eller förlorade länkar, bekräftat i drift i
  basvarvet 14:57Z. m20-reserven
  använder redan hämtade svar när budgeten är slut. pit-v4 och pit-total-v1
  fortsätter med datumnot.
- **Styrkeshadowen**: manifest v2 (`ps-8cbcf320`, fryst 14:13:13Z, beslut 3A)
  efter tyst stopp 2026-08-21. Stopp syns nu i rapport, gater och poolhälsa.
- **Pooloptimeraren** avläst vid 40 parade omgångar (beslut 5aA): ingen cell
  passerad, ingen utmanare. Sista avläsning vid 120 framåtomgångar.
- **Sharp-utmanaren** fortsätter med samma nyckel (beslut 5bA). Primär
  jämförelse utesluter omgångar frysta med inaktuellt Pinnacle före
  färskhetsregeln: 8 av 49 vid 180 min och 6 av 49 vid 20 min.
- **Backup** (beslut "backup ja"): nattlig onlinekopia 04:15, 14 dagar lokalt
  och senaste kopian i det privata repot `spelkompisen-backup`.
  Återställningen är verifierad, och poolhälsan varnar om kopian blir äldre
  än 36 h eller inte når GitHub. `docs/backup.md`.
- Småfel rättade: settlementurvalet tolkar spelstopp som tid (facit för
  ospelade omgångar två timmar tidigare), κ-texten i portföljkortet och
  teckenandelar för spelade reducerade kuponger.

**Kväll 2026-09-24 ("fixa det också"), i drift 2026-09-24T19:51:01Z:** matcharen **pool-name-v6**
(truppmarkörer ur Pinnacles liganamn; inga av dagens länkar ändrade), omsättnings-
prognosen **tp2** (sann median, dagtypsläge, svensk veckodag; Europatipset 2610 gick
från 9,0 till 4,5 Mkr), utdelningsprognosen med minimiutdelning 15 kr och garanti på
egen rad, oddsrörelse per match (SvS-serie för olänkade matcher), Ö/U-reservens
gemensamma kö (pool-reserve-ou-v2), m20-reservens avslagsorsaker, kupongdetaljens
markering av inaktuella priser, ren läsning i `/api/external-odds`, avstängd
trådinsamlare och tidsjämförelser i sharp-serien. tp2 och rörelsen ändrar PH3:s
radval (datumnot).

**Nytt 2026-09-30, pool-name-v7 (i drift 2026-09-29T23:47:34Z, Samans beslut):** ligans
dammarkör är veto för landslag (SvS skriver alltid Dam) men bara skiljeregel för omärkta
klubbnamn — en damrad länkas när ingen herrrad kvalificerar inom ankaret, annars vinner
herrraden som i v6. SvS egna damformer (Dam, WFC, LFC, Ladies) är truppmarkörer som
gäller båda lagen. Alias: Sporting Jax, Junior de Barranquilla, Estudiantes mot Platense.
Bakgrund: damernas Champions League i Topptipset 4359 hade 2 av 8 länkade i v6 fastän fyra
rader fanns i Pinnacles index med exakt avspark. Första basvarvet med v7 (23:57:43Z):
4359 från 2 till 6 av 8, 4360 från 5 till 7 av 8, 4361 från 4 till 5 av 8; 38 av 45 matcher
i de öppna omgångarna oförändrade och de sju ändrade exakt de avsedda, ingen länk tappad.
Kvar olistade hos Pinnacle: Malmö FF–St. Pölten, Rangers LFC–Hammarby, Panama–Nya Zeeland
och tre landskamper 2/10.
`docs/overlamningar/overlamning-2026-09-30-poolnamn-v7.md`.

**PIT:** pit-v4 + pit-total-v1 med datumnoter 14/9, 15/9, 21/9, 24/9 och 30/9.
Redovisa regimerna vid skörd. Systemjämförelsens nycklar är oförändrade;
färskhetsregeln är en datumnot från 14:11:09Z.

**Grindar avlästa 2026-09-24:** poolopt 47/40 par, avläst vid 40 (ej
passerad). Sharp-utmanaren 49/40 par (41/43 efter uteslutning). PH3
Topptipset "ingen utmanare" 52/53. PH4 out-of-time Stryk 9/40, Europa 17/40.

**Nästa steg:** följ första dygnet med v5 i poolhälsan och
`pool_match_diagnostic`, och kör täckningsrapporten `--sedan 2026-09-24`
omkring 2026-10-01 som egen regim. Kvarvarande fynd står i backloggen
(punkt 19).


## STATUS (2026-09-24 — färska Pinnacle-priser, matchregel v5, backup och avläsningar)

Projektets aktuella kontrakt står här; historiska statusblock finns i
`docs/status-historik.md`. Överlämning:
`docs/overlamningar/overlamning-2026-09-24-status-och-beslut.md`.

**Drift:** endast MacBook-servern 192.168.50.100, backend 8002 och byggd
frontend 5175. Launchd och `tools/tjanster.sh` gäller; ny tjänst `backup`
(04:15). Full kontroll via `tools/kontroll.sh`, som sätter `SPELKOMPISEN_DB`
till en temporär fil så att testerna aldrig öppnar produktionsdatabasen.

**Kontrakt oförändrade:** live-radar chance-gap-shadow-v12, V2.2 manifest
v10/sharp s-2f14f9a6, amber-modell, powerrank-v2. Poolens champion
dr1-b256-medel, radprofiler, pool-draw-risk-v1, matematiskt max v2 och
reducerat max v2 oförändrade. Inga modellpromotioner.

**Nytt 2026-09-24 (statusauditen och Samans beslut samma dag):**
- **pool-sharp-freshness-v1** (i drift 14:11:09Z): ett cachat Pinnacle-pris
  används bara om det är högst 90 min gammalt och ingen observation efter
  priset sagt att länken tappats. Gäller analys, bygge, PH3-frysningar,
  rörelser/steam, poolens CLV-logg, notiser och Ö/U-reserven. Oddsvarningen
  visar orsaken; poolhälsan varnar när under 70 % av en omgångs matcher har
  färsk Pinnacle inom 48 h före stopp. CLV-stängningen kräver en bekräftad
  länk högst 90 min före avspark eller spelstopp.
- **pool-name-v5** (i drift 14:30:53Z, beslut 1A): tidsankare ±15 min,
  nivåer A/B/C/F, landsnamn bara för landslag och bara exakt. De öppna
  omgångarna gick från 62 till 94 av 106 länkade matcher (Stryktipset 4972
  från 0 till 13) utan ändrade eller förlorade länkar, bekräftat i drift i
  basvarvet 14:57Z. m20-reserven
  använder redan hämtade svar när budgeten är slut. pit-v4 och pit-total-v1
  fortsätter med datumnot.
- **Styrkeshadowen**: manifest v2 (`ps-8cbcf320`, fryst 14:13:13Z, beslut 3A)
  efter tyst stopp 2026-08-21. Stopp syns nu i rapport, gater och poolhälsa.
- **Pooloptimeraren** avläst vid 40 parade omgångar (beslut 5aA): ingen cell
  passerad, ingen utmanare. Sista avläsning vid 120 framåtomgångar.
- **Sharp-utmanaren** fortsätter med samma nyckel (beslut 5bA). Primär
  jämförelse utesluter omgångar frysta med inaktuellt Pinnacle före
  färskhetsregeln: 8 av 49 vid 180 min och 6 av 49 vid 20 min.
- **Backup** (beslut "backup ja"): nattlig onlinekopia 04:15, 14 dagar lokalt
  och senaste kopian i det privata repot `spelkompisen-backup`.
  Återställningen är verifierad, och poolhälsan varnar om kopian blir äldre
  än 36 h eller inte når GitHub. `docs/backup.md`.
- Småfel rättade: settlementurvalet tolkar spelstopp som tid (facit för
  ospelade omgångar två timmar tidigare), κ-texten i portföljkortet och
  teckenandelar för spelade reducerade kuponger.

**Kväll 2026-09-24 ("fixa det också"), i drift 2026-09-24T19:51:01Z:** matcharen **pool-name-v6**
(truppmarkörer ur Pinnacles liganamn; inga av dagens länkar ändrade), omsättnings-
prognosen **tp2** (sann median, dagtypsläge, svensk veckodag; Europatipset 2610 gick
från 9,0 till 4,5 Mkr), utdelningsprognosen med minimiutdelning 15 kr och garanti på
egen rad, oddsrörelse per match (SvS-serie för olänkade matcher), Ö/U-reservens
gemensamma kö (pool-reserve-ou-v2), m20-reservens avslagsorsaker, kupongdetaljens
markering av inaktuella priser, ren läsning i `/api/external-odds`, avstängd
trådinsamlare och tidsjämförelser i sharp-serien. tp2 och rörelsen ändrar PH3:s
radval (datumnot).

**Nytt 2026-09-30, pool-name-v7 (i drift 2026-09-29T23:47:34Z, Samans beslut):** ligans
dammarkör är veto för landslag (SvS skriver alltid Dam) men bara skiljeregel för omärkta
klubbnamn — en damrad länkas när ingen herrrad kvalificerar inom ankaret, annars vinner
herrraden som i v6. SvS egna damformer (Dam, WFC, LFC, Ladies) är truppmarkörer som
gäller båda lagen. Alias: Sporting Jax, Junior de Barranquilla, Estudiantes mot Platense.
Bakgrund: damernas Champions League i Topptipset 4359 hade 2 av 8 länkade i v6 fastän fyra
rader fanns i Pinnacles index med exakt avspark. Första basvarvet med v7 (23:57:43Z):
4359 från 2 till 6 av 8, 4360 från 5 till 7 av 8, 4361 från 4 till 5 av 8; 38 av 45 matcher
i de öppna omgångarna oförändrade och de sju ändrade exakt de avsedda, ingen länk tappad.
Kvar olistade hos Pinnacle: Malmö FF–St. Pölten, Rangers LFC–Hammarby, Panama–Nya Zeeland
och tre landskamper 2/10.
`docs/overlamningar/overlamning-2026-09-30-poolnamn-v7.md`.

**PIT:** pit-v4 + pit-total-v1 med datumnoter 14/9, 15/9, 21/9, 24/9 och 30/9.
Redovisa regimerna vid skörd. Systemjämförelsens nycklar är oförändrade;
färskhetsregeln är en datumnot från 14:11:09Z.

**Grindar avlästa 2026-09-24:** poolopt 47/40 par, avläst vid 40 (ej
passerad). Sharp-utmanaren 49/40 par (41/43 efter uteslutning). PH3
Topptipset "ingen utmanare" 52/53. PH4 out-of-time Stryk 9/40, Europa 17/40.

**Nästa steg:** följ första dygnet med v5 i poolhälsan och
`pool_match_diagnostic`, och kör täckningsrapporten `--sedan 2026-09-24`
omkring 2026-10-01 som egen regim. Kvarvarande fynd står i backloggen
(punkt 19).

## STATUS (2026-09-21 — Ö/U-reserv, tydligare byggvy och manuellt täckningstest)

Projektets aktuella kontrakt står här; historiska statusblock finns i
`docs/status-historik.md`. Överlämning:
`docs/overlamningar/overlamning-2026-09-21-reserv-och-byggarval.md`.

**Drift:** endast MacBook-servern 192.168.50.100, backend 8002 och byggd
frontend 5175. Inga tjänster startade på gamla datorn. Launchd och
`tools/tjanster.sh` gäller; full kontroll via `tools/kontroll.sh`.

**Kontrakt oförändrade:** live-radar chance-gap-shadow-v12 (Flashscore
ankare, FotMob sekundär), V2.2 manifest v10/sharp s-2f14f9a6, amber-modell,
powerrank-v2. Poolens champion dr1-b256-medel, radprofiler och X-riskregel
pool-draw-risk-v1 oförändrade. Matematiskt max v2 39 366 rader (3 spikar,
1 halv, 9 hela), reducerat max v2 20 000. Inga modellpromotioner.

**Senaste insamlingsfix:** pool-name-v4 rättar två belagda namnkopplingar i
Topptipset 4346: Cuiaba Esporte/Cuiaba och Estudiantes/La Plata endast
mot exakt Lanus, känd avspark ±15 min och exakt målklubb. Ingen global
Estudiantes-mappning. Vasalund lämnas enligt Samans besked. 1X2 och Ö/U
följer samma Pinnacle-id. Gamla frysningar, modeller och källval orörda.
**Ö/U-reserv:** pool-reserve-ou-v1 samlar separat SvS/Kambi-underlag i
befintligt basvarv, högst 3 anrop/varv och 15 min cooldown/provider-id.
Visas källmärkt i oddsvarningens matchlista. Ingen ny sharp, inget aktivt
reservstyrt teckenval, ingen PIT-/CLV-påverkan. Explicit backup/migrering
aktiverar journalen. Ninja-reserv är ännu inte inkopplad.

**Senaste UI-leverans:** pool-input-health-v1 varnar före analystabellen
och vid byggt system för saknad SvS/Pinnacle 1X2 och Ö/U. Rött när ingen
källa har komplett 1X2. Utfällbar matchlista och ”Kopiera för granskning”
ger ett underlag till Claude/Codex. Byggvarningen gäller bygganropets egen
analys. Ingen ändrad modell, färskhetsgaranti eller ny nättrafik.
Överlämning: `docs/overlamningar/overlamning-2026-09-21-poolvarning.md`.

**Tidigare levererat 21/9:** pool-name-v3 rättar åtta belagda kortnamnsalias från
Stryk 4971, utan globala modellalias eller sänkta matchtrösklar. Hörn-/kort-event
får inte kopplas till målmarknaden. Upp till fem avvisade sökledtrådar sparas
i befintlig diagnostiktabell. Täckningsrapporten ser nu även SvS-id med
Pinnacle-länk och kallar inte fuzzy-/hörnpar för säkert rätt match.
Tre av tio luckor (Luton–Bradford, Oxford–Cambridge, Sheffield W–Stockport)
saknar ännu tillräckligt historiskt källbevis. De är INTE förklarade som
saknat Pinnacle-utbud. Inga historiska priser eller frysningar bakfyllda.

**PIT:** pit-v4 + pit-total-v1 fortsätter med datumnot enligt tidigare
insamlingsbeslut. Pool-capture-v2:s begränsade m20-reserv och öppna
horisontfönster kvar. Vid skörd ska regimerna 14/9, 15/9 och 21/9
(pool-name-v3 respektive v4) redovisas.

**UI:** vanliga byggvyn visar nu ”Så är kupongen byggd” direkt under
förslagsrubriken, med 1/X/2 i procent och antal av de egna raderna, inklusive
0. Motivering per match kan fällas ut. Matematiska system visar rena tecken.
Reducerade testkuponger visar sedan tidigare andelen rader under 1/X/2.
Matematiska visar fortsatt bara tecken. Skillnaden mellan saknade tecken
och saknade kombinationer fanns redan och behålls.

**Reduceringsscreening:** pool-portfolio-screen-v1 är kvar som offline-test
och kan nu väljas MANUELLT som ”Täckningstest v1 · experiment” (Samans
uttryckliga beslut). En kupong, högst 512 kr, inget automatiskt forwardspår
och Standard förvalt vid ny start. Byggsvar visar förändrade rader,
fallback och beräknad toppchans mot Standard på samma input. Gemensam
väljare för offline och manuellt val; inga ändrade vikter. Samma budget och frystidsinput,
girig kupongtäckning, EV-/teckengolv, separat utvärderingssample. Referensen
reproducerades exakt på Stryk 4971:s 20k-kupong. Kandidaten fick 10 mot 9 rätt
och bättre 10/11-rättstäckning men betydligt SÄMRE beräknad toppträffchans.
Ingen promotion. Protokoll/körning: `docs/pool-portfolio-screen-v1-2026-09-21.md`.
Standardbyggen och befintliga frysta nycklar är orörda.

**Grindar avlästa inför arbetet:** 62/62 läsbara; poolopt 42 parade
omgångar har nått skörd, ingen säker förbättring i preliminär jämförelse.
Formell skörd enligt eget protokoll återstår. PH5/max bara Stryk 3 / Europa 6
aktuella omgångar. V2.2 207/217/217 av 300, tid/ligakrav kvar.
Radar 231/200 men 17/30 dygn, 18/20 matchdygn, ROI −4,1 %, KI90
[−14,1; +6,2] %. Ingen förändring av gates eller kohorter.

**Nästa steg:** följ nya oddsobservationer efter 21/9; utred återstående
kandidatledtrådar. Kör den frysta reduceringsscreeningen brett på samma budget,
mät runtime/fallback/samplevariation. Nästa kandidat behöver ett uttryckligt
toppchansskydd, särskilt för Topptipset. Ändra inte v1 efter en bra/dålig omgång.
Separat förregistrering krävs före automatisk forwardfrysning.

## STATUS (2026-09-21 — pool-name-v4, synliga oddsluckor och reduceringsscreening)

Projektets aktuella kontrakt står här; historiska statusblock finns i
`docs/status-historik.md`. Överlämning:
`docs/overlamningar/overlamning-2026-09-21-poolnamn-v4.md`.

**Drift:** endast MacBook-servern 192.168.50.100, backend 8002 och byggd
frontend 5175. Inga tjänster startade på gamla datorn. Launchd och
`tools/tjanster.sh` gäller; full kontroll via `tools/kontroll.sh`.

**Kontrakt oförändrade:** live-radar chance-gap-shadow-v12 (Flashscore
ankare, FotMob sekundär), V2.2 manifest v10/sharp s-2f14f9a6, amber-modell,
powerrank-v2. Poolens champion dr1-b256-medel, radprofiler och X-riskregel
pool-draw-risk-v1 oförändrade. Matematiskt max v2 39 366 rader (3 spikar,
1 halv, 9 hela), reducerat max v2 20 000. Inga modellpromotioner.

**Senaste insamlingsfix:** pool-name-v4 rättar två belagda namnkopplingar i
Topptipset 4346: Cuiaba Esporte/Cuiaba och Estudiantes/La Plata endast
mot exakt Lanus, känd avspark ±15 min och exakt målklubb. Ingen global
Estudiantes-mappning. Vasalund lämnas enligt Samans besked. 1X2 och Ö/U
följer samma Pinnacle-id. Gamla frysningar, modeller och källval orörda.
Reserv-Ö/U via Kambi/Ninja föreslås separat, inte inkopplat eller märkt sharp.

**Senaste UI-leverans:** pool-input-health-v1 varnar före analystabellen
och vid byggt system för saknad SvS/Pinnacle 1X2 och Ö/U. Rött när ingen
källa har komplett 1X2. Utfällbar matchlista och ”Kopiera för granskning”
ger ett underlag till Claude/Codex. Byggvarningen gäller bygganropets egen
analys. Ingen ändrad modell, färskhetsgaranti eller ny nättrafik.
Överlämning: `docs/overlamningar/overlamning-2026-09-21-poolvarning.md`.

**Tidigare levererat 21/9:** pool-name-v3 rättar åtta belagda kortnamnsalias från
Stryk 4971, utan globala modellalias eller sänkta matchtrösklar. Hörn-/kort-event
får inte kopplas till målmarknaden. Upp till fem avvisade sökledtrådar sparas
i befintlig diagnostiktabell. Täckningsrapporten ser nu även SvS-id med
Pinnacle-länk och kallar inte fuzzy-/hörnpar för säkert rätt match.
Tre av tio luckor (Luton–Bradford, Oxford–Cambridge, Sheffield W–Stockport)
saknar ännu tillräckligt historiskt källbevis. De är INTE förklarade som
saknat Pinnacle-utbud. Inga historiska priser eller frysningar bakfyllda.

**PIT:** pit-v4 + pit-total-v1 fortsätter med datumnot enligt tidigare
insamlingsbeslut. Pool-capture-v2:s begränsade m20-reserv och öppna
horisontfönster kvar. Vid skörd ska regimerna 14/9, 15/9 och 21/9
(pool-name-v3 respektive v4) redovisas.

**UI:** reducerade testkuponger visar direkt andelen rader under 1/X/2.
Matematiska visar fortsatt bara tecken. Skillnaden mellan saknade tecken
och saknade kombinationer fanns redan och behålls.

**Reduceringsscreening:** pool-portfolio-screen-v1 är ett körbart OFFLINE-test,
inte standard eller nytt aktivt forwardspår. Samma budget och frystidsinput,
girig kupongtäckning, EV-/teckengolv, separat utvärderingssample. Referensen
reproducerades exakt på Stryk 4971:s 20k-kupong. Kandidaten fick 10 mot 9 rätt
och bättre 10/11-rättstäckning men betydligt SÄMRE beräknad toppträffchans.
Ingen promotion. Protokoll/körning: `docs/pool-portfolio-screen-v1-2026-09-21.md`.
Standardbyggen och befintliga frysta nycklar är orörda.

**Grindar avlästa inför arbetet:** 62/62 läsbara; poolopt 42 parade
omgångar har nått skörd, ingen säker förbättring i preliminär jämförelse.
Formell skörd enligt eget protokoll återstår. PH5/max bara Stryk 3 / Europa 6
aktuella omgångar. V2.2 207/217/217 av 300, tid/ligakrav kvar.
Radar 231/200 men 17/30 dygn, 18/20 matchdygn, ROI −4,1 %, KI90
[−14,1; +6,2] %. Ingen förändring av gates eller kohorter.

**Nästa steg:** följ nya oddsobservationer efter 21/9; utred återstående
kandidatledtrådar. Kör den frysta reduceringsscreeningen brett på samma budget,
mät runtime/fallback/samplevariation. Nästa kandidat behöver ett uttryckligt
toppchansskydd, särskilt för Topptipset. Ändra inte v1 efter en bra/dålig omgång.
Separat förregistrering krävs före automatisk forwardfrysning.

## STATUS (2026-09-21 — synliga pooloddsluckor, pool-name-v3 och reduceringsscreening)

Projektets aktuella kontrakt står här; historiska statusblock finns i
`docs/status-historik.md`. Överlämning:
`docs/overlamningar/overlamning-2026-09-21-pool-odds-reducering.md`.

**Drift:** endast MacBook-servern 192.168.50.100, backend 8002 och byggd
frontend 5175. Inga tjänster startade på gamla datorn. Launchd och
`tools/tjanster.sh` gäller; full kontroll via `tools/kontroll.sh`.

**Kontrakt oförändrade:** live-radar chance-gap-shadow-v12 (Flashscore
ankare, FotMob sekundär), V2.2 manifest v10/sharp s-2f14f9a6, amber-modell,
powerrank-v2. Poolens champion dr1-b256-medel, radprofiler och X-riskregel
pool-draw-risk-v1 oförändrade. Matematiskt max v2 39 366 rader (3 spikar,
1 halv, 9 hela), reducerat max v2 20 000. Inga modellpromotioner.

**Senaste UI-leverans:** pool-input-health-v1 varnar före analystabellen
och vid byggt system för saknad SvS/Pinnacle 1X2 och Ö/U. Rött när ingen
källa har komplett 1X2. Utfällbar matchlista och ”Kopiera för granskning”
ger ett underlag till Claude/Codex. Byggvarningen gäller bygganropets egen
analys. Ingen ändrad modell, färskhetsgaranti eller ny nättrafik.
Överlämning: `docs/overlamningar/overlamning-2026-09-21-poolvarning.md`.

**Tidigare levererat 21/9:** pool-name-v3 rättar åtta belagda kortnamnsalias från
Stryk 4971, utan globala modellalias eller sänkta matchtrösklar. Hörn-/kort-event
får inte kopplas till målmarknaden. Upp till fem avvisade sökledtrådar sparas
i befintlig diagnostiktabell. Täckningsrapporten ser nu även SvS-id med
Pinnacle-länk och kallar inte fuzzy-/hörnpar för säkert rätt match.
Tre av tio luckor (Luton–Bradford, Oxford–Cambridge, Sheffield W–Stockport)
saknar ännu tillräckligt historiskt källbevis. De är INTE förklarade som
saknat Pinnacle-utbud. Inga historiska priser eller frysningar bakfyllda.

**PIT:** pit-v4 + pit-total-v1 fortsätter med datumnot enligt tidigare
insamlingsbeslut. Pool-capture-v2:s begränsade m20-reserv och öppna
horisontfönster kvar. Vid skörd ska regimerna 14/9, 15/9 och 21/9 redovisas.

**UI:** reducerade testkuponger visar direkt andelen rader under 1/X/2.
Matematiska visar fortsatt bara tecken. Skillnaden mellan saknade tecken
och saknade kombinationer fanns redan och behålls.

**Reduceringsscreening:** pool-portfolio-screen-v1 är ett körbart OFFLINE-test,
inte standard eller nytt aktivt forwardspår. Samma budget och frystidsinput,
girig kupongtäckning, EV-/teckengolv, separat utvärderingssample. Referensen
reproducerades exakt på Stryk 4971:s 20k-kupong. Kandidaten fick 10 mot 9 rätt
och bättre 10/11-rättstäckning men betydligt SÄMRE beräknad toppträffchans.
Ingen promotion. Protokoll/körning: `docs/pool-portfolio-screen-v1-2026-09-21.md`.
Standardbyggen och befintliga frysta nycklar är orörda.

**Grindar avlästa inför arbetet:** 62/62 läsbara; poolopt 42 parade
omgångar har nått skörd, ingen säker förbättring i preliminär jämförelse.
Formell skörd enligt eget protokoll återstår. PH5/max bara Stryk 3 / Europa 6
aktuella omgångar. V2.2 207/217/217 av 300, tid/ligakrav kvar.
Radar 231/200 men 17/30 dygn, 18/20 matchdygn, ROI −4,1 %, KI90
[−14,1; +6,2] %. Ingen förändring av gates eller kohorter.

**Nästa steg:** följ nya oddsobservationer efter 21/9; utred återstående
kandidatledtrådar. Kör den frysta reduceringsscreeningen brett på samma budget,
mät runtime/fallback/samplevariation. Nästa kandidat behöver ett uttryckligt
toppchansskydd, särskilt för Topptipset. Ändra inte v1 efter en bra/dålig omgång.
Separat förregistrering krävs före automatisk forwardfrysning.

## STATUS (2026-09-21 — pool-name-v3, tydligare kuponger och isolerad reduceringsscreening)

Projektets aktuella kontrakt står här; historiska statusblock finns i
`docs/status-historik.md`. Överlämning:
`docs/overlamningar/overlamning-2026-09-21-pool-odds-reducering.md`.

**Drift:** endast MacBook-servern 192.168.50.100, backend 8002 och byggd
frontend 5175. Inga tjänster startade på gamla datorn. Launchd och
`tools/tjanster.sh` gäller; full kontroll via `tools/kontroll.sh`.

**Kontrakt oförändrade:** live-radar chance-gap-shadow-v12 (Flashscore
ankare, FotMob sekundär), V2.2 manifest v10/sharp s-2f14f9a6, amber-modell,
powerrank-v2. Poolens champion dr1-b256-medel, radprofiler och X-riskregel
pool-draw-risk-v1 oförändrade. Matematiskt max v2 39 366 rader (3 spikar,
1 halv, 9 hela), reducerat max v2 20 000. Inga modellpromotioner.

**Levererat 21/9:** pool-name-v3 rättar åtta belagda kortnamnsalias från
Stryk 4971, utan globala modellalias eller sänkta matchtrösklar. Hörn-/kort-event
får inte kopplas till målmarknaden. Upp till fem avvisade sökledtrådar sparas
i befintlig diagnostiktabell. Täckningsrapporten ser nu även SvS-id med
Pinnacle-länk och kallar inte fuzzy-/hörnpar för säkert rätt match.
Tre av tio luckor (Luton–Bradford, Oxford–Cambridge, Sheffield W–Stockport)
saknar ännu tillräckligt historiskt källbevis. De är INTE förklarade som
saknat Pinnacle-utbud. Inga historiska priser eller frysningar bakfyllda.

**PIT:** pit-v4 + pit-total-v1 fortsätter med datumnot enligt tidigare
insamlingsbeslut. Pool-capture-v2:s begränsade m20-reserv och öppna
horisontfönster kvar. Vid skörd ska regimerna 14/9, 15/9 och 21/9 redovisas.

**UI:** reducerade testkuponger visar direkt andelen rader under 1/X/2.
Matematiska visar fortsatt bara tecken. Skillnaden mellan saknade tecken
och saknade kombinationer fanns redan och behålls.

**Reduceringsscreening:** pool-portfolio-screen-v1 är ett körbart OFFLINE-test,
inte standard eller nytt aktivt forwardspår. Samma budget och frystidsinput,
girig kupongtäckning, EV-/teckengolv, separat utvärderingssample. Referensen
reproducerades exakt på Stryk 4971:s 20k-kupong. Kandidaten fick 10 mot 9 rätt
och bättre 10/11-rättstäckning men betydligt SÄMRE beräknad toppträffchans.
Ingen promotion. Protokoll/körning: `docs/pool-portfolio-screen-v1-2026-09-21.md`.
Standardbyggen och befintliga frysta nycklar är orörda.

**Grindar avlästa inför arbetet:** 62/62 läsbara; poolopt 42 parade
omgångar har nått skörd, ingen säker förbättring i preliminär jämförelse.
Formell skörd enligt eget protokoll återstår. PH5/max bara Stryk 3 / Europa 6
aktuella omgångar. V2.2 207/217/217 av 300, tid/ligakrav kvar.
Radar 231/200 men 17/30 dygn, 18/20 matchdygn, ROI −4,1 %, KI90
[−14,1; +6,2] %. Ingen förändring av gates eller kohorter.

**Nästa steg:** följ nya oddsobservationer efter 21/9; utred återstående
kandidatledtrådar. Kör den frysta reduceringsscreeningen brett på samma budget,
mät runtime/fallback/samplevariation. Nästa kandidat behöver ett uttryckligt
toppchansskydd, särskilt för Topptipset. Ändra inte v1 efter en bra/dålig omgång.
Separat förregistrering krävs före automatisk forwardfrysning.


## STATUS (2026-09-15 — säker poolmatchning och begränsad m20-reserv) — läs detta först i ny session

Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 30
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld). **Insamlingen
  rättad 2026-09-14 under samma versioner** (datumnot i manifestet): fönster ±
  toleransen, bygge efter fönstret, ett Pinnacle-index per basvarv, Oddsets
  namnregel i poolmatcharen, avslag i `pool_match_diagnostic`. Namnregeln
  hårdnad 2026-09-15 som `pool-name-v2`: bekräftade alias, inga godtyckliga
  delnamn, EN kvalificerad kandidat/orientering; tvetydighet avstår med
  capturestatus `ambiguous`. Datumnot tillagd, ingen historik omskriven.
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
prissatta/avgjorda matcher, 30 dygns spann och 20 matchdygn) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (8–14/40).
`cli.py gater` läser allihop, inkl. pit-total, i PARADE OBEROENDE omgångar mot
respektive förregistrering, med statustrappan samlar → underlag klart →
granskad: stöd|ej stöd → infört|avslutad (PH4 Topptipset visas granskad ur
`docs/ph4-forward-status.json`).

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat, 2026-09-15 (Codex): pool-capture-v2.** Öppna h24/h3-fönster
får inte längre hoppas över av basintervallet. Inför m20 kan saknad giltig
bulkobservation kompletteras från exakt Pinnacle-match-id: bara före as-of,
fullständig 1X2 + total, verifierad Age och oförändrad 10-minuterstolerans.
Max 13 försök och 12 s startbudget per varv, delat mellan alla produkter;
timeout 2 s per nätverksfas, cooldown 240 s per id. Ingen extra bulkloop,
ingen ändring i tips eller styrke-shadow. Snapshotklockan går inte bakåt.
Loggen skiljer källfel/skip/pristid/Age. Datumnot i PIT-manifestet;
överlämning: `docs/overlamningar/overlamning-2026-09-15-poolkadens.md`.

**Tidigare samma dag: säker poolmatchning.** Inter/Inter Miami
och Barcelona/Barcelona SC kan inte längre bli exakta träffar. Bekräftade
kortnamn finns kvar som poolspecifika alias; flera kandidater/orienteringar
avstår i stället för att välja första indexraden. Globala modellalias och
PIT-toleranser är oförändrade. Regressioner + hela kontrollsviten gröna.
Överlämning: `docs/overlamningar/overlamning-2026-09-15-poolmatchning.md`.

**Täckning, tidig kontroll:** tre avslutade Topptipsomgångar sedan 14/9:
h24 20/24, h3 14/24, m20 8/24 matcher giltiga. Blandar observationer före
och efter Claudes fix; inte ett före/efter-experiment. Omg 4333 missade m20
med 70 sekunder (15-minuters observationstakt, 10-minuters tolerans); h3 låg
i en fyratimmars sharp-lucka trots att servern körde var femte minut.
Omg 4334 har 8/8 vid h3 och m20. Reservvägen är nu implementerad, men
verklig täckningsvinst ska mätas framåt. Orsaken till den historiska
källluckan går inte att fastställa ur dåvarande logg. Ingen modellpromotion.

**Tidigare, 2026-09-14 (Claude): täckningspaketet a–e.** Samans
beslut: genomför allt, behåll pit-v4 (datumnot i
`docs/pool-ph4-forward-manifest-v3.json` och pit-total-dokumentet), namnregel
och diagnostik enligt rekommendation. Ändrat: `horizon_window_open` ±
toleransen (var bara efter as-of), `horizon_ready` bygger först fönster +
16 min, `sharp_service.VarvIndex` delar ett Pinnacle-index per basvarv med
`force` avgjort före första produkten, `odds_provider.team_sim` = Oddsets
`norm_team` + delsträng med truppmarkörer och `TEAM_REJECTED_LINKS` som spärr,
`pinnacle.match_index` fyller diagnostik som bokförs i `pool_match_diagnostic`.
Presence-regeln är oförändrad. Uppföljning ~2026-09-21 med täckningsrapporten
`--sedan 2026-09-14`. Regel 10 i observationstidsregeln.

**Tidigare, 2026-09-13 natt (Claude): UI-planens del B och C.** Historik
har tre underflikar (Samans val 2026-09-13): **Mina kuponger** (verkligt
spelade, filter + summering på samma population, status per kupong, detalj
med livekort), **Tester** (katalog ur nya `/api/pool/tests`, en rad per
experiment med gater-trappan, omgångsvy som standard i 5 000-/maxtester,
Standardjämförelsen och Poolstyrka utbrutna) och **Facit & prognos**. Idag
visar Mina kuponger överst med lätt livebild och nya resultat, och ett
Tester-kort med bara nyheter. Direktlänkar via hash (`lib/routes.js`), stäng
backar i historiken. Samma kväll: **utdelningsprognos per nivå** bredvid
liverättningen (egen skattning ur pott ÷ förväntade vinnare, SvS ger ingen)
i Mina kuponger, testkupongerna och detaljkortet. Verifierat på desktop och
375 px. Överlämning:
`docs/overlamningar/overlamning-2026-09-13-mina-kuponger-tester.md`.

**Tidigare samma dag.** Codex granskade driften (`dba6f16`) och lade
en plan: `docs/overlamningar/overlamning-2026-09-13-modell-ui-plan.md` —
del B/C (Mina kuponger, Tester, personlig Idag) levererades senare samma dag
enligt Samans beslut, liksom del A. Codex: registret `_bench` känner poolopt
och Pinnacle-utmanaren, `research_groups` per produkt × nyckel × frystid, ett
filterkontrakt i 5 000-/maxtester (`f3d600a`, driftsatt av Claude samma
kväll). Claude: `cli.py gater` komplett (`49bbe1b`) och **täckningsrapporten**
`docs/pool-tackning-2026-09-13.md` (`scripts/pool_tackning_rapport.py`,
read-only). Fynd: Ö/U-luckan ÄR 1X2-luckan; Topptipset har giltig sharp i
12 % av matcherna vid 180 min; tre mekanismer i insamlingen — horisontfönstret
tvingar Pinnacle EFTER as-of, den globala spärren ger bara första produkten
ordinarie captures, featurebygget hinner före fönstercapturen — plus fyra par
som poolmatcharen fällde. Besluten a–e genomfördes 14/9 enligt ovan.
Föregående leveranser i `docs/status-historik.md`.


## Arkiverat 2026-09-15 — före m20-reservhämtningen

## STATUS (2026-09-15 — poolmatchningen hårdnad, insamlingskadensen behöver följas upp) — läs detta först i ny session

Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 30
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld). **Insamlingen
  rättad 2026-09-14 under samma versioner** (datumnot i manifestet): fönster ±
  toleransen, bygge efter fönstret, ett Pinnacle-index per basvarv, Oddsets
  namnregel i poolmatcharen, avslag i `pool_match_diagnostic`. Namnregeln
  hårdnad 2026-09-15 som `pool-name-v2`: bekräftade alias, inga godtyckliga
  delnamn, EN kvalificerad kandidat/orientering; tvetydighet avstår med
  capturestatus `ambiguous`. Datumnot tillagd, ingen historik omskriven.
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
prissatta/avgjorda matcher, 30 dygns spann och 20 matchdygn) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (8–14/40).
`cli.py gater` läser allihop, inkl. pit-total, i PARADE OBEROENDE omgångar mot
respektive förregistrering, med statustrappan samlar → underlag klart →
granskad: stöd|ej stöd → infört|avslutad (PH4 Topptipset visas granskad ur
`docs/ph4-forward-status.json`).

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat, 2026-09-15 (Codex): säker poolmatchning.** Inter/Inter Miami
och Barcelona/Barcelona SC kan inte längre bli exakta träffar. Bekräftade
kortnamn finns kvar som poolspecifika alias; flera kandidater/orienteringar
avstår i stället för att välja första indexraden. Globala modellalias och
PIT-toleranser är oförändrade. Regressioner + hela kontrollsviten gröna.
Överlämning: `docs/overlamningar/overlamning-2026-09-15-poolmatchning.md`.

**Täckning, tidig kontroll:** tre avslutade Topptipsomgångar sedan 14/9:
h24 20/24, h3 14/24, m20 8/24 matcher giltiga. Blandar observationer före
och efter Claudes fix; inte ett före/efter-experiment. Omg 4333 missade m20
med 70 sekunder (15-minuters observationstakt, 10-minuters tolerans); h3 låg
i en fyratimmars insamlingslucka. Omg 4334 har 8/8 vid h3 och m20. Nästa
driftarbete: utred kadens/CDN-Age och avbrottet. Ingen modellpromotion.

**Tidigare, 2026-09-14 (Claude): täckningspaketet a–e.** Samans
beslut: genomför allt, behåll pit-v4 (datumnot i
`docs/pool-ph4-forward-manifest-v3.json` och pit-total-dokumentet), namnregel
och diagnostik enligt rekommendation. Ändrat: `horizon_window_open` ±
toleransen (var bara efter as-of), `horizon_ready` bygger först fönster +
16 min, `sharp_service.VarvIndex` delar ett Pinnacle-index per basvarv med
`force` avgjort före första produkten, `odds_provider.team_sim` = Oddsets
`norm_team` + delsträng med truppmarkörer och `TEAM_REJECTED_LINKS` som spärr,
`pinnacle.match_index` fyller diagnostik som bokförs i `pool_match_diagnostic`.
Presence-regeln är oförändrad. Uppföljning ~2026-09-21 med täckningsrapporten
`--sedan 2026-09-14`. Regel 10 i observationstidsregeln.

**Tidigare, 2026-09-13 natt (Claude): UI-planens del B och C.** Historik
har tre underflikar (Samans val 2026-09-13): **Mina kuponger** (verkligt
spelade, filter + summering på samma population, status per kupong, detalj
med livekort), **Tester** (katalog ur nya `/api/pool/tests`, en rad per
experiment med gater-trappan, omgångsvy som standard i 5 000-/maxtester,
Standardjämförelsen och Poolstyrka utbrutna) och **Facit & prognos**. Idag
visar Mina kuponger överst med lätt livebild och nya resultat, och ett
Tester-kort med bara nyheter. Direktlänkar via hash (`lib/routes.js`), stäng
backar i historiken. Samma kväll: **utdelningsprognos per nivå** bredvid
liverättningen (egen skattning ur pott ÷ förväntade vinnare, SvS ger ingen)
i Mina kuponger, testkupongerna och detaljkortet. Verifierat på desktop och
375 px. Överlämning:
`docs/overlamningar/overlamning-2026-09-13-mina-kuponger-tester.md`.

**Tidigare samma dag.** Codex granskade driften (`dba6f16`) och lade
en plan: `docs/overlamningar/overlamning-2026-09-13-modell-ui-plan.md` —
del B/C (Mina kuponger, Tester, personlig Idag) levererades senare samma dag
enligt Samans beslut, liksom del A. Codex: registret `_bench` känner poolopt
och Pinnacle-utmanaren, `research_groups` per produkt × nyckel × frystid, ett
filterkontrakt i 5 000-/maxtester (`f3d600a`, driftsatt av Claude samma
kväll). Claude: `cli.py gater` komplett (`49bbe1b`) och **täckningsrapporten**
`docs/pool-tackning-2026-09-13.md` (`scripts/pool_tackning_rapport.py`,
read-only). Fynd: Ö/U-luckan ÄR 1X2-luckan; Topptipset har giltig sharp i
12 % av matcherna vid 180 min; tre mekanismer i insamlingen — horisontfönstret
tvingar Pinnacle EFTER as-of, den globala spärren ger bara första produkten
ordinarie captures, featurebygget hinner före fönstercapturen — plus fyra par
som poolmatcharen fällde. Besluten a–e genomfördes 14/9 enligt ovan.
Föregående leveranser i `docs/status-historik.md`.

## Arkiverat 2026-09-15 — status 2026-09-14, ordagrant

## STATUS (2026-09-14 — täckningspaketet a–e i drift, pit-v4 behålls) — läs detta först i ny session

Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 30
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld). **Insamlingen
  rättad 2026-09-14 under samma versioner** (datumnot i manifestet): fönster ±
  toleransen, bygge efter fönstret, ett Pinnacle-index per basvarv, Oddsets
  namnregel i poolmatcharen, avslag i `pool_match_diagnostic`.
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
prissatta/avgjorda matcher, 30 dygns spann och 20 matchdygn) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (8–14/40).
`cli.py gater` läser allihop, inkl. pit-total, i PARADE OBEROENDE omgångar mot
respektive förregistrering, med statustrappan samlar → underlag klart →
granskad: stöd|ej stöd → infört|avslutad (PH4 Topptipset visas granskad ur
`docs/ph4-forward-status.json`).

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat, 2026-09-14 (Claude): täckningspaketet a–e.** Samans
beslut: genomför allt, behåll pit-v4 (datumnot i
`docs/pool-ph4-forward-manifest-v3.json` och pit-total-dokumentet), namnregel
och diagnostik enligt rekommendation. Ändrat: `horizon_window_open` ±
toleransen (var bara efter as-of), `horizon_ready` bygger först fönster +
16 min, `sharp_service.VarvIndex` delar ett Pinnacle-index per basvarv med
`force` avgjort före första produkten, `odds_provider.team_sim` = Oddsets
`norm_team` + delsträng med truppmarkörer och `TEAM_REJECTED_LINKS` som spärr,
`pinnacle.match_index` fyller diagnostik som bokförs i `pool_match_diagnostic`.
Presence-regeln är oförändrad. Uppföljning ~2026-09-21 med täckningsrapporten
`--sedan 2026-09-14`. Regel 10 i observationstidsregeln.

**Tidigare, 2026-09-13 natt (Claude): UI-planens del B och C.** Historik
har tre underflikar (Samans val 2026-09-13): **Mina kuponger** (verkligt
spelade, filter + summering på samma population, status per kupong, detalj
med livekort), **Tester** (katalog ur nya `/api/pool/tests`, en rad per
experiment med gater-trappan, omgångsvy som standard i 5 000-/maxtester,
Standardjämförelsen och Poolstyrka utbrutna) och **Facit & prognos**. Idag
visar Mina kuponger överst med lätt livebild och nya resultat, och ett
Tester-kort med bara nyheter. Direktlänkar via hash (`lib/routes.js`), stäng
backar i historiken. Samma kväll: **utdelningsprognos per nivå** bredvid
liverättningen (egen skattning ur pott ÷ förväntade vinnare, SvS ger ingen)
i Mina kuponger, testkupongerna och detaljkortet. Verifierat på desktop och
375 px. Överlämning:
`docs/overlamningar/overlamning-2026-09-13-mina-kuponger-tester.md`.

**Tidigare samma dag.** Codex granskade driften (`dba6f16`) och lade
en plan: `docs/overlamningar/overlamning-2026-09-13-modell-ui-plan.md` —
**del B/C (Mina kuponger, Tester, personlig Idag) är förslag som väntar på
Samans beslut**, del A är levererad. Codex: registret `_bench` känner poolopt
och Pinnacle-utmanaren, `research_groups` per produkt × nyckel × frystid, ett
filterkontrakt i 5 000-/maxtester (`f3d600a`, driftsatt av Claude samma
kväll). Claude: `cli.py gater` komplett (`49bbe1b`) och **täckningsrapporten**
`docs/pool-tackning-2026-09-13.md` (`scripts/pool_tackning_rapport.py`,
read-only). Fynd: Ö/U-luckan ÄR 1X2-luckan; Topptipset har giltig sharp i
12 % av matcherna vid 180 min; tre mekanismer i insamlingen — horisontfönstret
tvingar Pinnacle EFTER as-of, den globala spärren ger bara första produkten
ordinarie captures, featurebygget hinner före fönstercapturen — plus fyra par
som poolmatcharen fäller. **⚖ Fem beslut (a–e) i
`docs/overlamningar/overlamning-2026-09-13-pooltackning.md`; ingen tids- eller
providerregel är ändrad.** Föregående leveranser i `docs/status-historik.md`.

## Statusblock 2026-09-13 (natt) — ersatt 2026-09-14


Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 30
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld).
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
prissatta/avgjorda matcher, 30 dygns spann och 20 matchdygn) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (8–14/40).
`cli.py gater` läser allihop, inkl. pit-total, i PARADE OBEROENDE omgångar mot
respektive förregistrering, med statustrappan samlar → underlag klart →
granskad: stöd|ej stöd → infört|avslutad (PH4 Topptipset visas granskad ur
`docs/ph4-forward-status.json`).

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat, 2026-09-13 natt (Claude): UI-planens del B och C.** Historik
har tre underflikar (Samans val 2026-09-13): **Mina kuponger** (verkligt
spelade, filter + summering på samma population, status per kupong, detalj
med livekort), **Tester** (katalog ur nya `/api/pool/tests`, en rad per
experiment med gater-trappan, omgångsvy som standard i 5 000-/maxtester,
Standardjämförelsen och Poolstyrka utbrutna) och **Facit & prognos**. Idag
visar Mina kuponger överst med lätt livebild och nya resultat, och ett
Tester-kort med bara nyheter. Direktlänkar via hash (`lib/routes.js`), stäng
backar i historiken. Samma kväll: **utdelningsprognos per nivå** bredvid
liverättningen (egen skattning ur pott ÷ förväntade vinnare, SvS ger ingen)
i Mina kuponger, testkupongerna och detaljkortet. Verifierat på desktop och
375 px. Överlämning:
`docs/overlamningar/overlamning-2026-09-13-mina-kuponger-tester.md`.
**⚖ Kvar för Saman: besluten a–e i pooltäckningen.**

**Tidigare samma dag.** Codex granskade driften (`dba6f16`) och lade
en plan: `docs/overlamningar/overlamning-2026-09-13-modell-ui-plan.md` —
**del B/C (Mina kuponger, Tester, personlig Idag) är förslag som väntar på
Samans beslut**, del A är levererad. Codex: registret `_bench` känner poolopt
och Pinnacle-utmanaren, `research_groups` per produkt × nyckel × frystid, ett
filterkontrakt i 5 000-/maxtester (`f3d600a`, driftsatt av Claude samma
kväll). Claude: `cli.py gater` komplett (`49bbe1b`) och **täckningsrapporten**
`docs/pool-tackning-2026-09-13.md` (`scripts/pool_tackning_rapport.py`,
read-only). Fynd: Ö/U-luckan ÄR 1X2-luckan; Topptipset har giltig sharp i
12 % av matcherna vid 180 min; tre mekanismer i insamlingen — horisontfönstret
tvingar Pinnacle EFTER as-of, den globala spärren ger bara första produkten
ordinarie captures, featurebygget hinner före fönstercapturen — plus fyra par
som poolmatcharen fäller. **⚖ Fem beslut (a–e) i
`docs/overlamningar/overlamning-2026-09-13-pooltackning.md`; ingen tids- eller
providerregel är ändrad.** Föregående leveranser i `docs/status-historik.md`.

## Statusblock 2026-09-13 (kväll) — ersatt 2026-09-13 (natt)


Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 30
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld).
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
prissatta/avgjorda matcher, 30 dygns spann och 20 matchdygn) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (8–14/40).
`cli.py gater` läser allihop, inkl. pit-total, i PARADE OBEROENDE omgångar mot
respektive förregistrering, med statustrappan samlar → underlag klart →
granskad: stöd|ej stöd → infört|avslutad (PH4 Topptipset visas granskad ur
`docs/ph4-forward-status.json`).

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat, 2026-09-13.** Codex granskade driften (`dba6f16`) och lade
en plan: `docs/overlamningar/overlamning-2026-09-13-modell-ui-plan.md` —
**del B/C (Mina kuponger, Tester, personlig Idag) är förslag som väntar på
Samans beslut**, del A är levererad. Codex: registret `_bench` känner poolopt
och Pinnacle-utmanaren, `research_groups` per produkt × nyckel × frystid, ett
filterkontrakt i 5 000-/maxtester (`f3d600a`, driftsatt av Claude samma
kväll). Claude: `cli.py gater` komplett (`49bbe1b`) och **täckningsrapporten**
`docs/pool-tackning-2026-09-13.md` (`scripts/pool_tackning_rapport.py`,
read-only). Fynd: Ö/U-luckan ÄR 1X2-luckan; Topptipset har giltig sharp i
12 % av matcherna vid 180 min; tre mekanismer i insamlingen — horisontfönstret
tvingar Pinnacle EFTER as-of, den globala spärren ger bara första produkten
ordinarie captures, featurebygget hinner före fönstercapturen — plus fyra par
som poolmatcharen fäller. **⚖ Fem beslut (a–e) i
`docs/overlamningar/overlamning-2026-09-13-pooltackning.md`; ingen tids- eller
providerregel är ändrad.** Föregående leveranser i `docs/status-historik.md`.

## Statusblock 2026-09-13 (granskning, Codex) — ersatt 2026-09-13 (kväll)


Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 13
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld).
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
prissatta/avgjorda matcher, 30 dygns spann och 20 matchdygn) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (6–11/40).
`cli.py gater` är översikten men saknar ännu pit-total-grinden och korrekt
researchstatus; se granskningen nedan.

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast granskat, 2026-09-13 (Codex).** Drift `dba6f16`, read-only data-
och UI-genomgång. PH3 Topptipset 29/30 rättade omgångar per horisont;
Pinnacle-utmanaren 26 och poolopt 24 per arm/horisont före strikt parad
beslutsgranskning. Aktuella 5 000-/maxversioner har bara 2 Stryk + 3 Europa
rättade omgångar. Ingen ny modellpromotion. Verifierat: `_bench` saknar
poolopt/Pinnacle-utmanarens registerposter; testöversikter blandar aktiva
räknare med arkivsummeringar och filtren styr inte allt. Ö/U-seriens
kompletthet i ordinarie Topptipset är 2/22 vid 180 min och 8/22 vid 20 min.
Föreslagen ordning: korrekta räknare/täckningsdiagnostik → Mina kuponger +
Tester → personlig Idag → befintliga modellgrindar och bortfallsanalys.
**Plan, inte godkänd ny arbetsordning eller genomförd UI-/modelländring.**
Detaljer, evidens, acceptans och handover:
`docs/overlamningar/overlamning-2026-09-13-modell-ui-plan.md`.

**Senast driftsatt, 2026-09-06.** Claude: liveöversikt och metodsummering i
5 000-/maxtester. Codex: poolutvärdering och mobil kupongvisare, äldre
40 000-pilot dold. Full föregående status i `docs/status-historik.md`;
leveransrapport `docs/overlamningar/overlamning-2026-09-05-poolutvardering-mobil.md`.

## Statusblock 2026-09-06 (natt) — ersatt 2026-09-13

Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 13
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld).
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
matcher/60 dagar) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (6–11/40).
`cli.py gater` läser allihop.

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat.** 2026-09-06 (Claude): liveläge per öppen testkupong i 5 000-test/Max-tester-listan,
summering per arm × frystid (saldo, träffar per nivå, ROI) och "✗ ej streckat" i
kupongdetaljen (`/api/pool/systems/live-overview`, `research_groups`). 2026-09-06 natt (Codex): utvärdering av Stryktipset
4969, både egna kuponger och stora frysta tester. Konstaterade hårda
teckenbortval, koncentrerat kombinationsurval och 3/13 matcher utan
sharp/total vid frysning. Balanserat 5 000 h3 gav trots allt 12 rätt och
cirka 29 528 kr simulerat tillbaka; slumpkontrollen 13 och cirka 747 568 kr.
Ingen modellpromotion eller ny kohort på ett enstaka utfall.
Kupongvisare med 1/X/2-rutor och inramat facit, mobilkort/dialog,
utvikbara odds/streck, X-diagnostik bort ur UI (O/U-regel kvar), gamla
40 000 reducerade piloten dold utan DB-radering. Bekräftelse + explicit
”Visa kupongen” ersätter automatisk scroll. Full utvärdering, nästa
arbetsordning och verifiering:
`docs/overlamningar/overlamning-2026-09-05-poolutvardering-mobil.md`.
Maskinläsbar evidens: `docs/pool-audit-2026-09-05.json`.
Befintliga gater gäller fortsatt; dataluckor och urvalsstabilitet granskas
före nya modellspår. Tidigare leveranser: `docs/status-historik.md`.

## Statusblock 2026-09-02 (natt) — ersatt 2026-09-06

Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 13
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v12` (Championship i scope från
  2026-09-02T22:00Z; Ligue 1 sedan v11;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats. Championship är nu
  fullt följd för odds/live men står också utanför målmodellen; football-data
  `E1` fortsätter ge resultat.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld).
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
matcher/60 dagar) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (6–11/40).
`cli.py gater` läser allihop.

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat.** 2026-09-02 natt (Codex): Championship fullt följd hos
Pinnacle, Kambi, Ninja, Smarkets, Flashscore och FotMob; ren livekohort v12,
två verifierade kortnamnsdubbletter backupat hopslagna 15→13 utan oddsförlust,
produktions-API och båda livekällor verifierade; ingen modellpromotion eller
bakfyllning. 2026-09-02 kväll (Claude): exakt chansmotor; PH4-skörd;
optimerarens fullsökning + forwardfamilj `poolopt` (`app/pool_optimizer.py`);
`prob_base` i EV-byggaren + PH3-utmanare; `pit-total-v1`; `jackpot_close` +
migrering; Historik visar jackpot-prognosträff och alla nya spår. 2026-09-02
dag: tystnadsvakt i UI, `cli.py gater`, frontend-utbrytning, CLAUDE.md
halverad. 2026-08-31 (Codex): X-risk v1 + matematiskt max v2. Allt äldre:
`docs/status-historik.md`.

## Statusblock 2026-09-02 (kväll) — ersatt samma natt

Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (900+ backendtester, eslint, 13
frontendtester, ~90 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v11` (Ligue 1 i scope sedan 2026-08-23;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `dr1-b256-medel`
  (sannolikhetsbas SvS), Topptipset-familjen tak 512 och **en tionde nyckel
  sedan 2026-09-02: `dr1-b256-medel-sharp`** (samma byggare, Pinnacle först).
  Radprofiler Standard/Träffsäkrare/Radform v1·test. Topptipset Dagens/Stryk/
  Extra är ETT spel i all redovisning (`family_of`). Chansmotorn räknar EXAKT
  (klotunion). Spelade kuponger liverättas från tre 1X2-källor; glömda
  kuponger kan importeras ur radfil.
- **PIT-serier.** `pit-v4` (1X2/streck) + **`pit-total-v1`** (Pinnacles
  huvudtotal, syskonserie sedan 2026-09-02, aldrig bakfylld).
  `pool_draw_settlement.jackpot_close` = senast verifierade jackpot före
  stängning (9 omgångar bakfyllda ur egna snapshots; prognosen jackpotblind
  tills `JACKPOT_MODEL_MIN_N` = 30/produkt).

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v2`/`reducedmax-v2` (Stryk 4969/Europa 2604→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
matcher/60 dagar) · **PH3 sannolikhetsbas** (`dr1-b256-medel-sharp`, Topptipset,
grind 40 parade omg) · **pooloptimerare v1 forward** (`poolopt` research-
familj: träff/balans/X-kvot à 256 rader, Topptipset 4309/Stryk 979/Extra 1864→,
grind 40 parade omg mot championen, avslut 120) · **pit-total-v1** (grind ≥ 40
Topptipsomgångar med total på alla åtta) · PH4 pit-v4 Stryk/Europa (6–11/40).
`cli.py gater` läser allihop.

**Skördat 2026-09-02.** PH4 Topptipset: streck + streckrörelse slår INTE ren
Pinnacle vid h3 — promotion nej. Pooloptimerare v1 fullsökning (10 000 konf.,
2 006 omg): ingen arm slog Standard på ROI i slutauditen (402 omg); tre armar
nominerade till forward. Sannolikhetsbas retro (pit-v4): identiskt facit 21/21
träffar på 77 omg, Pinnacle täcker Topptipset vid h3 i bara 18/87 omg (m20
56/88). Se `docs/overlamningar/overlamning-2026-09-02-poolforbattringar.md`.

**Senast levererat.** 2026-09-02 kväll (Claude): exakt chansmotor; PH4-skörd;
optimerarens fullsökning + forwardfamilj `poolopt` (`app/pool_optimizer.py`);
`prob_base` i EV-byggaren + PH3-utmanare; `pit-total-v1`; `jackpot_close` +
migrering; Historik visar jackpot-prognosträff och alla nya spår. 2026-09-02
dag: tystnadsvakt i UI, `cli.py gater`, frontend-utbrytning, CLAUDE.md
halverad. 2026-08-31 (Codex): X-risk v1 + matematiskt max v2. Allt äldre:
`docs/status-historik.md`.

## Statusblock 2026-09-02 (dag) — ersatt samma kväll

Det här blocket **ersätts** vid varje leverans — skriv över, stapla inte.
Tidigare statusblock ligger daterade och ordagranna i
`docs/status-historik.md`. Överlämningar: `docs/overlamningar/`. Aktiv
arbetslista: `docs/backlog.md` (avsnittet **Aktivt** överst).

**Drift.** Allt kör på MacBook-servern `192.168.50.100` (backend 8002, byggd
frontend 5175, launchd: snapshot/pool/kalltest + Chartervakt/Bonusvakt);
se `docs/macbook-server-2026-08-11.md` och `docs/AI-OVERLAMNING-SERVER.md`.
Kontroll före push: `tools/kontroll.sh` (837+ backendtester, eslint, 13
frontendtester, ~60 s) — pre-push-hooken i `tools/githooks/` kör den.
`backend/requirements.lock` är serverns frysta venv.

**Kontrakt som gäller nu.**
- **Live-radar** `chance-gap-shadow-v11` (Ligue 1 i scope sedan 2026-08-23;
  v10 från 2026-08-18 låser bästa färska överpris från Kambi/Ninja/Pinnacle,
  Pinnacle bara vid Age ≤ 90 s). Flashscore ankare, FotMob sekundär, Sofascore
  urkopplad ur radarn men kvar för resultatstatistik/frånvaro.
- **V2.2** samlar under manifest v10
  (`docs/model-v2.2-multileague-forward-manifest-v10.json`), sharp
  `s-2f14f9a6`; `/api/health` bevakar versionskontraktet. Aldrig tipsinput.
- **Modell** (amber, sämre än Pinnacle i alla ligor): modelldata v5,
  `powerrank-v2`. Modelligor: Allsvenskan/Superettan/Eliteserien/OBOS/MLS +
  PL/Serie A/La Liga/Bundesliga. Ligue 1 samlas (621/622 med xG) men står
  utanför `MODEL_LEAGUES` tills temperaturen kalibrerats.
- **Pool.** `pool-draw-risk-v1`: X skyddas ≥ 29,5 % vid Pinnacle-total ≤ 2,25
  (32 % utan total) i ALLA automatiska byggen. Matematiskt max v2 = 3 spikar +
  1 halv + 9 hela = 39 366 rader. PH3 gen 2, champion `b256-medel`,
  Topptipset-familjen tak 512. Radprofiler Standard/Träffsäkrare/Radform v1·test.
  Topptipset Dagens/Stryk/Extra är ETT spel i all redovisning (`family_of`).
  Spelade kuponger liverättas från tre 1X2-källor; glömda kuponger kan
  importeras ur radfil.

**Pågående mätningar — passiva. Läs på kadens, bygg inget nytt före skörd.**
V2.2-gaten · PH5 forward (5 000 rader; Stryk 4966→, Europa 2600→) ·
Max-tester `mathmax-v1`/`reducedmax-v1` (Stryk 4968/Europa 2603→) ·
`pool-strength-blend-v1` (Historik → Poolmodell) · radarens blindtest (200
matcher/60 dagar) · pooloptimerare v1 (nästa: färsk read-only-snapshot + full
10 000-sökning; `final_only` får nominera, aldrig promovera).

**Senast levererat.** 2026-09-02 (Claude, granskningen): rött test rättat med
klockinjektion; `tools/kontroll.sh` + pre-push-hook + `requirements.lock`;
KAPPA-synklås backend↔frontend; dokumentstrukturen (ett statusblock, historik,
`docs/overlamningar/`); tystnadsvakt `oddset_health` på Idag/`/api/health`/
`kallhalsa` (UI, ingen ntfy); 30 tester för `derive`/`steam`/`bomben`/`clv`;
`cli.py gater` (alla grindar på ett ställe); frontend-utbrytning (`src/lib/`,
`src/components/`, `src/oddset/OddsetView.jsx`); CLAUDE.md halverad (1 274 →
619 rader) med evidensen fryst i `docs/claude-md-bakgrund-2026-09-02.md`.
2026-08-31 (Codex): X-risk v1 + matematiskt max v2. Allt äldre:
`docs/status-historik.md`.


Flyttade hit ordagrant 2026-09-02. Nyaste överst. **Inget här är nuvarande
kontrakt** — det står i statusblocket överst i `docs/plan.md`. Vid varje ny
leverans: skriv över blocket i plan.md och klistra det gamla överst här.

## STATUS-SAMMANFATTNING (2026-08-31 — X-risk v1 och matematiskt max v2 klara)

**LÅGMÅLSMATCHER FÅR ETT GEMENSAMT X-SKYDD OCH MATEMATISKT MAX BYTER FORM
(Codex).** Europatipset 2603 visade ett konstruktionsfel: två spanska matcher
med X nära 3,00/3,25 och Pinnacle-total 2,0/2,25 fick båda noll X-täckning i
matematiskt EV medel. `pool-draw-risk-v1` sparar totalen point-in-time och
skyddar X från 29,5 procent vid total högst 2,25 (eller 32 procent utan
total). Regeln gäller alla automatiska systembyggen, inte bara maxtester.
Matematiskt max v2 är 3 spikar + 1 halv + 9 hela = 39 366 rader. Alla berörda
forwardserier har nya nycklar; gamla kuponger pensioneras men skrivs aldrig
om. 837 backendtester, 13 frontendtester och produktionsbygget är gröna.
Kontrakt/acceptans: `docs/pool-xrisk-v1-mathmax-v2-2026-08-31.md`.
Överlämning: `docs/overlamningar/overlamning-2026-08-31-pool-xrisk.md`.

## STATUS-SAMMANFATTNING (2026-08-30 — lokal systemoptimerare pilotklar)

**EN LOKAL TOPPTIPS-256-SÖKMOTOR ÄR BYGGD SOM OFFLINEFORSKNING (Codex).** V1
håller sannolikhetsmodellen fast och söker bara radportföljens värdevikt,
X-gruppvärdering, X-kvot och teckenexponering. Historiken delas kronologiskt
60/20/20; upp till 10 000 deterministiska kandidater gallras successivt och
utvärderas med samma referensmodell. En teknisk pilot med 500 konfigurationer
och 60 tidsutspridda omgångar är klar: två lokala kärnor tog cirka 25 sekunder,
kontrollmodellen var giltig genom alla steg och slutkandidaterna valde samma
rader i den lilla slutauditen. Det är teknikbevis, inte modellresultat.
`final_only` får nominera men aldrig promovera; endast senare
point-in-time-forwarddata kan ändra Standard. Nästa steg är färsk konsistent
read-only-snapshot och full 10 000-sökning. Förregistrering och pilotrapport:
`docs/pooloptimerare-v1-forregistrering.md`,
`docs/pooloptimerare-v1-pilot-2026-08-30.md`.

## STATUS-SAMMANFATTNING (2026-08-29 — import av glömd spelad kupong)

**SPARADE RADFILER KAN NU BOKFÖRAS I EFTERHAND (Codex).** Historik har ett
återhämtningsflöde för när användaren faktiskt lämnade in kupongen men glömde
”Spelad kupong”. En sparad Svenska Spel/Egna rader-fil förhandsgranskas innan
något skrivs: produkt, Topptipsvariant, omgång, radbredd, tecken, insats och
dubbletter valideras. Stryktipsets/Europatipsets rubrik saknar omgång, så våra
filnamn är identitetskälla; en omdöpt fil kräver uttryckligt manuellt
omgångsnummer och konflikter avvisas. Bekräftad import använder samma
`pool_played_coupon`-ledger, livestatus och officiella settlement som
direktknappen. Finns facit redan lokalt rättas kupongen direkt. Importen
kontaktar aldrig Svenska Spel, lägger inget spel och är inte ett
betalningskvitto. Ingen DB-migration eller historisk bakfyllning.
Handover: `docs/overlamningar/overlamning-2026-08-29-importera-spelad-kupong.md`.

## STATUS-SAMMANFATTNING (2026-08-29 — läs detta först i ny session)

**40 000-PILOTEN ÄR ERSATT AV TVÅ KORREKT DEFINIERADE MAXTESTER (Codex).**
Svenska Spels aktuella externa filspecifikation tillåter högst 10 000
enkelrader per fil och 20 000 kr total insats. Samtidigt är ett matematiskt
13-matchsmax `3^4 × 2^9 = 41 472` rader. Den gamla max40-serien valde 40 000
enskilda rader ur `3^13` och var därför reducerad till sin konstruktion; den
är nu avslutad men alla gamla nycklar, rader och facit ligger orörda kvar.

Två nya research-only-familjer startar utan bakfyllning på Stryktipset 4968
och Europatipset 2603: `mathmax-v1` är äkta kartesiska M-system med exakt fyra
hel- och nio halvgarderingar (41 472 rader); `reducedmax-v1` rankar exakt
20 000 E-rader ur hela `3^13`. Båda har parade EV medel/EV högt-armar vid h3
och m20, egna hälsolarm, API:er, liverättning och underflikar i **Max-tester**.
Inga riktiga spel eller vanliga kupongförslag påverkas. Förregistrering,
källor och driftkontrakt: `docs/maxtester-2026-08-29.md`.

## STATUS-SAMMANFATTNING (2026-08-27 — läs detta först i ny session)

**5 000- OCH 40 000-TESTERNA KAN LIVERÄTTAS (Codex).** Öppna en fryst
testkupong i dess egen flik: samma beprövade matchstatusmotor som för spelade
kuponger visar nu fastställda matcher, bästa fastställda rätt, rätt om
ställningarna står sig, max nåbart och hur många frysta rader som fortfarande
kan nå 13/12/11/10 rätt. Matchlistan visar aktuell ställning och tecken; de
100 rader som visas på aktuell detaljsida markeras mot nuläget och får
`fast · max`. Bilden uppdateras var 30:e sekund medan fliken är synlig och
byter till officiellt facit när settlementjobbet är klart. Livebilden är
uttryckligen preliminär och skriver aldrig facit. Max40 hoppar över
oddsbaserad chans, heja-på-matris och enskilda levande-rader-listor, så
40 000-rättningen gör bara det arbete vyn behöver. API:
`GET /api/pool/systems/live`; metod/handover:
`docs/max40-forward-2026-08-26.md`.

## STATUS-SAMMANFATTNING (2026-08-26)

**ETT SEPARAT 40 000-RADERSTEST STARTAR FRAMÅT (Codex).** Stryktipset 4968
och Europatipset 2602 fryser två research-only-armar vid h3 och m20: EV medel
(medel/0,50) och EV högt (tuff/0,80), exakt 40 000 rader vardera. Ett första
försök mot vanliga byggarens 41 472 kandidater gav 99,8 procent överlapp och
var metodiskt svagt. Max40 rankar därför isolerat hela `3^13`-rummet; vanliga
förslag och PH5 är oförändrade. API/UI visar facit, fryst marknadsdata,
teckenvikt, exakt kupong samt parad radöverlapp. Topptipset ingår inte
(`3^8 = 6 561`). 40 000 är vår teststorlek, inte en verifierad aktuell
officiell SvS-gräns. Ingen bakfyllning, automatisk promotion eller riktiga
spel. Förregistrering och handover: `docs/max40-forward-2026-08-26.md`.

## STATUS-SAMMANFATTNING (2026-08-25)

**TOPPTIPSETS FELAKTIGA 0,8-PROCENTSCHANS ÄR IDENTIFIERAD OCH STÄNGD (Codex).**
Ninjas Altenar-feed återanvänder `typeId=1` för syntetiska marknader som
`Fjärde målet`; utfall 7 heter där `Ingen` men tolkades som X. Därför kunde en
3–0-ledning få 73 % krysschans och Topptipset 4292 visas med cirka 0,8 % trots
en rad med alla åtta aktuella tecken. Live-1X2 godtas nu endast med Altenars
kanoniska `sportMarketId=70472`, utan `isAlt`, och typ 7 är aldrig kryss.
Rättningskortet skiljer samtidigt mellan avslutade matchers **fastställda**
rätt, **om det slutar som nu**, och oddsbaserad **chans att nå**. Systembygge,
facit och spel är oförändrade. Teknisk evidens finns i
`docs/overlamningar/overlamning-2026-08-25-topptips-radform.md`.

**TOPPTIPSETS X-PROBLEM ÄR BACKTESTAT PÅ 1 985 MODERNA OMGÅNGAR (Codex).**
Den faktiskt spelade Topptipset 4289-kupongen saknade alla 4X-rader och blev
utgångspunkt, men hölls utanför både träning och holdout. En förregistrerad
radformsmodell skattar separat medvinnarkappa för 0, 1, 2, 3 och 4+ X utan att
tvinga in kryss. På 597 senare holdoutomgångar gav den 208 mot currents 204
åttarättsträffar, fyra egna/noll förlorade, och +1,34 pp parad winsoriserad ROI
med 90 % KI `[+0,34..+2,35]`; cirka 10 av 384 rader ändrades. Utvecklingsdelen
var dock svagt negativ, så kandidaten får starta separat forwardtest men inte
ersätta standarden. Full marknadskalibrerad X-balans eliminerade X-omöjliga
kuponger och hade fångat 4289 i en final_only-rekonstruktion, men gav 203 mot
204 träffar och lägre beräknad träffchans på holdout — underkänd som standard.
Värdevikt 0 gav fler träffar (225) men sämre rå utdelningsprofil och löste inte
fyrkryssutfallet. Resultat, metod och nästa steg:
`docs/overlamningar/overlamning-2026-08-25-topptips-radform.md`.
Kupongskaparen har nu manuella profiler för **Standard** och
**Träffsäkrare** (låst värdevikt 0) på Topptipset-familjen, Stryktipset och
Europatipset. **Radform v1 · test** (låst 0,5 och fryst kappakarta) gäller bara
Topptipset och exakt 384 kr: robusthetskontrollen gav 171/173 toppträffar mot
Standard vid 256 och 235/236 vid 512, så 384-resultatet var budgetspecifikt.
Träffsäkrare gav fler toppträffar i alla testade familjer/budgetar men ingen
säker ROI-fördel på 13-matchsspelen. Standard och grundbudget 256 är fortsatt
förvalda; vald profil och effektiv vikt följer med till kuponghistoriken.
Inget har automatiskt bytt modell eller lämnat in spel. Metod och rådata:
`docs/radprofiler-256-512-2026-08-25.md`.

## STATUS-SAMMANFATTNING (2026-08-24)

**PH5 HAR EN EGEN `5 000-test`-VY OCH X-BORTFALLET ÄR MÄTBART (Codex).**
Det framåtriktade researchtestet låg tidigare gömt bland Historiks drygt hundra
benchmarkgrupper. Den nya huvudfliken visar varje fryst testkupong separat med
produkt, omgångsdatum, h3/m20, metod, facit, simulerad utdelning och ROI. Ett
klick hämtar lazy samtliga 5 000 sparade rader samt teckenandel per match,
sharp-/SvS-odds, streck vid frysning, streckrörelse och slutligt facit. Öppna
tester visar raderna även innan facit finns; de visades tidigare som tomma.
Marknadsdatan rekonstrueras ur de append-only förändringsserier som redan
sparades före frysningen (`snapshots` och `sharp_snapshots`, sista observation
`<= frozen_at`) och bakfylls aldrig med ett senare pris.

Samans X-misstanke har en verklig mekanism: ett binärt kandidatval kan välja
1+2 och lämna X helt utanför. Produktionsauditen över de fyra första oberoende
omgångarna visar för appens `varderader` att X saknades i 33 av 104 frysta
matchbeslut; 7 av 32 observerade X-facit saknades helt. Samma fotbollsmatch kan
ingå vid både h3 och m20, så 32 är inte 32 oberoende matcher. Det är tillräckligt
för synlig diagnostik, inte för en retroaktiv modelländring. PH5-v3 förblir
orörd. Nästa modellsteg bör vara en separat förregistrerad X-balanserad arm med
ny nyckel och start på en ännu ofryst omgång — aldrig en tyst ändring av v3.
Metod och UI: `docs/overlamningar/overlamning-2026-08-24-ph5-testvy.md`.

**SPELADE KUPONGERS LIVEBILD HÄMTAS EN GÅNG PER UPPDATERING (2026-08-24,
Codex).** Historikens snabbsvar och efterföljande chanssvar gjorde tidigare
var sitt komplett källsvep. Nu delar de en 20 sekunders single-flight-livebild;
kupongchansen räknas fortfarande separat men SvS/Kambi/Ninja/Pinnacle frågas
inte dubbelt och båda stegen beskriver samma ögonblick. Frontend avbryter gamla
förfrågningar och ett sent svar kan inte skriva över en nyare uppdatering.
Ett förifyllt `Fulltime` får inte längre maskera `Current` i en pågående match.
MLS-bakfyllningens standardsidgräns är 20 i stället för 14, så en hel
522–540-matcherssäsong ryms med marginal.

**LIGUE 1-RETRYN ÄR KLAR SEDAN 2026-08-23.** Den gamla 578/613-texten var
driftad. Aktuell audit är 621/622 med xG; enda kvarvarande luckan är
Nantes–Toulouse 2026-05-17 (0–0). V11-radarn är samtidigt bevisligen aktiv i
produktion. Ligue 1 står fortsatt utanför `MODEL_LEAGUES` tills dess egen
temperatur har kalibrerats och versionskontraktet uppdaterats i en samlad
ändring.

## STATUS-SAMMANFATTNING (2026-08-19 — läs detta först i ny session)

**SPELADE KUPONGERS LIVERÄTTNING HAR TRE 1X2-KÄLLOR (2026-08-19,
Codex).** Topptipset 4278 hade fem pågående matcher men bara Atlético
Madrid–Málaga bar ett öppet Kambi-1X2. Nijmegen–Bodø/Glimt och
Slovan–Celje var korrekt länkade men marknaden var stängd; Celtic–LASK
saknades i Kambi-listan och Hapoel–Sabah föll på namnvarianten. De fyra
visades därför som modellskattningar trots att Ninja hade öppet 1X2 på alla.
Liverättningen provar nu Kambi först, därefter Ninjas separata
`GetLiveEvents` och sist Pinnacles per-matchup-moneyline. Pinnacle får bara
räknas vid HTTP Age ≤90 sekunder; ett pris som hämtas nu men observerades för
flera minuter sedan är inte live. Ninjas kanoniska matchresultatmarknad
använder kryss-id 2; id 7 visade sig betyda `Ingen` på en syntetisk
nästa-mål-marknad och spärras sedan 2026-08-25. Suspension spärras, entydig
samma-sida-identitet krävs och ett
ensidigt namnbevis kräver känd avspark på båda sidor, högst 30 minuter och
exakt en kandidat. Först när alla tre saknar ett komplett pris används den
redan märkta skattningen ur ställning/tid/prematch. UI:t visar källfördelning,
exempelvis `Ninja 4, SvS 1`. Ändringen gäller bara sannolikhetsvisningen för
en redan inlämnad kupong; systemförslag, värde, liveblindtest, settlement och
facit är oförändrade.

**LIVEBLINDTEST V10 LÅSER BÄSTA FÄRSKA ÖVERPRIS FRÅN TRE KÄLLOR
(2026-08-18, Codex).** Varje ny Följer-/Stark-observation frågar Svenska
Spel/Kambi, Ninja/Altenar och Pinnacles separata liveflöde. Spelets lina
definieras av en färsk Pinnacle-huvudlina när den finns, annars Kambi och sist
Ninja. Högsta Över-odds väljs därefter bara mellan exakt samma linje; ett
högre odds på en svårare lina får aldrig vinna. Varje källas pris, status,
event-id, observationstid, cacheålder och vald/inte vald sparas append-only.
Pinnacle-provet på servern visade riktiga öppna live-totaler men CDN-ålder upp
till 15 minuter; därför får bara Pinnacle ≤90 sekunder påverka ROI. Äldre svar
loggas som `stale`. Altenars separata `GetLiveEvents` var verifierat öppet med
`max-age=3` och skiljer öppet pris från `oddStatus=7` (suspenderat).
Prisprocessen ändrar ROI-facitet och startar därför rent som
`chance-gap-shadow-v10` från 2026-08-18 00:00Z; v9 ligger kvar orörd historik.
Signaltrösklar, notiser och systemförslag är oförändrade. Migration och backup
finns i `backend/scripts/migrera_live_signal_quotes.py`; full metod och
överlämning finns i `docs/overlamningar/overlamning-2026-08-17-live-blindtest.md`.
Driftsatt som commit `1836e33`: backup/migration, 742 backendtester, 12
frontendtester, källprov och browserkontroll är gröna.

**LIVEBLINDTESTET VISAR ENBART FAKTISKA TESTSPEL SOM STANDARD
(2026-08-17, Codex).** Signaljournalen blandade tidigare första blindbeslut,
senare Stark-eskaleringar, signaler utan odds och riktiga testspel. Backend
märker nu explicit `blind_entry` och `test_bet`; UI:t visar bara prissatta
förstbeslut från start, med grönt ✓, rött ✕, väntande facit och odds från
beslutsögonblicket. Ej spelade signaler finns kvar bakom en toggle med konkret
orsak. `Följer` förklaras som första aktiva testsignal, inte passiv bevakning.
Oddstäckningen förbättras framåt genom en entydig direktkoppling till Kambis
pågående lista när prematchkanonen saknas. Facit kan nu läka observerade
kortnamn (`Odense`/`Odense Boldklub` m.fl.) endast vid exakt datum, ett strikt
matchande motståndarlag och unik kandidat. Gamla odds bakfylls aldrig; vid
just den korrigeringen ändrades inga signaltrösklar eller radarversioner. Full överlämning:
`docs/overlamningar/overlamning-2026-08-17-live-blindtest.md`.
Efter Häcken–Halmstad 17/8 kompletterades settlementet med en riktad
slutresultatkontroll: en nyligen avslutad signalmatch behöver inte längre
vänta på den långsammare resultatinsamlingen. Snabbvägen använder enbart
Flashscores uttryckliga färdigfeed, högst var tionde minut. Flashscore-id, lag,
liga och avspark måste stämma; bara ordinarie slutstadium godtas och
förlängning/straff faller stängt. Nivårutorna skiljer nu också mellan antal
matcher som nådde en nivå, antal med odds och antal avgjorda; de förklarar att
Följer→Stark kan vara samma match och visar separat hur många som faktiskt
blev spel i huvudblindtestet. Den upprepade etiketten `Testspel` är borttagen
från varje journalrad.
Labb-UI:t har därefter gjorts om till en sammanhängande tabellrapport. Radarens
huvudblindtest ligger i en egen tabell och visar hela kedjan signalmatcher →
pris låst → facit. En separat nivåtabell beskriver de kontrafaktiska reglerna
”alltid spela vid Följer” respektive ”alltid vänta till Stark”; samma match får
förekomma i båda dessa jämförelser men aldrig två gånger i huvudtestet.
Över-ROI märks `preliminärt` tills den formella 200 matcher/60 dagar-grinden
är passerad. Signalreglerna anger exakt när priset låses och matchjournalen är
en riktig tabell med signalögonblick, beslut, låst liveodds och facit. Även
Sharp-facit, modell-close, aktiva valideringsgrupper och övriga forskningsspår
använder nu samma lodräta tabellspråk i stället för blandade kortstorlekar.
Matchjournalen har nu separata filter för blindtest/alla/ej spelade, Följer/
Stark, xG/skott och låst/saknat livepris. Stark-valet öppnar automatiskt alla
observationer eftersom de 28 Stark-raderna nästan uteslutande är senare
eskaleringar, inte extra blindtestspel. Både nivåtabellen och matchjournalen
sorteras via kolumnrubrikerna (egen sortväljare på mobil). API:t redovisar
dessutom prisstatus per nivå. Stark-gruppens 15 rader utan säkert låst pris är
13 osäkra matchkopplingar, en suspenderad marknad och ett källfel. Samtliga 13
kopplingsluckor observerades före den direkta Kambi-livekopplingen driftsattes
17/8; historiska priser bakfylls fortsatt aldrig.

**POOLFRYSNINGEN TÅL SHARP-ONLY-VÄRDE (2026-08-16, Codex).** Topptipset
4274 missade både h3 och m20 trots att snapshots och styrke-shadow samlades.
Orsaken var inte modellen eller källan: två matcher hade giltigt
`value_sharp` men saknade SvS-oddsbaserat `value`. Analysen valde korrekt
sharp-värdetecknet, men byggarens rena förklaringstext försökte formatera det
tomma SvS-fältet och fällde hela PH3-varvet. Byggaren använder nu samma
sharp-först-fallback som analysen och alla valfria poängfält formateras
defensivt. Missade frysningar före ett framtida spelstopp är fortsatt röda
driftfel; efter spelstopp klassas de som historiska bortfall och visas
hopfällda, eftersom de inte längre går att reparera utan att förfalska
point-in-time-kohorten. 4274 har avsiktligt inte bakfyllts.

**TVÅ KOMPLETTERANDE KUPONGER I POOLBYGGAREN (2026-08-15, Codex).**
Värderader har ett frivilligt dubbelkupongsläge där A och B byggs gemensamt
med disjunkta spikankare. V1 ersattes samma dag efter att de faktiskt sparade
Stryktipskupongerna 27/28 visade 57 procent exakta dubblettrader och bara 10
procents kosmetisk gardering; Topptipset Stryk 976 gav dessutom upp när
singelförslaget saknade spik. V2 kräver högst 10 procent radöverlapp, minst 50
procent gardering av den andra kupongens ankare och har 75 procent som
föredraget kvalitetsriktmärke för båda systemen. Europatipset 2599 visade att
ett fast 75-procentskrav fortfarande kunde ge upp trots att två verkligt olika
kuponger fanns. Byggaren försöker därför först nå 75 procent, därefter 60 och
har 55 procent som sista hårda minimum för snapshots precis på gränsen.
Avsteget visas öppet i UI:t med
båda värdena; måttet är intern `träffchans^k × EV`, aldrig vinstchans. Den
skapar egna ankare även när singelförslaget saknar spik. UI:t visar båda
kvaliteterna, ankare,
överlapp samt kostnad per kupong och totalt. Läget är avstängt som standard,
ändrar inte enkelbyggaren/PH5/modeller och lägger aldrig spel automatiskt.
Evidens och kontrakt: `docs/kompletterande-kuponger-2026-08-15.md`.

**PH5 FORWARD STARTAR PÅ STRYKTIPSET 4966 (2026-08-15, Codex).** Det
historiska 5 000-raderstestet slog byggarslump tydligt men passerade inte den
strikta grinden mot folk-/favoritrad. Ingen ordinarie konfiguration promoveras.
I stället startar ett separat, research-only point-in-time-test: värderader,
byggarslump, favoritrader och maxev fryser exakt 5 000 rader vardera vid
T−3 h och T−20 min (`folkrad` var fjärde arm till 2026-08-18 men delade
91,5 % av sina rader med favoritraden och ersattes därför). Nycklarna är
uteslutna ur championrapport och automatisk promotion, ändrar inga vanliga
system och lämnar aldrig in spel. Historik-UI
märker dem 🧪 och poolhälsan larmar separat om någon frysning saknas. Första
omgång är Stryktipset 4966 med spelstopp 2026-08-15 15:59 CEST och —
sedan 2026-08-18, efter att täthetssvepet visade att det var EUROPATIPSET som
passerade grinden — Europatipset 2600 med spelstopp 2026-08-20 18:59 CEST.
Två separata serier som aldrig delar underlag; ingen bakfyllning.
Förregistrering och uppföljning:
`docs/ph5-forward-2026-08-15.md`.
Driftverifieringen rättade samtidigt poolhälsans Topptipslarm: hälsan ska
jämföra högsta kända omgång via `stored_seed`, inte det avsiktligt lägre
scanankaret från `seed_hint`.
Fullskaligt torrtest mot den riktiga 4966-payloaden gav 16 + 16 frysningar,
0 dubbletter vid retry och exakt 5 000 rader i alla åtta PH5-system;
produktions-DB:n rördes inte. Servern kör commit `587ed51` och hälsan är grön.

**PH5 v3:s täthetssvep är låst och körs 2026-08-14.** Den första planen var
inte giltig: vid 8 192 rader var det binära kontrolluniversumet uttömt,
kohorten kunde ändras efter armens träffar och den saknade en slumpkontroll ur
byggarens verkliga kandidater. Den förregistrerade v3-körningen testar i
stället 4 096 och exakt 5 000 rader för Stryktipset/Europatipset på en fast
kohort med identifierbara vinstnivåer (216 + 477 omgångar). Promotionsgrinden
kräver positiv undre 95 %-KI-gräns mot folk-, favorit- och byggarslump separat
per produkt; Hamming är borttagen ur detta täthetssvep. Fyra sekventiella,
lågprioriterade körningar är startade från commit `8698a5b` mot en fixerad
SQLite-snapshot. Kontrakt, kör-id och sökvägar:
`docs/ph5-tathetssvep-2026-08-14.md`.

**Poolens livestatusprestanda 2026-08-13.** Tre öppna kuponger tog 19,9 s att
rätta live trots att SvS-resultat, Flashscore och Kambi tillsammans bara tog
omkring 1,2 s. Resten var oddsbaserad vinstchans som räknades separat för
varje kupong; två kuponger på Europatipset 2598 hämtade dessutom samma
omgångsdata två gånger. `/api/pool/played` återanvänder nu källdata per unik
produkt × omgång och simuleringens radpoäng använder matematiskt identiska
bitmasker. Idag anropar `?chance=false`: faktisk ställning, avgjorda matcher,
bästa rad, max möjligt och levande rader kommer utan att vänta på den
sekundära vinstchansen, som fortsatt finns i Historiks detaljkort. Uppmätt
snabbväg på kvällens riktiga två omgångar: cirka 1,2 s. Ingen sannolikhet,
rad, oddsgrund eller settlementregel ändrades.

**Spelfamiljer 2026-08-12.** Topptipset Dagens/Stryk/Extra räknas nu som ETT
spel överallt där något mäts eller redovisas: historik (`?family=1`),
championrapporten (`champion_report` grupperar på familj, parering på
`(produkt, omgång)`), Autopools konfigurationstabell, spelade kuponger och
Idag-korten. Underlaget gick från tre rader med 4/2/1 parade omgångar till en
med 7. `svenskaspel.family_of()` är enda källan; produktslug,
settlementidentitet och `config_key` är OFÖRÄNDRADE. Variantetiketterna
(Dagens/Stryk/Extra) är borttagna ur UI:t — omgångsnumret skiljer serierna åt.

**Två sorters "aldrig spelad" 2026-08-12.** (1) INSTÄLLD OMGÅNG: SvS sätter
`cancelled: true` på resultatet men lämnar `drawState` på `Finalized`.
`settle_draw` skriver nu `draw_state='Cancelled'` och ledgern skiljer
`cancelled` från `unresolvable`. 56 av 8 324 omgångar migrerade efter
verifiering mot källan. (2) UPPSKJUTEN MATCH: `statusId 23` betyder
"Uppskjuten", inte en övertidsperiod — den låg i den gissade serien 20–25 och
gjorde en aldrig spelad match till avgjord. Bara observerade koder får ligga i
statusmängder; klartexten är skyddsnätet. Se
`docs/overlamningar/overlamning-2026-08-12-idag-och-familjer.md`.

**Idag-vyn ombyggd 2026-08-12.** Spelstopp en box per rad i spelstoppsordning
med omsättning och prognos; Värdespel/Rörelser bredare och rikare (Pinnacles
devigade odds respektive `3.10 → 2.31 på 24 h`); Forskningsligor dolt tills en
liga är research; Signal-facit kokat till en statusrad; Systemfacit summerat
med ROI dold under `ROI_MIN_N`; Historikfacit visar senast settlade omgång.
Spelläge-etiketten bär avståndet till nästa tröskel (`playRec.js`).
⚓/andra ankaret borttaget ur hela UI:t. Båda AWS-instanserna avvecklade.

## STATUS-SAMMANFATTNING (2026-08-11 — historik)

> **Aktiv backlog och prioritering: `docs/backlog.md`** (uppdaterad 2026-08-09).
> WP-listan längre ned är historik över avslutat arbete.

**Aktuellt kontrakt.** Live-radarn är `chance-gap-shadow-v9` från
2026-08-09T18:00Z med exakt TVÅ
bärande livekällor: Flashscore som ankare och FotMob som sekundär. Sofascore
är urkopplad ur live-radarn eftersom saknad xG kunde rapporteras som 0,00; den
finns kvar för resultatstatistik och frånvaro. Backend skickar den aktiva
källistan till UI/diagnoser — inga egna kopior. Ensidig träningsmatchidentitet
kräver giltig avspark på båda sidor, entydig kandidat och högst 15 minuters
skillnad; den äldre tvåsidiga regeln behåller sitt tvåtimmarsfönster.
Oddset har 18 synliga ligor. Danska Superliga, belgiska Pro League, Primeira
Liga och Bolivias Primera División är fullt följda sharp-ligor med Pinnacle,
Smarkets och livebevakning hos Flashscore/FotMob; SvS/Kambi visas när deras
utbud innehåller ligan (Bolivia är tomt där vid verifieringen). Besta deild
fanns redan; v9 rättar FotMobs aktuella namn `Besta deildin` och lägger
Sofascore UT 188 explicit i radarscopet. De är medvetet utanför
målmodellen och V2.2 tills egen xG-/closehistorik har mätts och kalibrerats.

**Aktuell V2.2-kohort är manifest v8** från 2026-08-12T10:19:18Z
(`docs/model-v2.2-multileague-forward-manifest-v8.json`). V7 frös felaktigt
sharp-basversionen som ledgerns sammansatta signalversion; dess fyra rader
föll därför korrekt stängt och är diagnostisk historik. V8 rättar bara
versionskontraktet och börjar rent. Ett lyckat men
xG-tomt Sofascore-svar kan nu återförsökas och äldre säsongssidor nås;
`MODEL_DATA_VERSION=5`. V6:s 19 rader/8 matcher är orörd historik. PL, Serie A, La Liga
och Bundesliga är fullt följda modelligor efter providerseparerad xG-backfill;
powerranken är `powerrank-v2` och fortsatt AMBER. Modellen är sämre än
Pinnacle i samtliga ligor och påverkar aldrig spelbar edge, urval eller notiser.
Allsvenskan 2026 är 125/125 i xG efter säker bakfyllning. Lagstyrketabellen
visar nu både faktiska `Spelade` och `Med xG`, så täckning inte kan misstolkas
som lagets matchantal.

**V2.2-versionerna bevakas automatiskt 2026-08-12.** `/api/health` jämför
manifestets sharp-signal, sharp-bas, modell och feature mot runtime innan
första capture, larmar på sparade `source_version_changed`-rader och varnar
om minst fem rader samlats utan en enda eligible. Felet syns både i menyns
datastatus och med konkret orsak på Idag-vyn.

**Poolstatus 2026-08-09.** Settlement omprövas per payload och på varje
femminuterstick; Topptipsets scanhint delas av API och insamlingsvarv; b1024
är ute ur åttamatchsfamiljen. Ett rent läsande änd-till-änd-larm kontrollerar
nu färska snapshots per öppen omgång, komplett PH3-frysning efter respektive
horisont, scanhint som halkat efter och passerad settlement-retry. Det visas i
Idag-vyn, `/api/health` och `cli.py kallhalsa`. Frontenden accepterar pottdata
bara när både produkt och omgång matchar och ignorerar sena svar från tidigare
val.
Omprövningstider normaliseras alltid till UTC före ett `Z`-suffix; felet som
tolkade svensk `+02:00`-väggtid som UTC fördröjde Europatipset 2597 exakt två
timmar och är regressionstestat. Omgången och den spelade kupongen är settlade.
Historik visar Autopoolens alla konfigurationsgrupper från start (ingen dold
global topp-20), skiljer automatiskt frysta förslag från faktiskt markerade
spel och visar omgångens datum även före settlement genom fallback till
`draws.reg_close_time`.

**Poolens lagstyrke-shadow 2026-08-10.** Den ordinarie poolbyggaren använder
fortsatt inte lagstyrka. Ett nytt isolerat `pool-strength-blend-v1` fryser i
stället Pinnacles devigade 1X2-prognos och samma tidsviktade xG-styrka som
Oddset/PowerRank använder vid h24/h3/m20. 90/10 Pinnacle/styrka är enda
kandidat; 80/20 och ren modell är diagnostik. Ingen historik rekonstrueras,
inga system ändras och spåret kan inte fälla PH2/PH3-varvet. Status och
bortfall följs i **Historik → Poolmodell** eller
`/api/pool/strength-shadow`. Grind: minst 300 avgjorda matcher per
beslutshorisont, 30 per liga i minst tre ligor, 42 dagar, positiv nedre
90 %-KI-gräns och högst 0,005 loglossförsämring i någon liga. Ett eventpass
leder bara till en separat system-shadow, aldrig direkt till livebyggaren.

**Mobilens första skärm och kupongbredd 2026-08-10.** Idag-vyn använder nu
kompakta, read-only sammandrag för Oddset och prediction-ledgern i stället för
att hämta 2,4 MB fulla prisserier och köra alla bootstrap-KI:n. Spelade
kuponger visas från lokal DB på cirka 0,1 s; extern SvS-livestatus fylls på
efteråt och blockerar inte sidan. Poolspelen renderas ett i taget och appen
startar alltid i Idag, inte i en tung senast sparad vy. Verifierat vid 390 px:
första Oddset-innehåll cirka 0,9 s, första poolkort cirka 1,0 s; samtliga fyra
poolkort cirka 2,3 s men sidan är användbar under tiden. Kupongtabellerna hålls
inom sin gridkolumn och “Lägg i kupongen” scrollar endast vertikalt; dokumentet
förblir 375 px brett före och efter klicket.

**Oddset-progressiv laddning + poolhälsans h3-tolerans 2026-08-10.** Oddset
visar nu en 0,11 MB snabbpayload med 40 matcher på cirka 0,25 s via API:t;
korrekt total- och ligaantal följer separat. Modell/frånvaro berikar hela
listan först efter 1,2 s och råa rörelsepunkter hämtas bara för öppnad match.
Första renderingen begränsas till 40 korrekt sorterade matcher med explicit
“visa alla”, och Idag-anrop avbryts vid vybyte. Tidigare första svar var cirka
2,70 MB och 1,0–1,6 s lokalt, tydligare långsamt över mobilnät.
Poolhälsan använder frysningens verkliga tolerans: h3 får ett helt
30-minutersbasvarv, m20 fortsatt minst 15 minuter. Därmed blinkar inte Idag
falskt rött mellan h3:s 15:e och 30:e minut.

**Slutlig startprestanda 2026-08-10.** Modellfit och powerrank delar en
cachad basfit men varje request får en isolerad kopia före Elo-priorer, så
anropsordning kan inte ändra modellen. Kalla samtidiga pottkort delar exakt
ett jackpotanrop. Idag väntar 650 ms med kärnan och 1200 ms med sekundära kort;
ett direkt Oddset-val hinner rensa båda innan synkront backendarbete startar.
Ordinarie 5175 kör nu byggd bundle, dev/StrictMode ligger på 5181. Uppmätt vid
390 px: första Oddset-lista **2472 → 619 ms**, första Idag-poolkort 953 ms,
40/187 matcher efter berikning, ingen overflow eller konsolfel.

**Drift flyttad till MacBook 2026-08-11.** Produktionsdatabasen, backend,
frontend, Oddset-snapshot, pool/settlement och liveradar kör nu på
`192.168.50.100`. Huvuddatorns motsvarande tjänster är stoppade och dess
orörda databas är rollback. MacBooken har verifierad SQLite-onlinebackup,
691 gröna backendtester och tolv gröna frontendtester efter Codex-granskningen
2026-08-12, alla åtta källfamiljer
gröna och bevisat nya pool-, live- och källhälsorader efter skiftet.
`caffeinate -s` håller den vaken på nätström. Huvuddatorns Serverkontroll
startas vid behov från skrivbordet och kontrollerar fjärrapp, datastatus och
launchd-jobb; servern har en separat kontinuerlig lokal version. Menyn har
projektgrupper, kontrastrik status, hover-förklaringar och visar även sin egen
serverprocess i huvudöversikten. Full
drift-/rollbackbeskrivning: `docs/macbook-server-2026-08-11.md`.

**Chartervakt flyttad till samma MacBook 2026-08-11.** Ving/TUI-tjänsten kör
nu som `com.saman.chartervakt` på port 3100; alla 176 tester var gröna före
skiftet och 8 bevakningar/hela prishistoriken verifierades efter kopieringen.
Den gamla processen är stoppad men databasen är kvar för rollback.
Serverkontrollen kräver nu även att Chartervakts process och webbsida är friska och
har en egen genväg dit. Samma monitor är installerad lokalt i MacBookens
interaktiva Aqua-session, där den läser tjänsterna utan SSH. Detaljer:
`docs/macbook-server-2026-08-11.md`.

**Bonusvakt flyttad till samma MacBook 2026-08-11.** Den inloggningsfria
SAS-pollern och ntfy kör nu som `com.saman.bonusvakt` på port 3000 efter 102
gröna tester och ett skarpt SAS-källprov från MacBooken. Fyra bevakningar och
hela databasen verifierades. Partnerfavoriten är inte schemalagd och den
gamla Keychain-bundna Chrome-sessionen kopierades inte; partnerinloggning kan
återställas senare utan att kärnan påverkas. Serverkontrollen visar
även Bonusvakt. Extern telefonåtkomst väntar på Tailscale; LAN-adressen är
under tiden `http://192.168.50.100:3000`. Detaljer:
`docs/macbook-server-2026-08-11.md`.

**Spelade kupongers live-retry 2026-08-11.** Topptipset 4260 var inte
osettlad på grund av serverflytten: sista matchen startar 21:00 och den
payloadstyrda settlementtiden 23:10 är korrekt. Däremot kunde ett enstaka
misslyckat livestatusanrop ligga kvar i UI:t för alltid. Öppna kuponger
uppdateras nu varje minut, feltexten lovar samma retry och backend loggar den
tidigare bortkastade orsaken. 52 pool-/settlementtester, fem frontendtester,
produktionsbygge och skarpt API är gröna på den distribuerade versionen.

**Aktuell överlämning:** `docs/overlamningar/overlamning-2026-08-12-idag-och-familjer.md`,
därefter `docs/macbook-server-2026-08-11.md` och
`docs/overlamningar/overlamning-2026-08-10-prestanda.md` och
`docs/overlamningar/overlamning-2026-08-09.md`. Alla statusblock
nedan är daterad historik och får inte läsas som nuvarande kontrakt.

## Historisk status 2026-08-01 (ersatt, behålls som evidens)

**CODEX-HÄRDNING: REN LIVEKOHORT v4 (2026-08-01).** Flashscore, FotMob och
Sofascore samlar var sin råserie, presence och source-health. Ett livekort får
bara länkas mellan providers vid unik liga/lag/avsparksträff; starttid är
obligatorisk, ungdoms-/prefixkrockar och tvetydighet faller stängt. En färsk
olänkad serie står på egna ben. Alla kandidater måste vara högst 12 minuter
gamla. Källvalet rankar **strukturell fälttäckning** — komplett xG-par,
komplett proxygren, partiellt, inget — och aldrig signalvärdet; först vid lika
vinner Flashscore, sedan FotMob, sedan Sofascore. Chansmåtten kommer alltid ur
en enda provider. Endast saknad minut/ställning får lånas fältvis från en
verifierad Sofascore-länk och API/UI redovisar exakt
`minute_source`/`home_score_source`/`away_score_source` plus
`stats_source`. `last_run` är gemensam vattenstämpel först när alla tre
källor kontrollerats; annars visar UI det uttryckligen.
Malformed 200-svar (`{}`/`leagues:null` hos FotMob eller Flashscore utan
globalt `SA÷`-huvud) får inte tömma presence. Partiella detaljfel är aldrig
gröna; de visas amber i UI medan fulla fel/saknade/gamla kontroller är röda.

Den korta v3-perioden **2026-08-01 08:00–21:00Z är en ogiltig historisk
pilot**: den hade inte dagens sammanhängande färskhets-, identitets-,
presence- och koherenskontrakt och får aldrig användas som stöd. Ren kohort är
`chance-gap-shadow-v4` från exakt **2026-08-01T21:00:00Z**. v2, v3 och v4
settlas efter capturetid och redovisas var för sig. Flashscore och FotMob har
nya råformat `flashscore-live-v2` respektive `fotmob-live-v2`: resultat och
stats måste vara koherenta inom 20/15 sekunder, annars omhämtas hela listan
eller capturen hoppas över. Lyckad tom providerlista avslutar presence;
transport-/parsefel gör det aldrig. Provider-id är ogenomskinlig TEXT hela
vägen, inklusive momentsettlementets `event_id`; säker migration + backup:
`scripts/migrera_radar_event_id_text.py`. Metod och driftbevis:
`docs/live-radar-2026-07-25.md` och den aktuella överlämningen.

**MODELLDATA v4 + V2.2-MANIFEST v4 (2026-08-01).** Resultatidentiteten i
`oddset_results.source` är nu skild från statistikproveniensen; `+fs` används
inte längre. En komplett football-data-rad vinner atomiskt som normaltidsfacit
(källa, råa namn och båda målen). Flashscore och Sofascore skriver parallella
rader i `oddset_result_stats`. Läsningen väljer ett helt xG-par och ett helt
hörnpar separat med explicit provider/event-id/observationstid — aldrig
fältvis providerblandning. Frånvarocaptures har provider i primärnyckeln,
status `observed`/`unavailable` och namespacade spelar-id:n; lyckat tomt svar
är observation, transportfel är inte `unavailable`. Resultatskelettet hämtas
före providerstatistiken och Flashscore-matchning kräver unik exakt
providerstart + slutresultat. `MODEL_DATA_VERSION=4`. Manifest v3 från 21:00Z
hann få 0 captures innan slutgranskningen upptäckte att matarligornas alias i
`FIT_POOLS` inte ingick i featurefingeravtrycket. Det lämnades oförändrat som
historik. V2.2 börjar därför rent 2026-08-01T21:20Z under
`docs/model-v2.2-multileague-forward-manifest-v4.json`, där både huvud- och
matarligor fingeravtrycks. Äldre manifest/shadowversioner blandas aldrig in.

**FACITETSIDENTITET HÄRDAD (2026-08-01).** Momentsettlement läser alla gamla
captureformat men grupperar per provider × event-id × capture-version och
stämplar radarversion från observationstiden. Signalledgern behåller exakt
lånad minut/ställning som signalen faktiskt räknades på. Close-drift v1/v2
väljer en exakt `signal_version` (default aktuell sharp-version); både
minnesnycklar och linjeflyttsjoin innehåller versionen, så historiska och
aktuella modeller kan inte korsblandas.

**SIGNALJOURNALEN GRANSKAD OCH HÄRDAD (2026-08-01, Fable 5).**
Multi-agent-granskning av 38a45ff gav 17 verifierade fynd — alla åtgärdade
samma dag, innan serien hunnit växa (1 rad fanns, intakt). Kritiskt: Kambis
betOffer-nivå-`suspended` spärras nu (utfallen kan stå OPEN under den —
livereproducerat; suspenderat pris kunde bokföras som spelbart och förorena
blindgatens ROI). Allvarligt: `match_key` är nu LÅST per fysisk match
(`_locked_key` — sen kanonisk länkning/källflip kunde dubblera blindkohorten)
och officiellt FT-resultat bevisar numera BÅDA utfallen för fler-mål-före-FT
(bara sanna ettor censurerades → nedåtbias). Dessutom: `suspended` som eget
statusvärde (kräver OBSERVERAD stängning, ≠ `not_offered`), per-rad-
tidsstämplar, klockproveniens `clock_source`/`clock_observed_at` — journalen
speglar exakt signalens per-fält-beräkningsbas (migration + backup + DB-
logg), capture-fel syns i launchd-loggen, `ag=NULL`-krasch vaktad, svensk
facit-enum i Labb, migration validerar FÖRE mutation inkl. UNIQUE-vakten.
Fixarna verifierades adversariellt av tre oberoende skeptiker som fällde och
skärpte tre av dem (lås-spärrar mot U23-falskmerge/dubbelmöten/spegling,
per-fält-klocka, migrationsatomicitet). 390 tester gröna (27 nya), API + UI
verifierade. Full rapport: `docs/granskning-codex-38a45ff-2026-08-01.md`.

**LIVE-RADARNS SIGNALJOURNAL OCH BLINDFACIT BYGGT (2026-07-31, Codex).**
Råcapture-/kontrollgruppsfacitet fanns redan; nu sparas dessutom exakt den
första synliga Följer- respektive Stark-signalen per match × typ, med minut,
ställning, provider/version, xG-/skottmått, samtidigt observerad öppen
SvS/Kambi-huvudlina för live Ö/U samt separat oddsobservationstid. Suspenderat
eller saknat pris loggas som saknat, aldrig som spelbart, och livepriser kan
inte förorena prematchtabellen. Efter matchen sparas normaltidsresultat, mål
efter signalen, mål inom nästa 15 matchminuter, fler mål före full tid och
korrekt Asian-Över-resultat inklusive kvartslinjer. Labb visar alla trösklar,
nivåfacit och detaljerad journal. Blindkohorten är fryst till första aktiva
signalen per match och får först ge stöd vid ≥200 oddssatta+avgjorda matcher,
≥60 dagar och undre KI90 > 0. Allt är shadow; inga tips/notiser/system ändras.
Additiv migration + backup + DB-logg klara; inga historiska liveodds
bakfyllda. 363 backendtester och frontend-build gröna. Metod:
`docs/live-radar-2026-07-25.md`.

**ODDSET-UI REFRESH KLAR (2026-07-30, Claude E1 + Codex E2–E7).**
Oddset är nu fyra persisterade sub-tabbar: Matcher, Live, Värdespel och
Rörelser, med en alltid synlig räknarrad. Desktop visar sorterbara
jämförelsetabeller; vid ≤760 px används samma sortering över mobilkort.
Huvudtabellen och marknadsradarn är också sorterbara. Prognosledger,
modell-mot-close, gruppgrindar och hela signalloggen har flyttats till Labb;
loggen laddas 200 rader i taget. Vald flik och sortering överlever omladdning.
Matcher-fliken har dessutom ett persisterat val för att dölja redan startade
matcher; Live och signalflikarna påverkas inte.
Verifierat i browser på 1280/390 px, frontend-build grön och 351 backendtester
gröna. Arbetsplan och verifiering: `docs/ui-oddset-tabbar-2026-07-29.md`.

**MODELLPLANEN P1–P6 KÖRD (2026-07-28 kväll, Fable 5, Samans "kör
samtliga i ordning"; detaljer + avvikelser i backlog.md:s MODELLPLAN).**
Kärnpunkter för nästa session: (1) **κ nu i ALLA tre värderingsvägar**
(builder + evalRows + pool_mc `kappa_by_tier`) — PH4 äger mätningen, dess
gate (≥40 OOT-omgångar efter 24/7) styr nästa steg. (2) **Utfalls-facit**:
`oddset_value_log.outcome` settlas via `resolve_outcomes` (1X2,
modellspårets join); `RESULT_ONLY_UT` ger cuper/bestadeild/friendlies
resultat via Sofascore (normaltid, inga statistik-anrop, SOFA_UT ORÖRD).
Skarpt: 370 resultat, 176 settlade, resultat-ROI −1,6 % (träff 34 %) mot
close-EV +2,5 % — close-EV äger grindarna, 🎯-raden är display.
(3) **Omsättningsprognosen** veckodagsviktad ur lokala settlementlagret
(`projection_basis` i /api/payouts; Europatipset to 7,36 M mot blandade
4,33 M; 0 nätverk). (4) `TEAM_ALIASES` i norm_team (IBV); SPEGELPAR i
odds-flödet upptäckta = egen designpunkt (teckenspegling krävs — bygg
inte utan förregistrering). (5) PH5:s Hamming-fråga förregistrerad
(`docs/ph5-hamming-forregistrering-2026-07-28.md`), arm i scriptet,
fullkörning 256/512 KLAR 29/7: grinden passeras INTE (endast Stryk-256
signifikant, gränsfall; slump ej klart sämst) — ingen byggaråtgärd,
dom i förregistreringsdokumentet. (6) UI: 🎯 resultat-ROI + 🌡 kalibrering i Signal-loggen,
prognosgrund-tooltip; 🧬 MODELLHÄLSA-kort i Labb (utfalls-facit,
prognosfel per produkt/metod, PH4-OOT-räknare) via /api/pool/
turnover-prognos. Prognos-METODVALET är datadrivet per produkt —
backtesten fångade att veckodag förlorar stort för dagliga produkter
(topptipset 173 % mot 43 %); blandad median väljs då automatiskt. 351 tester gröna. OBS: test_book_cdn_age är
nätverksflaky (Smarkets-anrop i collect — fix-chip skapad).

**HISTORISK MILSTOLPE FÖRE v4: EUROPACUPERNA INLAGDA (LIGA 8–10) + FOTMOB
INKOPPLAD LIVE (2026-07-28, Fable 5, Samans beställningar).** (1) FotMob var
då radarns första livekälla med Sofascore som reserv. Detta källval är
**ersatt** av v4:s tre separata serier och strukturella täckningsrankning;
avsnittet beskriver bara vad som levererades den dagen. FotMob täcker nu
även Oddset-spärrade friendlies via DELADE `live_radar.known_friendly`
(spegling 1↔2 — odds- och statskällor är oense om hemmalag på turnématcher,
Chelsea–WSW-fallet — plus `_same_team` i stället för exakt likhet: FotMob
kortar namnen). (2) **CL/EL/Conference INKL. kval**: cuperna är TVÅ
Pinnacle-ligor (2627/205451, 2630/2632, 214101/271382) och TVÅ Kambi-vägar
per nyckel — `pin_ids`/`kambi_paths` i oddset.py, batcharna stämplas med
sin EGEN observationstid (🕐 p.3). Smarkets: kvalslugs + Conference-huvudslug
OBSERVERADE, CL/EL-huvudslug mönsterhärledda tills ligafasen (september).
Sofascore lägger kvalet under huvudturneringens UT (verifierat) — 7/679/17015
direkt i radarns TARGET_UT, medvetet INTE i SOFA_UT (wp9c-fingeravtrycket,
samma som Besta deild). FotMobs SEPARATA kvalligor (10611/10613/10615)
mappade till samma nycklar. Sharp-ankrad väg utan modell; actionable.
(3) `_NOISE` utökad med föreningsformer (nk/gnk/hnk/kf/ks/pfc) — löste
dubbelkort i radarn (Sofascore "GNK Dinamo Zagreb" ↔ FotMob "Dinamo
Zagreb"). Liveverifierat 28/7 kväll under pågående CL-/ECL-kval: insamling
10+9+45 Pinnacle / 10+9+42 Kambi / Smarkets matchad, ~1024 oddsrader, 0 fel;
radarn visade kvalmatcher live med FotMob-xG; kommande cupmatcher får
SvS-odds + sharp + värde. Startade matcher får korrekt INGA odds
(live-odds-regeln). 342 tester gröna. Radartaken HÖJDA samma kväll
(Samans beslut): Sofascore 30→60, FotMob 20→60 — kvaltorsdagen 30/7 spelar
53 cupmatcher samtidigt och kvalen HAR chansdata (15/23 uppmätt), så gamla
"det som klipps döljs ändå"-argumentet höll inte längre. Sortering +
skipped-loggning kvar som skydd; isolationstestets gräns flyttad till 60.

**BESTA DEILD INLAGD SOM SJUNDE LIGA (2026-07-27 kväll, Fable 5, Samans
beställning).** Recon 30 min: Pinnacle 2102 ("Iceland - Premier League",
22 matchups), Kambi kör GAMLA vägen `football/iceland/urvalsdeild`
(besta_deildin = 404), Ninja/Altenar saknar ligan, Sofascore ut 188
VERIFIERAD fotboll men medvetet INTE i SOFA_UT (hade fraktuerat V2.2-
manifestet via wp9c-fingeravtrycket — kopplas vid nästa naturliga
omfrysning ⇒ ingen xG/frånvaro/WP9c för Island än). Smarkets visade sig
köra TVÅ aktiva slugs för ligan — LEAGUE_SLUGS är nu flervärdig (tupel).
Ingen modell (ingen football-data); ren sharp-ankrad väg och NY utforskande
facitgrupp (BH-FDR) — primärgrupperna orörda. Liveverifierad insamling:
2 Pinnacle- + 2 Kambi-matcher, Smarkets matchad, 31 oddsrader, 0 fel; ligan
syns i UI med Rek-kolumn. Känd skönhetsfläck: Kambis "ÍB Vestmennaeyjar"
mot Pinnacles "IBV" mergar inte (fuzzy vågar rätteligen inte efter
identitetssaneringen) — en dubblettrad för matchen 1/8; alias-mekanism för
förkortningar är en backlog-småpunkt, INTE en tröskelsänkning.
331 tester gröna.

**BACKLOGGEN KÖRD (2026-07-27, Fable 5 + två agenter, Samans order "kör
backloggen förutom ntfy").** (1) **Matchbook byggd i skugga**: öppen publik
väg bekräftad utan konton (källgränsen), 1X2-pris + likviditet i samma
observationstid, insamling enbart i 3h-snabbfönstret mot befintliga
identiteter (kollision ⇒ hoppa), ny tabell `oddset_matchbook_liquidity`
(migration + backup), sex ligor mappade. Aldrig i BOOKS/ankare — ny
`SHADOW_SOURCES`-spärr i attach_value + payload-strip. Liveprov: Häcken–AIK
1,90/4,30/4,00 (41/30/9 EUR — tunn likviditet dagar före avspark bekräftar
snabbfönster-designen). ≥ 28 dagars ren skugga före all användning.
(2) **Rek per match** (Samans beställning): "Rek"-kolumn i Oddset-vyn för
följda ligor (ej träningsmatcher/research — de visar inget), bästa
värdeselektion med nivå/OMTVISTAD eller nedtonad "avstå"; delade
`oddsetBestValue`/`oddsetValueTier` gör att 💰-korten, Idag-panelen och Rek
läser exakt samma urval. (3) **Rek-historik i matchdetaljen**: 📒-sektion ur
nya `/api/oddset/match-flags` med close-EV-pills och ⚓-markering — första
exemplet bekräftade OMTVISTAD-vakten skarpt (Karlsruher: close-EV −0,8 %
precis som Smarkets varnade). (4) **Bomben-spelläge**: rullpott-styrd pill.
(5) **STATUS-loggen komprimerad** (249 rader 07-13→24 till GAMMAL STATUS).
331 tester gröna, build grönt, browser-verifierat. NTFY fortsatt av på
Samans besked.

**CLOSE-DRIFT v2 — Ö/U-LINJEFLYTTAR REVERSERAR (2026-07-26 sen kväll,
Fable 5, godkänd insats).** Förregistrerad i
`docs/close-drift-facit-v2-2026-07-26.md` FÖRE körning. Tvåsidigt test av
linjeflytt h24→h3 på befintlig data (v1 exkluderade dessa — utfallen aldrig
granskade): **Ö/U-fortsättningsandel 23,6 % [15,3..31,9]** (72 vidareflyttade,
139 stilla) — tidiga totallineflyttar dras TILLBAKA; AH neutral 46,8 %.
Konsistent med v1:s prisreversering: Pinnacles tidiga Ö/U-rörelser
överreagerar. Reverseringshypotesen (a) samlar forward-kohort från
2026-07-26T21Z (veckokadens, ≥100 aktiva före tolkning); frånvaro (c)
utforskande utan signal. Före tips: forward-replikering, pris-EV-storlek och
vanliga trappan. Ingen runtime-ändring.

**ETT GRÄNSSNITT + BESLUTSSTÖD (2026-07-26 natt, Fable 5, Samans order).**
Klassiska v2-vyn är RIVEN (−412 rader; App.jsx är nu komponentbiblioteket,
AppV3 enda skalet — build/browser/311 tester gröna). Nya beslutsstöd, allt
ur befintliga tal: spelläge-pillret (jackpot—spela / tunt—spela smått /
avstå ur prognostiserat spelvärde + PH5-domen) i Poolspel-rubriken OCH på
Idag per spelform; 🎟 Dina kuponger-kort på Idag med livestatus
(avgjorda/bäst/vid liv); personligt kupongfacit (PlayedPanel) överst i
Historik. Direkt utfall: nästa Europatipset (omg 2594) flaggar GRÖNT —
spelvärde 110 % med 2 Mkr rullpott — medan dagens Topptipset säger avstå
(70 %). NTFY förblir avstängt på Samans besked. Rek-historik i
matchdetaljen kvar som småpunkt (kräver flags i detail-payloaden).

**PH5 256/512 KLAR — 13-MATCHSDOMEN: TÄTHETSBEROENDE MEN ALDRIG EN FÖRDEL
(2026-07-26 kväll, Fable 5, godkänd insats).** Förregistrerad uppföljning
körd (`docs/ph5-radvalsablation-256-512-2026-07-26.md`): underskottet mot
slump krymper monotont med budgeten (Stryk −8,2 → −5,0 → −2,3 pp; Europa
neutral) — gleshetshypotesen stämmer — men ingen spelbar budget (≤512 rader
= 0,03 % av utfallsrymden) vänder det till en fördel, och toppnivåträffarna
hamnar systematiskt hos favorit-/folkraden (2 mot 7/7 vid 512). Kontrast:
8-matchsprodukterna +7,7..+15,5 pp med KI > 0 vid 100 rader. Konsekvens
enligt förregistreringen: ärlig text i byggaren för Stryktipset/Europatipset
(ingen logikändring, levereras i v3-konsolideringen); gles-täckningsmetod är
en egen framtida förregistrering.

**LIVE-TÄCKNING + ODDSIDENTITET HÄRDADE (2026-07-26 em, Codex).**
Superettan-matchen GIF Sundsvall–Falkenberg doldes trots FotMob-skott eftersom
fallbacken krävde xG; nu väljs en hel providerserie enligt xG > skott/chansdata
> saknad statistik. Verifierat live vid 85': FotMob 10–7 skott, 5–3 på mål,
matchen synlig utan xG. En färsk FotMob-serie visas dessutom som ett eget
namespacat kort om Sofascore helt saknar matchen; stats får inte vara beroende
av att två providers först råkar länka. FotMobs xG vinner också i halvtid när
dess egen minut tillfälligt är tom; en länkad matchklocka får komplettera
metadata men aldrig blanda providers chansmått. Karlsruhe–Inter-kortets
+187–206 % var en bevisad
eventkrock med Novara–Internazionale U23: per-lagströskel, write-once/globalt
unika provider-id:n, per-varv-claims och `data_conflict`-karantän skyddar nu
alla signal-/modell-/facitvägar. DB-backup + skript körda; 34 bevisat
kolliderade matcher fick 30 value-loggar, 598 prediction-loggar/84 captures,
frånvarocaptures och 80 falska lokala notiser borttagna. Karlsruhe reparerad,
Novara egen rad, hela gamla Pinnacle-serien borttagen, DB-integritet ok.
`DATA_VERSION 2→3`; detaljer:
`docs/oddset-identitetsaudit-2026-07-26.md` och `docs/db-atgarder.md`.
Efter första nya korrekta Pinnacle-varvet separerades priserna bevisligen
(Karlsruhe 3,74/5,69/1,49; Novara 1,80/3,33/3,70). Karlsruhe har nu en riktig
Pinnacle-edge +25,6 %, men Smarkets säger −6,9 %; UI:t märker därför kortet
`OMTVISTAD EDGE`/⚓ utan att tyst promovera tvåankargaten.
Versionsutfall efter saneringen: aktiv sharp `s-95e14fca`, aktiv modell
`m-c4ee7c5d`; båda börjar samla i nästa capturefönster. Historiska rader finns
kvar under sina äldre versioner men räknas aldrig ihop med post-fix-facitet.
Tvåankarbeslutspaketet är nu ärligt nedjusterat till 13 mätta/9 stängda
(3/9 överlever båda ankare, ~7 dygn till volymkravet vid nuvarande takt).

**CLOSE-DRIFT-FACIT v1 KÖRT — MOMENTUM FALSIFIERAD, TIDIGA SKIFT REVERSERAR
(2026-07-26 kväll, Fable 5, godkänd insats).** Förregistrerat i
`docs/close-drift-facit-2026-07-26.md` FÖRE körning; 3 303 aktiva selektioner
ur prediction-ledgern. Ingen cell passerar gaten till en 🔮-driftradar.
Huvudfynd: h24→h3-momentum träffar UNDER 50 % med hela KI:t under för AH
(39,8 % [32,2..47,5]) och Ö/U (36,5 % [28,8..44,2]) — sharpens tidiga skift
tenderar att reversera mot close. Att vända hypotesen i efterhand är
forking-paths; en reverseringshypotes kräver EGEN förregistrering på ny
kohort. Driftmagnituderna på samma lina är små (±0,1–0,2 pp); för
parmarknaderna är LINJEBYTENA driften (~500 exkluderade selektioner) — v2
bör studera ⇄ ur alt-linjelagret. Frånvaro-cellen samlar (28 selektioner).
Ingen runtime-ändring.

**RADAR-SETTLEMENT LEVERERAD (2026-07-26 em, Codex-agent under Fable 5-granskning,
godkänd insats).** Alla capture-ögonblick settlas nu mot de två förregistrerade
utfallen (mål inom 15 min / fler mål före FT) med kontrollgrupp = icke-signal-
ögonblick och villkorad basrate liga × minutband × ställning; DELAD
signalfunktion `live_radar.radar_signal` (chance-gap-shadow-v2) — ingen andra
implementation. `cli.py radar-settle`/`radar-facit`, settling i `_live_pass`
(try/except, DB-only), append-once — settlade rader skrivs aldrig om.
302 tester gröna (10 nya). En incident redovisad + åtgärdad i
`docs/db-atgarder.md`: testsviten hann skriva 2 335 deterministiska
settlementrader i prod-DB före backup (raderna identiska med riktig körning,
lämnas; anropet flyttat så det inte kan upprepas; backup tagen i efterhand).
Första facitläsning (shadow, INGEN slutsats): xg-signalens 15-minutersutfall
32,7 % mot basrate 48,2 % — pekar hittills åt fel håll, i linje med
220-matchersprovet; utfall B degenererat tills slutstatus-captures finns.

**REKOMMENDATIONSPASSET (2026-07-26 em, Fable 5, godkänt av Saman).**
(1) **PH3-gaten förregistrerad** (`docs/ph3-gate-2026-07-26.md`): n ≥ 40
settlade timely omgångar, ≥ 60 dagars spann, winsoriserad KI > 0,
veckokadens; armarna frysta, rollover-fallet manuellt första gången.
(2) **Beslutspaketet för konsensus-gaten** (`backend/scripts/
tva_ankare_beslut.py`): kör förregistrerade tvåankarregeln + devigkonsensus +
coverage-kostnad i en läsning. Läge: SAMLAR — 8/50 mätta+stängda i
primärgruppen, ~8 dygn till beslutsvolym; tidig varning: ankarkravet hade
bara behållit 25 % av kohortens flaggor. (3) **startOdds-semantiken
VERIFIERAD OCH UPPLÅST** (`docs/startodds-semantik-2026-07-26.md`):
öppningsodds med tidiga engångsrevisioner (23 % av selektioner, median 4 %
in i observationsfönstret), inte stängning, trackar inte aktuellt odds;
result-API:ts version kanonisk. Användbar som omgångs-kovariat i
final_only-analyser över 8 278 omgångar — aldrig som PIT-observation (ingen
tidsstämpel). PH0-spärren hävd. (4) Radar-settlement byggs (separat post
när klar). (5) **Nytt föreslaget spår efter Samans closing-fråga:
close-drift-facit v1** — se backlogens 3b: förutspå sharpens drift till
close med befintliga signaler (steam-momentum, XI/frånvaro, vila,
ankar-lead-lag, ⇄, RLM) mätt offline i prediction-ledgern; 🔮-driftradar i
UI som shadow om prediktorerna håller.

**DEVIG-ABLATIONEN KLAR — FACITET ÄR INTE EN DEVIG-ARTEFAKT, MEN 24
POWER-FLAGGOR BÄR INGET VÄRDE (2026-07-26, Fable 5, godkänd insats).**
Förregistrerat i `docs/devig-ablation-2026-07-26.md` FÖRE körning; 172 stängda
sharp-1X2-flaggor/89 matcher, Pinnacle-trion rekonstruerad ur oddsserien
(sanity: median |Δ| mot lagrad first_fair 0,002 pp). Under proportionell
devigning överlever bara 125/172 (73 %), Shin 148/172. Huvudmåttet
(power-estimand för båda grupperna): **konsensusflaggor (alla tre metoder)
+4,40 % close-EV [+2,54..+6,14] mot bara-power-flaggornas −0,49 %
[−3,50..+2,45]**. Devig-tvetydighet är alltså en äkta filtersignal — samma
mönster som två ankare-mätningens första flagga. Ingen runtime-ändring:
eventuellt konsensusfilter tas som del av SAMMA signal_version-bump som två
ankare-gaten om den promoteras (en bump, inte två).

**PH3-SETTLEMENTAUDIT KLAR — MASKINERIET HÅLLER, SIFFRORNA FÅR INTE TOLKAS
(2026-07-26, Fable 5, godkänd insats).** 30 settlade system (24 topptipset/
6 topptipsetstryk, 5 omgångar) auditerade i `docs/ph3-settlementaudit-
2026-07-26.md`: correct_dist re-zippad mot settlement-kanonen och
utspädningen omräknad oberoende — **30/30 identiska**, alla timely, alla
payout_complete. ⚠ Rollover-vägen (0 vinnare på träffad nivå ⇒ okänd ROI) är
ännu oprövad av skarp data — verifiera manuellt första gången. ROI:erna
(−100 % på 50-kronorsarmarna, −68,5 % på ev256 över 4–5 omgångar) är brus vid
n=5 och citeras inte; ingen PH3-gate är förregistrerad än — skriv den innan
någon vill läsa ledgern som bevis.

**FIXPASSET F1–F5 GENOMFÖRT + DRIFTBUGG F5c HITTAD I TID (2026-07-26, Fable 5,
godkänt av Saman).** Alla granskningsfynd åtgärdade; 292 tester gröna (14 nya
regressionsfall), backend omstartad. F1: saknad Ö/U i Altenars lyckade
listsvar markerar nu priset unavailable (spökpriset borta). F2: SvS-deep
sparas med per-anropstid − Age. F3: Kambi-/Altenar-klienterna läser HTTP Age
defensivt (uppmätt: Kambi skickar inget Age-huvud, Altenar `max-age=3`) och
alla bokstämplar Age-justeras — "kvar"-bevisets cachefönster är nu ≤3 s.
F4: spelade kuponger settlar mot settlement-kanonen (`played-v2`: officiellt
outcome per eventNumber, events_order-join, hård breddvakt, struken match =
fastställt tecken; livevyn räknar struken/okänd som oavgjord). F5:
avsparkstider PIT-serialiseras i nya `oddset_sofa_team_event_start`
(migration + backup, 6 728 seedade rader), forward-självguard 6 h, och
wp9c-POLICY schema 3→4 fingeravtrycker statusomfång + forwardvikter — det
bumpar f22 och V2.2-manifestets egen change_policy gav då nytt manifest
`docs/model-v2.2-multileague-forward-manifest-v2.json`
(`v2.2-wp9c-multileague-v2`, start 2026-07-26T11:00Z; v1-raderna 07-23→26
kvar som historik under gammal shadow-version — de var redan fracturerade av
den tysta payloadändringen). **F5c, allvarligast, hittad under fixarbetet:**
capture-valideringen krävde `finished` medan insamlaren sedan 2026-07-25
skickar även scheduled/inprogress — varje lagcapture med kommande fixtur hade
kraschat tyst från ~16:26 i dag när 20h-TTL:n släppte, och rotationsriskdatat
hade ALDRIG flödat (0 scheduled-event sparade). Fångad innan driftsmällen;
efter fix gav force-refresh Allsvenskan 16/16 captures, 757 event varav 150
scheduled, 0 fel. Detaljer + backup: `docs/db-atgarder.md` (2026-07-26).

**GRANSKNING AV KVÄLLS-/NATTPASSET + NY BACKLOG (2026-07-26, Fable 5).**
Codex Altenar-/modell-mot-close-pass granskat: metodiken HÖLL — ANKARE ≠ BOK
intakt, ingen signalversions-drift (hörnversionen korrekt isolerad via
`fair_source`), modell-mot-close-implementationen matchar förregistreringen
punkt för punkt, Altenar-deep följer observationstidsregeln per event.
Fem bekräftade fel lades i backloggen (F1–F5, fil:rad där): (F1) bok-ÖU utan
else-gren markerar aldrig plockat ÖU-pris unavailable — draget pris kan
flaggas i upp till 45 min; (F2, förelåg före passet) SvS-deep sparas med
varvstart i stället för anropstid; (F3) "kvar"-etiketten läser inga
Age-huvuden på bokssidan — CDN-cachat svar kan "återbekräfta" (villkoret i
`oddset_value` är rätt, etiketten display-only); (F4) spelade kuponger settlar
mot draw-payloadens Current-score positionsvis (events_order oanvänd, tyst
trunkering, struken match = rätt för alla rader) i stället för
settlement-kanon — 0 kuponger bokförda, inget skadat, fixa före första
användning; (F5) rotationsrisk-upserten skriver över `start_at` (as-of-läsaren
tappar PIT vid ombokning) och v22-POLICY bumpades inte trots ändrad
wp9c-payload (whitelist skyddar modellfeatures — inget spelbart ändrat).
Kvällens tre commits (spelade kuponger, rotationsrisk, radar-förtätning)
saknade STATUS-poster — radar-förtätningen verifierad ren (ingen extra
Pinnacle-trafik, budgetmatten håller). Verifierat i övrigt: 278 tester gröna,
frontendbygge grönt, frysta manifest orörda, launchd + API friska, PH3 har nu
30/42 settlade system (auditens blockerare släppt). Dokumentstädning:
`docs/backlog.md` är enda aktiva backloggen (UTKAST tills Saman godkänt),
`forbattringar.md` arkiv. Den dåvarande källdomen (FotMob i drift,
Flashscore avförd) **ersattes 2026-08-01** när den publika pipe-feeden
verifierades och infördes; kallplanens tvåankarkrav pekar på den förregistrerade
regeln i `tva-ankare-2026-07-25.md`.

**ALTENAR SYNLIG + SPELBAR VÄRDEKÄLLA (2026-07-26, Codex).** `+ Fler odds`
visar nu Ninja/Altenar som `N` även för Ö/U och totalhörnor, inte bara 1X2.
Ninja döljs inte längre när 1X2 råkar vara identiskt med SvS eftersom Altenar
är en oberoende prismotor. Värdemotorn valde redan bästa färska bokpris mot
devigad Pinnacle; regressionstester låser nu att färska Ninja-hörn/ÖU kan
vinna bokvalet och att gamla priser exkluderas. En ny `kvar`-etikett är
striktare än vanlig färskhet: bokens oförändrade pris måste ha återbekräftats
**efter** Pinnacles senaste prisändring. Därmed betyder “Ninja bekräftat kvar”
ett observerat lagg, aldrig en gammal cache. Ö/U/hörnor kräver fortfarande
exakt samma lina (huvud- eller färsk Pinnacle-altlina). Ingen signalversion
ändrad: urval och edge-formel är oförändrade; detta synliggör källa och
observationsbevis.

**ALTENAR-HÖRNOR HITTAD OCH INKOPPLAD (2026-07-25, Codex).** Claude hade
korrekt konstaterat att `GetEvents` saknar hörnor, men eventdetaljen var inte
kartlagd. Den publika vägen `Widget/GetEventDetails?eventId=…` innehåller
marknadsgrupp `Hörnor` och `typeId=166` för totalt antal hörnor, med `isMB`
som markering av huvudlinan. Verifierat live på Brommapojkarna–Hammarby:
alternativa linor 7,5–11,5 och huvudlina 9,5 till 1,70/2,05. Ninja/Altenar
hämtar nu huvudlinan inom samma 7-dygns-/3-timmarsfönster som Kambi-deep;
varje event får egen observationstid, avstängda eller ofullständiga par
ignoreras och ett eventfel fäller inte ligan. Alternativlinorna sparas ännu
inte: nuvarande book-lager representerar ett par per marknad, och tecken från
olika linor får aldrig blandas. 278 backendtester gröna. Ingen signal-, modell-
eller dataversion ändrad — detta är en ny oberoende mjuk prisobservation, inte
en algoritmändring.

**NÄSTA MODELLORDNING KORRIGERAD AV SAMAN (2026-07-25).** Efter de nya
prispunkterna: (1) modell-mot-close-facit från hela prediction-ledgern, inte
bara sällsynta flaggor; (2) modelltransparens i matchvyn — modell mot sharp mot
SvS per marknad och pp-differenser; (3) hörnkalibrering sist med samma
close-mått. Förregistrerat mått och grind:
`docs/modell-mot-close-2026-07-25.md`. PH3/Smarkets/manifest var punkter ur en
äldre överlämning och är inte denna arbetsordning.

**MODELLORDNINGEN GENOMFÖRD (2026-07-25, Codex).** Måttet ovan är nu byggt
direkt på prediction-ledgern och visas i Oddset-vyn. Av 261 kompletta
modellvektorer kunde 213 paras säkert med direkt Pinnacle vid samma horisont,
marknad och exakta lina. Den äldre modellversionens 1X2 är redan fälld som
**sämre än sharp**: 103 cases, 48 matcher och 8 dagar; modellen låg i snitt
4,25 pp från close mot sharpens 1,68 pp och parad log-score-förbättring var
−0,0129 med 90 % KI [−0,0195..−0,0073]. Nuvarande version samlar ännu
(10 cases/5 matcher/0 dagar) och får inte tolkas trots negativt tidigt KI.
Ö/U är som väntat i princip identisk med sharp eftersom totalnivån är ankrad
dit. Matchtabellen visar nu marginalrensad modell/Pinnacle/SvS och differenser
i pp för 1X2, AH, Ö/U och hörnor; parmarknader jämförs bara på exakt samma
lina. Hörnens `corner-poisson-total-v1` fryses framåt i samma ledger/grind —
ingen bakfyllning med dagens modell. Full svit: 278 backendtester och
frontendbygge gröna; API och desktopvyn verifierade i drift.

**TVÅ ANKARE I SKUGGA + TRANSPORTFIX (2026-07-25 eftermiddag, Opus 5).**
Sharp-facitets `+2,4 % [1,0..3,8]` över 166 stängda (uppdaterat från +2,65 %/147
när fler flaggor stängt) kan i dag inte skiljas från ett devig-/ankarval: median
oenighet Pinnacle vs Smarkets är 1,12 pp och 11 % av selektionerna skiljer mer än
hela 2 %-tröskeln. Därför mäts nu ANDRA ANKARET i skugga —
`anchor2_source/_fair/_edge/_closing_fair/_note` på `oddset_value_log`, rapport i
`/api/oddset/clv` (`anchor2`) och en ⚓-rad i Signal-loggen. **Runtime är
oförändrat**: `SHARP_PARAMS` och `signal_version` orörda, så de stängda flaggorna
behåller sin facitgrupp. En riktig gate promoteras bara enligt den förregistrerade
regeln i `docs/tva-ankare-2026-07-25.md` (n ≥ 50 mätta+stängda i primärgruppen,
veckokadens, ≥ 1,0 pp bättre close-EV med undre KI > 0). Första mätta flaggan
visade caset direkt: Pinnacle-edge +2,6 % mot Smarkets −0,4 %. Takt 14–32 nya
1X2-flaggor/dygn ⇒ beslutsläge inom ~1 vecka.
Dessutom: **ANKARE ≠ BOK har nu ett test** (spärren fanns i kod men i inget av de
219 testfallen), och **brotli** ligger i `requirements.txt` — CloudFront svarar `br`
även på `Accept-Encoding: gzip`, så Betsson-bootstrapen dog i drift på en hel sida
medan fixturtesterna var gröna. Se 📦 TRANSPORTREGELN i CLAUDE.md. Betsson
omverifierad: context-details 200, events-table **403** — fortsatt parkerad.
Sviten är 226 tester grön.

**PH5 v2 KLAR — RADVALET SLÅR BASLINJERNA PÅ TOPPTIPSET, FALLER PÅ 13-MATCHS
(2026-07-25, Opus 5).** 3 976 omgångar. Sanity-kravet (slump ska ligga klart sämst)
**passerar på de tre 8-matchsprodukterna och faller på de två 13-matchs**:
* **Topptipset +7,7 pp mot favoritraden [+5,2..+10,2] och +8,5 pp mot folkrad
  [+6,1..+10,9]** (n=2 496) · **Extra +15,5/+14,7 pp** (n=523) · **Stryk +10,4/+9,5 pp**
  (n=229). Alla sex undre KI-gränser > 0, och vår metod har flest toppnivåträffar
  i alla tre (386 mot 273/263 i Topptipset). Regel 1 uppfylld: **radvalet gör
  verklig skillnad här.**
* **Stryktipset och Europatipset får INTE tolkas** (regel 3): vi förlorar mot slumpen
  (−8,2 pp [−15,4..−1,7]) och har **0 toppnivåträffar på 223 omgångar**. Orsaken är
  sannolikt täthet — 13 matcher = 1,6 M utfall, och 100 rader är 0,006 % av rymden
  mot ~1,5 % på Topptipsets 8 matcher. **Nästa körning: samma ablation vid 256 och
  512 rader.** Återvänder kravet med tätheten är slutsatsen budgetberoende och hör
  in i UI:t som varning; gör den inte det är värderad-metoden fel verktyg för
  13-matchsprodukter och det ska stå i byggaren.
Talen är PARADE DIFFERENSER mellan armar, inte förväntad ROI: alla armar ser
slutstrecket (ej PIT), medianen är +0,0 pp och vi "vinner" bara 10–17 % av
omgångarna — snitten drivs av minoriteten omgångar där något faller ut.
Per-omgångs-ROI ligger i `docs/ph5-radvalsablation-v2-2026-07-25.json` så
omkörningar aldrig behöver räkna om Topptipset-delen.

**PH5 v1 UNDERKÄNDES AV SITT EGET SANITY-KRAV (2026-07-25, Opus 5).**
Nytt spår som svarar på frågan PH3-ledgern inte kan besvara i tid (6 settlade system
i dag): slår vårt radval baslinjerna, mätt på 4 000 kompletta omgångar med faktiska
vinnarantal och utdelningar? `scripts/ph5_radvalsablation.py` anropar den RIKTIGA
`build_ev_system` på omgångar rekonstruerade ur settlementlagret — ingen tredje
EV-implementation — mot folkets rad, favoritraden och slumpen, alla med samma
information. Kohort `final_only`, hålls utanför pit-manifesten.
**v1:s förregistrerade sanity-krav ("slump ska ligga klart sämst") FÖLL i fyra av fem
produkter** — slump låg som mest +45,5 % med KI [−69,7..+197,7]. Slumpen var inte
bättre, den var tyngre i svansen: ROI per omgång är golvad vid −100 % och obegränsad
uppåt, så en enda toppvinst bär medelvärdet. Samma estimand-fälla som gav "+6,6 %"
när sanningen var +2,65 %. **Ingen ROI-slutsats får dras ur v1.**
v2 (specificerad före körning, motiverad av validitetsbrottet): PARAD differens per
omgång — omgångens tur delas av alla armar — winsoriserad ±200 pp, plus andel
omgångar vi vinner, plus per-omgångs-ROI sparad i JSON så omräkning aldrig kräver ny
1,5-timmarskörning. Provkörning: `vs slump +16,6 pp [+1,8..+32,1]`, KI utan noll i
rätt riktning. Läs `docs/ph5-radvalsablation-2026-07-25.md` INNAN någon läser
v1-siffrorna i `ph5-radvalsablation-2026-07-25.json`.

**PIT-v4 + RADARURVALET LAGAT (2026-07-25 kväll, Opus 5).** Samans beslut:
`pit-v4` med nytt manifest `docs/pool-ph4-forward-manifest-v3.json`
(`pool-streckmove-v3`) i stället för att skriva om pit-v3 — dess 71 featurerader
lämnas orörda som historik och hann aldrig forward-scoras. Toleranser,
featureuppsättningar, mått, seed och promotionsgrind är OFÖRÄNDRADE; enda tillägget
är `skipped_fetch_is_not_an_observation`. `ph4_ablationer` läser v3-manifestet och
testet som binder runtime till manifestet är uppdaterat.
Live-radarns urval hade två riktiga fel: (1) bara EN träningsturnering var mappad,
så England 20 / Bulgarien 11 / Polen 8 / Serbien 8 / Kroatien 5 / Tyskland 5 live
låg helt utanför radarn — nu mappade bakom samma Oddset-spärr; (2) `MAX_MATCHES=14`
delas av alla ligor och urvalet var *det Sofascore råkade lista först*, så 43
behöriga träningsmatcher kunde tränga ut Allsvenskan — nu riktiga ligor först,
därefter mest återstående speltid, och **vad som föll bort redovisas** i källhälsan
och radarns fotnot. Kortens dubbeltext bort (`reason` + `warning` sa samma sak
ovanpå en statsrad som redan visade siffrorna); proxyvarningen står nu en gång i
fotnoten. **Mätt om träningsmatcher: 0 av 56 har xG** (FotMob har 0 nycklar även
för Hoffenheim och Bologna — providerna täcker inte försäsong), 4 av 56 har skott,
50 av 56 har hörnor. Fler träningsmatcher på skärmen = fler kort utan
chansinformation; taket är inte begränsningen, datan är.
Källsvar: Betsson 403 på events-table i HELA koncernen (betsson.com/betsafe/
nordicbet; `.se` omdirigerar bara till `.com/sv`) — inget Saman kan göra utan att
exportera WAF-session. Den dåvarande Flashscore-domen (401 och inget mervärde)
**upphävdes 2026-08-01** när en publik pipe-feed med statisk publik
headerkonstant verifierades; se v4-statusen överst. Opta gratis = renderade
visualiseringar, feeds kräver betald outlet-nyckel. Detaljer om det historiska
försöket: `docs/live-kallor-2026-07-25.md`.

**HISTORISK MILSTOLPE: FOTMOB SOM ANDRA LIVE-ÖGA (2026-07-25 eftermiddag,
Opus 5).** Radarn var blind
just där vi spelar mest — Sofascore saknar xG helt för Allsvenskan, och den rena
skottproxyn har ett negativt facit. Recon av sju källor: FotMob ger live-xG, xGOT
och open/set-play för Allsvenskan OCH Eliteserien; ESPN ger skott/possession utan xG
(reserv). Flashscore-bedömningen i detta daterade recon var fel och ersattes
2026-08-01 av den verifierade publika pipe-feeden; Opta har fortfarande ingen
gratisväg. `app/fotmob.py` + tabellen
`oddset_live_fotmob` + steg i `cli.py live-tick`. Verifierat live: Degerfors–Djurgården
65' fick xG 0,73–1,45 (Sofascore: tomt) och gick från "xG saknas · proxy" till
GRANSKA LIVE; på Eliteserien där båda källorna har xG är de **identiska** (0,36–0,08).
**xG blandas aldrig mellan providers**: egen tabell, och när FotMob används räknas
hela signalen inkl. 15-minutersdeltat i FotMobs egen serie (`signal.xg_source` säger
vilken källa som talar). Fortsatt shadow — inga tips, Kelly, notiser eller CLV.
Nio tester. Detaljer: `docs/live-kallor-2026-07-25.md`.

**m20-FRÅGAN AVGJORD — FALSK FRÅNVARO HITTAD (2026-07-25 eftermiddag, Opus 5).**
m20 skrivs INTE bort som scope: mätvärdet bakom "sharp kan strukturellt inte nå
10-minuterstoleransen" var en artefakt av vår egen dubbeltrafikspärr. Captures var i
tid överallt — det var PRISET som fattades, för `record_sharp_capture` bokförde
spärrens tomma svar (`skipped`, inget fel) som `not_listed`. **Före spärren: 0 tomma
sharp-ticks av 591. Efter: 228 av 435 (52 %).** Åtgärdat: överhoppad hämtning ger
ingen capture; `collect_pinnacle(force=…)` förbigår spärren enbart i ett öppet
horisontfönster (`pool_dataset.horizon_window_open`, max ett anrop per horisont och
omgång, toleranser oförändrade); `/api/external-odds` svarar `ej ompollad` i stället
för att påstå att Pinnacle inte listar matchen. Fyra regressionstester.
**ÖPPET FÖR SAMAN:** 2 240 falska `not_listed`-rader (2026-07-25) + 474 (07-24) ligger
kvar och `pit-v3`-features är beräknade på dem — där betyder `sharp_eligible=0` "vi
frågade inte". Välj A) rensa + räkna om pit-v3, eller B) bumpa till `pit-v4` med nytt
manifest (rekommenderat, kostar ~1 dygn, samma mönster som v2→v3).
Full analys: `docs/m20-och-falsk-franvaro-2026-07-25.md`.

**GRANSKNING AV CODEX-PASSET + FEM FIXAR (2026-07-25, Fable 5).** Codex arbete
(live-radar, CDN-fix, pit-v3, m20-kadens, Betsson) granskades kritiskt. Det
metodiska höll: pit-v3 startades som NYTT experiment i stället för att smyga in
ändrad datasemantik, gamla manifestet är verifierat orört, och Betsson håller
gränsen (ingen cookie-/WAF-replay, ej i BOOKS). Fem fel hittades och lagades:
1. **Ankarkontaminering (allvarligast).** Smarkets blev en bok i värdemotorn
   trots att den låg utanför BOOKS — `attach_value` använde "allt utom
   pinnacle". 192 felaktiga flaggor rensade med backup; ANCHOR_SOURCES-spärr
   införd. Facitet tillbaka på +2,65 % [1,19..4,11].
2. **Överkorrigering av CDN-Age** — drogs från varvets STARTTID, så sena ligor
   i en 25-minutersloop bakåtdaterades med Age plus hela insamlingstiden. Nu
   mot det egna anropets tid; gäller även Kambi, sidoböcker och Smarkets.
3. **Ingen monotonispärr** — olika CDN-noder kunde flytta färskhetsklockan
   bakåt och skapa falska rörelsepunkter. `MAX(last_seen_at, ?)`, och
   cacheobjekt äldre än senaste bekräftelse hoppas över helt.
4. **Radarn delade HTTP-klient med den spelbara xG-pipelinen** — egen klient,
   matchtak, tidsbudget, tidsstämpel per event, och proxy skild från xG i
   fältnamn och sortering.
5. **Dubbeltrafik mot Pinnacle** från två launchd-jobb — spärr på 10 min.
Ett agentfynd verifierades bort: radarfel kan INTE släcka Oddset-vyn.
Observationstidsregeln och ANKARE ≠ BOK står nu i CLAUDE.md — samma bugg hade
uppstått tre gånger på tre dygn.

**GRANSKNINGSFIXAR 2026-07-24 (Fable 5) — läs innan poolspels- eller
facitarbete.** En bred genomgång (kod + mätning mot settlementlagret) hittade
fyra fel som påverkade pengar och ett som påverkade slutsatser:
1. **Europatipset hade fel vinstplan** — 12-rätt kopierad från Stryktipset
   (0,15 mot uppmätta 0,22), potten underskattad 47 %. Rättad i PRIZE_PLANS.
2. **Spelvärdet var 5 pp för snällt** — splits summerar till 0,92/0,98, så
   faktisk återbetalning är 59,8 %/63,7 %, inte 65 %. `_payout_ratio` +
   break-even-hurdle (+67 %) visas nu i statusraden.
3. **Ensamvinnargarantin var osynlig** — `guaranteedJackpots` (10 Mkr på
   Stryk 4963) lästes aldrig. Parsas nu och visas, men går INTE in i EV
   förrän villkoren verifierats mot SvS regler.
4. **Strukna matcher helgarderades i onödan** — antagandet om återbetalning
   är empiriskt falskt (52,8 % favorittäffar mot 52,1 % i ostrukna; inga
   extra toppvinnare). Kostade 3× rader per struken match.
5. **CLV-facitet var för optimistiskt** — `LIMIT 300` gav ett rullande
   fönster, och det owinsoriserade snittet redovisades mot ett winsoriserat
   KI. Ärlig siffra över hela historiken: sharp **+2,65 % [1,19..4,11]**
   (147 stängda), inte +6,6 %. Statusbeslut är nu veckokadens i stället för
   varje varv (sekventiell testning), och censurerade linjeflyttar blockerar
   grönt när de dominerar.
Dessutom: κ per produkt/nivå ur PH4 är inkopplad i radvalet (sänker EV),
frontend fick backendens streck-golv och räknar mot prognostiserad
slutomsättning, och amber-modellen (−4,2 % close-EV) ger inte längre stöd
på värdekorten. Detaljer i commit 15c1d7c/bb9a412.
**Codex-uppföljning 2026-07-25:** Claude hade korrekt hittat att Pinnacles
HTTP `Age` bokfördes men inte användes. Nu gäller `observationstid =
hämtningstid − Age` i Oddset, altlinjer och pool-PIT; cacheobjekt äldre än
5 min öppnar inte notisgrinden. Liveprov: 23:15:31 − 338 s = 23:09:53,
63 DB-rader verifierade. Datasemantiken bumpades därför till `pit-v3` och
nytt orört manifest `docs/pool-ph4-forward-manifest-v2.json`;
`pool-streckmove-v1` hann aldrig forward-scoras. m20-hålet löses utan ändrad
tolerans genom separat pool-launchd var 5:e min, medan Oddset ligger på fasta
:00/:30. Full rapport: `docs/pool-pit-v3-2026-07-25.md`. Efter live-radarn
och käll-UI:t är hela sviten 212 tester grön.
**Codex-uppföljning 2 — källor + live-radar:** Altenar/Ninja och Smarkets
visas nu explicit i Odds-tabellen och källhälsan. Betssons `brandId` och
publika context-bootstrap är lösta och testade i `app/betsson.py`; dess
eventtabell kräver däremot fortfarande en CloudFront-browsersession, så
källan är inte inkopplad och skyddet ska inte kringgås. Coolbet är
Imperva-blockerad. Matchbook är nästa byggbara reservspår.
Genomförande och accepter finns i
`docs/bookmaker-kallplan-2026-07-25.md`.
Live-radarn är levererad i shadow mode: Sofascore live-xG/chansmått sparas
var femte minut, visas i Oddset och påverkar inga tips/notiser.
`docs/live-radar-2026-07-25.md` är metod- och settlementplanen.
**Appen är komplett och i drift** (backend 8002, frontend 5175; separata
launchd-jobb för Oddset och poolspel)
— och sedan 2026-07-20 **enda driften**: SvS kompisen (svs, 8000/5173) är pausad som
fryst arkiv efter verifierad total paritet (delad git-historik, svs sista commit
2026-07-02; poolspelsmotorn här är bättre via WP6). Halverar även Pinnacle-trafiken.
- **6 ligor**: Allsvenskan, Superettan, Eliteserien, OBOS-ligaen, MLS (nytt 2026-07-13),
  Träningsmatcher. Källor per match: SvS (Kambi), Pinnacle (sharp, AH/ÖU/hörnor),
  Expekt (Kambi expektse — ≈identisk med SvS, visas bara vid diff),
  Ninja Casino (Altenar; Betinia var sämre skin i jämförelsen).
- **Signaler**: grön = sharp-ankrat värde, KVALITETSVIKTAT q=edge/(odds−1) (Kelly-andel;
  högoddsare kräver mer); 🔥 steam (devigade pp, radar-panel); ⇄ linjeflytt; 🚑 frånvaro
  (Sofascore missingPlayers, spelarstatus-viktad); ✓XI bekräftade elvor.
- **Modell (amber)**: xG-viktad **Poisson-styrkefit med DC-korrektion (ρ) i
  prediktionen** (per liga-pool, SWE/NOR-pooler; kalla den inte "Dixon-Coles-MLE" —
  granskningen 2026-07-13), Elo-prior, temperatur-kalibrerad (Allsv T=1.0, Elite
  T=0.85), prisar 1X2+AH/ÖU+hörnor. Backtest: nära marknaden i Allsvenskan (±0 %
  bästa pris), svag Eliteserien. **GRÖNT-KRITERIUM v2 (beslut 2026-07-13)**:
  ≥50 stängda flaggor OCH undre 90 %-KI-gränsen > 0 (kluster-bootstrap per match,
  close-EV winsoriserad ±20 %), per liga × marknad × modellversion — positivt
  snitt ensamt räcker inte. Flaggor stämplas med semantisk signalversion + git-hash.
- **UI**: spelkort m. Kelly + stödchips, radar, amber-lista, detaljvy (klick på match),
  loggtabell (📒), 🔔 larmhistorik, 🎯 bara-signaler, ℹ-prickar + legend;
  källhälsa och prisets bekräftelseålder visas direkt i Oddset-vyn.
- **Insamling (A1 ✅ 2026-07-13; kadensdelning 2026-07-25)**: launchd kör
  Oddsets `cli.py smart` på :00/:30 — fullt varv (alla källor + deep +
  modelldata), och därefter SNABBVARV
  var 4:e min så länge någon match startar inom 3 h (Pinnacle + böckernas 1X2
  för ligorna i fönstret samt SvS deep-marknader för just 3h-matcherna).
  Separat pooljobb går var 5:e min; `pool-tick` gör basvarv var 30:e min och
  varje tick när omgång stänger inom 2 h, varefter `live-tick` samlar
  shadowdata för pågående matcher.
- **EJ GJORT ÄNNU**: NTFY/notifieringsspåret **PAUSAT på Samans begäran
  2026-07-16** — notera: med notisvakt + källhälsa på plats är det säkert att
  återaktivera, och utan pushar tävlar systemet inte i latens mot manuell
  odds-inspektion; beslut om mobil-default för `Bara signaler` återstår;
  P1/P2-backloggen finns nedan. Europaligorna är inlagda som isolerade
  forskningsligor och är sedan 2026-07-24 synliga i vanliga Oddset-vyn
  (🔬, icke-actionable — se produktbeslutet ovan).

## Backlog (WP-struktur efter granskningen 2026-07-13 — HISTORIK; aktiv backlog i `docs/backlog.md`)

Research-grund: steam-värde dör på minuter, inte halvtimmar ("if you're seeing the
same price after 10-20 min, the value is gone" — [SportBot om steam](https://www.sportbotai.com/blog/steam-moves-betting-explained-ai-data),
[Arbusers teknisk analys](https://arbusers.com/how-to-find-value-bets-on-sharps-by-odds-movements-aka-technical-analysis-t10188/),
[CLV-metodik](https://www.wunderdog.com/sports-betting/how-to-beat-the-closing-line-in-sports-betting));
Dixon-Coles-familjen står sig som guldstandard — XGBoost m. 40–100 features slår
den sällan med >1 pp ([Wilkens 2026](https://journals.sagepub.com/doi/10.1177/22150218261416681)) →
jaga inte ML, jaga LATENS, DATAKVALITET och ÄRLIGT FACIT. Granskningsevidens och
acceptanskriterier per WP: `docs/granskning-2026-07-13.md`.

**Metodregler (tillägg 2026-07-13/16, viker aldrig):**
- Asiatiska sannolikheter hanteras alltid settlement-aware (push/half-win) —
  i ankring såväl som prissättning.
- Notiser kräver närvaro-bekräftat bokpris (sett i senaste varvet) — aldrig larm
  på pris som kan vara plockat/suspenderat (✅ notisvakten, 2026-07-16).
- Alla prediktioner loggas vid fasta horisonter med modellversion — flaggor är
  ett urval för handling, aldrig underlaget för utvärdering (WP5).
- **Grönt beslutas per signalgrupp** (tier × liga × marknad × version) — aldrig
  per tier eller aggregat; aggregatraden är enbart översikt.
- **DB-ändringar = skript + backup + rapport** (`docs/db-atgarder.md`) — aldrig
  ad-hoc-SQL.
- Versionspolicy: `signal_version` (s-/m-fingeravtryck av signalrelevanta
  parametrar + T-kalibrering + DATA_VERSION) grupperar facitet; `git_hash` ger
  reproducerbarhet. Docs/UI-commits får aldrig fragmentera facitet.

**Klart ur granskningen:** *(2026-07-13)* WP3 identitetslager light (alias +
datumtolerans ±1 dygn + audit-lista; MLS-fitten sanerad inkl. straff-resultat,
normaltime-fixen), grönt-kriterium v2 (kluster-bootstrap-KI + versionsstämpel),
decay-benämningen, A1-snabbpollen (`cli.py smart`). *(2026-07-16, runda 2)*
WP0 (WAL/busy_timeout/`bulk()`), WP2-mini (notisvakten), version-split
(signal_version + git_hash, migrerad). *(2026-07-16, Codex)* WP1 settlement-
ankring + testgrund, WP2 full prisnärvaro/källhälsa, WP4 CLV-identitet +
linjeflytt-facit, WP5 prediction ledger + grönt v3, WP8a Sofascore seen/retry.

**P0 — sanningslager & matematik (i ordning):**
- **WP1 ✅ 2026-07-16**: settlement-aware ÖU-ankring för hel/halv/kvart;
  rotlösningen mäter den slutliga temperaturjusterade matrisen så T inte bryter
  ankaret. `pair_fair` och ankaret delar settlement-matematik; `anchor` bumpad i
  MODEL_PARAMS. Historisk T är fortfarande fittad på oankrade 1X2-prediktioner —
  omkalibrera inte skenbart utan historiska Ö/U-linjer; WP5-ledgern ger PIT-data.
- **WP2 full ✅ 2026-07-16**: persistent `last_seen_at` per selektion
  (uppdateras vid dedup-skip), available/suspended, källhälsa, 45-minutersvakt
  i värde/modell/steam/facit, bekräftelseålder i UI och SvS-deep i 3h-varvet.
  Misslyckade källanrop ändrar aldrig availability. Migration + backup +
  rapport finns i `docs/db-atgarder.md`.
- **WP4 ✅ 2026-07-16**: CLV-identitet = `(match_id, market, sign, line_key,
  model_version)`; `line_key` är heltalsnormaliserad lina och 1X2 har sentinel.
  Stängningen använder färskt exakt-line-pris för jämförbart close-EV och
  sparar samtidigt `closing_line`, `line_delta` och selektionsriktat
  `line_move_score` (>0 = marknaden rörde sig med spelet). Finns inte färsk
  exakt lina redovisas `linje flyttad`, aldrig ett fabricerat close-EV.
  Skript, backup och produktionsutfall finns i `docs/db-atgarder.md`.
- **WP5 ✅ 2026-07-16**: prediction ledger — ALLA prediktioner vid fasta
  horisonter (T−24h/−3h/−20m) med sharp-fair/modell-fair, bästa bokpris,
  availability, kontrollgrupp och komposit signalversion. Capture-markören är
  atomär och skrivs även vid tomt källutfall; missade horisonter bakfylls aldrig.
  Timingvakt: max 45/15/10 min sen för 24h/3h/20m i valideringsfacitet.
  **Grönt-kriterium v3 på ledgern**:
  status per grupp amber → candidate (n_flags ≥ 50 OCH n_matches ≥ 30 OCH
  span ≥ 28 d OCH undre 90 %-KI > 0) → green (bekräftad out-of-time: ≥15 nya
  matcher EFTER candidate-datumet med KI_lo > 0); förregistrerade primära
  grupper = sharp × 1x2 × de fem riktiga ligorna, övriga (inkl.
  träningsmatcher) är utforskande och kräver BH-FDR-korrigering (10 %) på
  kluster-signflip-p-värden före candidate. Rapporten visar n_flags/n_matches/
  n_weeks/span, kontrollantal och timing; KI märks instabilt under 10 matcher.
  Modellen fittas i snabbvarv endast när en ny horisont saknas. Ersätter gamla
  A2 (öppningslinje = första horisonten) och ger gamla A3 (odds-band-facit)
  gratis.

**P1 — EV-ärlighet, integritet, validering:**
- **WP6 ✅ 2026-07-16** (S+M): jackpot före radvalet; κ̂-metod och
  100-omgångsaudit; runtime κ=1,00 enligt konservativ riktning. Portfolio-
  värderingen räknar alla 6 561 Topptipsetutfall eller 10 000 reproducerbara
  13-matchsutfall, utfallsberoende Poisson-medvinnare, egna raders konkurrens,
  EV/risk/percentiler och jämförelse mot snabbformeln.
- **WP7 ✅ 2026-07-16** (S): ärliga benämningar — "xG-viktad Poisson-
  styrkefit med DC-korrektion i prediktionen" i kod och alla centrala UI-
  förklaringar; T:s in-sample-status visas och ledgern pekas ut som oberoende
  forward-facit.
- **WP8 ✅ 2026-07-16** (S/M): insamlingsintegritet — seen/retry,
  tidsstämplad frånvaro med spelar-ID/position och PIT-Elo. Elo har både
  observerade dagscaptures och providerintervall för historisk `as_of`-läsning;
  källtimeout lämnar klubben omarkerad för retry. Tre klubbhistoriker är ännu
  partiella enligt statusblocket, aldrig tyst klassade som kompletta.
- **WP-test** (M, löpande): testgrund ✅ med standardbibliotekets `unittest`
  (pytest-kompatibel, ingen dependency). 107 fall täcker bland annat
  settlement/push/kvart, temperatur-roundtrip, normaltime, seen-retry/404,
  bulk-rollback, prisnärvaro, Elo-PIT/retry samt CLV-identitet/linjeflytt och
  WP6:s Poissonandel, portföljkonkurrens, full enumeration och reproducerbar MC.
  Nya regressionsfall läggs före varje framtida fix.
- **WP3-tillägg ✅ 2026-07-16** (S): fuzzy-links-audit — ALLA icke-exakta/
  icke-alias-länkar visar likhet + antal berörda matcher + verified-flagga.
  Godkända länkar ligger i TEAM_ALIAS/meta; kända falska länkar ligger i en
  verifierad avvisningslista. Auto-gräns 0,75, review-band 0,55–0,75. Scope:
  WP3 light löser resultatmergen — INTE pre-match-eventidentitet/spelare/
  arenor/provider-ID generellt.
- **Backtest v4 ✅ 2026-07-16:** q-grid med förregistrerad policy q=1,5 %,
  edgegolv 2 %, matchblock-KI, B365-täckning/Max-tak och X-frekvens per liga.
  Ingen policyändring; se `docs/backtest-v4-2026-07-16.md`.

**P1 — datakällor (efter WP3, identiteten är förutsättningen):**
- **WP9a**: ASA (American Soccer Analysis) som oberoende MLS-kontroll — **cert-
  fel härifrån 2026-07-13** (hostname mismatch via både httpx och Chrome-TLS);
  verifiera åtkomst innan planering. xG blandas ALDRIG mellan providers — egen
  kolumn/tagg.
- **WP9b**: Sofascore coverage-matrix per liga/säsong/endpoint/fält (script →
  docs). Verifierat 2026-07-13: shot-xG+xGOT finns för Eliteserien (30/30),
  saknas för Allsvenskan (0/31) — match-xG via /statistics finns för båda.
- **WP9c ✅ 2026-07-17**: Sofascore team-events (alla tävlingar per lag) ger
  PIT-säker vila, 7/14/30-dagars belastning och tydligt märkt basarena-reseproxy
  utan cup-blindhet. 94/94 arenor; 48/48 kommande matcher komplett. Samlas
  forward men är inte modellinput.

**P2 — senare:**
- Frånvaro-modellering (gamla B5) — när WP8-historiken samlats; amber tills facit.
- MLS-kalibrering `oddsetcalibrate` + mls (gamla B7) — efter WP1+WP3 (nu sanerad
  data, men ankringen först).
- Hörn-värde grön väg (gamla B8) — efter WP5.
- Officiell MLS-frånvarorapport, NFF fiksId-sidor (JS-RE), Fogis-spaning,
  Open-Meteo point-in-time-väder, domare/underlag — features med liten väntad
  effekt; Betfair Historical: skip tills konkret behov.
- Manuell spel-journal i appen (skild från forskningsfacitet) — Samans beslut B8
  i granskningen, öppet.

**C. UI/mobil (Samans punkt: inte optimalt än — parallellspår, blockerar inget)**
9. ✅ UI v3-pass: spelkorten är 1 kolumn utan sidscroll; 💰 visar fyra först;
   📈 är kollapsad; datakällor ligger i expander; pool/Bomben har fasta
   mobilåtgärder; panelernas öppet/stängt-läge sparas och detaljgraferna är
   responsiva. Kvar som produktbeslut: om 🎯 Bara signaler ska vara mobil-default.
10. ✅ Oddset-städning: Hörnor-kolumnen döljs när allt innehåll saknas;
   sekundära bokrader (E/B) styrs med `Fler odds`; liga-/verktygsraden är sticky.
11. ✅ PWA: manifest, maskbar SVG/PNG-ikon och Apple touch-ikon ger
    hemskärms-appen egen identitet. Ingen offline-cache — odds ska vara färska.
    iOS kan lägga sidan på hemskärmen direkt; Chromium kräver HTTPS utanför
    localhost för att själv erbjuda installation (Tailscale Serve är separat).
12. ✅ Facit per signalgrupp + candidate-ETA: aktuella primärgrupper har egna
    statuskort på desktop/mobil; tier-raden är endast aggregat utan grönt-✓.

**D. Stora ligorna — V2.2-research inlagt; UI-synlighet klar 2026-07-24.**
PL, Bundesliga, La Liga och Serie A samlas nu med Pinnacle/Kambi-1X2,
historiska topplige-/andradivisionsresultat, Elo och WP9c, och visas i vanliga
Oddset-vyn som 🔬-märkta forskningsligor. Synligheten är implementerad separat
från V2.2-actionability, notiser och CLV. Ligue 1 är inte inlagd.
| Liga | football-data | Sofascore ut | Kambi-väg | Pinnacle |
|---|---|---|---|---|
| MLS ✅ (inlagd, i säsong) | new/USA.csv | 242 | football/usa/mls | 2663 |
| Premier League ✅ research | mmz4281/{säsong}/E0.csv | 17 | football/england/premier_league | 1980 |
| Bundesliga ✅ research | .../D1.csv | 35 | football/germany/bundesliga | 1842 |
| La Liga ✅ research | .../SP1.csv | 8 | football/spain/la_liga | 2196 |
| Serie A ✅ research | .../I1.csv | 23 | football/italy/serie_a | 2436 |
| Ligue 1 | .../F1.csv | 34 | football/france/ligue_1 | proba |
OBS: huvudligornas filer ligger under mmz4281/-strukturen (inte new/) och
Div/FTHG/FTAG-formatet stöds nu av parsern. FÖRVÄNTNING: dessa
marknader är extremt effektiva — SvS/Pinnacle-gap blir mindre och stängs fortare;
värdet sitter i tidiga linjer + mindre marknader. Kärnvärdet förblir Norden/MLS.
Verifiera alltid Sofascore-id:ns SPORT (handbolls-läxan).

**E. Infra/övrigt**
12. NTFY/notifieringar — pausat 2026-07-16; återuppta först när Saman ber om det.
13. Betsson (egen oddsmotor) — `brandId`/OBG-kontext löst; eventtabellen
    CloudFront-blockerad utanför browser, ingen cookie-/WAF-replay.
14. Servermigrering (Pi 5/N100, launchd→systemd) — beslut öppet sedan tidigare.
15. Altenar-champ för träningsmatcher/MLS hos Betinia (GetSportMenu-sväng).

## GAMMAL STATUS (historik — nyaste överst)

### Avslutade milstolpar 2026-07-13 → 2026-07-24 (flyttade ur STATUS 2026-07-27 — backlogpunkt C6)

- **Granskningsrunda 2026-07-13** (Codex + Claude-verifiering, full rapport i
  `docs/granskning-2026-07-13.md`): 8/10 områden bekräftade med evidens.
  Åtgärdat samma dag: identitetslager light (WP3 — MLS-fitten 1648→1270 rader,
  304 datum-dubbletter borta, LA Galaxy en identitet, xG 57→73 %, straff-
  kontaminerade slutspelsresultat rättade/raderade, normaltime i stället för
  current), grönt-kriterium v2 (KI + modellversion), ärlig decay-text.
  **P0-sanningslagret är nu klart:** WP0–WP5 ✅ (se backloggen).
- **Granskningen runda 2 åtgärdad (2026-07-16)**: WP0 klar (WAL, busy_timeout,
  batch-transaktioner), WP2-mini klar (**notisvakten**: notiser kräver att både
  bok- och Pinnacle-priset observerades i det aktuella lyckade varvet — presence-
  set genom collect→log_and_notify, gated-räknare i loggen), version-split klar
  (`model_version` = semantiskt fingeravtryck `s-`/`m-` per tier; `git_hash` =
  exakt kodversion; migration via `scripts/migrera_signalversion.py`, se
  `docs/db-atgarder.md`). Facitet är ett **interimistiskt flaggfacit** tills
  WP5-ledgern finns; grönt beslutas **per signalgrupp** (aldrig per tier) med
  v3-trappan i WP5. Överlämning till Codex: `docs/overlamningar/overlamning-2026-07-16.md`.
- **Codex-fortsättning (2026-07-16)**: WP1 klar — Ö/U-ankringen matchar nu
  settlement-sannolikheten för hel/halv/kvart **efter** temperaturjustering;
  modellversionen byts automatiskt till `m-9b5389a7`. Verifierat med roundtrip-
  tester och 35 aktuella ankrade matcher (linjer 2.25–3.75). Akuta delen av WP8
  klar: transient Sofascore-statistikfel sparar resultatet men lämnar eventet
  för retry; 404/410 avslutas som permanent statistik-saknad. Första automatiska
  sviten finns i `backend/tests/` (57 `unittest`-fall, inga nya dependencies).
  **WP2 full klar:** prisförändring (`fetched_at`) och senaste bekräftelse
  (`last_seen_at`) är separerade; lyckade svar markerar plockade/suspenderade
  priser, källfel gör det inte. Värde, steam, modellkanter och closing-facit
  kräver tillgängligt pris bekräftat inom 45 min. Källhälsa + prisålder visas i
  UI och SvS-deep ingår i 3h-snabbvarvet. Slutliga signalversioner efter
  närvaroregeln: sharp `s-0f1355fb`, modell `m-fce3b64e`.
  **WP4 klar:** CLV-identiteten är nu match × marknad × tecken × lina ×
  signalversion. Stängning sparar både flagglina och slutlina; linjeflytt blir
  ett eget, selektionsriktat facit i stället för censur. 110/110 gamla rader
  bevarades vid migreringen och nya versionsrader loggas separat.
  **WP5 klar:** prediction-ledgern fryser alla sharp-/modellprediktioner och
  oflaggade kontroller en gång vid T−24 h/T−3 h/T−20 min. Separata
  capture-markörer bevarar även källfrånvaro; sena starter sparas men får inte
  kvalificera en grupp. V3-statusen är amber → candidate → out-of-time green,
  med kluster-KI per match, kluster-signflip-p-värde och BH-FDR 10 % för
  utforskande grupper. Träningsmatcher är utforskande, aldrig primär "liga".
  Första livepasset: 220 prediktioner/30 tier-captures; bootstraprader som
  startade mitt i en horisont sparades men timingvakten släpper bara 4 captures
  till valideringsfacitet. Nya matcher bygger rena serier automatiskt.
  **WP6a klar:** jackpot/rullpott ingår nu i EV-toppens och färgreduceringens
  toppnivå redan när rader väljs, och samma jackpot används i systemvyns EV/ROI.
  **WP6b κ-audit klar:** backtestskattaren är nu exponeringsviktad
  (`Σ vinnare/Σ prognos`) med 90 % blockbootstrap. 100 omgångar gav Stryk
  0,98 [0,90..1,05] och Europa 0,91 [0,81..0,97]. Eftersom κ<1 skulle höja
  visad EV lämnas runtime konservativt på 1,00 tills ett oberoende tidsfönster
  bekräftar effekten. UI:t märker nivåer under toppvinsten som approximationer.
  **WP6c portfolio klar:** Topptipset räknar alla 6 561 utfall; 13-matchskuponger
  använder reproducerbara 10 000 utfall. Utfallsberoende medvinnare integreras
  som `E[1/(W+k)]`, egna rader delar potten och UI visar EV, pluschans, nollrisk,
  percentiler och MC-fel. 2 048 rader tar ~0,38 s. Full metodrapport:
  `docs/wp6-portfolio-2026-07-16.md`.
  **WP8b frånvarohistorik klar:** varje lyckat Sofascore-lineup-svar får en
  tidsstämplad capture även vid tom lista; spelarrader bevarar provider-ID,
  position, orsakskod/beskrivning, slutdatum, matcher och rating. Första
  livevarvet gav 14 captures och 75/75 spelare med ID+position; 15 äldre
  senaste-payloads backfylldes som legacy utan påhittade identiteter.
  **WP8c PIT-Elo klar:** dagliga rankingar sparas som immutabla captures och
  ClubElos egna inkluderande From/To-intervall kan läsas med `as_of`. Tre
  säsongsankare fann 39 klubbar; full historik hämtades för 36 och gav totalt
  4 197 intervall. KFUM Oslo, Odd Grenland och Sirius har verifierade
  ankarintervall men fulla klubbendpoints timeoutar och förblir retrybara.
  Effektiv täckning med modellens namnmatchning: Allsvenskan 507/581 (87,3 %),
  Eliteserien 483/587 (82,3 %), men Superettan 19/600 och OBOS 11/600 — Elo får
  därför fortsatt bara vara en sporadisk prior i andradivisionerna.
  **WP3-tillägg fuzzy-audit klar:** varje automatisk icke-exakt/icke-alias-länk
  redovisar likhet, berörda matcher och verified-status. Tolv entydiga
  provider-varianter flyttades till verifierade alias. Auditen hittade en riktig
  felkoppling: Egersund hade blivit Haugesund i 3 kvalmatcher vid likhet 0,706.
  Auto-gränsen är nu 0,75; länken är explicit verifierad som avvisad och kan
  inte mergas. Modellversionen byts till `m-c00f8a09`; sharp ligger kvar på
  `s-0f1355fb` eftersom dess facit inte påverkas.
- **UI v3-pass klart (2026-07-16):** global status visar nu dataålder först och
  teknisk insamlingsstatus i en expander; poolspelen prioriterar prognostiserat
  spelvärde vid spelstopp och har fasta mobilgenvägar till byggare/kupong.
  Oddset visar fyra viktigaste värdespel först, har kollapsad marknadsradar och
  källhälsa, separata liga-/verktygsrader samt riktiga mobilkort utan sidscroll.
  Liga-/verktygsraden är sticky, sekundära bokodds ligger bakom `Fler odds`,
  tom Hörnor-kolumn döljs och detaljgraferna skalar med skärmen. Panelval sparas
  mellan besök och laddning, tomt resultat samt fel har tydliga egna tillstånd.
  Bomben visar faktisk modellsannolikhet bredvid värdekvoten, tonar ned extrema
  lågchansutfall och håller radbyggaren synlig på desktop/nåbar från mobil.
  PWA-manifest, maskbar 1–X–2-ikon och Apple-hemskärmsmetadata ger appidentitet
  i fristående läge utan offline-cache som kan göra oddsdata missvisande gammal.
- **Kvalitetspaket + Backtest v4 klart (2026-07-16; 107 tester efter WP9c):** tester täcker nu även
  power-devig, event/tidszon, post-kickoff/closinglina, analytisk poolutdelning,
  klusterbootstrap, signalgrupp och versionsisolering. Backtest v4 mäter den
  förregistrerade q-policyn med matchblock-KI och X-frekvens per liga; full rapport
  i `docs/backtest-v4-2026-07-16.md`. Beslut: q=1,5 % och edgegolv 2 % behålls,
  ingen X-korrigering, modellen fortsatt amber. B365 täcker bara ~20 %; Max
  closing är ett optimistiskt tak, så prediction-ledgern förblir domaren.
  Pinnacle-opening avvisas uttryckligen från q-facitet.
- **Modell v2 (V2-A klar 2026-07-17):** marknadsankrad residualmodell med
  PIT-dataset, nested walk-forward, fryst outer-testdom och forward-skuggläge.
  Featureinputs fryses nu samtidigt med ledgern, versioneras semantiskt och
  redovisar resultat/xG-cutoff+hash, PIT-Elo-intervall, saknasfält och öppna
  laglänkar. Coverage behåller tomma/missade captures i nämnaren; rekonstruerade
  historikrader kan aldrig bli promotionsbevis. Första audit: 5 horisontrader/
  4 matcher, komplett fit+Elo, 0 läckor/dubbletter och marknadsidentitet
  max |Δp| 2,78e−17. Outer-manifestet är fryst före modellarbete. Rapport:
  `docs/v2-a-audit-2026-07-17.md`; plan: `docs/modell-v2-plan.md`.
  **V2-B-motorn är klar men modellen STOPPAD (2026-07-17):** deterministisk
  multinomial ridge, träningsfönster-standardisering/missing-indikatorer och
  nested matchdags-walk-forward är verifierade. Äkta ledgermatcher har ännu
  inget facit. Ett separat, icke-promoverbart Pinnacle-closing-upper-bound gav
  1 097 OOT-developmentprediktioner: total Δlogloss −0,00126, KI
  [−0,00745..+0,00511]; Allsv +0,00168, Elite −0,00437. Kompletta features var
  positiva (+0,00230), missing-rader negativa (−0,00426), så kriteriet att alla
  matcher ska hålla missades. **Ingen V2-C/skugga och ingen live-ändring.**
  Rapport: `docs/v2-b-backtest-2026-07-17.md`.
  **Separat V2.2-flerligeförsök startat 2026-07-23:** V2.1 förblir stoppad.
  Allsvenskan-only-manifestet hann få 0 rader och ersattes före första
  observationen. Nytt scope: Allsvenskan + research-only Premier League,
  Serie A, La Liga och Bundesliga, fortsatt bara 1X2 och kompletta styrke-/Elo-/
  WP9c-rader. Championship, Serie B, Segunda och 2. Bundesliga är fit-only så
  nyuppflyttade lag inte blir historiklösa. 6 292 fria resultatrader, 78 lag/
  arenor och 3 441 lag-event är inlästa; 38/39 aktuella premiärmatcher är
  kompletta (Bayern–Stuttgart saknar giltigt ClubElo-intervall och behålls öppet
  som missing). De fyra ligorna syns inte i UI och kan inte skapa signaler,
  notiser eller CLV. Träningsgate: 300 avgjorda kompletta matcher per horisont,
  ≥50 per liga, ≥42 dagar; forwardgaten upprepar volymen och kräver positiv
  undre 90 %-KI utan att någon liga försämras >0,005 logloss. Shadow
  `v22-7450a9ff`, features `f22-9c205e9c`, modellkälla `m22-957459bc`.
  Manifest: `docs/model-v2.2-multileague-forward-manifest.json`; rapport:
  `docs/v2.2-multileague-start-2026-07-23.md`.
- **Produktbeslut 2026-07-24, del 1 LEVERERAD samma dag:** Premier League,
  Serie A, La Liga och Bundesliga syns nu i vanliga Oddset-vyn som egna
  ligafilter och matchrader (🔬-märkta, dotted filterknapp) med SvS-/Pinnacle-
  odds, prisålder och rörelseserier. Synlighet och actionability är separerade
  i `oddset.py`: `visible_in_ui`-flaggan ger `VISIBLE_LEAGUE_KEYS`,
  `ACTIONABLE_LEAGUE_KEYS` (= ej research) styr värde/Kelly/notis/CLV.
  UI-payloaden strippar värde-/modellfält för research (`research=True`-
  markerade), `Bara signaler` räknar aldrig research som signal, spelkort/
  amber-listan exkluderar dem, och `_research_next_round` visar nästa omgång
  när 10-dagarsfönstret är tomt (premiärerna 16/8+ syns direkt). Insamlings-
  payloaden (`include_research=True`), V2.2-identiteter, ledger och v22audit
  är oförändrade (`actionable nej · notiser nej`). 135 backendtester + bygge
  gröna; verifierat i browser på desktop + 390 px utan sidscroll.
  Del (2), immutable PIT-facit för poolspelen, är påbörjad: **PH0-auditen är
  klar** (`docs/ph0-kallaudit-2026-07-24.md` + JSON; skript
  `backend/scripts/ph0_kallaudit.py`). Nyckelfynd: result/streck/omsättning
  finns i API:t hela vägen till 2013 (Stryktipset #4267, exakt gräns), inga
  429 vid 0,35 s takt; aktuella odds är flyktiga → rörelser finns BARA i de
  86 lokalt observerade omgångarna (`observed_pit`); `startOdds` når ~2022
  och är osemantiserad; API:ts drawState är korrekt även när lokala
  `draws.state` fryst. **PH1 är GENOMFÖRD 2026-07-24** (grönt ljus via "kör
  vidare med backloggen"): `app/pool_settlement.py` + fyra append-once-tabeller
  (kanon-hash, ingen tyst overwrite, journal med retrybara statusar),
  migration + backup + backfillskript (se `docs/db-atgarder.md`), 10 nya
  tester, framåtriktad settlement i snapshotvarvet och läs-API
  `/api/pool/history`. Full backfill körd: **8 278 omgångar, alla fem
  produkter tillbaka till januari 2013** (API:ts arkivhorisont), 76 554
  matchfacit, 14 476 utdelningsnivåer, 0 fel/divergenser — detaljer i
  `docs/db-atgarder.md`. `startOdds` sparas rått men är SPÄRRAT för analys
  tills semantiken verifierats. Äldre API-bakfill får bara ge finalvärden,
  facit och utdelning, aldrig fabricerad rörelse. **PH2 + PH3 är också
  GENOMFÖRDA 2026-07-24** (`docs/db-atgarder.md`): PIT-dataset `pit-v1`
  (256 horisontrader över 98 observerade omgångar, enbart observed_pit,
  no-backfill-regeln kodad), framåtriktad omsättnings-/jackpottserie
  (`pool_draw_snapshot`), och systemledgern med FÖRREGISTRERAD
  benchmarkmatris (primär `ev50-medel-vw50` + två sekundära) som fryser
  byggarens konkreta rader vid T−3h/T−20min i varvet och settlar mot
  riktig utdelning — champion = dagens byggare, `/api/pool/systems`.
  **PH4-analyspasset är KÖRT 2026-07-24** (`docs/ph4-analys-2026-07-24.md`,
  läsande, ingen runtime-ändring): folket överstreckar favoriter i alla fem
  produkter (65–70 %-streck träffar 56–60 %); **κ>1 överallt** (2013–2026:
  1,04–1,29; 2024+: 1,02–1,11 — medvinnarna är FLER än oberoende-antagandet,
  dagens EV är optimistisk i medvinnartermen); folkkorrelationen är U-formad
  (fetare svansar — systemspel täcker skräll- och folkfacit bättre än
  mitten); ablationerna (34 topptipsomgångar walk-forward) slår INTE rå
  devigad marknad — endast streckrörelse har negativt punktestimat (KI över
  noll, hypotes). FÖRREGISTRERAD GATE: ≥40 out-of-time-omgångar efter
  2026-07-24 med hela KI90<0 per produkt; challengers (nivå-κ under toppen,
  svansjusterad P_folk) ska slå champion i PH3-ledgern före runtime.
  **Codex-eftergranskning åtgärdad 2026-07-24:** PH0/`pit-v1` hade blandat
  senaste värdeförändring med senaste lyckade observation. Ny
  `pool_market_capture` skriver därför varje lyckad SvS-/Pinnacle-läsning
  även när värdet står still; `pit-v2` kräver presence + timingtolerans och
  bakfyller aldrig v1. PH3 räknar nu kontrafaktisk egen-vinnarutspädning,
  rollover med noll officiella vinnare blir okänd ROI, och rapportering/gate
  sker per produkt × config × horisont enbart på timely+lösbara rader.
  Jackpot har explicit endpointproveniens utan `draw.fund`-fallback.
  Forwardmanifestet `docs/pool-ph4-forward-manifest.json` fryser kandidat d
  och börjar scoring 2026-07-25; development kan inte räknas mot de 40
  omgångarna. Första livevarvet gav 212 presence-rader men korrekt 0
  `pit-v2`-horisonter (cutoffs får inte bakfyllas). Full rapport:
  `docs/pool-pit-v2-2026-07-24.md`. **Ingen runtime-modell ändrad.**
  Slutverifiering: 163 backendtester, frontend production build och
  produktions-DB:s integritetskontroll är gröna.
  Kvar: låt v2/PH3 växa, kontrollera första horisont/frysning/settlement,
  `startOdds`-semantikverifiering och gate-omprövning först vid volym.
  Överlämning och arbetsordning:
  `docs/overlamningar/overlamning-till-claude-2026-07-24.md`.
- **UI v3-experiment levererat 2026-07-24 (Samans beställning):** ny
  gränssnittsversion i `frontend/src/AppV3.jsx` + `AppV3.css` med växel —
  klassiska v2-vyn är orörd och default; ✨-knappen i v2-headern öppnar v3,
  "Klassisk vy" går tillbaka (val i localStorage `svs_ui_version`, växling
  laddar om sidan; kupong/omgång/inställningar delas via `svs_state` åt båda
  håll — verifierat med 128-raderskupong genom hela rundresan). v3 = fyra
  vyer: **Idag** (nästa spelstopp med spelvärde/jackpot per spel, topp-
  värdespel, rörelseradar, forskningsligornas status, signal-facit per
  primärgrupp, historikfacit-ingång), **Poolspel** (v2:s analystabell/
  byggare/kupong/sharp/steam/CLV återanvända i stegflöde 1-2-3),
  **Oddset** (samma OddsetView) och **Historik** (settlementlagret: KPI:er,
  omsättnings-sparkline, expanderbara omgångar med nivåer + matchfacit +
  slutstreck). Desktop + 390 px utan sidscroll, teal-accent skiljer
  versionerna åt.
- **WP9c team-events klar (2026-07-17):** Sofascore-lagflödet samlar nu alla
  tävlingar per aktivt lag med provider-ID, tournament, första/senaste
  observation och basarena. 94 lag/94 arenor, 94 lyckade captures och 3 329
  unika matcher i 24 tävlingar backfillades. Alla 48 kommande källligamatcher
  hade komplett exakt/aliasverifierad vila, 7/14/30-dagars belastning och
  basarena-reseproxy. Backfillens `first_seen_at` är 2026-07-17 och kan därför
  aldrig bli historiskt promotionsbevis. **Ej inkopplat i dagens tipsmodell;**
  endast nya tidsenliga captures ingår i V2.2:s isolerade forskningslager. Rapport:
  `docs/wp9c-team-events-2026-07-17.md`.
- **Alt-linjelagret (steg-upp 2026-07-20, Samans beställning):** sharpens ALLA
  Ö/U-/AH-/hörnlinjer sparas nu (`oddset_sharp_alt`, samma två API-anrop som
  förut) och värdemotorn jämför på BOKENS exakta lina via alt-linjen när
  huvudlinorna skiljer — samma-linje-regeln dödade tidigare 67 % av AH- och
  ~40 % av Ö/U-jämförelserna. Stängningen läser alt-lagret när huvudlinan
  flyttat (exakt-line-close i stället för censur). Rent marknadspris (grön väg,
  ingen modell); ny sharp-version `s-776ca0e0`. Första varvet: 1 238 alt-rader/
  38 matcher; Ö/U-jämförelser 66 (28 via alt), AH 38 (12), hörnor 6 (2).
  Facit-läge samma dag: sharp 1X2 +3,8 % close-EV på 50 stängda (Allsvenskan
  +3,7 %/16 matcher, MLS +6,8 %/12) — långt kvar till candidate (30 matcher/
  liga) men riktningen är rätt; modell-tiern fortsatt negativ = amber gör sitt
  jobb. Detaljer i `docs/db-atgarder.md`.
- **Facit-UI + alt-linje-efterkontroll (2026-07-23):** prognosledgern visar
  nu status som aktuella liga × marknad × tier × versionskort; tier-summan i
  signal-loggen är uttryckligen bara översikt och kan inte längre få ett
  missvisande ✓. Primärgrupper visar 50 flaggor/30 matcher/28 dagar samt en
  försiktig tidigaste candidate-prognos när stickprovet räcker; positiv undre
  KI-gräns måste fortfarande bevisas. Äldre signalversioner ligger kvar i
  detaljtabellen men räknas inte som aktuell insamling. Oddset-listorna visar
  en bästa värdeselektion/rörelse per match och kan sorteras på datum eller
  kvalitet/storlek. Efter tre drift­dygn hade `s-776ca0e0` 98 sharp-flaggor och
  52 jämförbara stängningar; 8 stängdes exakt på flagglinan trots flyttad
  huvudlina (5 Ö/U, 2 hörnor, 1 AH). DB 47 MB, integritet `ok`; 114 tester och
  frontendbygge gröna, desktop + 390 px verifierade utan konsolfel.
- **Drift-audit 2026-07-23:** v2-modulerna är kodmässigt märkta vilande och får
  inte återupptas utan ny hypotes + nytt fryst outer-manifest. 45-minutersvaktens
  flimmerrisk är mätt: 120/236 fullvarvsintervall på sju dygn var längre än
  45 minuter (median 51, max 63), främst för djuppriser utanför snabbfönstret.
  Gränsen ändras inte — gamla priser ska inte göras spelbara. Om UX-problemet
  märks blir nästa lösning en separat nedtonad ”senast sedd signal” utan
  Kelly/notis/logg/facit. Se `docs/flimmer-audit-2026-07-23.md`.

**2026-07-12 — Etapp 0 + Etapp 1 KLARA.**
Etapp 0: repo klonat från svs, portar 8002/5175/5181, eget venv, DB seedad, Oddset-flik.
Prober gröna; omtestning av "blockade" källor gav genombrottet **Sofascore-xG i
browser-kontext** (xG-risken struken). App-URL (Tailscale): `http://100.122.85.66:5175`.
Etapp 1: `app/kambi.py` + `app/oddset.py` (LEAGUES, Pinnacle-ligaindex, klubbnamns-
matchning, insamling med dedup), tabeller `oddset_matches`/`oddset_odds`,
`/api/oddset/matches` + `/api/oddset/refresh`, `cli.py oddset`, OddsetView (tidsordnad
lista, dagrubriker, liga-visa/dölj i localStorage, SvS + P-odds, AH/ÖU huvudlinor,
rörelsepilar med serie-tooltip). Verifierad i browser (desktop + mobil): 23 matcher,
11 med båda källorna korrekt ihopslagna (KFUM↔KFUM Oslo, HamKam↔Hamarkameratene).
launchd-plist + snapshot.sh (oddset + snapshot-smart) klara — EJ laddade: Saman kör
`cp backend/scripts/com.saman.spelkompisen.snapshot.plist ~/Library/LaunchAgents/ &&
launchctl load ~/Library/LaunchAgents/com.saman.spelkompisen.snapshot.plist`.
OBS: Kambis träningsmatch-listView är tom just nu (SvS lägger upp nära avspark) —
Pinnacle-only-matcher visas med P-odds tills dess. Rörelsepilar syns när serien växer.
Etapp 2 (samma dag): `app/oddset_value.py` — power-devigad Pinnacle = fair; edge =
fair × SvS-odds − 1; AH/ÖU bara på samma linje; P~ (härlett) visas med ° men loggas
ALDRIG i CLV. UI: 💰 Värdespel-panel (edges ≥2 % sorterade), gröna edge-pills i
tabellen, 🔥 steam-badge (devigade pp-skift 6/24 h, ≥3,5 markant / ≥6 stark),
📒 Signal-logg-rad (CLV: first/best per flagga, stängning = devigad Pinnacle före
avspark, close-EV i rapporten). ntfy-notiser: edge ≥3 % (💰) + 6h-steam ≥5 pp (🔥,
träningsmatch-caset), dedup i meta — **kräver NTFY_TOPIC i backend/.env (EGET topic,
inte svs:s) — EJ satt ännu = avstängt.** Starta-knappen fixad: installerar plisten
själv + laddar; launchd-jobbet är LADDAT och kör (verifierat).
Första riktiga fynden direkt: SvS 10.0 på Kalmar borta vs fair 7.78 (+28,6 %),
IFK Göteborg borta 4.10 vs fair 3.70 (+10,8 %) — loggade i facitet.
Etapp 3 (samma dag) — egen modell, allt amber-tier:
- **curl_cffi ERSATTE Playwright**: Sofascore-API:t svarar 200 med Chrome-TLS-
  imitation (`impersonate='chrome'`) — xG-hämtningen kör direkt i pipelinen,
  inget browserberoende. (Ny dep i requirements.txt.)
- `app/oddset_data.py`: football-data.co.uk bulk (SWE/NOR, säsonger ≥2024, 12h-
  throttle), Sofascore-xG + hörnor + resultat (6h-throttle, pacad 1.2 s/anrop,
  ~90 matcher/liga backfillade), ClubElo hela rankingen dagligen (SWE+NOR-filter).
  `merged_results()` kanoniserar Sofascore-namn till football-data-namnen och
  dedupar (annars splittras lag som djurgardens/djurgarden i fitten — hittad bugg).
- `app/oddset_model.py`: iterativ DC-fit per liga (att/def per lag, hemmafördel,
  tidsavklingning 240 d, effektiva mål = 0.65·xG + 0.35·mål), rho −0.13 (klubb-
  litteratur, refit i Etapp 5), MIN 8 viktade matcher per lag. Totalnivån ankras
  mot devigad sharp Ö/U-linje när Pinnacle finns (bisektion på skalfaktor,
  bevarar modellens styrkeförhållande). Sanity: modell 1.49/5.29/7.04 vs
  Pinnacle 1.38/5.48/7.02 (Hammarby–Kalmar); prediktioner + Elo även för nästa
  omgång INNAN Pinnacle öppnat.
- UI: 🧪 Modell-toggle (localStorage), amber M-rad under P-raden, amber-pill vid
  modell-edge ≥5 % (högre ribba än sharp), Elo/μ i tooltip på matchnamnet.
  Modellen är UTANFÖR värdelistan och CLV-facitet (vm-metodregeln).
- `cli.py modeldata` tvingar datauppdatering; insamlingen kör refresh_all throttlat.
**Etapp 4 SKIPPAD (Samans beslut 2026-07-12):** nyheter/lineups som egen funktion
tillför inte — det vi jagar är ODDSRÖRELSEN när lineups släpps, och den fångas
redan av steam-flaggan + ntfy (Etapp 2). Bevaka inte nyheter.

**Etapp 5 KLAR (2026-07-12)** — `app/oddset_backtest.py` + `cli.py oddsetbacktest`:
walk-forward mot Pinnacle-STÄNGNING (football-data PSC), fit endast på matcher före
resp. matchdag, eval 2024-07→ (n=351 Allsvenskan, 330 Eliteserien). **Domen:**
- Allsvenskan: modell-logloss 1.029 vs marknadens 1.010 — nästan marknadskvalitet;
  optimal blandvikt w=0.1; beslutsregel-ROI −1..−2 % mot Pinnacle-pris, ±0..+1 %
  mot bästa pris. Imponerande för ren DC, men INTE bättre än sharpen.
- Eliteserien: klart sämre (0.991 vs 0.958, w=0, ROI −11..−15 %) — giftig som
  spelregel. Amber-status är alltså RÄTT och kvarstår; grön = sharp-ankrat förblir
  enda spelbara signalen. Obs: backtestens säsonger saknar xG (Sofascore täcker
  bara nuvarande) — live-modellen med xG-viktning kan vara något bättre.
- **rho REFITTAD: −0.01** (grid-minimum i BÅDA ligorna; klubblitteraturens −0.13
  överkorrigerar — samma mönster som vm fann för landslag). DC_RHO_CLUB uppdaterad.
- Kalibreringstabellen ser sund ut (deciler pred ≈ verklig träff ±3 pp).

**Samma pass (Samans önskemål):**
- **Expekt** tillagd som sidobok: Kambi-operatör `expektse` (verifierad — samma
  event-id:n som svenskaspel, trivial matchning). `BOOKS`-listan i oddset.py;
  1X2 sparas som source `expekt`; värdemotorn räknar edge mot BÄSTA bok-odds och
  posten säger vilken bok (💰-listan: "@ 15.00 hos Expekt"). ATG (`atg`) verifierad
  och kan läggas till som en rad till i BOOKS.
- **Altenar VÄNTAR**: deras API kräver operatörens `integration`-namn (webdemo/
  pixelbet gav 400; sb2.altenar.com svarar ej). Behöver veta VILKEN Altenar-sajt
  Saman spelar hos — då är det en BOOKS-rad + liten klient.
- **Hörnor tillagda**: Pinnacle hörn-specials (units='Corners', barn-matchup →
  förälder, huvudlinje) + Kambi "Antal hörnor" → market `cor`, egen kolumn i UI,
  med i värdemotorn (samma-linje-regeln). Verifierat live: P och SvS båda på
  9.5/10.5 för dagens matcher.
- **Live-skydd**: startade matcher sparas ej (odds), värderas ej, modelleras ej —
  och 54 live-förorenade rader städades ur DB (räddade rörelseserierna).
- **Översikts-UI**: ℹ-förklaringspanel (vad raderna/pillsen/pilarna/🔥 betyder, vad
  som är spelbart vs spaning, backtest-domen inbakad), 🧪-amber-lista med modell-
  avvikelser under 💰-listan, bok-namn i värdelistan, backtest-ärlighet i tooltips.
**Senare samma dag:**
- **Betinia (Altenar) LÖST**: `integration=betinia` mot
  `sb2frontend-altenar2.biahosted.com/api/Widget` — GetSportMenu → soccer=66,
  champ-id:n Allsvenskan **3537**, Eliteserien **3458**, Superettan **4825** (!).
  `app/altenar.py`; BOOKS har nu expekt + betinia; matchning fuzzy namn+avspark.
- **Expekt ÄR Kambi, bekräftat**: LeoVegas Group (inkl. Expekt) kör Kambi Turnkey
  t.o.m. 2027 (Kambi-pressrelease). `expektse`-flödet = produktionsodds.
- **Live-flagg-sanering**: 14:52-körningen (före live-skyddet) hann flagga live-odds
  mot förmatch-fair (+112 % "edges") — 4 rader raderade; guards finns nu i BÅDE
  collect (inga live-sparningar), attach_value och attach_model. Kvarvarande facit
  är rent (2 äkta stängda flaggor, båda positiva).
- **Modellens forward-logg**: modell-edges ≥5 % loggas som tier='model'
  (market 'm1x2'), notifierar aldrig, egen rad i 📒-panelen. Grönt-kriteriet
  nedan avgörs av denna logg.
**Nästa:** se "Modellplan" nedan; Superettan som egen flik (Altenar 4825 + Pinnacle
+ Kambi-väg finns); hörn-modell på Sofascore-datat.

**Rörelse-radarn + OBOS-ligaen (2026-07-12 kväll):**
- **📈 "Största rörelserna"-panel** i Oddset-vyn: största devigade Pinnacle-skiften
  (6/24 h, ≥1,5 pp, sorterade) över ALLA ligor oavsett flikfilter (träningsmatch-
  caset får inte missas). Varje rad visar P-oddsets väg + om någon bok står kvar
  på gamla priset (grön pill = agera). Startade matcher exkluderas.
  Verifierad live direkt: GAIS +3,5 pp/6h med "Expekt kvar på 1.87 (+2%)";
  Yverdon–Sion (träningsmatch) flyttade 8,2 pp/6h.
- **Steam-fallback**: _probs_at använder äldsta punkten när serien är yngre än
  fönstret men äldre än halva (skift på kortare tid = starkare signal; annars
  är steam blind tills 6/24 h-historik samlats — hittad när radarn var tom).
- **OBOS-ligaen tillagd**: Pinnacle 2331, Kambi `football/norway/obos-ligaen`,
  Sofascore ut 1420; FIT_POOLS: Norge-pool (Eliteserien + OBOS) — samma grepp
  som Sverige-poolen, riktat mot Eliteseriens svaghet (nykomlingar). Ingen
  Betinia/Altenar-champ för OBOS. Backfill av resultat/xG kör i bakgrunden.

**Parmarknaderna kompletta (2026-07-12 kväll, Samans önskemål):**
- **Rörelser på AH/ÖU/hörnor**: punktserierna bär nu LINJEN; UI visar pilar för
  prisrörelse på nuvarande linje + ⇄-märke när själva linjen flyttats (ofta
  starkare signal än priset) — för både SvS och Pinnacle. Serie-tooltip med
  [linje] odds per punkt.
- **Modell på AH/ÖU**: `pair_fair` prisar båda sidor vid SvS:s linje ur DC-
  matrisen (push på hellinjer, kvartslinjer som split — asiatiska regler).
  M-rad i cellerna + amber-pill ≥5 %; AH bär modellens egen supremacy (kan
  avvika på riktigt), ankrad ÖU ligger nära sharpen per konstruktion (edgen
  mäter mest bokens marginal — dokumenterat i tooltip). AH/ÖU-avvikelser med
  i amber-listan och forward-loggas som market mah/mou (facit per marknad).
- **Ridge-shrinkage i fitten** (att/def ^0.98 per iter): skydd mot skala-drift
  i svagt kopplade pool-subgrupper. Sanity-backtest: logloss 1.0229 vs 1.0216
  (brusnivå), ROI oförändrad/bättre — behållen.
- **OBOS-datat**: Sofascore-id 1420 visade sig vara HANDBOLL (48–19-resultat
  i fitten — base exploderade till 29 och avslöjade det), 28937 volleyboll;
  rätt id är **ut 22 "Norwegian 1st Division"** (verifierad: riktiga lag + xG
  finns). 370 handbollsrader utrensade, ombackfill körd. Läxa inskriven i
  oddset_data: verifiera ALLTID sporten på Sofascore-id:n.

**UI 2.0 + kalibrering (2026-07-12 kväll, Samans 5 punkter + mer):**
- **Spelkort med mänskliga etiketter**: "2 · Halmstads BK @ 14.00" i stället för
  "1X2 2" (tecknet smälte in i marknadsnamnet), "Degerfors +0.5 AH", "Under 3.5 mål".
  `selLabel()` används i kort, radar, amber-lista.
- **¼-Kelly på korten** (bank-input i panelhuvudet, localStorage svs_oddset_bank).
- **Matchdetalj vid klick**: 3 odds-grafer (SvS grön/Pinnacle blå per tecken),
  parmarknadsserier med linjer, modell-μ/fair/T/Elo, matchens alla loggade flaggor.
- **Signal-loggen som tabell**: klick på 📒-raden → full tabell (flagga, bok, odds,
  edge, bäst, stängnings-EV, tier).
- **🎯 Bara signaler**-läge (filtrerar tabellen till matcher med någon signal).
- **🔔 Larm-historik**: ALLA triggade larm loggas nu i meta (JSON med sent-flagga)
  även utan NTFY_TOPIC ("ej pushad") — /api/oddset/notices + panel.
- **Info-städning**: all förklaringstext borta från ytan — ℹ-prickar (hover) per
  panel + legenden som full referens.
- **Temperatur-kalibrering (steget mot icke-amber)**: `cli.py oddsetcalibrate`
  fittar T per liga på walk-forward-prediktioner (hela målmatrisen p^(1/T)) och
  sparar i meta; attach_model tillämpar live (Superettan/OBOS ärver pool-huvud-
  ligans T). Resultat: **Allsvenskan T=1.0 (redan välkalibrerad!), Eliteserien
  T=0.85** (underkonfident — skärpning förbättrar logloss 0.981→0.980).
  Kvar mot grönt: forward-loggens facit (M3-kriteriet ≥50 stängda, positivt snitt).

**Mer modelldata — utredning + Sofascore-frånvaro (2026-07-12 sen kväll):**
- **Opta (performfeeds)**: vm-outleten är scopad till VM-flödena — 403 på
  tournamentcalendar/authorized. Stängd väg för våra ligor utan ny outlet-nyckel.
- **allsvenskan.se**: wp-json ger 403 (botskydd). Flashscore: feed svarar men
  odokumenterat teckenprotokoll och inget vi saknar (resultat/xG/hörnor har vi
  bättre via Sofascore). Båda nedprioriterade.
- **Den verkliga guldådern: Sofascore /event/{id}/lineups** — strukturerade
  FRÅNVAROLISTOR (missingPlayers med orsakskod) + bekräftade elvor, gratis från
  källan vi redan kör. `refresh_absences` (2h-throttle, matcher <48 h, pacad):
  `oddset_absence_capture`/`oddset_absence_player` bevarar PIT-historik med
  spelar-ID/position; meta `oddset_abs:{match_id}` är senaste-kompatibilitet.
  🚑N-märke med spelarnamn/position i tooltip + ✓XI när elvorna bekräftats
  (= kolla radarn för sen sharp-rörelse!) + lista i detaljvyn. Verifierat live:
  första historikvarvet gav 75/75 spelare med ID+position. Orsakskoder verifierade
  mot råbeskrivningen: 0 annat, 1 skada, 11/12/13 kortavstängningar. Nästa steg
  när data samlats: viktad frånvaro-styrka in i modellen (amber tills facit).
- **Buggfix**: .lgtag-CSS:en var scopad till tabellen — utanför den klistrades
  ligataggen mot lagnamnet ("SÖsters IF"). Nu global chip-stil.

**Kvalitetsviktning (2026-07-12 natt, Samans poäng):**
- **Värdesignaler väger nu edge mot oddsnivån**: kvalitet q = edge/(odds−1)
  (= Kelly-andelen). Samma edge är mycket skörare på höga odds — ett halvt
  procentenhets fel i fair blåser upp en 15.0-edge enormt (och backtestens
  ≥8 %-band var giftigt). Kort sorteras + nivåsätts på q (STARK ≥4 %, EDGE
  ≥2 %, SVAG ≥0,75 %; under golvet visas ingen pill), notiser triggar på
  q ≥1,5 % i stället för rå edge. Facit-LOGGEN förblir bred (edge ≥2 %
  oavsett odds) så vi kan mäta högoddsar-flaggornas verkliga utfall per band.
  Kvitto: Hammarby @1.33 +2,1 % toppar nu (q 6,4 %), Halmstad @14 +2,8 %
  försvann ur korten (q 0,2 %).
- **Frånvaro viktas efter spelarstatus**: refresh_absences hämtar säsongs-
  matcher + rating per saknad spelare (Sofascore player-statistics, pacad);
  🚑-siffran räknar bara etablerade (≥5 matcher eller okänd), marginella
  listas i tooltip som "— marginell". Verifierat: Marqués 8 m/6.84,
  Boman 11 m/6.65.
