# Vakten — deterministisk driftvakt (vakt-v1, 2026-10-01)

**Varför:** Sofascore svarade 403 i varje källprov från 2026-09-25T10:43:18Z i sex
dygn utan att något syntes i appen. Testsviten var röd ett dygn 2026-09-02 utan
att någon såg det, och en kupongkrasch (`NameError` i backend) låg kvar 24–27/9.
Vakten ska upptäcka sådant före Saman och visa det på **Idag** — aldrig som
ntfy/push (Samans beslut 2026-09-02).

**Vad den inte gör:** ingen AI, inga anrop till datakällor (Pinnacle, Svenska Spel,
Sofascore …), inga skrivningar i databasen (den öppnas `mode=ro`), inga omstarter
och inga spel. Den LÄSER artefakter som redan finns och skriver ett läge.

## Körning

| Vad | Hur |
|---|---|
| Schema | launchd `com.saman.spelkompisen.vakt` (`backend/scripts/com.saman.spelkompisen.vakt.plist`), `StartInterval` 1800 s + `RunAtLoad` |
| Manuellt | `cd backend && .venv/bin/python -B cli.py vakt` (utskrift med per-kontroll-tider i terminal) |
| Testsviten nu | `cli.py vakt --tester-nu` (annars en gång per natt) |
| Prov utan sidoeffekter | `cli.py vakt --utan-tester --utan-fetch --status-dir /tmp/x` (+ `--data`, `--db`, `--repo` för andra sökvägar) |
| Tjänst | `tools/tjanster.sh status vakt` · `start vakt` · `stopp vakt` (grupp *Server & övervakning*) |

En körning åt gången (`flock` på `<status>/.vakt.lock`). En kontroll som kraschar
fäller aldrig de andra: den ger `vakt_check_failed` (warning) med undantagstypen,
och kontrollens senaste kända fynd och tillstånd bärs oförändrade (`carried`).

## Var läget skrivs och hur man läser det

- `backend/data/vakt/vakt.json` — senaste läget, skrivs atomiskt (tmp + `os.replace`):
  `version` (`vakt-v1`), `checked_at`, `counts`, `findings`, `checks` (per kontroll:
  `ok`, `ms`, detaljer eller `error`), `paths` och `state` (loggoffsets, senaste
  testkörning, experimentens senaste status). Katalogen kan styras med
  `SPELKOMPISEN_VAKT_DIR`.
- `backend/data/vakt/vakt-logg.jsonl` — EN rad per körning (tid, antal per nivå,
  `level:kind:key` per fynd, kraschade kontroller). Append-only.
- `backend/data/vakt-launchd.{out,err}.log` — launchd; utskriften är kort (fynd +
  kraschade kontroller).

Ett fynd: `{level: error|warning|info, area, kind, key, message, since, last_seen,
check, …detaljer}`. `since` = när felet först sågs; det bärs mellan körningar på
`kind` + `key`. Där kontrollen vet starttiden ur sina data (källprovets första
felkörning, testsvitens första röda natt) anges den direkt. `held: true` = fyndet
sågs inte i den här körningen men ligger kvar (se *hålltid*).

**I appen:** `/api/health` läser `vakt.json` via `pool_health._vakt_issues`:
fel/varningar blir `pools.issues` med `product: "server"` och fyndets `kind`;
info-fynd blir ALDRIG issues (frontendens `splitPoolIssues` räknar allt som inte är
`warning` som fel) utan ligger i `vakt: {checked_at, version, notes}` på toppnivån.
Idag visar `⚠️ Driften behöver tillsyn` (fel), en ihopfälld `Drift att se över: …`
(varningar) och `Vakten noterade senaste 7 dygnen: …` (info). Databasbackupens
varningar (också `product: "server"`) flyttade från "Poolunderlag" till samma
driftrubrik. Saknas `vakt.json` ⇒ `vakt_missing`; äldre än 90 min ⇒ `vakt_stale`
(senaste kända fynd visas ändå); oläslig ⇒ `vakt_unreadable`.
`cli.py kallhalsa` visar samma sak i poolhälsans utskrift.

