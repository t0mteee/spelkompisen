# Databas-åtgärder (löpande logg)

**Processregel (granskningen runda 2, punkt 7):** varje manuell ändring av
`data/stryktips.db` sker via (1) backup i `backend/data/backups/`, (2) skript
eller dokumenterad SQL i repot, (3) post i denna fil. Ad-hoc-SQL utan spår är
förbjudet. Automatisk upptäckt av kända felmönster: `cli.py modeldata`
(identitets-audit: okopplade namn, datum-dubbletter med olika mål).

---

## 2026-12-22 — Ny tabell `pool_system_forecast` (poolmodell x5)

**Bakgrund.** Från x5 sparas modellens löfte (chans till full pott, typisk vinst och
väntat tillbaka) bredvid varje fryst testsystem, så att löfte och utfall kan jämföras i
måndagsrundan. Tabellen är ny och additiv: `CREATE TABLE IF NOT EXISTS` i
`app/storage.py`. Inga befintliga tabeller eller rader ändrades.

**Utfall.** Tabellen skapades av pool-ticken när den öppnade databasen med den nya
koden, alltså före backupen. Den var tom när backupen togs, så kopian innehåller all
äldre data oförändrad. **Backup** (backup-API):
`backend/data/backups/stryktips-2026-12-22T011903Z-fore-pool-x5.db`.
`PRAGMA quick_check` på kopian: **ok**.

---

## 2026-11-27 — Livespel 275 rättat på resultat ur öppna källor (körd 2026-11-27T01:08:24Z)

**Bakgrund.** Beslut driften-2026-11-27-livespel-275-saknar-resultat, val 1 ("Rätta spel
275 manuellt med resultatet från en öppen källa"). Spel 275 (Inter Club d'Escaldes–FC
Köpenhamn, Conference League 2026-11-26 20:00Z, Kambi-id 1028946453, under 2,5 @ 1,91,
50 kr, lagt vid minut 57 och 1–0) låg orättat och vakten larmade `livespel_orattat`:
`oddset_results` hade 17 Conference League-resultat för dagen men inte det här.
**Slutresultat 2–0** enligt ESPN (gameId 401915738), Flashscores matchrapport
(`/news/soccer-conference-league-inter-escaldes-fc-copenhagen-report-26-11-2026/CAKiuTYP/`)
och 365scores. Det stämmer med 1–0 vid spelet och med Kambis sista livepris (21:47:05Z:
under 2,5 @ 1,04, över @ 9,0, alltså två mål).

**Skript:** `backend/scripts/ratta_livespel_manuellt.py --spel 275 --resultat 2-0
--beslut driften-2026-11-27-livespel-275-saknar-resultat` (torrkörning gav vinst
+45,50 kr), sedan `--skarp`. **Backup** (backup-API):
`backend/data/backups/stryktips-2026-11-27T010824Z-fore-manuell-liverattning.db`.
**Utfall:** en rad i `spelai_live_result` (275, `vinst`, +45,5, settled_at
2026-11-27T01:08:24Z, nästa pris 3,0 @ 2026-11-26T21:17:26Z) och journalhändelsen
`live_rattat` (ref 1028946453, `kalla: manuellt`, beslutets id). Inga andra tabeller
ändrade; `oddset_results` orörd. Öppna livespel efteråt: 0. `PRAGMA integrity_check`:
**ok**.

---

## 2026-11-26 — Livespel 257 rättat på Samans verifierade resultat (körd 2026-11-26T06:23:00Z)