## Kontrollerna och trösklarna

| Kontroll | Fynd (`kind`) | Nivå | Tröskel / regel |
|---|---|---|---|
| **A. källor** — `backend/data/kalltest-macbook-192.168.50.100.jsonl` | `kalla_nere` (key = källa) | error | källan fallerat (`outcome: source_error`) i ≥ 2 källprov i rad; `since` = första felkörningens `at`, meddelandet bär senaste `note`. Bara källor som finns i senaste körningen bedöms |
| | `natverk_nere` (key `kalltest`) | warning, error vid ≥ 2 i rad | körningar med `infrastructure_error`/DNS-fel. Sådana rader är ingen observation av källan: de varken bryter eller förlänger en källas felserie |
| | `kalltest_stale` | warning | senaste körning äldre än 2 × 6 h = 12 h, eller loggen saknas |
| **B. jobb** — `launchctl list` via `tools/spelkompisen_tjanster.py` (`Launchd.state`) för backend, frontend, snapshot, pool, backup, kalltest, vakt | `jobb_ej_laddat` | error (warning om avstängd med `--permanent`) | tjänsten är inte laddad |
| | `jobb_nere` | error | KeepAlive-tjänst (backend/frontend) utan PID |
| | `jobb_exit` | warning | schemalagt jobb med senaste exit ≠ 0. Källprovet avslutar med 1 när en kritisk källa fallerar — meddelandet hänvisar då till `kalla_nere` |
| **B. insamling** — append-only-tabeller, databasen `mode=ro` | `insamling_star_still` (key `pool`/`oddset`) | error | senaste `pool_market_capture.fetched_at` (bara när en öppen omgång finns) resp. Pinnacles icke-live-rad i `oddset_source_health_log` äldre än **90 min** |
| B. insamling — ATG (Big 9, 2026-10-24) | `insamling_star_still` (key `atg`) | warning | senaste lyckade `atg_offering_capture.fetched_at` äldre än **13 h** (basvarvet går var 6:e timme); bara när tabellen finns |
| **C. backend** — `backend-server.out.log` (accesslogg) | `backend_5xx` (key `access`) | warning | ≥ 5 svar 5xx sedan förra körningen, eller ≥ 3 på samma endpoint (sökväg utan querysträng); visar de värsta |
| — `backend-server.err.log` | `backend_traceback` (key `err`) | warning | ≥ 1 nytt slutligt undantag som inte är nät; visar sista undantagsraden |
| | `natverk_nere` (key `backend`) | warning | ≥ 1 nytt `ConnectError`/DNS-fel (`nodename nor servname` m.fl.) — nätet, inte en bugg. Timeouts räknas bara i sammanfattningen |
| **D. drift** — git/ps i driftkopian | `backend_kor_gammal_kod` | warning | senaste commit i `backend/app` > backendprocessens start + 5 min |
| | `appen_ej_byggd` | warning | senaste commit i `frontend/src` > mtime på `frontend/dist/index.html` + 5 min, eller dist saknas |
| | `main_ej_utcheckad` | warning | `origin/main` har commits som HEAD saknar (efter `git fetch --quiet origin`, 30 s timeout; hämtfel noteras i `checks.drift.fetch` men larmar inte) |
| | `opushade_commits` | warning | HEAD har commits som `origin/main` saknar |
| | `ocommittat_i_driftkopian` | warning | ändrade SPÅRADE filer (`git status --porcelain --untracked-files=no`) |
| **E. tester** — `tools/kontroll.sh` | `tester_roda` (key `kontroll`) | error | senaste nattliga körning röd eller timeout; `since` = första röda natten i serien |
| **F. server** | `disk_lag` | warning < 10 GB, error < 3 GB | ledigt på volymen med `backend/data`; databasens storlek står i `checks.server.db_bytes` |
| **G. experiment** — `pool_tests.catalog()` (samma som `/api/pool/tests`) | `test_status_andrad` (key `id:före->efter`) | info | ett tests rubrikstatus bytte sedan förra körningen |
| | `avlasningspunkt_nadd` (key = test) | info | underlaget PASSERADE kravet (`n/krav` gick från under till på/över) medan testet fortfarande `samlar` |
| **H. identitet** (vakt-v3, 2026-10-04) — `oddset_matches`, databasen `mode=ro` | `oddset_delad_identitet` (key `oddset`) | warning | en kommande match har en ren Pinnacle-rad och en ren Svenska Spel-rad: samma liga, avspark högst 2 h isär, samma truppmarkörer och minst ett gemensamt lag (`norm_team` + `oddset.ODDS_LINK_ALIASES`; landslag på landskod). Meddelandet visar tre exempel och `pairs` högst 20 |
| **I. poolens Pinnacle-länk** (vakt-v4, 2026-10-13, beslut koordinatorn-2026-10-13-pool-namnmatchning) — `draws`, `pool_market_capture`, `pool_match_diagnostic`, `mode=ro` | `pool_pinnacle_saknas` (key `produkt:omgång`) | error | spelstopp inom **6 h**, senaste sharp-capture för matchen är inte `matched`/`derived`, och poolmatcharens diagnostik från samma varv (`last_seen_at` ≥ capturen) har en kandidat med avspark inom `POOL_ANCHOR_S` (15 min). Alltså ett namnfel, inte en match Pinnacle saknar. Meddelandet visar SvS-namn och kandidat; `events` per match |
| **J. agentens roller** (vakt-v4, 2026-10-13, beslut koordinatorn-2026-10-08-larm-rollfel) — `spelai_run`, `mode=ro` | `roll_fel_i_rad` (key = roll) | error | de **2** senaste körningarna för samma roll har status `fel` eller `timeout`; `since` = första misslyckade körningen i serien, orsaken (`note`, t.ex. "OAuth session expired") står i meddelandet. En lyckad körning släcker. Larmkörningen hos agenten dedupliceras på `since`, så en serie ger högst ett larm |
| **K. livekassan** (vakt-v4, 2026-10-13, beslut drift-2026-10-12-live-orattade) — `spelai_live_bet`/`spelai_live_result`, `oddset_matches`, `mode=ro` | `livespel_orattat` (key `livekassa`) | error | ett fiktivt livespel saknar facit mer än **3 h** efter förväntat slut (avspark + `livekassa.RATTAS_EFTER` 110 min; okänd match räknas från när spelet lades minus spelminuten). `since` = tidigaste förväntade slutet, `spel` högst 20 |
| **L. Sofascores veckoprov** (vakt-v5, 2026-10-14, beslut koordinatorn-2026-10-14-sofascore-larm) — `backend/data/sofascore-veckoprov.jsonl` | `sofascore_svarar` (key `sofascore`) | warning | minst en Sofascore-endpoint svarade OK i senaste veckoprovet. Sofascore är ur det ordinarie källprovet sedan 2026-10-14; `kalltest_ip.py` provar den en gång i veckan (`VECKOPROV`, egen logg, påverkar aldrig exitkoden). Ett nekat prov är tyst |
| | `sofascore_veckoprov_gammalt` | info | senaste veckoprovet äldre än 8 dygn |
| **M. oddskällor per liga** (vakt-v6, 2026-12-22) — `oddset_source_health_log`, `mode=ro` | `oddskalla_nekar` (key = källa) | warning | en kärnkälla (`oddset_health.core_sources`) har misslyckats i minst **hälften** av kontrollerna för en liga senaste **6 h** (minst 6 kontroller). Bakgrund: Smarkets svarade 429 på 28 % av kontrollerna i minst en månad utan larm, eftersom källprovet gör ett enda anrop och `oddset_health` nöjer sig med ett lyckat svar per 90 min. `ligor` listar alla; meddelandet visar fem. Slocknar av sig självt när hämtningarna går igenom |

**Hålltider:** info-fynd ligger kvar 7 dygn efter senaste observation;
`backend_5xx`, `backend_traceback` och backendens `natverk_nere` ligger kvar 24 h
(annars syns ett skov bara i 30 min). Övriga fynd försvinner när orsaken är borta.

## Detaljer och medvetna avvägningar

- **Insamlingens liv mäts INTE på `snapshots`/`sharp_snapshots`.** De är
  förändringsserier (observationstidsregeln 1): under normal drift 17/9–1/10 hade
  de luckor på 150 resp. 187 min, medan `pool_market_capture` och Pinnacles rader i
  `oddset_source_health_log` aldrig hade mer än 30 min. 90 min = tre missade
  basvarv. `oddset_health` larmar redan efter 45 min på meta-stämplarna; vaktens
  kontroll är ett oberoende bakstopp på själva artefakterna.
- **Senaste tid jämförs som tid**: de 200 senast inskrivna raderna (rowid) tolkas
  och den största tiden väljs — databasen blandar `Z`, `+00:00` och mikrosekunder,
  så SQL:s `MAX` över text räcker inte.
- **Backendloggarna läses inkrementellt.** Byte-offset och inode sparas i
  `state.backend_log`. Krympt fil eller ny inode ⇒ läs om från 0. Första körningen
  läser högst de sista 5 MB (halv första rad kapas) och dess fynd hålls inte kvar:
  de beskriver gamla skov, inte vad som hänt sedan vakten började. Bara hela rader
  konsumeras. En undantagskedja (`The above exception was the direct cause…`)
  räknas som EN händelse, och ett undantag som skrivs just när vakten läser
  (ramar men ingen undantagsrad ännu) läses om nästa gång i stället för att tappas.