**Bakgrund.** Beslut driften-2026-11-26-livespel-257-orattat, val 2 ("Saman verifierar
slutresultatet och beslutar hur spelet rättas", kommentar "2-0"). Spel 257
(Atlético Madrid–Viking Stavanger, Champions League 2026-11-25 20:00Z, Kambi-id
1028943176, över 4,5 @ 2,65, 50 kr) låg orättat: matchen saknades i `oddset_results`
och stod `pending` i `oddset_matches`. Kambis sista livepriser (21:47Z: över 2,5 @ 3,65,
21:50Z @ 15,0) stämmer med två mål.

**Skript:** `backend/scripts/ratta_livespel_manuellt.py --spel 257 --resultat 2-0
--beslut driften-2026-11-26-livespel-257-orattat` (torrkörning gav förlust −50 kr), sedan
`--skarp`. **Backup** (backup-API):
`backend/data/backups/stryktips-2026-11-26T062300Z-fore-manuell-liverattning.db`.
**Utfall:** en rad i `spelai_live_result` (257, `forlust`, −50,0, settled_at
2026-11-26T06:23:00Z, nästa pris 2,8 @ 2026-11-25T20:23:08Z) och journalhändelsen
`live_rattat` (ref 1028943176, `kalla: manuellt`, beslutets id). Inga andra tabeller
ändrade; `oddset_results` orörd. Öppna livespel efteråt: 0. `PRAGMA integrity_check`:
**ok**.

---

## 2026-10-24 — ATG-insamlingens tabeller för Big 9 (körd 2026-10-24T12:14:54Z)

**Bakgrund.** Beslut driften-2026-10-24-big9-atg (val 0): samla in Big 9 från ATG
och lägg Big 9 som produkt på facitsidan. Två nya append-only-tabeller
(`atg_offering_capture`, `atg_round_observation`, fyra triggrar) och nyckeln
`facit_start_big9` i `spelai_state`. Inga befintliga tabeller rörs.

**Skript:** `backend/scripts/migrera_atg.py` (idempotent, prövat två gånger på en
temporär databas). **Backup** (backup-API):
`backend/data/backups/stryktips-2026-10-24-fore-atg.db`. **Utfall:** tabellerna
skapade, 4 triggrar, `facit_start_big9` = 2026-10-24T12:14:54Z. Skyddade antal
oförändrade (snapshots 424 523, sharp_snapshots 118 367, draws 371,
pool_draw_settlement 8 534, pool_event_settlement 78 797, pool_system_ledger
5 274, spelai_input 124, spelai_pool_proposal 402). `PRAGMA integrity_check`:
**ok**. Första hämtningen 12:15:12Z (`cli.py atg`): 104 omgångar (BIG9 101
FINALIZED och 2 CANCELED, SP96 1 SELL_OPEN), 104 observationer.

---

## 2026-10-04 — Oddsets PSG-par (körd 2026-10-04T08:32:12Z)

**Bakgrund.** Svenska Spel skriver `PSG` och Pinnacle `Paris Saint-Germain`.
Likheten 0,27 höll isär alla PSG-matcher sedan augusti, även inom listfönstret.
Saman beslutade 2026-10-04 att rätta det. Källkopplingens eget alias
(`oddset.ODDS_LINK_ALIASES`) kopplar nya PSG-matcher. De tre redan delade
kommande paren slås ihop med samma skript som 2026-10-03
(`backend/scripts/migrera_oddset_identitetspar.py`), samma regler, backup först
och snapshot-jobbet stoppat.

**Torrkörning 2026-10-04T08:23:01Z** (med aliaset): 3 par (alla "ena laget"),
0 överhoppade, 71 oddsrader att flytta, 0 modellflaggor. Plan:
`docs/oddset-identitetspar-plan-2026-10-04-psg.json`.

**Körd 2026-10-04T08:32:12Z** efter driftsättningen av `e3f9507` (08:30:11Z).
Snapshot-jobbet var vilande och urladdat 08:32:04–08:32:21Z; inget varv
avbröts. Torrkörningen 08:32:04Z gav samma 3 par som planen. Backup:
`backend/data/backups/stryktips-2026-10-04T083212Z-fore-oddset-identitetspar.db`.
Utfall: **3 av 3** par sammanslagna. `oddset_matches` gick från **3 768 till
3 765**. `oddset_odds` var oförändrat (902 097 i backupen), varav **80 rader
flyttade** (svenskaspel 50, expekt 16, smarkets 14). `oddset_sharp_alt` och
`oddset_matchbook_liquidity` hade 0 rader på SvS-id, och inga modellflaggor
fanns där. Skriptets `moved_rows` (366 odds, 1 316 sharp_alt) är raderna på
hela paren före, inte de flyttade. `PRAGMA integrity_check`: **ok**.
Identitetskonflikter: 0. Driftvaktens kontroll H visade 0 delade par efteråt
(vakt-v3, 08:33:03Z).

---

## 2026-10-03 — Oddsets identitetspar (körd 2026-10-03T20:46:40Z)

**Bakgrund.** `oddset.collect()` länkade bara mot rader inom listfönstret
[nu−12 h, nu+10 d]. Matcher som Pinnacle och Svenska Spel listade mer än tio
dygn före avspark, i olika varv, fick en `pin:`- och en `svs:`-rad, och de
write-once käll-id:na höll isär dem. Koden är rättad (`link_cands`). Analys och
tabeller: `docs/overlamningar/overlamning-2026-10-03-oddset-identitet.md`.

**Skript.** `backend/scripts/migrera_oddset_identitetspar.py`. Utan `--kor` är
det en ren läsning (`mode=ro`) som skriver en plan. `--kor --plan <fil>` tar en
onlinebackup med SQLite:s backup-API till
`backend/data/backups/stryktips-<UTC-tid>-fore-oddset-identitetspar.db`. Den
slår ihop bara de par i den granskade planen som fortfarande uppfyller
reglerna: samma liga, avspark högst 15 min isär och mellan nu + 49 h och
2026-10-31, insamlingens egen förstalänk, minst ena laget strikt lika, lika
truppmarkörer, entydigt och inga referenser utanför `oddset_odds`,
`oddset_sharp_alt` och `oddset_matchbook_liquidity`. Pinnacle-raden är kanon.
Kambi-id, Kambis namn och oddshistorik flyttas dit, och SvS-raden tas bort.
Amber-modellflaggor i `oddset_value_log` lämnas på sitt gamla id. En transaktion;
antal, samtidiga prisvarianter och kvarvarande par kontrolleras före commit,
`integrity_check` efter. Tester: `tests/test_migrera_oddset_identitetspar.py`.

**Torrkörning 2026-10-03T10:33:33Z.** 170 par (exakt 120, ordmängd 29, ena
laget 21), 0 överhoppade, 2 380 oddsrader att flytta, 60 modellflaggor i 43
par lämnas kvar. Plan: `docs/oddset-identitetspar-plan-2026-10-03.json`.
De 138 passerade paren berörs inte; deras WP5-, V2.2- och frånvarocaptures
finns på båda raderna.

**Körd 2026-10-03T20:46:40Z** efter Samans godkännande samma kväll, i
produktionscommit `77bc50d` (driftsatt 20:45:28Z). Snapshot-jobbet var vilande
och urladdat 20:46:35–20:47:21Z; inget varv avbröts. Torrkörningen 20:46:26Z
gav samma 170 par som den granskade planen. Backup:
`backend/data/backups/stryktips-2026-10-03T204640Z-fore-oddset-identitetspar.db`
(895 MB). Utfall: **170 av 170** par sammanslagna. `oddset_matches` gick från
**3 934 till 3 764**. `oddset_odds` var oförändrat **898 318**, varav 2 805 rader
flyttade (svenskaspel 1 805, expekt 754, smarkets 186, ninjacasino 60).
`oddset_sharp_alt` och `oddset_matchbook_liquidity` hade 0 rader att flytta. 88
amber-modellflaggor i 44 par ligger kvar på sina gamla SvS-id.
`PRAGMA integrity_check`: **ok**. Efterkontrollen visade 0 par kvar i
torrkörningen, 170 Pinnacle-rader med Kambi-id, 0 rader kvar på SvS-id och 0
identitetskonflikter (`Storage.oddset_identity_conflicts`) på de sammanslagna
raderna.

---

## 2026-10-01 — spel-ai-kompisens facitsida (`spelai_*`, körd 2026-10-01T19:34:31Z)

`backend/scripts/migrera_spelai.py` skapar tolv additiva tabeller
(`spelai_state`, `spelai_event`, `spelai_input`, `spelai_pool_proposal`,
`spelai_pool_result`, `spelai_run`, `spelai_inbox`, `spelai_inbox_answer`,
`spelai_played`, `spelai_live_price`, `spelai_live_bet`,
`spelai_live_result`), deras index och 24 append-only-triggrar (UPDATE och
DELETE avbryts) i EN transaktion, efter en onlinebackup med SQLite:s
backup-API till `backend/data/backups/stryktips-<datum>-fore-spelai.db`.
Skriptet kontrollerar att antalet rader i `snapshots`, `sharp_snapshots`,
`draws`, `pool_draw_settlement`, `pool_event_settlement` och
`pool_system_ledger` är oförändrat, skriver `facit_start` i `spelai_state`
första gången (fönster som öppnat före den räknas aldrig som missade) och kör
`integrity_check`. Idempotent; inga befintliga rader rörs och inget bakfylls.
`Storage` skapar inte tabellerna — läsvägarna svarar tomt tills migreringen
körts. Provkört mot en temporär kopia av produktionsdatabasen 2026-10-01
(12 tabeller, 24 triggrar, skyddade antal oförändrade). Se
`docs/spelai-facit.md`.

**Körd 2026-10-01T19:34:31Z** efter merge av `claude/spelai-facit` till main. Backup: `backend/data/backups/stryktips-2026-10-01-fore-spelai.db`. `facit_start` = `2026-10-01T19:34:23Z`. `integrity_check`: ok (spelai-schema-v1).

---

## 2026-09-21 — separat Ö/U-reservjournal

`backend/scripts/migrera_pool_reserve.py` skapar `pool_reserve_quote` och
ett index efter SQLite-onlinebackup till ett nytt namn under
`backend/data/backups/`. Inga gamla odds eller captures ändras/bakfylls.
Körd på servern efter kodcommit `471f511`. Backup:
`backend/data/backups/fore-pool-reserv-20260921-471f511.db`.
Resultat: `integrity_check=ok`, `backfilled=0`. Journalen var tom vid första
kontrollen före nästa ordinarie poolvarv; det är inte bevis på oddstäckning.

---

## 2026-09-14 — `pool_match_diagnostic` (additiv diagnostiktabell)

Ny tabell i schemat (`CREATE TABLE IF NOT EXISTS`, skapas av `Storage` vid
start). Ingen befintlig rad rörs, ingen migrering, ingen backup behövd.
Innehåll: när poolmatcharen säger `not_listed` sparas den närmaste
Pinnacle-kandidaten med sidopoäng, kombinerat mått och antal varv den var
närmast (upsert på produkt/omgång/event/kandidat). Skrivs av
`sharp_service.collect_pinnacle`, läses av ingen serie — bara av
täckningsrapporten och människor. Beslut e i
`docs/overlamningar/overlamning-2026-09-13-pooltackning.md`.

---

## 2026-08-31 — point-in-time-totaler för poolens X-risk

**Additiv migration körd i produktion:**
`backend/scripts/migrera_pool_totaler.py`. Spelkompisens backend-, frontend-
och insamlingsjobb stoppades kontrollerat före migreringen och startades igen
efter frontendbygget. Inga andra projekt berördes.

Skriptet skapade SQLite-onlinebackupen
`data/backups/stryktips-2026-08-31-fore-pool-totaler.db`, lade till kolumnerna
`total_line`, `over_odds` och `under_odds` i `sharp_odds` samt skapade den
append-only-tabellen `sharp_total_snapshots`. Produktionsutfall:
`backup_created=True`, tre kolumner tillagda, 0 historiska rader bakfyllda,
0 initiala total-snapshots och `integrity_check=ok`. Noll rader är avsiktligt:
bara totaler som faktiskt observeras från och med driftsättningen får sparas.

Efter migreringen byggdes produktionsfrontend på servern och samtliga fyra
Spelkompisen-tjänster startades. `/api/health` svarade `ok`, poolkontrollen
hade 0 problem och `/api/pool/mathmax` exponerade de aktiva
`mathmax-v2-dr1-b39366-*`-konfigurationerna. Driftsatt kodcommit:
`2ea3f3f`.

---

## 2026-08-18 — fler-källors livepris per radarsignal

**Additiv migration körd i produktion:**
`backend/scripts/migrera_live_signal_quotes.py`. Spelkompisens backend-,
frontend- och insamlingsjobb pausades före `git pull`; inga andra projekt
berördes. Skriptet skapade en konsistent SQLite-backup i
`data/backups/stryktips-2026-08-18-fore-live-signal-quotes.db`, därefter den
tomma append-only-tabellen `oddset_live_signal_quote`. Tabellen sparar en rad
per signal och tillfrågad källa; historiska priser bakfylls inte.

Migrationen validerar exakt schema, primärnyckeln `(signal_id, source)`,
främmande nyckel till `oddset_live_signal`, `PRAGMA integrity_check` och
`foreign_key_check`. Produktionsutfall: backup skapad, tabell skapad med 11
kolumner och 0 start-rader, `integrity_check=ok`, 0 foreign-key-fel. Efter
migrationen passerade 742 backendtester, 12 frontendtester, lint och bygge;
samtliga pausade Spelkompisen-jobb startades igen och `/api/health` svarade
`ok`. Tabellen var fortsatt 0 rader direkt efter drift, som väntat före v10:s
första nya signal — ingen historik rekonstruerades.

---

## 2026-08-10 — poolens lagstyrke-shadow (additiv, tom forwardtabell)

**Backup:** `data/backups/stryktips-2026-08-10-fore-pool-strength-shadow.db`
(`sqlite3.backup()`, skapad innan någon skarp capture).

**Skript:** `scripts/migrera_pool_strength_shadow.py` (idempotent).

Ny tabell `pool_strength_shadow_capture` har 28 kolumner och primärnyckel
produkt × omgång × horisont × event × shadowversion. Den lagrar Pinnacle,
modell, 90/10- och 80/20-vektorer vid verkliga h24/h3/m20-observationer.
Ingen historik bakfylldes. Första produktionsläget är därför **0 rader**.

Processavvikelse, öppet dokumenterad: tabellen hann skapas tom av
`Storage.__init__` när den nya schemakonstanten verifierades, innan det
dedikerade migrationsskriptet kördes. Ingen capture eller annan datamutation
hade skett. Backupen togs därefter före första möjliga skarpa capture och
migrationen validerade den redan existerande tabellens exakta schema/PK.
Skyddade radantal var oförändrade: `snapshots` 132 249,
`sharp_snapshots` 42 838, `pool_event_settlement` 76 938 och
`pool_system_ledger` 357. `PRAGMA integrity_check=ok` och
`foreign_key_check` gav 0 fel. Framtida nya scheman ska migreras innan någon
produktions-`Storage()` öppnas.

---

## 2026-08-10 — xG-luckor återhämtade utan nya matcher

**Backup:** `data/backups/stryktips-2026-08-10-fore-xg-luckor.db`
(`sqlite3.backup()` före första skarpa körningen).

### Orsak och kodfix

`oddset_sofa_seen:<event-id>` sattes efter ett lyckat event/resultatanrop även
när statistik-endpointen svarade 200 men ännu inte innehöll xG. Alla senare
varv hoppade över eventet för alltid. Dessutom avbröt `refresh_xg` en säsong
så fort den nyaste sidan bara innehöll redan kända resultat, trots att äldre
sidor kunde innehålla luckor.

`MODEL_DATA_VERSION` är nu 5. Ett lyckat men xG-tomt svar får en beständig
retrymarkör och kontrolleras igen; 404 återförsöks och endast 410 är terminalt. En fullständig
provider-xG-rad hoppas fortfarande över. Sidbläddringen fortsätter till
källans slut/hårda sidgräns. Bakfyllningsskriptet använder samma
identitetsordning som modelläsningen: exakt kanonnamn vinner före alias. Det
rättade tre IFK Göteborg-matcher som ett gammalt alias annars mappade bort.

### Skarp bakfyllning

`scripts/backfill_xg_ligor.py` kördes med `--skarpt` mot redan kända resultat.
En rad fick bara fyllas när liga, verifierad lagidentitet, datum ±1 dygn och
normaltidsresultat gav exakt en träff. Inga nya matcher importerades och
befintlig provider-xG skrevs inte över.

| Liga | xG före | xG efter | senaste säsong efter |
|---|---:|---:|---:|
| Allsvenskan | 584/609 | **608/609** | **125/125** |
| Superettan | 599/630 | **628/630** | 141/142 |
| OBOS-ligaen | 597/623 | **617/623** | 132/135 |
| MLS | 1092/1331 | **1102/1331** | **269/269** |

Totalt återställdes **83 xG-par**. Matchantalen var exakt oförändrade i varje
liga och `PRAGMA integrity_check` gav `ok` efter samtliga körningar.

Den sista färska Superettan-matchen och först fyra färska OBOS-matcher matchades
även entydigt mot Flashscore, men ingen av de två leverantörerna publicerade
xG för dem. Vid nästa Sofa-retry hade Sogndal–Bryne fått 0,79–1,39 och läkte
automatiskt. De återstående fyra (Sofascore 404 just nu; Flashscore matchad
men xG saknas) lämnas därför
öppet saknade; inga uppskattade värden skrivs som observationer. Samtliga
andra aktuella modellligor är 100 % kompletta. Äldre kvarvarande luckor är
Allsvenskan 1, Bundesliga 1, Eliteserien 1, Superettan 1, OBOS 2 och MLS 229;
modellen använder sin dokumenterade mål-fallback där, inte fabricerad xG.

V2.2:s datagenererande process ändrades och startar därför rent under
`docs/model-v2.2-multileague-forward-manifest-v7.json`; v6:s 19 rader/8
matcher ligger kvar orörda som historik.

**2026-08-12, ingen DB-skrivning:** Codex-granskningen fann att v7-manifestet
bar `s-ccdfecc0` (sharpens basversion) som `sharp_signal_version`, medan
prediction-ledgerns sammansatta version redan var `s-2f14f9a6`. Alla fyra
v7-rader (två matcher × h3/m20) föll därför stängt med
`sharp_source_version_changed`; noll var eligible. V8 börjar rent vid
2026-08-12T10:19:18Z med rätt signal-/baspar och den därav manifestbundna
featureversionen `f22-d6baf69c`. V7-raderna skrivs inte om och ingen
databasåtgärd behövs.

---

## 2026-08-07 — xG-bakfyllning för Europaligorna + skotska rader ur La Liga

**Backup:** `data/backups/stryktips-2026-08-07-fore-xg-backfill-europa.db`
(206 MB, `sqlite3.backup()` — konsistent ögonblicksbild, inte filkopia).

### Bakgrund

Saman upptäckte att Allsvenskan har xG tillbaka till 2024 trots att projektet
bara körts en säsong, och frågade varför Premier League saknar det. Svaret:
xG ÄR bakfyllt, via Sofascore (`oddset_data.xg_backfill`), och Europaligornas
tournament-id:n har hela tiden funnits i `SOFA_UT` (17/23/8/35). Nollan berodde
på att ligorna var `research_only` när insamlingen kördes.

Bakfyllning är tillåten här men inte för priser och signaler: **ett avgjort
resultat och dess xG är settlade fakta som inte ändrar sig.**
Observationstidsregeln gäller mätningar där tidpunkten är en del av mätningen.

### 1. Skotska matcher låg i La Liga (upptäckt under förberedelsen)

Namnkartläggningen visade att La Ligas kanoniska lagnamn innehöll `arbroath`,
`ayr`, `morton`, `partick`, `raith rvs`, `stenhousemuir` m.fl.

**Orsak — football-datas eget fel:** `mmz4281/2627/SP1.csv` serverar just nu
skotsk Championship. Filens EGEN `Div`-kolumn säger `SC1`. Fem matcher spelade
2026-08-01 (Ayr–Arbroath m.fl.) hade lagts in som `la_liga` med 5 tillhörande
statistikrader.

* **Kodfix:** `_fd_result_rows(..., div=...)` hoppar över rader vars `Div` inte
  matchar den förväntade koden. Källan avslöjar sig själv — vi ska lita på
  innehållet, inte på URL:en. Landsfilerna (`Country`/`League`) saknar `Div`
  och påverkas inte. Låst av två tester i `test_oddset_data.py`.
* **Städning:** `scripts/stada_fel_division_laliga.py --skarpt` tog bort
  5 + 5 rader. `la_liga` gick 765 → 760 resultatrader, vilket är exakt två
  fulla säsonger.
* Klubblistan är HÅRDKODAD i skriptet, inte härledd ur dagens data: ett
  engångsskript ska beskriva ett historiskt tillstånd (samma lärdom som
  `migrera_v22_research_identitet.py`, som tystnade när listan den läste
  blev tom).

### 2. Lagnamn kartlagda mot football-datas kanon

Torrkörning på en sida avslöjade att `Wolverhampton` inte kopplade alls, och
att närmaste kandidat var **`southampton` (0,67)** — under auto-tröskeln 0,75,
men marginalen till en felmerge var tunnare än den borde vara.

Sofascores `standings/total` per säsong användes som facit på vilka namn som
faktiskt förekommer. Två saknades helt (`wolverhampton` → `wolves`,
`athletic club` → `ath bilbao`) och 19 mergade redan på fuzzy ≥0,75. Samtliga
skrevs in explicit i `TEAM_ALIAS` — CLAUDE.md kräver att en godkänd fuzzy-länk
flyttas till alias-tabellen i stället för att ligga kvar som overifierad
automatik i varje audit.

Efter det: **0 fuzzy-länkar och 0 okopplade namn** i alla fyra ligorna.

### 3. Bakfyllningen

`scripts/backfill_xg_ligor.py --ligor <nycklar> --sasonger 3`, 3 säsonger,
14 sidor/säsong, 1,1 s mellan event (artighet mot delad gratiskälla).

Säkerhet: `oddset_save_result` är FÖRST-VINNER för xG/hörnor (se
2026-08-01-posten), så körningen kan bara FYLLA luckor — aldrig skriva över ett
värde som redan är modellindata. `_ingest_event` hoppar över event med
`oddset_sofa_seen`-markör, så skriptet är idempotent och kan avbrytas.

**RESULTAT — 61 minuter, mätt i den SAMMANSLAGNA vyn (`merged_results`), inte
i råtabellen:**

| Liga | matcher | xG före | xG efter | fuzzy | okopplade |
|---|---|---|---|---|---|
| premier_league | 760 | 0 (0 %) | **760 (100 %)** | 0 | 0 |
| serie_a | 760 | 0 (0 %) | **760 (100 %)** | 0 | 0 |
| la_liga | 760 | 0 (0 %) | **760 (100 %)** | 0 | 0 |
| bundesliga | 612 | 0 (0 %) | **611 (100 %)** | 0 | 0 |
| mls | 1 330 | 972 (73 %) | **1 091 (82 %)** | 0 | 0 |
| allsvenskan / eliteserien / superettan / obosligaen | — | — | oförändrat 96–100 % | 0 | 0 |

Matchantalen är OFÖRÄNDRADE, vilket är det viktiga kvittot: inga dubbletter
skapades, Sofascore-raderna mergade in i football-data-raderna. 760 är exakt
två fulla säsonger för de tre 20-lagsligorna och 612 för Bundesligas 18.

### 4. Falsk noll-xG och relegationsmatcher (upptäckt i körningens egen utdata)

Bundesligas utdata visade fyra matcher med `xg 0.0/0.0` — varav en 2–2. Det är
**samma fel som kopplade bort Sofascore som livekälla 2026-08-06**: providern
rapporterar 0.0 i stället för att utelämna, och en nolla ser ut som ett
mätvärde. I modellen är skillnaden stor — effektiva mål är 0,65·xG + 0,35·mål,
så en falsk nolla gör en 2–2-match till 0,7–0,7.

* **Kodfix framåt:** `_xg_is_measured()` förkastar xG-paret på två OBJEKTIVA
  kriterier — (1) båda exakt 0,00 i en spelad match, (2) ett lag som gjorde mål
  har xG 0,00 (aritmetiskt omöjligt: varje mål är ett avslut). Resultat och
  hörnor behålls. Låst av två tester.
* **Städning:** `scripts/stada_falsk_nollxg.py --skarpt` nollade xG på 5 rader
  (4 Bundesliga + MLS 2025-05-04 Sporting KC 1–0 med `xg_h = 0,0`).
* **Tre rader lämnades ORÖRDA** där det nollade laget inte gjorde mål
  (Cremonese–Pisa 3–0, Barcelona–Sociedad 4–0, Werder–Bayern 0–5). Osannolikt
  men möjligt. Att radera på osannolikhet i stället för omöjlighet vore att
  börja tycka till om datat.
* **Fyra relegationsmatcher borttagna:** Sofascore nästlar
  `Bundesliga, Relegation/Promotion Playoffs` under samma uniqueTournament (35),
  så playoff mot SC Paderborn 07 och SV 07 Elversberg följde med. De lagen
  spelar i 2. Bundesliga och kan omöjligt stå i Bundesligas tabell; de gav två
  lag med två matcher var i fitten. Bundesliga gick 616 → 612 = exakt två
  säsonger.
* **Ingen generell playoff-spärr infördes.** MLS slutspel spelas mellan
  MLS-lag och är legitim ligadata, och diskriminatorn är inte verifierad för
  alla ligor. Öppen fråga hellre än en gissning.

### Vad som INTE gjordes

Ingen liga lades till i `MODEL_LEAGUES`/`FIT_POOLS`. Det ändrar
`MODEL_PARAMS["pools"]` och därmed modellens `signal_version`, vilket delar
facitgruppen — en förregistreringsfråga, inte en sidoeffekt av en insamling.

Championship, Segunda, Serie B och 2. Bundesliga står kvar på 0 % xG: de finns
i `FD_SEASON_CODES` men saknar verifierat tournament-id i `SOFA_UT`. Ett id får
aldrig sökas fram utan att sporten verifieras — 1420 ("1. Divisjon") visade sig
vara HANDBOLL.

---

## 2026-08-01 (natt) — källordning: Flashscore primär, Sofascore alternativ 3

- **Ingen schema- eller dataändring** — men SKRIVSEMANTIKEN i
  `oddset_save_result` är ändrad och det påverkar all framtida statistik:
  xG och hörnor är nu **första observationen vinner**
  (`COALESCE(oddset_results.xg_h, excluded.xg_h)` i stället för tvärtom).
  Skälet: med Flashscore som primär källa och Sofascore som tredje skulle den
  gamla ordningen låta den som råkar skriva SIST vinna — och ett lagrat värde
  är modellindata i en pågående mätserie som inte får byta värde i efterhand.
  Luckor fylls precis som förut; bara omskrivning är borta.
- **Sofascores frånvarohämtning hoppar över** matcher där den primära källan
  redan skrivit en capture inom `ABS_TTL_H` (`oddset_absence_sources`,
  proveniens via `fs:`-prefixet). Annars hade den sämre källan blivit
  "senaste capture" och tagit över visningen.
- **Första varvet med ny ordning:** Flashscore skrev 39 frånvaromatcher,
  Sofascore hoppade över 19 och fyllde 8 kvarvarande. xG: 97 matchade,
  0 nya att fylla (allt redan gjort i förra körningen).
- **Efterkontroll:** 430 backendtester gröna (4 nya som låser
  först-vinner-semantiken och proveniensskillnaden).

---

## 2026-08-01 (sent) — Flashscore som modelldatakälla (xG + frånvaro)

- **Orsak:** mätning samma dag visade att Flashscore har allt Sofascore ger
  oss och mer: **noll** bekräftade fall där Sofascore hade statistik och
  Flashscore saknade den, xG för Allsvenskan där Sofascore ger 0 (och där
  Sofascores egen serie dessutom har stannat — 0 av de 19 senaste mot 63 %
  historiskt), samt frånvarande spelare med orsak via deras publika
  persisted query. Samans beslut: kör in Flashscore fullt ut.
- **Ingen schemaändring.** Ny modul `app/flashscore_data.py` skriver till
  BEFINTLIGA tabeller (`oddset_results`, `oddset_absence_capture/_player`).
  Ny storage-metod `oddset_fill_xg` med `xg_h IS NULL` i SQL-villkoret.
- **Backup före första skarpa körningen:**
  `backend/data/backups/stryktips-2026-08-01-fore-flashscore-modelldata.db`.
- **Två skyddsregler, båda testade:** (1) en befintlig xG skrivs ALDRIG över
  — modellindata i en pågående mätserie får inte byta värde i efterhand;
  (2) ingen bakfyllning — bara dagsfeeds ~5 dygn bakåt, aldrig säsongsfeeds,
  trots att de senare finns och når hela säsongen.
- **Proveniens:** ifylld xG märks `source` = `sofa+fs`; frånvarocaptures får
  `source_event_id = 'fs:<flashscore-id>'`. Båda går att skilja i efterhand.
- **Första körningen:** 406 rader saknade xG i fönstret, 103 kunde länkas
  entydigt, **7 fylldes** (resten är träningsmatcher där Flashscore inte
  heller har xG — konsistent med mätningen 9 av 230). Fyllda rader:
  Allsvenskan Häcken–AIK (1,99–0,16), Champions/Conference League och två
  träningsmatcher. **19 frånvarocaptures** skrevs; API:t visar dem
  (Häcken–Kalmar: 4 hemma/1 borta, "Berisha E. — Ryggskada").
- **Efterkontroll:** 425 backendtester gröna (13 nya), API verifierat mot
  produktions-DB.

---

## 2026-08-01 (kväll) — Flashscore som primär livekälla + textbaserat signal-id

- **Orsak:** Saman upptäckte att Chelsea–Tottenham saknade all chansdata hos
  oss. Mätning samma dag visade att Flashscore hade full xG (1,76–0,26,
  11–4 skott) där FotMob bara hade skott eller ingenting alls, och aldrig
  sämre. Beslut: Flashscore blir radarns primära statistikkälla.
- **Skript:** `backend/scripts/migrera_flashscore.py`.
  **Backup:** `backend/data/backups/stryktips-2026-08-01-fore-flashscore.db`.
- **Ny tabell `oddset_live_flashscore`** (25 kolumner, PK
  flashscore_id × captured_at × capture_version) — egen tabell av samma skäl
  som FotMob har en: providrar blandas ALDRIG inom en serie.
- **`oddset_live_signal.provider_event_id` INTEGER → TEXT.** Flashscores
  event-id är alfanumeriskt (`SKg88Q3T`). SQLite kan inte ändra kolumntyp med
  ALTER, så tabellen byggdes om med samma kolumner, UNIQUE-vakt och index;
  båda befintliga signalraderna bevarades oförändrade.
- **INCIDENT (redovisad):** första körningen av ombyggnaden använde
  `executescript`, som committar implicit. Skriptet föll på ett `COMMIT` utan
  aktiv transaktion — men rename/create/copy/drop hade då redan committats
  var för sig, så DB:n var i praktiken migrerad medan skriptet rapporterade
  fel. Värre: eftersom `PRAGMA legacy_alter_table` inte var påslagen skrev
  SQLite om resultattabellens främmande nyckel till den tillfälliga
  `oddset_live_signal_gammal`, som sedan droppades — en hängande referens.
  Ofarlig i drift (`foreign_keys` är av) men fel, och den hade fällt varje
  insert den dagen kontrollen slås på. **Åtgärd:** ombyggnaden kör nu en
  MANUELL transaktion med rollback och `legacy_alter_table=ON`, och skriptet
  har ett idempotent reparationssteg (`_repair_result_fk`) som upptäcker och
  bygger om en felpekande resultattabell. Reparationen provkördes först mot
  en kopia av produktions-DB:n, sedan skarpt: FK pekar åter på
  `oddset_live_signal(id)`, 0 resultatrader berördes, inga rester kvar.
- **Ingen bakfyllning:** Flashscore-serien börjar samla framåt.
  Signalversionen bumpas till `chance-gap-shadow-v3` i samma leverans —
  v2:s två rader är historik och blandas aldrig med v3.
- **Efterkontroll:** `PRAGMA integrity_check=ok`; 412 backendtester gröna
  (22 nya, inkl. bevarad signalrad, UNIQUE/index efter ombyggnad,
  FK-reparation och idempotens); frontend-build grön; radarn verifierad i
  browser med Flashscore som bärande källa på två av tre kort.

---

## 2026-08-01 — signaljournalen: klockproveniens-kolumner + skärpt migration

- **Orsak:** granskningen av 38a45ff (17 verifierade fynd, se
  `docs/granskning-codex-38a45ff-2026-08-01.md`) visade att en FotMob-rad
  som lånar minut/ställning från Sofascore-kortet i halvtid inte bar något
  spår av lånet. Journalen speglar nu EXAKT signalens beräkningsbas (samma
  per-fält-regel som `_fotmob_signal`; en första "atomär helpar"-variant
  fälldes av den adversariella verifieringsrundan eftersom den gav rader som
  motsade signalens egen basis) och proveniensen bokförs i TVÅ nya nullbara
  kolumner: `clock_source` (fotmob/sofascore/fotmob+sofascore) och
  `clock_observed_at` (de lånade fältens egen observationstid).
- **Skript:** `backend/scripts/migrera_live_signal_ledger.py` (uppdaterat:
  additiva ALTER för båda kolumnerna + validering FÖRE mutation — en
  avvikande befintlig tabell var tidigare en tyst `IF NOT EXISTS`-no-op och
  den första fail-högt-varianten muterade DB:n innan den fällde; nu fälls
  migrationen utan att röra något. Valideringen kräver även att
  UNIQUE-vakten (match_key × version × typ × nivå) faktiskt finns — bara
  kolumnnamn räcker inte, en constraint-lös kopia bryter append-once tyst).
  Samma ALTER-lista ligger i `Storage.__init__`.
- **Backup vid produktionskörningen:**
  `backend/data/backups/stryktips-2026-08-01-fore-live-signal-clock-source.db`
  (tagen före BÅDA kolumnerna).
- **Tillstånd vid körningen:** `oddset_live_signal` hade **1 rad** (första
  skarpa signalen, bokförd i natt 01:02Z av 38a45ff-koden: MLS, New York
  City FC–Toronto FC, Följer·xG, prissatt Ö 3,5 @ 2,30, kanonisk nyckel) och
  `oddset_live_signal_result` 0 rader. Raden lämnas orörd (append-only);
  dess proveniens-kolumner är NULL = "före 2026-08-01" och dess pris
  bokfördes FÖRE betOffer-suspension-vakten — förbehållet gäller bara denna
  rad. `PRAGMA integrity_check=ok`, 44/13 kolumner efter migration.
- **Ingen bakfyllning:** kolumnerna är nullbara; inga historiska värden gissas.
- **Efterkontroll:** 390 backendtester gröna (27 nya), frontend-build grön,
  API + Labb-UI verifierade mot produktions-DB.

---

## 2026-07-31 — framåtriktad signal- och resultatjournal för live-radarn

- **Orsak:** råa radarögonblick och kontrollgruppsfacit fanns, men inte den
  exakta signal användaren såg med nivå, minut, ställning, live-Ö/U och
  efterföljande matchutfall. Därför gick det inte att mäta blind ryggning utan
  att överräkna samma kvarliggande signal flera gånger.
- **Skript:** `backend/scripts/migrera_live_signal_ledger.py` (additivt,
  idempotent, integritetstestat).
- **Backup vid produktionskörningen:**
  `backend/data/backups/stryktips-2026-07-31-fore-live-signal-ledger.db`.
- **Schema:** `oddset_live_signal` (42 kolumner, unik match × signalversion ×
  typ × nivå) och `oddset_live_signal_result` (13 kolumner, append-once per
  signal-id). Båda hade 0 rader vid migreringskontrollen.
- **Viktig revisionsdetalj:** de två tomma tabellerna hade redan
  materialiserats av `Storage`-schemats additiva `CREATE TABLE IF NOT EXISTS`
  innan det explicita migreringsskriptet kördes. Backupen är tagen före den
  explicita migrationen men innehåller därför samma två tomma tabeller; ingen
  signal- eller resultatdata förelåg eller ändrades.
- **Ingen bakfyllning:** historiska captureögonblick saknar ett samtidigt
  observerat livepris. Journalen börjar framåt; saknad/stängd marknad får ett
  statusvärde och ersätts aldrig med dagens eller ett antaget odds.
- **Efterkontroll:** `PRAGMA integrity_check=ok`; migrationen dubbelkörs i
  test; totalt 363 backendtester och frontend-build gröna före driftstart.

---

## 2026-07-26 — Oddset-identitetskrockar + Karlsruhe/Novara

- **Orsak:** fuzzy-matchning med medelvärde lät ett exakt lagnamn väga upp ett
  orelaterat motståndarlag, samtidigt som match-upserten skrev över redan satt
  provider-id. Karlsruhe–Inter fick därför Pinnacle-priser från
  Novara–Internazionale U23 och UI:t visade en falsk edge över +180 %.
- **Skript:** `backend/scripts/sanera_oddset_identitetskrockar.py`
  (idempotent; strikt kollisionsaudit, riktad Karlsruhe-reparation,
  nedströmskarantänstädning och två unika provider-id-index).
- **Backup före första skrivning:**
  `backend/data/backups/stryktips-2026-07-26-fore-oddset-identitet.db`.
- **Audit före sanering:** 34 matcher / 15 826 bevisade kollisionsgrupper:
  32 friendlies, 1 MLS, 1 Superettan. Rådata för äldre fall bevaras för
  forensik; de relänkas inte genom gissning och karantänsätts av API:t.
- **Nedströmsrader borttagna:** 30 value-loggar, 598 prediction-loggar,
  84 prediction-captures, 103 frånvarospelarrader, 20 frånvarocaptures och
  80 lokala falska notisposter. De kan inte få ett styrkbart closing-/modell-
  facit när matchidentiteten varit kolliderad.
- **Karlsruhe:** canonical Pinnacle-id återställt till `1632753942`; Novara
  fick egen `pin:1632967000`. Hela Karlsruhes gamla Pinnacle/derived-serie
  togs bort efter att efterkontrollen visat att en ensam felrad föregick
  första samtidiga dubbelpriset (1 015 odds- och 1 354 sharp-alt-rader över
  de två idempotenta passen). SvS/Expekt/Smarkets bevarades.
- **DB-spärr:** partiellt unika index
  `uq_oddset_matches_pinnacle_id`/`uq_oddset_matches_kambi_id`.
- **Efterkontroll:** Karlsruhe 0 krockgrupper, rätt provider-id, Novara egen
  rad, `oddset_value_log=0` och `oddset_prediction_log=0` för Karlsruhe;
  `PRAGMA integrity_check=ok`.
- **Full metod/evidens:** `docs/oddset-identitetsaudit-2026-07-26.md`.

---

## 2026-07-24 — PH2/PH3 v2: presence, proveniens och kontrafaktiskt facit

- **Skript:** `backend/scripts/migrera_pool_capture_v2.py` (additivt,
  idempotent, testat med dubbelkörning). Full metodrapport:
  `docs/pool-pit-v2-2026-07-24.md`.
- **Backup:** `backend/data/backups/stryktips-2026-07-24-fore-pool-capture-v2.db`
  (69 MB SQLite online-backup före schemaändringen, SHA-256
  `abb0a6577dc6b91a05ec276573890a88350e50bd519e670ae48a552666d4403e`).
- **Schema:** ny `pool_market_capture`; jackpotproveniens i
  `pool_draw_snapshot`/`pool_system_ledger`; timingpolicy och källeligibility
  i PIT-tabellerna; publicerad vinst, payout-completeness och
  settlementversion i systemledgern.
- **Radbevarande:** före/efter oförändrat:
  `pool_draw_snapshot=109`, `pool_pit_draw_features=256`,
  `pool_pit_match_features=2333`, `pool_system_ledger=0`.
  `pit-v1` skrevs inte om och får inte användas som presence-bevis.
- **Första livevarv:** 212 capture-rader (SvS 106 matched; Pinnacle 95 matched
  + 11 not_listed). Jackpot: 2 `verified_endpoint`, 10 `missing`; 109 äldre
  värderader märkta `legacy_unverified`. `pit-v2=0` efter varvet eftersom
  ingen passerad horisont hade en capture före cutoff — korrekt no-backfill.
- **Kontroll:** `PRAGMA integrity_check = ok`; 163 backendtester gröna.

## 2026-07-24 — PH2/PH3: PIT-dataset och systemledger för poolspelen

> Historisk v1-post. Timing byggde på förändringspunkter och systemfacitet
> försummade egen utspädning. Båda semantikerna ersätts av v2-posten ovan.

- **Skript:** `backend/scripts/migrera_pool_pit_ph23.py` (backup + fyra
  tabeller) och `backend/scripts/bygg_pit_dataset.py` (idempotent helsvep).
  Moduler: `backend/app/pool_dataset.py` (features, `FEATURE_VERSION=pit-v1`)
  och `backend/app/pool_system_ledger.py` (frysning/settling). 11 unittest i
  `backend/tests/test_pool_pit.py`.
- **Backup:** `backend/data/backups/stryktips-2026-07-24-fore-ph23-pit.db`.
- **Nya tabeller:** `pool_draw_snapshot` (framåtriktad omsättnings-/
  jackpottserie — skrivs av varje snapshotvarv vid förändring),
  `pool_pit_draw_features` + `pool_pit_match_features` (frysta features per
  omgång/horisont, ENBART observed_pit — horisont utan observation byggs
  aldrig; devigade sannolikheter, first→as-of-rörelser i pp, streck, gap,
  reversal, entropi/favorittryck, laggar, coverage) samt `pool_system_ledger`
  (byggarens konkreta rader frysta före spelstopp + facit).
- **Helsvepet:** 98 observerade omgångar → **256 horisontrader** (h24/h3/m20
  där observation fanns; streck-täckning 100 %, sharp ~85–95 %).
- **Förregistrerad benchmarkmatris (ändra aldrig befintliga nycklar):**
  `ev50-medel-vw50` (PRIMÄR), `ev50-tuff-vw80`, `ev256-medel-vw50` —
  Värderader via samma motor som UI:t, frysta vid T−3 h (tolerans 30 min,
  varvkadens) och T−20 min (tolerans 10 min, tätläge). Sena frysningar
  sparas med `timely=0`. Settling mot `pool_draw_settlement`s riktiga
  utfall + faktiska utdelningsnivåer (egen-vinst-utspädning försummad,
  noterad i settle_note). Bomben ingår inte (egen kolumnbyggare).
- **Läs-API:** `/api/pool/systems` (champion-baselinens läge). Första
  frysningen sker automatiskt när nästa omgång går in i sitt T−3h-fönster.

## 2026-07-24 — PH1: immutable settlementlager för poolspelen

- **Skript:** `backend/scripts/migrera_pool_settlement.py` (backup + fyra nya
  tabeller, ingen data) och `backend/scripts/backfill_pool_settlement.py`
  (idempotent, resumable API-backfill, 0,35 s throttling, GAP_STOP=25 för
  permanenta gränser). Modul: `backend/app/pool_settlement.py`; schema i
  `POOL_SETTLEMENT_SCHEMA` (storage.py). Design + testfall granskade i
  `docs/ph1-settlement-schema-forslag-2026-07-24.md`; 10 unittest i
  `backend/tests/test_pool_settlement.py`.
- **Backup:** `backend/data/backups/stryktips-2026-07-24-fore-ph1-settlement.db`
  (tagen före tabellskapandet; backfillen är append-once i de nya tabellerna
  och rör inga befintliga).
- **Nya tabeller:** `pool_draw_settlement` (kanonrad per omgång med
  payload-hash + källversion), `pool_event_settlement` (utfall, cancelled,
  slutstreck, rått startOdds med NULL-provenance), `pool_payout_tier`
  (vinnare + belopp per nivå), `pool_backfill_log` (journal: ok/http_404/
  not_finalized/incomplete_result/divergence/error — gör allt retrybart).
- **Regler:** första lyckade läsningen är kanon; avvikande omhämtning loggas
  som `divergence` och skriver aldrig över. `final_only`-kohorten får aldrig
  påstås ha rörelser. Slug är identiteten (topptipsvarianterna separata).
  `startOdds` är spärrat för analys tills providersemantiken verifierats.
- **Framåtriktat:** `cli.py`-snapshotvarvet settlar nyss avgjorda omgångar
  via `pool_settlement.settle_recent` (budgeterat, tyst, retryfönster 6 h).
- **Backfill-resultat (slutfört 2026-07-24, två resumable körningar):**
  **8 278 omgångar totalt**, alla fem produkter tillbaka till **januari 2013**
  (= API:ts arkivhorisont — mycket djupare än PH0-sonderingens golv):
  Stryktipset 696 (#4267–#4962), Europatipset 1 370 (#1221–#2592),
  Topptipset 4 145 (#78–#4224), Topptipset Extra 1 371 (#481–#1851),
  Topptipset Stryk 696 (#273–#972). 76 554 event-facit och 14 476
  utdelningsnivåer. Journal: 8 278 ok, 131 http_404 (gränser/luckor),
  26 not_finalized (öppna/kommande — settlas av snapshotvarvet), 0 fel,
  0 divergenser. Ingen 429 under hela körningen (~17 000 requests, 0,35 s).
  PH0-golven i backfillskriptet var alltså konservativa — verkliga gränser
  hittades via GAP_STOP-serien precis som designat.
- **Läs-API:** `/api/pool/history` (lista + `draw`-detalj) driver v3-UI:ts
  Historik-vy. Enbart läsning.

## 2026-07-23 — V2.2 flerligedata och research-matchidentitet

- **Skript:** `backend/scripts/forbered_v22_multiliga.py` (idempotent
  resultat-/Elo-/WP9c-/oddsförberedelse),
  `backend/scripts/migrera_v22_research_identitet.py` (snäv
  placeholdertidsmigration) och read-only
  `backend/scripts/auditera_v22_multiliga.py`.
- **Backuper:**
  `backend/data/backups/stryktips-2026-07-23-fore-v22-multiliga.db` före första
  europeiska dataraden och
  `backend/data/backups/stryktips-2026-07-23-fore-v22-research-identitet.db`
  före matchidentitetsmigrationen.
- **Resultatdata:** 2 892 toppligerader (Premier League/Serie A/La Liga/
  Bundesliga) och 3 400 fit-only-rader (Championship/Serie B/Segunda/
  2. Bundesliga), 2024/25–2025/26. Dagens ClubElo-capture utökades med
  ENG/ITA/ESP/GER; providerintervall förlängdes aldrig manuellt.
- **WP9c:** 78 ligalag, 78 arenor med koordinat och 3 441 relevanta lag-event.
  Sofascore saknade koordinat för Brighton venue 2443; explicit
  OpenStreetMap/Nominatim way 28537290-override lades i den versionerade
  WP9c-policyn och samma förberedelseskript reparerade exakt lag 30.
- **Oddsidentitet:** första källvarvet hittade 39 matcher hos både Pinnacle och
  Kambi. Kambis gemensamma placeholdertider skapade 20 rena dubbla
  matchidentiteter (Serie A 10, La Liga 7, Bundesliga 3). Migrationen krävde
  entydigt hemma-/bortalagpar, vägrade rader med facit/features, flyttade
  Kambi-ID/oddshistorik till Pinnacle-raden och behöll Pinnacles avspark. 20
  sammanslagna, 0 rena Kambi-rader kvar, `integrity_check = ok`. Framtida
  researchinsamling har samma team-only-skydd.
- **Readiness:** 38/39 aktuella matcher kompletta. Enda missing är
  Bayern–Stuttgart eftersom ClubElo saknar giltigt 2026-07-23-intervall för
  båda; raden faller till sharp-identitet utan påhittad Elo.

## 2026-07-23 — V2.2 isolerad shadowledger

- **Skript:** `backend/scripts/migrera_v22_shadow.py` (idempotent, additivt
  schema och SQLite online-backup).
- **Säkerhetsbackup:**
  `backend/data/backups/stryktips-2026-07-23-fore-v22-tomtabell-stadning.db`.
  En första read-only-audit öppnade `Storage`, vars grundschema hann skapa den
  nya tabellen tom före migrationskörningen. Skriptet verifierade exakt 0 rader,
  tog säkerhetsbackupen och tog bort just den tomma förhandskopian.
- **Före-migrationsbackup:**
  `backend/data/backups/stryktips-2026-07-23-fore-v22-shadow.db`, skapad efter
  den verifierade tomtabellstädningen och före den avsedda migrationen.
- **Vad:** `oddset_v22_shadow_capture` är ett separat forskningslager per match
  × fast horisont × fryst shadowversion. Det sparar sharp-kontroll,
  V2.2-kontroll, eligibility, fallbackorsak, featurehash och källversioner men
  läses aldrig av värde, notiser, CLV eller ordinarie UI.
- **Första status:** migrationen skapade tabell + index med 0 rader;
  `integrity_check = ok`. Ingen gammal horisont bakfylldes. Första livecapture
  sker automatiskt när ledgern når en ny T−24 h/T−3 h/T−20 min-horisont efter
  manifestets frystid.

## 2026-07-20 — Alt-linjelager för sharpens parmarknader

- **Schema:** additiv tabell `oddset_sharp_alt` (skapas idempotent via `_SCHEMA`;
  dedup per match × marknad × linje × tecken, `last_seen_at`/`available` med
  samma närvarosemantik som `oddset_odds`).
- **Backup:** `backend/data/backups/stryktips-2026-07-20-fore-altlinjer.db`.
- **Varför:** samma-linje-regeln dödade 67 % av AH- och ~40 % av Ö/U-
  jämförelserna (mätt på 7 dygns matcher: AH samma linje 33 %, Ö/U 59 %,
  hörnor 60 %) — Pinnacles alternativa linjer fanns redan i samma API-svar men
  slängdes i parsningen. Ingen ny HTTP-trafik.
- **Första varvet:** 1 238 rader över 38 matcher (AH 280 match-linjer, Ö/U 307,
  hörnor 20). Värdejämförelser direkt: Ö/U 66 poster (28 via alt-linje),
  AH 38 (12), hörnor 6 (2). Sharp-versionen byts till `s-776ca0e0`
  (`alt_lines: True` i SHARP_PARAMS) så facitet delas rent.
- **Stängning:** `closing_snapshot` läser alt-lagret när huvudlinan flyttat —
  exakt-line-close i stället för "linje flyttad" där alt-linjen fanns färsk.
- **Tester:** `tests/test_alt_lines.py` (5 fall: dedup/plockning, historikpunkt,
  alt-värde, stale-alt avvisas, alt-stängning). Sviten: 112/112.

## 2026-07-17 — WP9c lagmatcher i alla tävlingar

- **Skript:** `backend/scripts/migrera_team_events.py` (idempotent, additiva
  tabeller/index och konsistent SQLite-backup innan första migration).
- **Backup:** `backend/data/backups/stryktips-2026-07-17-fore-wp9c.db`, skapad
  innan de fyra tabellerna fanns; `integrity_check = ok`.
- **Vad:** `oddset_sofa_team` + scope sparar providerlag och basarena;
  `oddset_sofa_team_event_capture` sparar lyckade, policyversionerade svar även
  när eventlistan är tom; `oddset_sofa_team_event` deduplicerar provider-event
  och bevarar första/senaste observation. PIT-läsning kräver att eventet både
  spelats och observerats före `as_of`.
- **Första backfill:** 94 lag och 94 captures, 5 533 lag-eventposter → 3 329
  unika matcher i 24 tävlingar. 94/94 lag har arenakoordinater. Den felaktiga
  gamla OBOS-säsongscachen 97377 förkastades; korrekt fotbollssäsong 87867/UT 22
  gav 16 lag och 687 relevanta event.
- **Verifiering:** alla 48 kommande källligamatcher fick komplett exakt/
  aliasverifierad identitet, vila, belastning och reseproxy. Inga gamla
  `first_seen_at` fabricerades; backfillen är användbar först framåt.
  Slutlig `integrity_check = ok`. Metodrapport:
  `docs/wp9c-team-events-2026-07-17.md`.

## 2026-07-17 — Modell v2-A point-in-time-features

- **Skript:** `backend/scripts/migrera_v2_features.py` (idempotent, additiv
  tabell/index, kräver namngiven backup).
- **Backup:** `backend/data/backups/stryktips-2026-07-17-fore-v2a.db`, skapad
  med SQLite online-backup före migrationen; `integrity_check = ok`.
- **Vad:** `oddset_v2_feature_capture` fryser kanoniskt JSON + SHA-256 per match
  × fast horisont × modellversion × featureversion. Payloaden innehåller
  resultat/xG-inputhash och cutoff, PIT-Elo-intervall, råa features,
  saknas-flaggor samt öppet redovisad lagidentitet.
- **Migration:** tabellen skapades tom, inga historiska värden fabricerades.
  Därefter skapades 6 uttryckligt `reconstructed` featurecaptures för att testa
  pipeline på de 4 redan ledgerförda V2-ligamatcherna. De är kodmässigt spärrade
  från promotion; framtida prediction-captures skriver `live` automatiskt.
  24 rekonstruerade rader från fyra semantiska utvecklingsversioner skapade före
  slutversionen rensades explicit av samma skript; kvar är exakt 6 aktuella.
- **Verifiering:** aktuell featureversion `f-7ce587c1`; 5 dataset-rader/4 matcher,
  0 post-kickoff-/featureläckor, 0 match-horisontdubbletter, identitetsmodellens
  max `|Δp| = 2,78e−17`; slutlig `integrity_check = ok`.

## 2026-07-16 — WP8 dagliga Elo-captures och PIT-historik

- **Skript:** `backend/scripts/migrera_elohistorik.py` (additivt schema,
  legacy endast när capture-tabellen är tom, idempotent) och
  `backend/scripts/backfill_elohistorik.py` (återupptagningsbar klubbbackfill;
  lyckat nätanrop krävs innan en klubb markeras klar).
- **Backup:** `backend/data/backups/stryktips-2026-07-16-fore-wp8-elo.db`
  (18 MB SQLite online-backup, `integrity_check = ok`, 0 Elo-tabeller före
  migrationen).
- **Vad:** `oddset_elo_capture` + `oddset_elo_rating` bevarar observerade
  dagrankingar och payload-hash. `oddset_elo_history` bevarar ClubElos
  inkluderande `From`/`To`-intervall; `get_elo(..., as_of=datum)` läser enbart
  intervallet som gällde den dagen. Meta-rankingen är kompatibilitetscache.
- **Migration:** befintlig meta-ranking → 1 legacy-capture + 32 ratings.
  Identisk omkörning 0/0. En verifieringskörning efter att meta flyttats hittade
  och rensade 1 sekundnära redundant legacy/daily-capture från en tidig
  skriptversion; nästa körning rensade 0 och skapade 0. Kvar: 1 legacy, 2
  backfill-ankare och 1 daily-capture (128 ratings totalt).
- **Backfill:** rankningar 2024-07-01, 2025-07-01 och 2026-07-16 gav 39 unika
  klubbar. Full klubbhistorik lyckades för 36; tillsammans med ankarintervallen
  finns 4 197 intervall för alla 39 klubbnycklar. KFUM Oslo, Odd Grenland och
  Sirius har bara 1–3 ankarintervall eftersom fulla endpoints timeoutade; deras
  `oddset_elo_backfill:*`-markörer saknas avsiktligt så nästa körning retryar.
- **Täckning:** med samma namnmatchning som modellen får 507/581 Allsvenskan-
  matcher och 483/587 Eliteserien-matcher båda lagens as-of-Elo. Superettan
  19/600 och OBOS 11/600 — ett dokumenterat skäl att inte behandla Elo som
  heltäckande feature i andradivisionerna. Slutlig `integrity_check = ok`.

## 2026-07-16 — WP8 tidsstämplad frånvarohistorik

- **Skript:** `backend/scripts/migrera_franvarohistorik.py` (idempotent,
  additiva tabeller/index, legacy-backfill utan påhittade identiteter).
- **Backup:** `backend/data/backups/stryktips-2026-07-16-fore-wp8-franvaro.db`
  (18 MB SQLite online-backup, `integrity_check = ok`, tagen innan tabellerna
  fanns och innan backenden startades med ny kod).
- **Vad:** `oddset_absence_capture` sparar varje lyckat lineup-svar, även tom
  frånvarolista, med match/event/tid/bekräftelsestatus och payload-hash.
  `oddset_absence_player` sparar sida, Sofascore player-ID, position, orsakskod,
  beskrivning/slutdatum samt säsongsmatcher/rating. Detta gör frånvaron point-in-
  time och möjlig att koppla till samma matchs oddshistorik.
- **Backfill:** 15 befintliga `meta oddset_abs:*` → 15 legacy-captures och 77
  spelarrader. Gamla payloads saknade ID/position; dessa lämnades NULL i stället
  för att fyllas med namnmatchade gissningar. Identisk omkörning gav 0/0.
- **Första livevarv:** 16 matcher kontrollerades, 14 hade lineup-svar och gav
  14 nya captures + 75 spelarrader; **75/75 hade både provider-ID och position**.
  Två källsvar saknades och skapade ingen falsk tom-observation. Totalt efter
  varvet: 29 captures, 152 spelarrader, 15 matcher; `integrity_check = ok`.
- **Källkorrigering:** råfälten verifierades mot Sofascore-lineups. Kod 0 =
  annat; 1 = skada; 11/12/13 = kortavstängningar (tidigare visades 11 felaktigt
  som "annat"). Rå `description` lagras också för framtida omklassning.

## 2026-07-16 — WP5 prediction ledger

- **Skript:** `backend/scripts/migrera_prediction_ledger.py` (idempotent,
  kräver backup; enbart additiva tabeller/index).
- **Backup:** `backend/data/backups/stryktips-2026-07-16-fore-wp5.db` (SQLite
  online-backup före schemaändringen).
- **Vad:** skapade `oddset_prediction_capture`, `oddset_prediction_log` och
  `oddset_prediction_group_state`. Capture är unik per match × horisont × tier
  × semantisk kompositversion och skrivs även vid noll prediktionsrader;
  ledgerrader är immutabla point-in-time-observationer.
- **Migrering:** 0 gamla rader bakfylldes (avsiktligt — historiska odds kan inte
  göras om till äkta T−24h/T−3h/T−20m-snapshots),
  `PRAGMA integrity_check = ok`.
- **Kopietest före live:** 58 aktuella matcher gav 30 tier-captures och 220
  prediktioner (8 captures i 3h-bucket, 22 i 24h-bucket); identisk omkörning
  gav 0 captures/0 rader. Dessa kopierader är testdata och finns inte i
  produktionsdatabasen.
- **Första live-capture:** launchd skrev 30 tier-captures/220 prediktioner
  2026-07-16 13:30:07Z. Timingvakten godkände 4/13 3h-captures och 0/17
  bootstrap-24h-captures; sena rader finns kvar för coverage men kan inte
  kvalificera en grupp. 220/220 prediktionsidentiteter är unika.
- **Staging-race, metadata-only:** launchd hann köra fem minuter innan commit
  `4cd0bb0` skapades och `_code_version()` skrev därför föräldrahashen
  `6156f74`, trots att det exekverade WP5-trädet var exakt det staged träd som
  blev `4cd0bb0`. `backend/scripts/korrigera_wp5_githash.py` verifierar HEAD,
  diff på alla kärnfiler, exakt capture-tid och exakt 220 rader innan den ändrar
  enbart `git_hash`. Separat backup:
  `backend/data/backups/stryktips-2026-07-16-fore-wp5-githash.db`.
  Utfall: 220 rader `6156f74→4cd0bb0`, `integrity_check = ok`.

## 2026-07-16 — WP4 CLV-identitet och linjeflytt

- **Skript:** `backend/scripts/migrera_clv_identitet.py` (idempotent, kräver
  backup och recreatar tabellen atomärt).
- **Backup:** `backend/data/backups/stryktips-2026-07-16-fore-wp4.db` (SQLite
  online-backup före schemaändringen).
- **Vad:** primärnyckeln byttes från `(match_id, market, sign)` till
  `(match_id, market, sign, line_key, model_version)`. `line_key` är
  `round(line×1000)`; marknader utan lina använder sentinel `2147483647`.
  Closing-facitet fick `closing_line`, `line_delta` och `line_move_score`, där
  positivt score betyder att marknaden rörde sig med selektionen.
- **Migrering:** 110→110 rader, 110 unika nya identiteter,
  `PRAGMA integrity_check = ok`. En tidigare censurerad Ö3,25-rad
  (Djurgården–Halmstad) öppnades för omkörning och klassades mot slutlinan
  3,50 som `linje flyttad`, delta/score `+0,25`; inget close-EV skapades eftersom
  exakt-line-priset inte var färskt nog.
- **Efterkontroll:** produktionen accepterade 41 nya version/lina-identiteter
  (totalt 151/151 unika rader) som den gamla nyckeln hade blockerat. Rapporten
  visar linjeflytten separat från de 16 jämförbara close-EV-raderna.

## 2026-07-16 — WP2 prisnärvaro och källhälsa

- **Skript:** `backend/scripts/migrera_prisnarvaro.py` (idempotent, kräver backup).
- **Backup:** `backend/data/backups/stryktips-2026-07-16-fore-wp2.db` (SQLite
  online-backup före schemaändringen).
- **Vad:** `oddset_odds` fick `last_seen_at` och `available`; befintliga 16 400
  rader backfillades konservativt med `last_seen_at=fetched_at`, `available=1`.
  Tabellen `oddset_source_health` skapades. Inga prisrader raderades eller
  skrevs om. `PRAGMA integrity_check = ok`, 0 NULL efter migrering.
- **Efterkontroll:** ett fullt live-varv gav 27 källhälsorader utan fel,
  349/349 aktuellt visade marknader färska och 72 nya prisförändringsrader
  (16 400→16 472). Notifiering var avstängd; 0 pushar.

## 2026-07-16 — Versionsmigration av signal-facitet

- **Skript:** `backend/scripts/migrera_signalversion.py` (idempotent, kräver backup).
- **Backup:** `backend/data/backups/stryktips-2026-07-16-fore-versionsmigration.db`.
- **Vad:** `model_version` bytte betydelse från git-hash till semantiskt
  signal-fingeravtryck (`s-`/`m-`-prefix per tier); git-hashen flyttades till nya
  kolumnen `git_hash`. Rader stämplade `5cfe78f` (43 st: 19 sharp → `s-c32b7065`,
  24 modell → `m-8bf25277`) loggades under exakt de parametrar dagens
  fingeravtryck beskriver (ingen algoritm-/parameter-/kalibrerings-/dataändring
  sedan ffc6d04) → infogade i nuvarande version utan regimblandning.
  66 rader med NULL (loggade före versionsstämpling OCH före identitetsfixen =
  annan dataregim) lämnades som legacy (`-`).

## 2026-07-13 — Sanering av straff-kontaminerade MLS-resultat

- **Upptäckt:** identitetsmergens målvakt (b11a7e8) flaggade Montreal–Atlanta
  som "olika mål — mergas ej"; skanning visade ett kluster av slutspelsrader
  där Sofascores `current`-score inkluderade straffläggning. **Rotorsaksfix:**
  `_ingest_event` läser nu `normaltime` (fallback `current`).
- **Backup:** `backend/data/backups/stryktips-2026-07-13-fore-sanering.db`
  (tagen som analys-kopia FÖRE åtgärden; flyttad hit 2026-07-16).
- **Urvalsregel:** sofa-rad med fd-motpart ±1 dygn och avvikande mål ⇒ rätta
  till fd (officiellt FT-resultat); utan fd-motpart men hg+ag ≥ 9 och datum
  okt–dec (MLS-slutspel) ⇒ radera (bevisligt straff-kontaminerad, facit saknas).
- **Berörda rader** (alla `league='mls'`, `source='sofa'`; PK = league+date+home+away):

| Åtgärd | date | home | away | före | efter |
|---|---|---|---|---|---|
| UPDATE | 2024-10-22 | montreal | atlanta united | 6-7 | 2-2 (fd 2024-10-23) |
| DELETE | 2024-10-29 | seattle sounders | houston dynamo | 5-4 | — |
| DELETE | 2024-10-30 | real salt lake | minnesota united | 4-5 | — |
| DELETE | 2024-11-03 | houston dynamo | seattle sounders | 7-8 | — |
| DELETE | 2024-11-03 | new york red bulls | columbus crew | 7-6 | — |
| DELETE | 2024-11-09 | cincinnati | new york city | 5-6 | — |
| DELETE | 2025-10-26 | philadelphia union | chicago fire | 6-4 | — |
| DELETE | 2025-11-01 | new york city | charlotte | 6-7 | — |
| DELETE | 2025-11-02 | portland timbers | san diego | 5-4 | — |
| DELETE | 2025-11-08 | minnesota united | seattle sounders | 10-9 | — |
| DELETE | 2025-11-23 | vancouver whitecaps | los angeles | 6-5 | — |

- **Reproducerbar SQL** (mot backupen ger exakt dagens läge):

```sql
UPDATE oddset_results SET hg=2, ag=2
 WHERE league='mls' AND source='sofa' AND date='2024-10-22'
   AND home='montreal' AND away='atlanta united';
DELETE FROM oddset_results
 WHERE league='mls' AND source='sofa' AND hg+ag>=9
   AND strftime('%m', date) IN ('10','11','12')
   AND (date, home, away) IN (VALUES
   ('2024-10-29','seattle sounders','houston dynamo'),
   ('2024-10-30','real salt lake','minnesota united'),
   ('2024-11-03','houston dynamo','seattle sounders'),
   ('2024-11-03','new york red bulls','columbus crew'),
   ('2024-11-09','cincinnati','new york city'),
   ('2025-10-26','philadelphia union','chicago fire'),
   ('2025-11-01','new york city','charlotte'),
   ('2025-11-02','portland timbers','san diego'),
   ('2025-11-08','minnesota united','seattle sounders'),
   ('2025-11-23','vancouver whitecaps','los angeles'));
```

- **Anmärkning (processavvikelse):** saneringen kördes 2026-07-13 som direkta
  SQL-satser i sessionen — skript/backup-i-repo fanns inte då. Denna fil +
  processregeln är åtgärden; framtida saneringar följer regeln från start.
- **Kvarvarande osäkerhet:** Superettan 2025-11-23 örebro–hammarby talang 7-4
  och Eliteserien 2025-11-30 kongsvinger–aalesunds 4-5 är kvalmatcher utan
  fd-motpart — kan inte verifieras, lämnade orörda (normaltime-fixen skyddar
  framåt).
## 2026-07-25 — Live-radarns observationslager

- **Skript:** `backend/scripts/migrera_live_radar.py` (additivt och
  idempotent; SQLite-backup före migration).
- **Backup:**
  `backend/data/backups/stryktips-2026-07-25-fore-live-radar.db`.
- **Vad:** skapade `oddset_live_capture` med 26 kolumner och index för
  femminuterssnapshots av observerad live-xG/chansstatistik. Tabellen lagrar
  råa källobservationer, aldrig spelrekommendationer.
- **Migration:** 0→0 rader, `PRAGMA integrity_check = ok`.
- **Efterkontroll:** första källprovet skrev 5 utvecklingsrader som
  `sofa-live-v1`. Scope-rättningen begränsade globala träningsmatcher till
  matcher som redan finns i Oddset och bumpade aktuell version till
  `sofa-live-v2`; första v2-provet skrev 2 matchcaptures. V1-raderna är
  auditerbara men filtreras ur API och utvärdering.

---

## 2026-07-25 — Rensning av ankarflaggor i CLV-facitet

- **Skript:** `backend/scripts/rensa_ankarflaggor.py` (torrkörning som default,
  `--kor` utför; idempotent — andra körningen raderar 0 rader).
- **Backup:** `backend/data/backups/stryktips-2026-07-25-fore-ankarrensning.db`.
- **Orsak:** Smarkets kopplades in 2026-07-24 som sharp-ANKARE och lades
  medvetet utanför `BOOKS`. Men `oddset_value.attach_value` byggde sin
  boklista som "allt utom pinnacle" — `BOOKS` styr insamlingen, inte
  värderingen. Börspriserna behandlades därför som en mjuk bok att hitta
  värde hos.
- **Omfattning:** 192 av 902 rader i `oddset_value_log` (varav 11 redan
  stängda) hade `book='smarkets'` — 133 i tunna träningsmatcher, snitt-edge
  13,2 % mot Svenska Spels 6,0 %. Raderna mätte ankaroenighet och
  bid-ask-spread, inte felprissättning.
- **Utfall:** 192 raderade, 710 kvar, `integrity_check = ok`. CLV-facitet
  tillbaka på +2,65 % [1,19..4,11] över 147 stängda — samma baslinje som före
  kontamineringen.
- **Spärr framåt:** `oddset_value.ANCHOR_SOURCES`. Se ANKARE ≠ BOK i CLAUDE.md.

---

## 2026-07-25 — Skuggmätning av andra ankaret i CLV-facitet

- **Vad:** fem additiva, nullbara kolumner på `oddset_value_log`:
  `anchor2_source`, `anchor2_fair`, `anchor2_edge`, `anchor2_closing_fair`,
  `anchor2_note`. Ingen befintlig rad ändras, ingen data raderas.
- **Mekanism:** schemat i `storage.py` + `ALTER TABLE`-listan i `Storage.__init__`
  (samma additiva mönster som `book`/`tier`/`model_version`/`git_hash`), inte ett
  separat skript — det finns ingen data att transformera.
- **Backup:** `backend/data/backups/stryktips-2026-07-25-fore-anchor2.db`
  (`VACUUM INTO`, `integrity_check = ok`).
- **OBS om ordningen:** migreringen hann köras av pool-jobbet (var 5:e minut,
  startar en färsk `Storage` och läser `storage.py` från disk) innan backupen
  togs. Additivt och nullbart ⇒ ofarligt, och 737 rader var intakta med
  `first_fair` komplett efteråt. **Lärdom:** en ändring i `storage.py` går live
  vid nästa launchd-tick, inte vid omstart av backend — ta backupen FÖRE
  redigeringen nästa gång, eller lasta ur jobbet under arbetet.
- **Orsak:** devigmetodens val rör ~3 pp medan flaggtröskeln är 2 pp; 11 % av
  selektionerna skiljer mer än hela tröskeln mellan Pinnacle och Smarkets. Utan
  mätning går det inte att säga om +2,65 % är marknadens felprissättning eller
  vårt ankarval. Förregistrerad plan och beslutsregel:
  `docs/tva-ankare-2026-07-25.md`.
- **Runtime:** OFÖRÄNDRAT. `SHARP_PARAMS` och `signal_version` är orörda, samma
  flaggor väljs, samma notiser går. Låst av
  `tests/test_oddset_value.py::AnchorSourceTests` (fem fall, inkl. den tidigare
  otestade ANKARE ≠ BOK-spärren).
- **Efterkontroll:** ett riktigt Oddset-varv 2026-07-25 loggade första mätta
  flaggan — Pinnacle-edge +2,6 % mot Smarkets −0,4 %, oenighet 0,82 pp. Den
  hade alltså inte flaggats med det andra ankaret. Bakfyllning är omöjlig
  (Smarkets-serien börjar 2026-07-24) och de 737 äldre raderna behåller NULL =
  "ej mätt", aldrig "eniga".

---

## 2026-07-25 — pit-v4: nytt forwardexperiment efter falsk frånvaro

- **Vad:** `pool_dataset.FEATURE_VERSION` `pit-v3` → **`pit-v4`**,
  `FEATURE_START_AT` = 2026-07-25T16:00:00Z. Nytt manifest
  `docs/pool-ph4-forward-manifest-v3.json` (`pool-streckmove-v3`).
  **Ingen rad ändras eller raderas.**
- **Orsak:** dubbeltrafikspärren mot Pinnacle returnerade tomma `hits`/`status`
  utan fel, och `record_sharp_capture` skrev då `not_listed` per match. 52 % av
  poolens sharp-ticks 2026-07-25 blev falska frånvaroobservationer (0 % dagen
  före), så `sharp_eligible = 0` kunde betyda "vi frågade inte". Fixen ändrar vad
  flaggan BETYDER — alltså nytt experiment, inte omskriven historik. Samma val som
  v2→v3 gjorde i går. Analys: `docs/m20-och-falsk-franvaro-2026-07-25.md`.
- **pit-v3 lämnas orört** (71 featurerader, `n_eval_draws = 0` — hann aldrig
  forward-scoras). v2-manifestet ligger kvar som historik och skrivs aldrig om.
- **Oförändrat i v3-manifestet:** toleranser (h24=45, h3=45, m20=10),
  featureuppsättningar b–f, primärt mått, bootstrap-metod och seed,
  promotionsgrind. Enda tillägget: `skipped_fetch_is_not_an_observation`.
- **Konsumenter:** `scripts/ph4_ablationer.py` läser v3-manifestet;
  `tests/test_ph4_forward.py` binder runtime-versionen till manifestet (den
  kopplingen fångade bumpen direkt). `tests/test_pool_pit.py` flyttade sin
  NOW-fixtur till 2026-07-27 så även h24-horisonten ligger efter feature-starten
  — att i stället backa `FEATURE_START_AT` hade öppnat för bakfyllning i drift.
- **Efterkontroll:** 239 tester gröna. Första v4-featurerader väntas när nästa
  omgångs h3-fönster öppnas.

## 2026-07-26 — Granskningsfixar F4/F5: kupongfacit, PIT-avsparkstider, wp9c-version

- **Skript:** `backend/scripts/migrera_team_event_start.py`.
  **Backup:** `backend/data/backups/stryktips-2026-07-26-fore-event-start-serie.db`.
- **Ny tabell `oddset_sofa_team_event_start`** (event_id, start_at, seen_at):
  PIT-förändringsserie för avsparkstid. `oddset_sofa_team_event`-upserten
  skriver över `start_at` vid ombokning, så `oddset_sofa_team_fixtures_as_of`
  läste DAGENS tid för historiska `as_of`. Seedad med 6 728 rader
  (`seen_at = first_seen_at`); ombokningar FÖRE migreringen kan inte
  återskapas — för dem gäller nuvarande tid från first_seen_at.
  Integritet: `ok`. **Ingen rad ändras eller raderas.**
- **F5c (drift):** capture-valideringen krävde `finished` medan insamlaren
  sedan 2026-07-25 22:39 skickar även `scheduled`/`inprogress` — varje
  lagcapture med kommande fixtur hade kraschat tyst. TTL:n (20 h, senaste
  captures 2026-07-25T20:26) gjorde att första skarpa försöket låg ~16:26
  2026-07-26; buggen fångades och fixades INNAN dess, så inga captures gick
  förlorade (0 scheduled-event fanns sparade = rotationsriskdatat hade aldrig
  flödat). Verifierat efter fix: force-refresh Allsvenskan gav 16/16 captures,
  757 event varav 150 scheduled, 0 fel.
- **wp9c POLICY schema 3→4** (F5b): statusomfång, forwardvikter och
  starttidsserien fingeravtrycks nu. Det bumpar `policy_version` →
  `feature_version` → V2.2-manifestets `change_policy` kräver nytt manifest:
  `docs/model-v2.2-multileague-forward-manifest-v2.json`
  (experiment `v2.2-wp9c-multileague-v2`, `feature_version` `f22-952e86fe`,
  start 2026-07-26T11:00Z). v1-raderna 2026-07-23→26 ligger kvar som historik
  under gammal shadow-version och blandas aldrig in; de var redan fracturerade
  av den tysta payloadändringen + insamlingsstoppet ovan.
- **Spelade kuponger `played-v2`** (F4): facit tas nu ur
  `pool_event_settlement.outcome` per eventNumber (samma kanon som PH3) i
  stället för draw-payloadens Current-score; `events_order`-join, hård
  breddvakt, struken match = SvS fastställda tecken (aldrig "rätt för alla").
  0 kuponger fanns bokförda — ingen historik påverkad.
- **Efterkontroll:** 292 tester gröna (14 nya regressionsfall: F1 spökpris,
  F2 deep-anropstid, F3 bok-Age, F4 kanonfacit/breddvakt/eventjoin,
  F5 självguard/statusomfång/starttidsserie).

## 2026-07-26 — Radar-settlement: ny momenttabell + incidentrapport

- **Skript:** `backend/scripts/migrera_radar_settlement.py` (körd i efterhand).
  **Backup:** `backend/data/backups/stryktips-2026-07-26-fore-radar-settlement.db`.
- **Ny tabell `oddset_live_moment_settlement`** (append-once, INSERT OR IGNORE):
  ALLA capture-ögonblick settlas (kontrollgrupp = icke-signal) mot utfall A
  (mål inom 15 min speltid, censur när fönstret inte täcks) och utfall B
  (ytterligare mål före FT; 0 kräver slutstatus-capture — i praktiken
  censureras B-nollor eftersom insamlingen bara sparar inprogress, syns
  öppet i facitet). Signal räknas med DELADE `live_radar.radar_signal`
  (chance-gap-shadow-v2) — ingen andra implementation. En settlad rad
  skrivs aldrig om.
- **INCIDENT (redovisad):** agentens första placering av settle-anropet låg i
  `cmd_live_tick`; testsviten mockar `_live_pass` men inte `Storage`, så en
  svitkörning skrev 2 335 settlementrader i produktions-DB (settled_at
  2026-07-26T11:37:14Z) INNAN backup fanns. Raderna är deterministiskt
  identiska med vad första riktiga körningen hade gett (append-once på
  naturlig nyckel; omkörning ger 0 nya) och lämnas kvar. Anropet flyttat in
  i `_live_pass` (mockas av sviten) — felet kan inte upprepas. Backupen
  ovan togs i efterhand.
- **Efterkontroll:** 302 tester gröna (10 nya); `radar-settle` idempotent
  (0 nya rader vid omkörning, 3 öppna serier väntar korrekt). Första
  facitläsning (shadow, små tal, autokorrelerade ögonblick — INGEN slutsats):
  xg-signal utfall A 32,7 % mot villkorad basrate 48,2 % — pekar hittills
  ÅT FEL HÅLL, i linje med 220-matchersprovet; utfall B är degenererat
  (bara ettor löses) tills slutstatus-captures finns.

## 2026-07-27 — Matchbook-likviditet: ny skuggtabell

- **Skript:** `backend/scripts/migrera_matchbook.py` (körd).
  **Backup:** `backend/data/backups/stryktips-2026-07-27-fore-matchbook.db`.
- **Ny tabell `oddset_matchbook_liquidity`** (match_id, sign, available EUR
  vid bästa back-nivå, seen_at): nytt belopp = ny rad, oförändrat = seen_at
  framåt med MAX, äldre svar skrivs aldrig. Odds sparas som vanlig källa
  `matchbook` i oddset_odds — men matchbook ∉ BOOKS/ANCHOR_SOURCES/
  ANCHOR2_SOURCE och en ny `SHADOW_SOURCES`-spärr i attach_value +
  payload-strip skyddar dubbelt mot 192-flaggors-felet. Endast snabbfönstret
  (< 3 h), identitetskonflikt ⇒ hoppa över, skapar aldrig matchrader.
  Integritet: `ok`, 0 rader vid migrering (insamlingen börjar när nästa varv
  träffar fönstret). Skuggreferens ≥ 28 dagar enligt
  `docs/bookmaker-kallplan-2026-07-25.md` innan någon användning ens föreslås.
- **Efterkontroll:** 331 tester gröna (20 nya, inkl. ANKARE≠BOK-lås för
  matchbook och monotonisk seen_at).

## 2026-08-01 — Modelldata v4 och radar-event-ID som TEXT

- **Driftstopp:** backend samt launchd-jobben för snapshot och pool stoppades
  innan migrering. De startades igen först efter kontroll av båda databaserna
  och en idempotent omkörning av respektive skript.
- **Skript:** `backend/scripts/migrera_modelldata_v4.py`.
  **Backup:**
  `backend/data/backups/stryktips-2026-08-01-fore-modelldata-v4.db`
  (159 703 040 byte, `integrity_check=ok`, 0 foreign-key-fel).
- **Modelldataresultat:** 11 665 resultatrader bevarades. 9 665
  providerseparerade statistik­rader skapades, 1 714 frånvarocaptures och
  8 058 frånvarospelare bevarades. Den andra körningen gav 0 inserts och
  gjorde ingen schemaombyggnad. Slutkontroll: `integrity_check=ok`,
  0 foreign-key-fel.
- **Semantik:** `oddset_results.source` beskriver endast resultatidentitet.
  xG och hörnor ligger providerseparerade i `oddset_result_stats` och har
  egna observationstider. Tvetydiga gamla gemensamma observationstider sattes
  till `NULL` i stället för att märkas med ett påhittat klockslag.
- **Transparens:** före den första backupen hade den då körande backendkoden
  redan auto-materialiserat en tom v1-version av `oddset_result_stats`
  (0 rader). Inga historiska resultat- eller frånvarorader hade ändrats.
  Migreringen förvaliderade och byggde om den tomma tabellen till v4.
- **Skript:** `backend/scripts/migrera_radar_event_id_text.py`.
  **Backup:**
  `backend/data/backups/stryktips-2026-08-01-fore-radar-event-id-text.db`
  (164 110 336 byte, `integrity_check=ok`, 0 foreign-key-fel).
- **Radarresultat:** 17 774 befintliga settlementrader bevarades och
  `event_id` ändrades till `TEXT` med PK
  `(provider, event_id, captured_at, capture_version)`. Andra körningen var
  en no-op. Slutkontroll: `integrity_check=ok`, 0 foreign-key-fel.
- **Återhämtad settlement:** första körningen skapade 5 112 rader
  (Flashscore 467, FotMob 451, Sofascore 4 194; censur A 799, censur B 1 820,
  20 öppna serier). Andra körningen skapade 0. Totalen blev 22 886: v2
  17 288, ogiltig pilot v3 5 598 och ren v4 0. Versionerna blandas inte.
- **Efter återstart:** det ordinarie jobbet settlade ytterligare 179 gamla
  v3-captures. Kontroll 2026-08-01T21:31Z: 23 065 totalt — v2 17 288,
  ogiltig pilot v3 5 777, ren v4 0. Direkt omkörning skapade 0 nya rader och
  16 serier var fortfarande öppna.
- **Efterkontroll:** 501/501 backendtester, 3/3 källhälso-UI-tester och
  frontendens produktionsbygge gröna. Backend, snapshot-jobbet och pool-jobbet återstartades. Den första
  skarpa v4-körningen såg inga liveevent men registrerade frisk source-health
  separat för Flashscore, FotMob och Sofascore.

## 2026-08-02 — Append-only kontrollhistorik för källhälsa

- **Bakgrund:** `oddset_source_health` har PK `(source, league, scope)` och
  skriver över sig själv vid varje kontroll. Den kan därför bara svara "vad sa
  källan sist", aldrig "kördes källan alls i varv N". Luckan upptäcktes när
  Flashscore visade sig sakna captures i det förtätade andra live-varvet
  (283 mot Sofascores 650 på samma 14 MLS-matcher natten 08-01/08-02) och
  orsaken inte gick att avgöra i efterhand: hälsoraden var överskriven och
  båda launchd-loggarna tomma. Det är samma klass av lucka som
  observationstidsregeln handlar om — utan en rad per kontroll går "vi frågade
  och fick tomt" inte att skilja från "vi frågade aldrig".
- **Ändring:** ADDITIV. Ny tabell `oddset_source_health_log` med PK
  `(source, league, scope, checked_at)` + index på `checked_at`. Skrivs med
  `INSERT OR IGNORE` i samma anrop som latest-state-tabellen, som lämnas helt
  orörd (UI:t och dess tester läser den). Ingen befintlig rad ändrades.
- **Volym och retention:** 84 kombinationer × varje varv ≈ 40 000 rader/dygn.
  `oddset_prune_source_health_log(keep_days=30)` beskär och anropas på
  djupvarvet (var 30:e min), inte i skrivvägen.
- **Backup:**
  `backend/data/backups/stryktips-2026-08-02-fore-source-health-log.db`
  (168 MB, `integrity_check=ok`, 0 foreign-key-fel, 84 hälsorader).
- **Utförande:** tabellen skapas av det ordinarie `CREATE TABLE IF NOT EXISTS`-
  schemat vid anslutning; inget migrationsskript behövdes. Backend startades om
  enligt driftkommandot.
- **Efterkontroll:** tabell och index på plats, `integrity_check=ok`,
  0 foreign-key-fel, latest-state fortsatt 84 rader. Ett verkligt `live-tick`
  skrev tre rader (flashscore/fotmob/sofascore, `ok=1`, `event_count=0` —
  korrekt, inga matcher var live). 505/505 backendtester gröna (4 nya).
- **Diagnosvärde:** Flashscores hälsorad bär `event_count = len(live)` och
  lägger matchfel, "ingen live-match hade läsbar statistik" samt
  "N matcher hoppade över (tidsbudget/matchtak)" i `error`. Nästa gång matcher
  är live skiljer loggen därför själv mellan icke-anropad, tomt svar,
  budgettak och per-match-fel.

## 2026-08-02 — Slå ihop klubbar som lagrats under två stavningar

- **Bakgrund:** `oddset_results` har lagnamnet i primärnyckeln
  `(league, date, home, away)` och lagrar det normaliserat via
  `oddset.norm_team`. football-data och Sofascore stavar samma klubb olika
  (`norrkoping`/`ifk norrkoping`, `halmstads`/`halmstad`,
  `atlanta utd`/`atlanta united`), så varje sådan match låg som TVÅ rader.
  Historiken var alltså inte halverad utan **dubblerad**, vilket dubbelviktar
  de klubbarna i modellanpassningen. Upptäckt via dubbla livekort för
  IFK Göteborg – Degerfors.
- **Bevisstandard:** paren identifierades som rader med samma liga, samma
  datum och samma motståndare men olika stavning. **588 grupper, alla exakt två
  rader, noll oense om resultatet.** Fem 1×-träffar avvisades som olika klubbar
  (Málaga ≠ Mallorca, Barnsley ≠ Doncaster m.fl.) — träningsmatchdagar där ett
  lag mötte två motstånd. Ingen fuzzy-matchning användes.
- **Ändring:** 13 par in i `oddset.TEAM_ALIASES` (svensk/norsk genitiv,
  föreningsprefix `IFK`, suffix `IL`/`Fotball`/`BoIS`, förkortningar
  `LA Galaxy`/`Atlanta Utd`). De fem MLS-/IFK-paren flyttades samtidigt UT ur
  `live_radar.LIVE_TEAM_ALIASES`: de var inte bara en live-presentations-
  skillnad utan en modellidentitetsfråga. `norm_team` körs före livetabellen,
  så radarlänken gäller fortfarande.
- **Skript:** `backend/scripts/migrera_lagnamn_alias.py`.
  **Backup:** `backend/data/backups/stryktips-2026-08-02-fore-lagnamn-alias.db`.
- **Sammanslagningsregel:** football-data vinner som resultatfacit enligt
  v4-kontraktet; vid lika källa vinner raden med flest ifyllda fält. En hel rad
  behålls — aldrig ett hopplock av fält från två rader.
- **Resultat:** `oddset_results` 11 796 → 11 206 rader (885 namn omskrivna,
  590 hopslagna). `oddset_result_stats` 591 namn omskrivna, 0 hopslagna
  (provider ingår i nyckeln, så inga krockar). `oddset_elo_rating` 2 namn
  omskrivna. `integrity_check=ok`, 0 foreign-key-fel. Omkörning: 0/0/0.
- **Drift:** endast snapshot-jobbet stoppades (enda skrivaren av de berörda
  tabellerna) så live-insamlingen kunde fortsätta under pågående matcher.
  Backend omstartad, snapshot-jobbet återstartat.
- **Efterkontroll:** 515/515 tester gröna (5 nya migrationstester). Kvarvarande
  namndubbletter: 5, samtliga de verifierade falska paren i `friendlies`.
  V2.2-fingeravtrycket är OFÖRÄNDRAT (`v22-be50c514`) — `TEAM_ALIASES` ingår
  inte i manifestets fingeravtryck. Live-vyn visar ett kort per match.

## 2026-08-05 — `Leicester City` → `Leicester` i resultathistoriken

- **Bakgrund:** funnen av `cli.py lanklucka` sedan detektorn lagats (den mätte
  namnlikhet på rå `norm_team`, alltså med Flashscores landsetikett kvar, och
  missade därför just de par landkodsstrippningen finns för). Flashscore/FotMob
  skriver `Leicester`, Sofascore `Leicester City`, vilket delade klubben i
  `oddset_results`: 84 rader `leicester` mot 2 `leicester city`.
- **Bevisstandard:** de två avvikande raderna är båda `friendlies` med
  `source='sofa'` — 2026-07-25 Málaga–Leicester City 3–3 och 2026-08-01
  Leicester City–Genoa 0–1. Ingen `leicester`-rad fanns för samma liga+datum,
  så det var en ren OMSKRIVNING, inte en sammanslagning: inget resultat behövde
  vägas mot ett annat. `oddset_result_stats` och `oddset_elo_rating` var redan
  rena (noll `leicester city`).
- **Ändring:** ett par in i `oddset.TEAM_ALIASES` (`leicester city` →
  `leicester`; kanonisk form = den entydigt dominerande i `oddset_results`).
  Samtidigt `varberg` → `varbergs bois` in i `live_radar.LIVE_TEAM_ALIASES` —
  det paret krävde INGEN DB-ändring eftersom resulthistoriken redan var hel
  (77 rader `varbergs bois`, noll `varberg`); det är enbart Flashscores
  presentation. Genitiv-plus-suffix faller mellan `_same_team`s regler:
  `varberg` är enordigt, så bara genitivregeln gäller, och `varbergs` räcker
  inte mot `varbergs bois`.
- **Skript:** `backend/scripts/migrera_lagnamn_alias.py` (oförändrad logik —
  den är generisk över `TEAM_ALIASES`; backupnamnet är nu ett `--backup`-
  argument så en omkörning inte tyst återanvänder 2026-08-02:s säkerhetskopia).
  **Backup:** `backend/data/backups/stryktips-2026-08-05-fore-leicester.db`.
- **Resultat:** `oddset_results` 11 298 rader oförändrat, 2 namn omskrivna,
  0 hopslagna; `leicester` 84 → 86. `home_raw`/`away_raw` bevarar källans egen
  stavning. `integrity_check=ok`, 0 foreign-key-fel. Omkörning: 0/0/0.
- **Drift:** snapshot-jobbet kunde INTE lastas ur (behörighetsspärr på
  `launchctl` i sessionen). Bedömd säkert ändå: inget insamlingsvarv kördes,
  13 min till nästa fullvarv, transaktionen är atomär med
  `busy_timeout=30000` och omfattar två rader — till skillnad från
  2026-08-02:s 885 omskrivningar över 11 796 rader. Backend omstartad.
- **Ingen signalversion bumpad.** Verifierat före ändringen: noll captures för
  Varberg/Falkenberg/Leicester i alla tre livetabellerna sedan v5-start, och
  klubbarnas enda journalrader ligger under den döda v3-kohorten
  (Leicester City–Genoa, 2 rader). v5-kohorten är alltså oförändrad.
  `V2.2-fingeravtrycket` oförändrat (`v22-be50c514`) — `TEAM_ALIASES` ingår
  inte i manifestets fingeravtryck.
- **Efterkontroll:** 540/540 tester gröna (2 nya detektortester).
  `lanklucka 96` rapporterar noll olänkade par. Falsk-merge-kontroll:
  `Varberg` ≠ `Varbergs GIF`, `Leicester` ≠ `Leicester City U21`.

## 2026-08-05 — Radarkohorter efter observerad kod, inte efter gränskonstanten

- **Bakgrund:** `RADAR_*_STARTED_AT` är handskrivna konstanter utan
  orsakssamband med när koden började köra. Insamlingsjobben startar en ny
  process varje tick ur ARBETSKOPIAN, så en versionsbump gäller i samma sekund
  filen sparas — inte när den committas och inte vid `*_STARTED_AT`. Journalen
  stämplade write-time-versionen (verkligheten) medan settlementet läste
  konstanten (avsikten). De gled isär åt BÅDA hållen:
  v5-gränsen sattes 16 h EFTER den verkliga växlingen (~2026-08-02T14:07Z) och
  v3-gränsen 3,5 h FÖRE (~2026-08-01T11:32–11:47Z).
- **Upptäckt:** 6 journalrader stämplade v5 låg i ett fönster settlementet
  kallade v4. Symtomet var litet; orsaken var det inte — **57 % av
  v4-kohorten (2 168 av 3 823 ögonblick) var v5-producerad.**
- **Bevisstandard:** journalen daterar den verkliga växlingen. Den stämplar
  `RADAR_VERSION` vid skrivning och `recorded_at` ligger 1–9 s efter
  `captured_at`, alltså realtid — inte efterkörning. Växlingsparenteserna är
  frysta i `live_radar.RADAR_OBSERVED_SWITCHES`. Commit-tid duger INTE som
  bevis: den första v5-raden skrevs 8 minuter före sin egen commit.
- **Regel (`live_radar.cohort_for`):** en rad hör till vN bara om vN-KODEN
  producerade den OCH den observerades i vN:s DEKLARERADE fönster. Annars
  `transitional` — ingen kohort. Rader flyttas ALDRIG till föregående kohort;
  det vore precis den kontaminering versionering finns för att förhindra.
  Inne i en observerad växling vet vi inte vilken kod som körde ⇒ transitional,
  aldrig gissat.
- **Rotfix:** kolumnen `radar_version` på `oddset_live_capture`,
  `oddset_live_fotmob` och `oddset_live_flashscore`. Nya rader bär versionen
  själva och behöver ingen rekonstruktion. Samma lärdom som presence-ledgern
  och `oddset_source_health_log`: **rekonstruera inte det du kan registrera.**
  Historiken bakfylls INTE — NULL betyder "härledd", och den skillnaden ska
  synas i efterhand.
- **Gränserna är ORÖRDA.** Det som ändrades är att koden slutade vara oense
  med dem.
- **Skript:** `backend/scripts/migrera_radar_kohorter.py`.
  **Backup:** `backend/data/backups/stryktips-2026-08-05-fore-radarkohorter.db`.
- **Resultat:** `oddset_live_moment_settlement` 3 273 ögonblick omstämplade
  till transitional (737 ur v3, 2 536 ur v4); `oddset_live_signal` 7 rader
  (6 ur v5, 1 ur v2). Kohorterna efteråt: v2 17 288 · v3 5 755 · v4 1 287 ·
  v5 2 529 · transitional 3 273. Journalen: v5 9 signaler (var 15), v4 24,
  v3 9, v2 1, transitional 7. `integrity_check=ok`, 0 foreign-key-fel.
  Omkörning: 0/0. Krockkontroll på journalens naturliga nyckel
  `(match_key, signal_version, typ, nivå)` görs FÖRE skrivning och avbryter.
- **KÄND BEGRÄNSNING:** journalens första rad är 2026-08-01T01:02:15Z.
  17 272 v2-märkta ögonblick före den — inklusive en v1→v2-växling omkring
  2026-07-25T10:41Z — går inte att validera och behåller sin deklarerade
  etikett. En påhittad transitional-etikett vore inte ärligare. v2 får därför
  inte användas som ren baslinje.
- **Konsekvens för mätningen:** v5:s blindkohort går från 15 till 9 signaler
  och v4 är oanvändbar som jämförelsebaslinje. Det är inte en förlust — de
  gamla siffrorna var uppblåsta av felmärkning.
- **Drift:** ingen launchd-ändring behövdes (inget varv pågick; migrationen är
  atomär). Backend omstartad, `cli.py live-tick` verifierad, `radar-facit`
  svarar med `transitional_n_signals` separerat från `historical_versions` —
  transitional är ingen äldre version och får inte läsas som en fjärde kohort.
- **Efterkontroll:** 546/546 tester gröna (6 nya kohorttester som låser båda
  glidningsriktningarna, växlingsfönstret, bevishorisonten och
  kontamineringsspärren).

## 2026-08-08 — `pool_backfill_log.retry_after`: settlementens omprövningstid

**Symtom (Samans ord):** "Återigen segar du med att avsluta pool spelen."
Kvällens Stryktipset 4965 och Topptipsetstryk 975 låg `Finalized` hos SvS med
full utdelning publicerad, medan appen fortfarande visade dem som öppna.

**Mätning före åtgärd** (`pool_backfill_log` ⨝ `pool_draw_settlement`,
30 observerade `not_finalized → ok`-övergångar):

| mått | värde |
|---|---|
| median gap `not_finalized` → `ok` | **6,21 h** |
| andel gap > 5,5 h | **100 %** |
| median spelstopp → facit | 8,47 h |

Backoffen var alltså inte *en del av* fördröjningen, den **var** fördröjningen.
SvS publicerade i tid; vi tittade inte.

**Två samverkande fel.**
1. `settle_recent` gjorde ofta sitt första försök *innan matcherna var
   färdigspelade* — en spelad kupong är kandidat från den sekund den bokförs.
   Det försöket kunde omöjligt lyckas, men det startade en 6-timmarsklocka som
   blockerade just det försök som hade lyckats.
2. Settlementen låg inne i det 30-minuters *basvarvet*, som är budgeterat för
   INSAMLING (odds, streck, sharp, PIT-frysning). Att settla en avgjord omgång
   kostar ett draw-anrop. De två kadenserna har ingenting med varandra att
   göra.

**Åtgärd.**
- **Kolumn `retry_after TEXT` på `pool_backfill_log`** (additiv, nullbar, via
  `storage.py`-migreringslistan — samma mekanism som övriga kolumntillägg).
  Varje loggrad bär sin EGEN tidigaste omprövning, härledd ur draw-payloaden
  vi ändå har i handen: matcher som rullar prövas när de rimligen är slut
  (avspark + 130 min), en färdigspelad omgång var 15:e minut, med ett tak på
  6 h. NULL = ingen åsikt ⇒ gammal fast backoff (historik och äkta 404).
- **`pool_played.match_finished()`** extraherad som EN delad definition av
  "matchen är färdigspelad", använd av livekortet och av omprövningstiden.
  Det var en parallell statuslista som gjorde två straffavgjorda cupmatcher
  till "pågående" tidigare samma dag.
- **Transportfel och ofullständig utdelning parkerar inte längre omgången** —
  ett nätfel säger ingenting om omgången, samma princip som att ett källfel
  aldrig får markera ett pris `unavailable`.
- **`cli._settle_pass()`** kör settlement på VARJE femminuterstick, även när
  `pool_tick_due` säger att inget basvarv behövs. Tak
  `SETTLE_PASS_MAX_DRAWS = 2` per produkt; uppmätt **0,15 s** i tyst läge, så
  radarns 180-sekundersbudget är orörd.

**Resultat.** Kvällens båda omgångar settlade direkt, och alla tre spelade
kuponger fick facit: Stryktipset 4965 (256 rader) 3× 11 rätt + 16× 10 rätt =
**1 758 kr, ROI +587 %**. Kupongvyn visar 13 kuponger · 13 med facit · 0 öppna.

**Förväntad kadens framåt:** facit inom ~15 min efter att SvS publicerar, mot
uppmätta 6–8 h. **Ingen bakfyllning** — `retry_after` är NULL på historiska
rader och ska förbli det.

**Efterkontroll:** 596/596 tester gröna (10 nya som låser omprövningstiden i
båda riktningarna: rullande matcher prövas inte för tidigt, färdigspelade
prövas inom kvarten, taket håller, straffavgjorda räknas som spelade,
transportfel parkerar inte, och historiska NULL-rader faller tillbaka på
backoffen).

## 2026-08-09 — b1024 ur Topptipset-familjen + scanhintet delas

Två åtgärder samma dag, båda utlösta av Samans observationer.

### 1. b1024-benchmarken borttagen ur Topptipset-familjen

**Skäl (Samans beslut):** budgeten i PH3-matrisen är ANTAL RADER, och vad en
budget betyder beror på utfallsrummets storlek.

| spel | matcher | möjliga rader | 1 024 rader = |
|---|---|---|---|
| Topptipset (alla tre) | 8 | 6 561 | **15,6 %** |
| Stryktipset/Europatipset | 13 | 1 594 323 | 0,06 % |

15,6 % av hela rummet är ingen selektion, det är en mattbombning — och
Topptipset har dessutom bara EN vinstnivå (8 rätt). Samma `config_key` mätte
alltså två olika saker beroende på produkt.

- **Kod:** `pool_system_ledger.benchmarks_for(product)` är nu ENDA källan till
  vad som mäts; frysning, championrapport och översikt läser samma familj.
  `EIGHT_MATCH_MAX_BUDGET = 512` gäller `topptipset`/`topptipsetstryk`/
  `topptipsetextra`. Stryktipset och Europatipset behåller 1 024 — där är den
  en genuin selektion.
- **Skript:** `scripts/ta_bort_topptipset_b1024.py` (torrkörning som default).
  **Backup:** `data/backups/stryktips-2026-08-09-fore-b1024-borttagning.db`
  (sqlite3-backup, inte filkopiering — databasen kör WAL).
- **Resultat:** 15 rader raderade i 12 grupper (topptipsetextra 9,
  topptipsetstryk 6). `integrity_check=ok`, efterkontroll 0 kvar.
  Topptipset-produkterna gick 15 → 12 konfigurationer i facitet; Stryktipset
  och Europatipset står kvar på 15. Championrapportens "bästa utmanare" för
  Topptipset Stryk 180 min gick från `b1024-saker +149 %` (n=1) till
  `b144-saker`.
- **ÄRLIGHETSNOT:** uteslutningen beslutades EFTER att raderna var synliga.
  Den vilar på utfallsrummets storlek och inte på deras ROI, men den är
  därmed inte en ren förregistrering. De kvarvarande Topptipset-jämförelserna
  ska läsas med det i minnet. Att familjen krymper gör dessutom FDR-
  korrektionen mildare för de kvarvarande utmanarna i just de produkterna.

### 2. Scanhintet delas mellan API och insamlingsvarv

**Symtom:** Topptipset Dagens hade inte fryst ett enda system sedan
2026-08-04 — dagen INNAN generation 2 infördes. Alla andra produkter fryste.

**Orsak:** Topptipset saknar listnings-API och hittas genom nummerscanning
(`_scan_draws`, 80 nummer framåt från ett hint). `main.py` läste hintet ur
meta (`latest_<product>` = 4259), men `cli.py` anropade `open_draws(product)`
UTAN hint och fick då kodens statiska seed **4177**. Scanfönstret blev
4169–4248, och Dagens omgångar låg på **4256–4259**. Appen visade dem;
varvet såg dem inte. Stryk (975 mot seed 966) och Extra (1856 mot 1840) låg
kvar inne i fönstret och fortsatte fungera, vilket dolde felet.

**Åtgärd:** `Storage.seed_hint()` / `Storage.store_seed()` — EN definition som
båda vägarna delar. Insamlingsvarvet läser hintet OCH skriver tillbaka det,
så det håller sig färskt även om ingen öppnar appen (tidigare underhölls det
bara av API-trafik). Hintet går bara FRAMÅT: ett kort scanresultat får aldrig
backa det, eftersom nästa varv då blir ännu blindare — precis den spiral som
gömde buggen.

**Verifierat i drift:** `list_draws('topptipset')` ger nu öppna 4256–4259,
`cmd_snapshot('topptipset')` snapshottar alla fyra, och `freeze_due` skriver
9 konfigurationer (inte 12 — budgettaket ovan). Ingen DB-ändring behövdes;
meta-hintet var redan korrekt.

**Not:** nio diagnosrader som skrevs under felsökningen (omg 4256,
`code_version='diagnos'`, simulerad frystid 15:09Z) togs bort direkt — de
hade blockerat den riktiga frysningen 14:59Z via `_frozen()`.

## 2026-08-11 — produktionsdatabasen flyttad till MacBook-server

**Skäl:** Saman valde ett direkt, reversibelt skifte från huvuddatorn till den
gamla Intel-MacBooken efter att ett fullständigt källprov var grönt, i stället
för ett tre dygn långt shadow-test.

**Skrivstopp och backup:** båda LaunchAgents som skriver på huvuddatorn
(`snapshot` och `pool`) laddades ur före kopieringen. Därefter skapades
`/tmp/spelkompisen-cutover-2026-08-11.db` med SQLite `.backup` från WAL-
databasen. `integrity_check=ok`, `foreign_key_check` utan rader. Vid skiftet
innehöll kopian 2 086 `oddset_matches` och 111 704
`pool_market_capture`; senaste poolpunkt var `2026-08-11T16:22:05Z`.

**Aktivering:** kopian skickades först som separat incoming-fil, verifierades
igen på MacBooken och bytte därefter namn atomiskt. Den tidigare testkopian
finns kvar där som
`backend/data/stryktips.pre-cutover-2026-08-11.db`. Huvuddatorns original-DB
är också orörd och fungerar som rollback. Ingen schema- eller innehålls-
migration gjordes av skiftessteget.

**Efterkontroll:** MacBookens första pool/live-varv ökade
`pool_market_capture` till 111 786 och senaste punkt till
`2026-08-11T16:27:27Z`. Nästa varv skrev ytterligare poolrörelser och en ny
radarsignal. Oddset-varvet skrev nya `oddset_source_health_log`-kontroller
till `2026-08-11T16:32:58Z`; de senaste 30 kontrollerna var samtliga gröna.
API-hälsan svarade `ok` och sidan svarade 200 från huvuddatorn efter att dess
egna backend/frontend hade stoppats.

**Enskrivarregel:** endast MacBookens snapshot- och pooljobb är nu laddade.
Vid rollback ska de först laddas ur innan huvuddatorns jobb startas. Om data
hunnit skrivas på MacBooken ska en ny SQLite-onlinebackup tas tillbaka före
rollback så att framåtriktat facit inte tappas.

## 2026-08-12 — inställda omgångar märks som inställda

**Problem.** Svenska Spel sätter `cancelled: true` på omgångens RESULTAT men
lämnar `drawState` på `Finalized`. Settlementet läste bara `drawState`, så en
inställd omgång lagrades som en vanlig avgjord omgång vars samtliga utfall
råkade saknas. Systemledgern dömde den då `utfall saknas för minst en match` —
alltså ett misslyckat rättningsförsök i stället för "spelades aldrig".

Upptäckt när Topptipset 4259 visade sig ligga bakom differensen 17 frysta mot
14 rättade i Idag-vyns Systemfacit.

**Omfattning.** 56 av 8 324 settlade omgångar (0,67 %), samtliga Topptipset,
från 2024-05-08 till 2026-08-10. Varje kandidat hittades lokalt (alla utfall
NULL, noll strukna matcher) och VERIFIERADES mot SvS resultat-API innan
skrivning: 56 bekräftade `cancelled: true`, noll avvisade.

**Åtgärd.** `scripts/migrera_installda_omgangar.py --skarp`
(backup: `data/stryktips-backup-installda-20260812-111648.db`).

- `pool_draw_settlement.draw_state` = `Cancelled` på 56 omgångar.
- `pool_system_ledger.settle_note` rättad på 9 rader från
  `utfall saknas för minst en match` till
  `omgången inställd — ingen insats, inget facit`. `settled_at` rördes inte —
  raderna ÄR avslutade, det var orsaken som var fel.

**Framåt.** `pool_settlement.settle_draw` skriver nu `CANCELLED_STATE` direkt
när resultatet är inställt, och `pool_system_ledger.settle_pending` skiljer
`cancelled` från `unresolvable` i sin rapport. En inställd omgång är inte en
misslyckad mätning — den är ingen mätning alls.

## 2026-08-14 — scanankaret tappade öppna Topptipset-omgångar

**Problem.** `Storage.seed_hint()` returnerade högsta sedda omgångsnummer, och
`_scan_draws` börjar `back=8` nummer före det. Svenska Spel publicerade
Topptipset Dagens längre fram än så: hintet stod på **4275** medan **4264**
fortfarande var öppen och stängde samma dag — elva nummer. Omgångarna
**4263–4266 föll under scanfönstret** och blev osynliga för insamlingsvarvet,
medan appen visade dem som vanligt (appen läser samma listning men användaren
ser bara det som returneras).

Samma fel som 2026-07-24, då `back` höjdes 4 → 8.

**Följd.** Inga snapshots och NOLL PH3-frysningar för 4263–4266. Upptäckt via
`/api/health`, som larmade `freeze_incomplete: h3 har 0/9 frysta system` för
4264 och 4265 — larmet byggt 2026-08-09 för precis den här klassen av tyst
bortfall fungerade som avsett.

**Åtgärd.** `seed_hint()` är nu scanANKARET: högsta sedda nummer, men aldrig
högre än lägsta omgång vi själva sett som `Open`, med `SCAN_ANCHOR_MAX_BACK`
(40) som skydd mot en omgång som fastnat. `stored_seed()` är det råa hintet och
är det `store_seed()` jämför mot, så ett kort scanresultat inte kan skriva ner
hintet. Golvet är mätt i stället för gissat och självläker.

Ingen datamigrering: inget felaktigt skrevs, det saknades data.

**Räddat.** Ett manuellt `pool-tick` 24 minuter före spelstopp gav 4264 och
4265 sina 9 systemfrysningar. De är stämplade `timely=0` eftersom h3-fönstret
passerat med 156 minuter — de sparas men räknas INTE i facitet. En
point-in-time-frysning kan inte bakfyllas; h3 för 4263–4266 är permanent
förlorad och det är den verkliga kostnaden för avbrottet.

**Tillägg samma dag.** Första fixen läkte inte av sig själv som påstått.
`draws` skrivs bara av `save_snapshot*`, som bara körs för ÖPPNA omgångar, så
en omgång som stängde utanför scanfönstret behöll `Open` för alltid — 61 sådana
spökrader fanns i Topptipset och pinnade ankaret på sin bound (49 uppslag per
varv i stället för 12). Två åtgärder, båda i kod och utan migrering:

1. `sync_draw_states()` skriver tillståndet för ALLA listade omgångar. Efter ett
   varv rättade sig 4262, 4263 och 4266 till `Finalized`.
2. Golvet räknar bara omgångar som rimligen är öppna: `state='Open'` OCH
   spelstopp inom 24 h bakåt. En omgång vars spelstopp passerade för 45 timmar
   sedan ÄR inte öppen oavsett vad raden säger, så de äldre spökraderna kan
   inte längre pinna ankaret.

Ankaret gick därmed 4235 (bounden) → **4264** (lägsta verkligt öppna) och
scanningen från 49 till 20 omgångar.

## 2026-08-21 — xG-luckorna var två fel, inget datahål

**Bakgrund.** MLS stod på 1 132/1 361 matcher med xG och La Liga på 767/847.
Antagandet var att Sofascore saknade datat. Det gjorde den inte.

### Fel 1: sidbläddringen var dimensionerad för fel ligastorlek

`scripts/backfill_xg_ligor.py` har `SIDOR_PER_SASONG = 14` med kommentaren
"14 täcker även en 380-matcherssäsong med marginal". MLS spelar **522–540**
matcher per säsong, alltså 18 sidor à 30 event. Sidorna 14+ nåddes aldrig, och
luckorna låg därför exakt på varje säsongs FÖRSTA matcher — 2024-02 t.o.m.
2024-04 (104 st) och 2025-02 t.o.m. 2025-05 (125 st). Inget annat mönster
fanns; alla lag hade ~17 luckor var.

Åtgärd: `--sidor 22`. Backup `stryktips-2026-08-10-fore-xg-luckor.db` togs av
skriptet före körning. Resultat: **+228 xG, matchantal oförändrat
1 361 → 1 361** (alltså inga dubbletter), 0 fel, `integrity_check: ok`.
Kördes 5,0 min.

### Fel 2: en enda felstavning i football-datas fil splittade en klubb

`merged_results.to_canon()` kortsluter på `if name in canon: return name` —
"namnet finns bland football-datas namn, alltså ÄR det kanoniskt". Det vilar
på att källan är internt konsekvent. Det är den inte: football-data skrev
`Rayo Vallecano` **en gång** och `Vallecano` **77 gånger**. Den enda raden
lyfte in varianten i `canon`, kortslutningen returnerade namnet oförändrat,
och det redan verifierade aliaset `rayo vallecano → vallecano` nådde aldrig
fram.

Följden var värre än saknad xG: klubben fanns som **två identiteter**, så La
Ligas fit bar **76 dubblettmatcher** (847 rader där 771 är rätt — 380/säsong ×
2 färdiga säsonger + 11 spelade i 2026/27) och 77 matcher stod utan xG trots
att Sofascores 78 rader låg där hela tiden.

Åtgärd: ett verifierat alias vinner nu över kortslutningen **när även aliasets
mål är kanoniskt**. Står båda stavningarna i `canon` är det bevis på att
källan är inkonsekvent, inte på att det är två klubbar. Är målet inte
kanoniskt gäller kortslutningen som förut, så ett historiskt alias kan
fortfarande aldrig mappa bort en exakt identitet (`ifk goteborg → goteborg`).

Säkerhetskontroll före ändring, över alla sju aliasligor: **exakt ETT par**
berörs (`rayo vallecano` 1 fd-rad mot `vallecano` 77). Inget annat alias har
både källa och mål i `canon`.

Ingen SQL kördes för fel 2 — det var en läsvägsrättelse, inga rader ändrades.

### Fel 3 (upptäckt på köpet): fitten bytte xG-skala mitt i serien

`Storage.RESULT_STATS_PRIORITY` stod på `flashscore` före `sofascore`. Det
valdes när Flashscore blev radarns ankare — men det argumentet gäller LIVE,
där Sofascore rapporterade xG som 0.0 i stället för att utelämna det. För
settlad resultatstatistik finns inget sådant problem, och de två mäter
bevisligen inte samma sak:

> 47 matcher där båda mätt: **Flashscore − Sofascore = −0,19 xG per lag** i
> snitt (median 0,00 · sd 0,384 · största avvikelse 1,99). Bara 63 % av de 94
> lagvärdena ligger inom ±0,10.

Flashscore vann alla 47, och eftersom den började samla 2026-08-06 låg de
uteslutande på de nyaste matcherna: **45 %** av Allsvenskans 40 senaste,
**42 %** av Eliteseriens, **55 %** av MLS. Fitten är tidsviktad, så exakt de
tyngst vägande matcherna bytte skala — modellen läste ett anfallstapp som bara
var ett källbyte.

Åtgärd: `sofascore` först. Flashscore står kvar som korskontroll och som
fallback när Sofascore genuint saknar matchen, alltid stämplad med provider.

### Efter

| liga | matcher | med xG | täckning | provider |
|---|---:|---:|---:|---|
| allsvenskan | 619 | 618 | 99,8 % | sofascore |
| bundesliga | 612 | 611 | 99,8 % | sofascore |
| eliteserien | 626 | 625 | 99,8 % | sofascore |
| la_liga | 771 | 768 | 99,6 % | sofascore 767 · flashscore 1 |
| mls | 1 361 | 1 360 | 99,9 % | sofascore |
| obosligaen | 632 | 629 | 99,5 % | sofascore |
| premier_league | 760 | 760 | 100 % | sofascore |
| serie_a | 760 | 760 | 100 % | sofascore |
| superettan | 640 | 639 | 99,8 % | sofascore |

### Versionskonsekvenser

`MODEL_DATA_VERSION` 5 → 6 (två ändringar i samma process). V2.2:s frysta
manifest v8 fick inte absorbera den — dess EGEN `change_policy` kräver nytt
manifest när en liga i FIT_POOLS byter datagenererande process, och både La
Liga och Allsvenskan berörs. **Manifest v9** skrevs med
`model_signal_version` `m22-9e2d2b4b → m22-f0e0257f` och `feature_version`
`f22-d6baf69c → f22-8a90906b`. Äldre manifest blandas aldrig in.
Sharp-pipelinen är orörd, så sharp-CLV-facitet rörs inte.

## 2026-08-21 — Ligue 1 in som resultat- och statistikliga

**Bakgrund:** Saman: "Xg finns garanterat, vi borde kunna backtracka samtliga
stora ligor … Fixa för samtliga ligor." Av de stora europeiska ligorna saknades
Ligue 1 helt — varken odds, resultat eller xG samlades.

**Skript:** `backend/scripts/backfill_xg_ligor.py --ligor ligue_1 --sasonger 3
--sidor 16 --skarpt`. Backuper: `--backup ligue1` och `--backup reims`.
Ingen ad-hoc-SQL; inga rader raderades.

### Identiteterna lästes, aldrig gissades

Pinnacle 2036, Kambi `football/france/ligue_1`, Sofascore UT 34, Flashscore
`FRANCE: Ligue 1`, FotMob `FRA`/`Ligue 1`, Smarkets `france-ligue-1`,
football-data `F1` (matarligan `F2`). Varje värde bekräftades mot källans eget
svar. `_fd_result_rows(..., div=)` kontrollerar dessutom filens EGEN
divisionskod — football-data har serverat fel liga på rätt URL förr.

`ligue_2` är resultatliga men läggs MEDVETET inte i `SOFA_UT`: den fittas inte,
så den ska inte kosta statistikanrop.

### Två namnfel, samma signatur båda gångerna

Första bakfyllningen nådde 145 av 612 matcher. Fördelningen avslöjade felet:
varje saknat lag saknade **exakt 68** matcher, alltså två hela säsonger. Ett
datahål är aldrig så jämnt fördelat — det är en identitet som inte länkar.
Nio verifierade alias räckte (`as monaco → monaco`, `olympique de marseille →
marseille`, `olympique lyonnais → lyon`, `paris saint germain → paris sg`,
`rc lens → lens`, `rc strasbourg → strasbourg`, `saint etienne → st etienne`,
`stade brestois → brest`, `stade rennais → rennes`).

**Paris-fällan:** football-data har BÅDA klubbarna — `paris` = Paris FC och
`paris sg` = Paris Saint-Germain. Fuzzy hade kunnat dra `paris saint germain`
till `paris`. Den vägen är spärrad explicit i `TEAM_REJECTED_LINKS`.

Andra körningen lämnade 35 luckor, och samma signatur igen: **34 av 35 var
Reims**, alla i 2024/25. Sofascore skriver `Stade de Reims`. Klubben syntes
inte i den första namnjämförelsen därför att den provet bara läste tre sidor av
två säsonger — Reims åkte ur efter 2024/25 och fanns inte i urvalet. Aliaset
`stade de reims → reims` är skrivet. Notera att `_team_sim` ger 1,0 här, men
bakfyllningens `_target` matchar MEDVETET bara exakt eller via alias: fuzzy får
aldrig avgöra vilken match ett xG-par skrivs till.

### Integritetsspärren löste ut — och hade rätt

Skriptet avbröt på `matcher 612 → 613`. Den 613:e är Marseille–Strasbourg
2026-08-21 ur Sofascore, som football-data ännu inte publicerat.
306 + 306 + 1 = 613 är exakt rätt för tre säsonger. Spärren gjorde sitt jobb:
den ska larma vid varje förändrat matchantal, och skillnaden mellan en dubblett
och en ny match avgörs av en människa, inte av skriptet.

### Läge

**578/613 (94,3 %)** med xG. De 35 återstående fylls när Sofascore svarar igen
— källan började returnera 403 efter kvällens anrop, och den gränsen
respekteras. `integrity_check: ok` efter varje körning.

Ligue 1 står **utanför `MODEL_LEAGUES`** tills täckningen är hel. Inträdet
kräver dessutom en per-liga-kalibrerad `T`, som i sig är en ändrad
datagenererande process — båda görs i EN ändring, inte i två.

### Versionskonsekvenser

- Live-radarn: `chance-gap-shadow-v10 → v11`, fönster från
  2026-08-21T22:00:00Z. Se `docs/radar-scope-v11-2026-08-21.md`. Enbart
  populationen ändras; trösklar och länkning är oförändrade.
- V2.2: **manifest v10** ersätter v9, som hann samla NOLL captures.
  `model_signal_version` `m22-f0e0257f → m22-2ea820a8`, `feature_version`
  `f22-8a90906b → f22-109a6fab`. Ligue 1 ingår inte i V2.2:s `SCOPE_LEAGUES`,
  men kontraktet mäter den datagenererande PROCESSEN, inte scopet.
  OBS: `feature_version` hashar manifestets EGET experimentnamn, så värdet
  måste läsas ut EFTER att den nya manifestfilen finns — annars fryser man in
  ett värde som runtime aldrig kommer att producera.
- Sharp-pipelinen är orörd. Sharp-CLV-facitet rörs inte.

## 2026-08-23 — Ligue 1-retry slutförd

Den dokumenterade 403-pausen ovan upphörde och samma verifierade
bakfyllningsväg kunde köras klart. Ingen ad-hoc-SQL och ingen historisk
prisbakfyllning användes. Efterkontroll: **621/622** resultat har xG (99,8 %).
Enda återstående lucka är Nantes–Toulouse 2026-05-17, 0–0. Den betraktas som
saknad statistik, inte som 0,00–0,00 xG. Matchantalet och identitetskontrollen
är gröna.

2026-08-24-arbetet med PH5-vyn gjorde **ingen DB-migration**: frysta odds och
streck fanns redan point-in-time i `sharp_snapshots` respektive `snapshots`.
Detalj-API:t läser sista observation `<= pool_system_ledger.frozen_at`; senare
värden kan därför inte läcka bakåt.

## 2026-09-02 — `jackpot_close` i settlementlagret

**Vad.** `pool_draw_settlement` fick två additiva, nullbara kolumner:
`jackpot_close REAL` och `jackpot_close_observed_at TEXT` (migreringslistan i
`storage.py`). Värdet är senast VERIFIERADE jackpotobservation i
`pool_draw_snapshot` (`jackpot_source='verified_endpoint'`) vid eller före
`regCloseTime`; `pool_settlement.jackpot_at_close()` skriver det vid varje
nytt settlement.

**Bakfyllning.** `scripts/migrera_jackpot_close.py --skarp` kopierade
observationen till redan settlade omgångar. Det är resultatstatistik i
CLAUDE.md:s mening: observationen gjordes vid rätt tid och låg redan i DB;
ingen jackpot hämtades i efterhand och `draw.fund` används aldrig.

- Kandidater: 8 395 settlade omgångar utan värde.
- Med verifierad observation före stängning: **9** (Stryktipset 4963, 4965,
  4968; Europatipset 2593, 2594, 2595, 2597, 2600, 2602). Snapshot-serien
  börjar 2026-07-24, så äldre omgångar förblir NULL = oobserverad, aldrig 0.
- Backup före skrivning: `data/stryktips-backup-jackpot-20260902-174304.db`
  (SQLite onlinebackup).
- Efterkontroll: 9 rader med `jackpot_close`, 0 fel.

**Konsument.** `/api/pool/turnover-prognos` visar prognos mot utfall per
jackpotomgång (Historik → Prognosträff). Prognosen `_projected_turnover` är
fortsatt jackpotblind; grinden `JACKPOT_MODEL_MIN_N = 30` per produkt är
förregistrerad i `main.py` innan en jackpotdimension får prövas.

**Samma dag, ingen migrering:** `pool_pit_total_features` (pit-total-v1) är en
ny tabell som bara fylls framåt av `pool_dataset.build_total_draw`; inga
historiska totaler bakfylls.

## 2026-09-02 (kväll) — pit-total-v1: rader före seriens fönster borttagna

**Vad hände.** Pool-ticken på servern kör alltid arbetskatalogens kod, så
`build_total_draw` var i drift ~50 minuter efter att den skrivits — före
commit och före fönsterspärren. Första `build_recent` byggde då alla passerade
horisonter för de senaste omgångarna: **487 rader** med as-of från 2026-08-25,
varav 459 `total_eligible=0` som betydde "serien fanns inte än", inte "Pinnacle
saknade total". Enligt kohortregeln hör rader före det deklarerade fönstret
till ingen kohort.

**Åtgärd.** `pool_dataset.TOTAL_FEATURE_START_AT = "2026-09-02T16:00:00Z"`
gatar byggaren (horisont med as-of före fönstret ⇒ ingen rad).
`scripts/migrera_pit_total_fonster.py --skarp` tog bort de 487 raderna.

- Backup före skrivning: `data/stryktips-backup-pittotal-20260902-180633.db`.
- Efterkontroll: 0 rader kvar i `pool_pit_total_features`; pit-v4, captures
  och `sharp_total_snapshots` orörda.
- Serien börjar därmed ärligt vid driftsättningen; första riktiga rader väntas
  från omgångar vars horisonter passerar efter 16:00Z den 2 september.

Lärdom (även i minnet): skriv fönsterspärren FÖRST i en ny insamlare/byggare
på servern — ticken väntar inte på commit.

## 2026-09-02 (natt) — Championship-provideridentiteter hopslagna

**Bakgrund.** Första produktionsvarvet efter att Championship öppnades i
Oddset skapade 15 matcher. Två fysiska matcher låg dubbelt eftersom Pinnacle
och Kambi använde namnpar som föll under den konservativa sidogränsen:
`Queens Park Rangers`/`QPR` och
`Birmingham City`–`Wolverhampton`/`Birmingham`–`Wolves`. Liga, motståndare och
avspark var identiska. Endast `oddset_odds` hade hunnit referera till de rena
Kambi-raderna; ingen signal, prediction, frånvaro eller annan konsument gjorde
det.

**Kod och spärrar.** De tre normaliserade namnen lades som explicita alias;
den globala fuzzy-tröskeln ändrades inte.
`backend/scripts/migrera_championship_identitet.py` kräver exakt aliasnormaliserat
hemma-/bortalag, känd avspark på båda sidor och högst 15 minuters skillnad.
Flera mål eller varje referens utanför `oddset_odds` stoppar hela
transaktionen. Tester verifierar flytt, oförändrat radantal, idempotens och
rollback vid blockerande referens.

**Produktionsutfall.** Spelkompisens fyra tjänster stoppades; Chartervakt och
Bonusvakt berördes inte. Skriptet skapade SQLite-onlinebackupen
`data/backups/stryktips-2026-09-02-fore-championship-identitet.db` och slog
ihop:

- `svs:1028142653` → `pin:1635003004` (QPR–Middlesbrough);
- `svs:1028142650` → `pin:1635126665` (Birmingham–Wolves).

Matcher: **15 → 13**. Hela databasens `oddset_odds`: **583 134 → 583 134**.
Kvarvarande aliasdubbletter: **0**. `PRAGMA integrity_check`: **ok**.
Tjänsterna startades igen, `/api/health` och Oddsets delhälsa svarade `ok`.
Produktionscommit: `c2792ff`.

## 2026-11-30 — spelai-schema-v2: `spelai_inbox.klartext_json` (nattpasset, WP-C)

**Varför.** Inkorgen strippade tyst agentens `klartext` (vad/påverkan/utan svar) och
alternativens `foljd` (granskningen 2026-11-30), så mobilkortet saknade klartext och
genomförandet fick inte veta följden av varje val.

**Ändring.** `app/spelai/schema.py`: `SCHEMA_VERSION = "spelai-schema-v2"`,
`ADDITIVE_COLUMNS = (spelai_inbox.klartext_json TEXT)` som läggs till med
`ALTER TABLE … ADD COLUMN` om den saknas (nullable, inga befintliga rader ändras, append-only-
triggrarna orörda). `foljd` bärs i `alternativ_json` som förut (bara nya poster).

**Produktionsutfall (23:5xZ).** `scripts/migrera_spelai.py` skapade onlinebackupen
`data/backups/stryktips-2026-11-30-fore-spelai.db` och lade till `spelai_inbox.klartext_json`.
Inga tabeller skapades, 24 append-only-triggrar, `facit_start` oförändrad. Skyddade tabeller
oförändrade (snapshots 576 910, sharp_snapshots 137 636, draws 469, pool_draw_settlement
8 639, pool_event_settlement 79 722, pool_system_ledger 6 144). `integrity ok`. 19 s.
Äldre inkorgsposter har `klartext_json = NULL` (ingen bakfyllning).