- **Backendprocessens starttid** = nu − `ps -o etime=` (förfluten tid) i stället för
  `lstart`: ingen lokal tidszon eller locale att tolka, och testbar med injicerad
  klocka. 5 min marginal eftersom `etime`/`%ct` har sekundupplösning (backend
  startades 2026-09-29T23:47:33Z, commit 23:47:34Z — samma omstart) och
  "redigera → starta om → committa" inte ska larma. `backend/cli.py` ingår inte:
  uvicorn läser den inte, launchd-jobben startar den på nytt varje varv.
- **git i driftkopian** körs med `--no-optional-locks` så att vakten inte skriver
  index eller lås. `git fetch` skriver däremot `origin/main` och `FETCH_HEAD` — det
  är hela poängen med D3; `--utan-fetch` stänger av det.
- **Testsviten** körs en gång per lokalt dygn (Europe/Stockholm): första körningen
  efter 03:00 när senaste start ligger före dagens 03:00. Den körs ALDRIG i
  driftkopian: `git worktree add --detach <tmp>/wt HEAD`, symlänkar till
  driftkopians `backend/.venv` och `frontend/node_modules`, `tools/kontroll.sh`
  (som sätter `SPELKOMPISEN_DB` till en temporär fil), timeout 15 min med hela
  processgruppen dödad, och alltid `git worktree remove --force` + `prune` efteråt.
  Resultatet (`ok`, `exit_code`, `head`, sammanfattningsraderna, första felraderna,
  tid) sparas i `state.tests` och bärs mellan körningar.
- **Experimentkatalogen läses skrivskyddat**: `Storage(path, read_only=True)`
  (`mode=ro`, inget schema, ingen mkdir). `gater._ph4_oot` → `main.turnover_prognos()`
  öppnar en egen `Storage()`; under katalogläsningen byts `main.Storage` mot en
  skrivskyddad fabrik till samma databas och återställs direkt efteråt.
  `avlasningspunkt_nadd` noterar bara ÖVERGÅNGEN: poolopt står på 62/40 efter sin
  avläsning vid 40 och ska inte läsas av igen förrän vid 120 (Samans beslut 5aA),
  så ett permanent "nått" vore en inbjudan att titta. Första körningen är baslinje.
- **Oddsets matchidentitet (H)** fångar samma match i två rader, både
  listfönsterfelet (170 par 2026-10-03) och namnmissar som PSG ↔ Paris
  Saint-Germain. Ett gemensamt lag räcker som bevis, eftersom ett lag spelar en
  match i taget. Truppmarkörerna (U21, dam, II …) måste vara lika, och damlandslag
  och U-landslag får ingen landskod. Bara kommande matcher räknas; tider jämförs
  som tider. Nivån är varning: den startar ingen larmkörning hos agenten (bara
  `error` gör det), och åtgärden är ett beslut, inte en omstart. Insamlingen läker
  aldrig en dubblett själv (käll-id:n är write-once). Utredning och sammanslagning:
  `docs/overlamningar/overlamning-2026-10-03-oddset-identitet.md`.

## Driftsättning (efter merge till main)

1. `cd ~/spelkompisen/frontend && npm run build` (Idag-vyn har ny driftsektion).
2. `cp ~/spelkompisen/backend/scripts/com.saman.spelkompisen.vakt.plist ~/Library/LaunchAgents/`
   och `tools/tjanster.sh start vakt` (= `launchctl bootstrap gui/501 …`; `RunAtLoad`
   kör första kontrollen direkt — inklusive testsviten om klockan är efter 03:00).
3. `tools/tjanster.sh omstart backend` (nya `/api/health`-fält).
4. Kontroll: `cat backend/data/vakt/vakt.json | head`, `tools/tjanster.sh status vakt`
   och Idag i appen.

Första kontrollen läser loggarnas sista 5 MB och kan därför visa gamla 5xx-/
undantagsskov i 30 min, märkta "vaktens första läsning".

## Kända fel (vakten v2, 2026-10-02)

Ett utrett fel med fattat beslut ska inte ligga rött på Idag i veckor. `KANDA_FEL` i
`app/vakt.py` kvitterar sådana fynd:

| Fält | Betydelse |
|---|---|
| `kind`, `key` | vilket fynd |
| `text` | måste finnas i meddelandet; annars är det ett nytt fel (403 → timeout larmar igen) |
| `foljd_av` | fyndet är en följd av andra fynd (källprovets kod 1) och kvitteras bara när ALLA fynd av den sorten är kvitterade |
| `kvitterad`, `till` | giltighet i svensk tid, till och med `till`; därefter larmar fyndet igen |
| `varfor`, `beslut` | visas i appen |

Ett känt fynd behåller sin nivå men får `kand` i `vakt.json`. Det räknas under
`counts.kanda` i stället för `error`/`warning` och blir ingen issue i `/api/health`;
där listas det under `vakt.kanda`. Det startar ingen larmkörning hos agentens Driften.
På Idag visas det under "Kända fel som inte larmar". Listan ändras bara av Claude eller
Codex, med datum och skäl.

Listan är **tom sedan 2026-10-14**. Där stod 2026-10-02–2026-10-14 Sofascores
`kalla_nere` (sofa_live, sofa_model, status 403) och källprovets `jobb_exit`, kvitterade
till 31/10 enligt beslut 20. Beslut koordinatorn-2026-10-14-sofascore-larm (val 0) tog
Sofascore ur källprovet i stället och lade det i ett tyst veckoprov (L). Mekanismen
prövas i `tests/test_vakt.py` med de riktiga raderna.

`kalla_nere:altenar` (Betinia, status 403 sedan 2026-10-21T12:19Z) släcktes på samma
sätt men utan veckoprov: beslut 2026-11-02-altenar-pausa (val 1) tog bort Altenar som
källa helt — ur källprovet, Oddset-insamlingen (Ninja Casino) och livekedjorna. Larmet
försvinner vid första källprovet efter driftsättningen, eftersom bara källor i senaste
körningen bedöms.

Samma dag ändrades poolhälsans Pinnacle-täckning (`SHARP_NOT_LISTED_WITHIN_H` i
`app/pool_health.py`). Saknas priserna bara för att Pinnacle inte listat matcherna
varnar den först inom 24 h före spelstopp. Landslag och lag med en match emellan listas
ofta först efter den matchen. Övriga orsaker varnar inom 48 h som förut.
