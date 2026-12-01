# Komplett Granskning & Handoff-specifikation: Spelkompisen + spel-ai-kompisen

> **Datum:** 2026-11-30  
> **Underlag:** Live-status (`127.0.0.1:8002/api/health`, `launchctl`) + fullständig källkodsläsning av `~/spelkompisen`, `~/spel-ai-kompisen` och `~/Library/LaunchAgents/com.saman.*.plist` på `MacBook-Pro-SERVER.local`.  
> **Syfte:** Tvärfunktionell granskning (användare, programmerare, QA, statistiker, matematiker, spelexpert) skriven som en **direkt exekverbar åtgärdsplan** för en implementerande AI-modell (t.ex. Claude eller Codex).

---

## 0. Kontrakt & Skyddsregler för Implementerande Modell

Innan du ändrar en enda rad kod, respektera projektets stående regler (`~/spelkompisen/CLAUDE.md` & `~/spel-ai-kompisen/CLAUDE.md`):

1. **Två separata repon med tydlig gräns:**
   - `~/spelkompisen` (backend `:8002`, frontend `:5175`) = källinsamling, SQLite-sanning (`stryktips.db`), facitsidan (`backend/app/spelai/`), driftvakt (`vakt.py`), Spelkompisens UI.
   - `~/spel-ai-kompisen` (backend `:8003`, frontend `:5176`) = agentens privata gaffel, `agent/`-minne, `agent_api/`, `backend/agent/`, Agentens UI. Läser `stryktips.db` **enbart skrivskyddat (`mode=ro`)**.
2. **Observationstid & kohortintegritet (PIT):**
   - Bakfyll **aldrig** historiska priser, live-signaler eller presence-rader.
   - Ändra **aldrig** parametrar/ankare inne i en pågående `config_key` eller `signal_version` — varje modell-, ankar- eller urvalsändring ska få en ny, förregistrerad version och prövas framåt (eller i strikt walk-forward).
   - Ändra **aldrig** historiska rader i append-only-tabeller (`spelai_*`, `oddset_odds`, `pool_market_capture`, osv.).
3. **Källgränsen:**
   - **Aldrig** VPN, proxy, WAF-/Cloudflare-bypass, cookie-replay eller inloggning för att kringgå Pinnacles eller Betfairs geo-blockering mot Sverige (båda är stängda för svenska IP:n — Betfair sedan 2025-07-16, Pinnacle sedan 2026-11-05).
4. **Säker testning & driftsättning på servern:**
   - Kör **aldrig** `unittest discover` direkt utan `SPELKOMPISEN_DB=$(mktemp -d)/t.db` — använd alltid `tools/kontroll.sh`.
   - Starta om tjänster på servern med `tools/tjanster.sh` (inte `stop.sh`), och kör `cd frontend && npm run build` före frontend-omstart.

---

## Exekutiv Sammanfattning: Topp 12 Fynd (Högst Effekt)

| Prio | Område | Fynd (verifierat i kod/drift) | Konsekvens idag |
|---|---|---|---|
| **P0** | **Drift / Pinnacle** | `vakt.py:138-145` tystar Pinnacle-larm bara t.o.m. **2026-12-06** (6 dagar kvar!), och `vakt.py:437` mäter hela Oddset-insamlingens livstecken enbart på `source='pinnacle'`! | Rött falsklarm 6 dec, och att stänga av Pinnacle utan att ändra `vakt.py:437` triggar direkt `insamling_star_still:oddset`. |
| **P0** | **Drift / Backup** | `backup_db.py:151,215` misslyckas i drift (`github.com:22: Undefined error: 0`) och kör `git gc` **efter** `git push`. | Ingen databasbackup till GitHub sedan 29 nov **och** `.git` läcker ~150+ MB föräldralösa blobbar varje misslyckad natt. |
| **P0** | **Säkerhet** | `tjanst.sb:52` tillåter agentens sandlåda mot `localhost:8002`; `POST /api/spelai/inbox/{id}/svar` kontrollerar bara spoofbara `Origin`/`User-Agent`-headers → triggar osandboxad `claude --permission-mode auto`. | Sandlådeeskalering + oautentiserade admin-endpoints (`collection/start\|stop`, `DELETE /api/pool/played/{id}`) över LAN/Tailscale. |
| **P0** | **Databas / Perf** | `Storage.__init__` (`storage.py:1213-1319`) kör komplett DDL, 34 misslyckade `ALTER TABLE` och oindexerad full-table-scan `UPDATE oddset_odds` på **varje** GET-request. | Ständig skrivlåsning och I/O-last på 800+ MB-databasen. |
| **P0** | **Agent-dödläge** | `Granskaren` saknar helt trigger i `spelai/roller.py`; `genomforande.py:92` kör aldrig godkända `forslag_forbattring`; `inkorg.py:75-110` strippar tyst `klartext` och `foljd`. | `live-ou-v0.3` (nödstopp) fast i **42 dagar** (−2 461 kr i livekassan); godkända UI-förslag genomförs aldrig; mobil-klartext försvinner. |
| **P0** | **Matematik / Pool** | `builder.py:1109` och `big9_builder.py:259` använder fel fältfördelning (`pk[c]`, fältträff mot *vår rad* i stället för *utfallet* $\omega$) på 10–12 / 6–8 rätt + Jensen-bias `pool/(λ+1)` (−22 %) + saknat 15 kr-golv. | Direkt matematisk rotorsak till att standardens EV-estimat överskattar avkastning ($1{,}22\times$ mot ROI $-14\%$) och gav omvänd rankning ($\rho = -0{,}22$ i `m6a`)! |
| **P0** | **UI/UX Mobil** | Upp till **9 staplade banners** på `Idag` + dubbla `PoolInputWarning` (med `"klistra in till Codex/Claude"`); `LiveView` kollapsar matchkolumnen till **28 px** med 3 kuponger på 390 px; falsk `"✓ Kopierad"` över HTTP; trasig Safari-download i `Big9View`. | Svår alert-fatigue och trasiga grundflöden på mobil. |
| **P1** | **Odds / Data** | `oddset.py:1044` jämför avspark mot **loop-starttid** (live-odds läcker in i prematch); `kambi.py:167` & `oddset.py:502` använder `abs(line)` (blandar `+X`/`-X`); `kambi.event_markets()` ignorerar `suspended`; `storage.py:1937` har död monotonicitetsvakt. | Tyst datakontaminering i prematch-odds, AH-linjer och sharp-alt. |
| **P1** | **Drift / Live** | `flashscore_data._same()` saknar `LIVE_TEAM_ALIASES` & `RESULTAT_ALIAS`. | Direkt rotorsak till återkommande orättade Europacupspel (#257, #275). |
| **P1** | **Odds / Ankare** | `smarkets.py:285` saknar spread-tak & likviditetskontroll för 1X2-ankaret; `sbobet.py:126` kastar bort redan parsade AH-altlinjer och `max_bet`; `derive.py` har Poisson median≠medelvärde-fel och saknar Dixon-Coles $\rho$. | Brusigt 1X2-ankare, censurerad AH-CLV och outnyttjad 2D-härledning av skarp 1X2 + Bomben. |
| **P1** | **Live-modell** | `agent/live.py:231-241` jämför ovillkorad `vinst` mot push-betingad `p_mkt` (5–8 pp fel på hel-/kvartslinjer); `T=95.28` för kort; blind för röda kort och game state. | +20 pp systematisk Under-bias och svår adverse selection mot Kambi. |
| **P1** | **QA / Tester** | `gater._ph4_oot(store)` ignorerar `store` → `test_gater.py` öppnar **produktions-DB** i skrivläge; **8 testfiler** har `if __name__ == "__main__"` mitt i filen så senare testklasser tyst hoppas över. | Falsk trygghet i testsviten och risk för prod-DB-åtkomst. |

---

## Spår 1 — Pinnacle-avveckling, Borttag av Varningar & Legitima Odds-Workarounds

> [!CAUTION]
> **Tidskritiskt före 2026-12-06:** `vakt.py:138-145` (`KANDA_FEL`) tystar `kalla_nere:pinnacle` enbart till `2026-12-06`. Dessutom läser `vakt.py:437-438` Oddsets livstecken enbart från `source='pinnacle'` — **stäng aldrig av Pinnacle-insamlingen utan att uppdatera `vakt.py:437` i samma commit!**

### 1.1 Steg-för-steg för att bli av med ALLA Pinnacle-varningar och 403-anrop (PIT-säkert)

1. **Inför central flagga `pinnacle.ENABLED` (`spelkompisen/backend/app/pinnacle.py`):**
   - Lägg till `ENABLED = os.getenv("PINNACLE_ENABLED", "0") == "1"` (default `False`). Historiska DB-rader förblir 100 % orörda.
2. **Flytta Pinnacle till tyst veckoprov (`spelkompisen/backend/scripts/kalltest_ip.py:283,307-313`):**
   - Flytta `("pinnacle", check_pinnacle, False, ...)` från `CHECKS` till `VECKOPROV` (samma mönster som `sofascore`). Då upptäcker vi automatiskt om spärren någonsin hävs, utan 4× 403/dygn eller röda larm.
3. **Laga `vakt.py` (`spelkompisen/backend/app/vakt.py:138-145, 437-438, 452-453`):**
   - Byt `check_insamling` (rad 437–438):
     ```python
     # Före: WHERE source='pinnacle' AND scope != 'live'
     # Efter: mät aktiva bärande Oddset-källor
     oddset = _latest_time(conn, "SELECT checked_at FROM oddset_source_health_log WHERE source IN ('svenskaspel', 'smarkets') AND scope != 'live'")
     ```
   - Rensa/ersätt `KANDA_FEL`-posten för `pinnacle` när den inte längre körs i `CHECKS`.
4. **Stoppa bortkastade 403-anrop (~200–1 500+/dygn) när `not pinnacle.ENABLED`:**
   - `spelkompisen/backend/app/oddset.py:189-231, 995-1021`:
     - Inkludera bara `"pinnacle"` i `active_sources()` om `pinnacle.ENABLED`.
     - **Buggfix i `passive_sources()` (rad 231):** Ta bort `ANCHOR2_SOURCE` (`"smarkets"`). Smarkets är aktivt 1X2-ankare, inte passiv källa!
     - Hoppa över Pinnacle-loopen i `collect()` (rad 995–1021) när `not pinnacle.ENABLED`.
   - `spelkompisen/backend/app/sharp_service.py:130-159`: Kortslut med `{"skipped": "pinnacle_disabled"}` utan HTTP-anrop och utan att skriva falska `not_listed`-rader i `pool_market_capture`.
   - `spelkompisen/backend/app/live_signal_ledger.py:354-357, 405-430`: Hoppa över `Pinnacle().soccer_live_totals()` när `not pinnacle.ENABLED` (logga `"source_disabled"`).
   - `spelkompisen/backend/app/pool_played.py:903-934`: Hoppa över Pinnacle-fallbacken i `attach_live_odds()`.
   - `spelkompisen/backend/app/main.py:416-420, 442-446`: Hoppa över `Pinnacle().soccer_index()` i `/api/bomben` och `/api/bomben/system`.
5. **Tysta falska pool- och UI-varningar:**
   - `spelkompisen/backend/app/pool_health.py:242-259`: Emittera inte `warning` för `sharp_link_coverage` när `not pinnacle.ENABLED` (behåll `svs_odds_coverage` och lägg valfritt till `info`-mätning för Smarkets/SBOBET-referenstäckning).
   - `spelkompisen/backend/app/pool_input_health.py:20-53`: När `not pinnacle.ENABLED`, ge högst nivå `"info"` (aldrig gul `"warning"`) och ange tydligt att poolbygget kör på Svenska Spel + Kambi Ö/U-reserv samt hur många matcher som har Smarkets/SBOBET-referens.
   - Uppdatera hårdkodade Pinnacle-texter i UI:
     - `spelkompisen/frontend/src/AppV3.jsx:473, 479, 503, 1225` (använd `anchorName(v)` / `"ankarets senaste prisändring"` / `"Smarkets"` för steam / ny footer).
     - `spelkompisen/frontend/src/oddset/OddsetView.jsx:71, 78, 807, 934, 1404` (visa `m.movement?.[mk === 'ah' ? LINE_ANCHOR : 'pinnacle']?.[mk]` så SBOBET:s AH-rörelser faktiskt syns!).
     - `spelkompisen/frontend/src/App.jsx:362-370, 1318` (`SharpPanel` och `BombenView`).
   - Arkivera formellt `o2` och `o4b` i `spel-ai-kompisen/agent/ko.md:90-101` som avbrutna (källa borta) så Forskaren slutar bränna tokens på dem.

### 1.2 Legitima Workarounds för Skarpa Odds från Sverige (utan VPN/antibot-bypass)

#### Rekommenderat Spår A (0 kr/mån — använd källor som REDAN finns i koden → `anchor-v2`)
Kodbasen samlar redan in fyra öppna, legitima skarpa/börskällor som fungerar från svensk IP:

| Källa | Fil | Redan insamlat idag | Förbättring i `anchor-v2` (ny förregistrerad `signal_version`) |
|---|---|---|---|
| **Smarkets** (börs) | `smarkets.py` | 1X2 + **Ö/U halvlinor (redan i `oddset.py:1302-1309` men oanvända som ankare!)**, 22 ligor | Inför 1X2 spread-tak ($\le 200$ bp) + **volymvägt microprice**; aktivera **Smarkets Ö/U** som Ö/U-ankare & för `oddset_model._anchor_total`! |
| **SBOBET** (asiatisk) | `sbobet.py` | AH huvudlina (~4,7 % vig) + 1X2 (~15 % vig), 14 ligor | Spara **alla redan parsade AH-altlinjer** + `max_bet` (löser AH CLV-censurering); utöka `LEAGUE_IDS` till CL/EL/ECL. |
| **Härledd 1X2** (`derive.py`) | `derive.py` | Endast Pinnacle-baserad, Poisson median-bugg | **Guldgruva:** 2D Dixon-Coles-invertering på **1 SBOBET AH-lina + 1 Smarkets/BetInAsia Ö/U-lina** → ger skarp, oberoende 1X2-referens OCH $(\mu_h, \mu_a)$ för **Bomben** och poolspel! |
| **BetInAsia & Betfair Ex** (via Betexplorer) | `betexplorer.py` | 1X2, Ö/U 2.5, AH huvudlina, 15 ligor | BetInAsia är en asiatisk mäklare som aggregerar **Pinnacle + Singbet + ISN + Orbit/Betfair**. Kör befintliga `cli.py betexplorer-matning` på insamlad data sedan 6 nov och bygg konsensus-ankare `{smarkets, betinasia, betfair_ex}` (kräv ≥2 överensstämmande källor inom 2 pp → dramatiskt färre falska flaggor!). |
| **Matchbook** (börs) | `matchbook.py` | 1X2 + EUR-likviditet (3h-fönster), 6 ligor | Utöka från 6 till topp-/nordiska ligor som 2:a direkt-API för sen steam (Betexplorer är långsammare nära avspark). |

#### Spår B (Om man vill ha tillbaka äkta Pinnacle-priser legalt via officiell API-nyckel)
> **Obs:** Betfair lämnade Sverige 2025-07-16 och spärrar svenska användare — inget direkt Betfair-konto.

1. **The Odds API (`the-odds-api.com`)** — mest prisvärt för personligt bruk:
   - Gratisnivå: **500 credits/mån** (perfekt för ett 1-veckors prov mot Allsvenskan/PL/CL med `regions=eu&bookmakers=pinnacle&markets=h2h,spreads,totals`).
   - Betald nivå: **$30/mån (20 000 credits)** — räcker för ~10 aktiva ligor × 16 varv/dygn om man bara pollar ligor med matcher inom 48 h. (`main.py:26` har t.o.m. redan spår av `ODDS_API_KEY`.)
   - Begränsning: Ingen hörnor på basplanen; viss minut-fördröjning (inte sub-sekund).
2. **OddsPapi (`api.oddspapi.io/v4`)** — bär explicit `bookmakers=pinnacle` med djupa fotbollsmarknader; liten gratis sandbox (~250 anrop/mån) för verifiering.
3. **SportsGameOdds (`sportsgameodds.com`)** — debiterar per unikt match-objekt (oavsett antal marknader/böcker), från ~$99/mån.

---

## Spår 2 — Kod, Arkitektur, Säkerhet, Drift & QA

### 2.1 P0 — Akuta drift-, säkerhets- och prestandabuggar

1. **Backup-haveri + `.git`-diskläcka (`spelkompisen/backend/scripts/backup_db.py:50,84,151-157,208-219,281`):**
   - **Rotorsak:** `_git()` kör naket `git push -q -f origin main` mot `github.com:22` utan `GIT_SSH_COMMAND`, utan `GIT_TERMINAL_PROMPT=0`, utan `stdin=DEVNULL` och med 0 retries → fallerar under `launchd` kl. 04:15 med `Undefined error: 0`.
   - **Diskläcka:** `git reflog expire` + `git gc --prune=now` ligger **efter** `git push` (rad 215–218). Vid varje misslyckad push hoppas städningen över och `.git` växer med ~150+ MB/dygn.
   - **Fix:**
     - Flytta `reflog expire` + `git gc --prune=now` **före** `git push` (eller in i `finally`).
     - Sätt `GIT_SSH_COMMAND="ssh -4 -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=15"` (gärna med fallback till `ssh.github.com:443`), `GIT_TERMINAL_PROMPT=0`, `stdin=DEVNULL`, och 3 retries med backoff (10/30/60 s).
     - Skriv `status.json` atomiskt (`.tmp` + `os.replace`) och sätt `timeout=30.0` på `sqlite3.connect` i `snapshot()` (rad 84).

2. **Sandbox-eskalering & oautentiserade admin-endpoints (`tjanst.sb:52-54`, `main.py:2078-2109, 2400-2455`, `inkorg.py:49,236-252`, `genomforande.py:183-199`):**
   - **Rotorsak:** Agentens sandlåda får anropa `localhost:8002`. `POST /api/spelai/inbox/{id}/svar` kontrollerar bara spoofbara headers (`Origin` port `5175`/`5181` och `User-Agent` innehåller `"Mozilla/"`). Ett godkänt beslut triggar sedan osandboxad `claude -p --permission-mode auto` med `SSH_AUTH_SOCK`. Dessutom saknar `/api/collection/start|stop` (anropar `launchctl`), `/api/spelai/paus`, `/api/spelai/spelat`, `/api/pool/played`, `DELETE /api/pool/played/{id}` helt autentisering.
   - **Fix:** Inför en delad hemlig token i en fil som uttryckligen nekas i `tjanst.sb` och `agent.sb`, eller separera skrivande/admin-endpoints till en intern port/socket som nekas i `tjanst.sb`.

3. **`Storage.__init__` DDL-storm & oindexerad full-table-scan på varje request (`spelkompisen/backend/app/storage.py:1213-1319`):**
   - **Rotorsak:** Varje `Storage()`-anrop med default `read_only=False` kör `PRAGMA journal_mode=WAL`, ~100 DDL-satser, 34 misslyckade `ALTER TABLE` och **`UPDATE oddset_odds SET last_seen_at=fetched_at WHERE last_seen_at IS NULL`** (utan index på `last_seen_at`) på 800+ MB-databasen.
   - **Fix:** Cacha initierade `(db_path, SCHEMA_VERSION)` i processen med `PRAGMA user_version` så DDL/migrationer bara körs vid ny version. Byt alla läsande GET-endpoints i `main.py` till `Storage(read_only=True)`.

### 2.2 P1 — Funktionella buggar, datakontaminering & övervakningshål

| ID | Fil & rad | Bugg / Rotorsak | Fix |
|---|---|---|---|
| **B1** | `spelkompisen/backend/app/flashscore_data.py:67-82,209-263` + `spelai/livekassa.py:365-370,452` | **Rotorsak till orättade Europacupspel (#257 & #275):** `flashscore_data._same()` saknar `LIVE_TEAM_ALIASES` och `RESULTAT_ALIAS` → missar både lag (t.ex. `Atl. Madrid` vs `Atlético Madrid`, `Viking` vs `Viking Stavanger`, `Inter Escaldes`, `FC Copenhagen`) så resultatet aldrig sparas i `oddset_results`. | Dela kanonisk lagmatchare med `LIVE_TEAM_ALIASES` + `RESULTAT_ALIAS` (inkl. `atl madrid` → `atletico madrid`) och lägg till E2E-test `hamta_resultat` → `refresh_recent_results` → `ratta`. |
| **B2** | `spelkompisen/backend/app/storage.py:1937,1963` | **Död monotonicitetsvakt i `oddset_save_sharp_alt`:** `SELECT` på rad 1937 saknar `last_seen_at` → kontrollen på rad 1963 är alltid `False`, så bakåtdaterade CDN-priser skrivs in. | Lägg till `last_seen_at` i `SELECT` och avvisa äldre observationer med `continue`. |
| **B3** | `spelkompisen/backend/app/kambi.py:167`, `oddset.py:502,548` | **AH-linjekollision:** Grupperar på `abs(line)` → blandar `Hemma -0.5` och `Hemma +0.5` i jämna matcher. | Gruppera alltid på hemmalagets signerade lina (`line if side == "H" else -line`). |
| **B4** | `spelkompisen/backend/app/kambi.py:104-119,148-184` | `event_markets()` ignorerar `suspended` och `status != "OPEN"` (sparar suspenderade prematch-priser); `_side()` testar prefix på hemmalaget före bortalaget (`Inter` vs `Inter Turku` inverterar AH). | Lägg till `suspended`/`OPEN`-vakt i `event_markets()`; matcha exakt på båda sidor före prefix och avvisa tvetydighet. |
| **B5** | `spelkompisen/backend/app/oddset.py:1021,1044,1145,1230,1272-1287`, `flashscore.py:458,508,525`, `fotmob.py:170,214` | **Live-kontaminering & tidsbrott:** Avsparksvakten jämför `start <= at` mot **loop-starttid `at`** (matcher som startar mitt i ett 10-min-varv skriver live-odds i prematch-tabellen); `source_health` stämplas med `at`; `smarkets`/`flashscore`/`fotmob` tar tid *före* HTTP-svar. | Jämför alltid `start <= observed_at` per anrop; flytta `_now()` till direkt *efter* HTTP-svaret; stämpla `source_health` med anropets egen tid. |
| **B6** | `spelkompisen/tools/spelkompisen_tjanster.py:82,197-199,437-447,471-475` | **Namnkollision:** Gruppen `"spelai"` skuggar tjänsten `"spelai"` (`com.saman.spelai.schema`) → `tjanster.sh omstart spelai` dödar alla 6 spelai-tjänster. `_print_status()` ignorerar `service_is_healthy()`. | Döp om tjänstnyckeln till `"spelai-schema"` (eller grupp till `"spelai-alla"`) och basera exitkod på `service_is_healthy()`. |
| **B7** | `snapshot.sh:15`, `pool_snapshot.sh:20-21`, `pool_health.py:390`, `spelkompisen_menubar.py:104-119`, `oddset.py:780-864` | **Fyra övervakningshål:** `\|\| echo ' FEL'` sväljer exitkoden i `launchd`; `backup_not_pushed`/`jobb_exit` är `"warning"` så `/api/health` och menyraden förblir gröna; Betexplorer `odds()`-fel anropar aldrig `health_fail()`. | Propagera exitkoder i `.sh`; inför 3-läges status (`ok`/`warning`/`error`) och lyft `backup_not_pushed > 48h` till `error`; logga `health_fail` vid Betexplorer `odds()`-fel. |

### 2.3 P2 — Race conditions, SQLite-låsning, tysta fel & QA-brister

- **Concurrency & minnesläckor:**
  - `kambi.py:24` (`last_age_s` muteras utan lås mellan trådar; inget `httpx.Client` connection pooling).
  - `main.py:1235-1241` (`_live_hub` saknar lås → risk för dubbla `LiveHub`-trådar); `main.py:1340-1358` (`_payouts_cache` saknar lås och `if draw is not None` gör att `draw=None` aldrig cachas); `main.py:119-121` (`_pool_live_sale`/`_pool_live_row_price` växer obegränsat utan eviction); `main.py:1460-1466` (`/api/system` anropar `ss.get_jackpot()` o-cachat).
  - `spelkompisen_menubar.py:426-439`: synkron nätverks-/SSH-I/O (upp till 40 s) direkt på AppKits huvudtråd + saknar `try...finally` för `self._refreshing = False`.
  - `live_settlement.py:236-290,401`: saknar `with store.bulk():` och laddar hela den växande `oddset_live_moment_settlement` i RAM.
  - `cli.py:1364,1419,1484`: öppnar skrivbar `Storage()` *före* `flock` och håller den öppen under 40–90 min `claude -p`-körningar.
  - `oddset.py:674-675` (`IndexError` om `pages` tom i `_collect_sbobet`), `oddset.py:1654-1657` ($O(N^2)$ sökning + tyst `except Exception: pass`), `pool_health.py:214-234,375` (SQL `MAX()` på blandade `Z`/`+02:00`-tidssträngar), `pool_health.py:53` (import-time `VAKT_STATUS_PATH`), `vakt.py:505,588` (UTF-8-offset-drift vid `U+FFFD`), `spelai/livekassa.py:185-186` (validerar ej `stake % 50 == 0`), `fotmob.py:65-72` (`"MLS"` → `"Major League Soccer"`, `"OBOS-ligaen"` → `"1. Divisjon"`), saknad loggrotation i `launchagents/*.plist`.
- **QA & Testsvit (kräver åtgärd):**
  1. **Verifierad prod-DB-läcka:** `gater.py:259-262` (`_ph4_oot(store)`) ignorerar `store` och anropar `main.turnover_prognos()` som öppnar `DEFAULT_DB` i skrivläge (`main.py:1625`). `test_gater.py:29-50` mockar den inte! **Fix:** Bryt ut `turnover_prognos_for(store)` och lägg in en säkerhetsspärr i `Storage.__init__` när `unittest` körs mot prod-sökvägen.
  2. **8 testfiler har `if __name__ == "__main__": unittest.main()` MITT i filen** (senare testklasser hoppas tyst över vid direktkörning):
     `test_storage.py:460`, `test_pool_health.py:347`, `test_pool_settlement.py:345`, `test_smarkets.py:203`, `test_spelai_inkorg.py:188`, `test_flashscore_data.py:496`, `test_pool_played.py:829`, `test_radar_settlement.py:475`. Flytta alla till filslutet.
  3. **Saknade högrisk- & kors-repo-kontraktstester:** Testa `tjanst.sb`/inbox-auth, `kambi.event_markets()`, `backup_db.py`-fellägen, `spelkompisen_tjanster._resolve()`, samt ett verkligt kontraktstest i `spelkompisen/tools/kontroll.sh` som kör `spel-ai-kompisen`'s `agent.forslag` och `agent_api/db.py` mot Spelkompisens riktiga `spelai/schema.py` (idag testar `test_agent_api.py:404-407` mot svenska kolumnnamn medan produktionsschemat har engelska!).
  4. **Git-miljöbugg i `spel-ai-kompisen/tools/kontroll.sh`:** Saknar `unset $(git rev-parse --local-env-vars 2>/dev/null)` (finns i `spelkompisen/tools/kontroll.sh:21`).

---

## Spår 3 — Matematik, Statistik & Spelmodeller

### 3.1 Poolspel: Rotorsaker till EV-haveriet (`m6a`: $\rho = -0{,}22$) & Konkreta Uppgraderingar

1. **KRITISK BUGG #1 — Fel fältfördelning på lägre vinstnivåer (`builder.py:1109-1114`, `big9_builder.py:259-263`):**
   - Idag beräknas `pk = _poisson_binomial([q(m, row[m]) ...])`. Det ger sannolikheten att en folkrad matchar **vår rad** på $c$ matcher — **inte** det **faktiska utfallet** $\omega$ givet att vår rad får $c$ rätt!
   - När en skrällrad får 10 rätt är de 3 missade matcherna vanligen favoriter (hög $q$), så antalet 10-rättsvinnare i fältet är 10–100× högre än $N \cdot \text{pk}[10]$. (Notera: `pool_mc.py:316-317` gör detta rätt.)
   - **Korrekt betingad fältträff (snabb analytisk/DP-ersättning):** Byt för varje missad match $i \in E$ ut $q_i(r_i)$ mot:
     $$\bar{q}_i^{(\text{miss})} = \frac{\sum_{s \neq r_i} p_i(s)\,q_i(s)}{1 - p_i(r_i)}$$
     För $c = n - 1$ (12 rätt) är exakt $\mathbb{E}[\text{utdelning} \mid 1\text{ miss}]$ en snabb $O(n)$-summa; för $c \le n-2$ ger 2D-DP över `(träffar, log-fältträff)` eller snabb scenario-MC rätt resultat.

2. **KRITISK BUGG #2 — Jensen-bias i `pool / (λ + 1)` (`builder.py:921,1045,1106`, `pool_optimizer.py:70`, `big9_builder.py:252`, `bomben.py:174`):**
   - Plug-in-formeln ger −21 % till −23 % fel vid $\lambda \in [1, 3]$! Byt överallt till exakta Poisson-identiteten (redan implementerad i `pool_mc.py:70-86`):
     $$\mathbb{E}\!\left[\frac{P}{W + 1}\right] = P \cdot \frac{-\operatorname{expm1}(-\lambda)}{\lambda}$$
   - Pröva även Negativ Binomial $\mathbb{E}[1/(W+1)] = \frac{1 - (1 + \lambda/r)^{-r}}{\lambda(1 - 1/r)}$ ($r > 1$ skattad PIT från `pool_payout_tier`) för att fånga klumpade systemspelare.

3. **Saknad 15 kr minimiutdelning (rullpott) & Ensam-vinnare-garanti:**
   - Lägg till SvS 15 kr-golv i både `builder.py:908-923` och `pool_mc.py:327-330` ($P(W + k \le \lfloor P / D_{\min} \rfloor)$).
   - För känd ensam-vinnare-garanti $G$: $\Delta\text{EV}_{\text{garanti}} = P(r)\,e^{-\lambda}\,\max(0, G - P_{\text{topp}})$.

4. **Winner's Curse på heltalsstreck & splittrad sannolikhetsbas (`builder.py:46-56, 996-1003`):**
   - Inför **Dirichlet/Laplace-krympning** av heltalsstreck mot $p_i$:
     $$\tilde{q}_i = (1 - \alpha)\,q_i^{\text{obs}} + \alpha\,p_i + \epsilon \quad (\alpha \in [0{,}05, 0{,}15])$$
     vilket fångar heltalsavrundning (`streck = 1` $\in [0{,}5\%, 1{,}5\%)$), sent sharp-inflöde och fältkorrelation.
   - Ena sannolikhetsbasen i byggaren (idag kör `_rank_ev_rows` `svs` medan kandidatval/sizing/X-skydd kör `sharp` först). Fixa även `pool_system_ledger.py:1307-1313` där `system_detail` falskt visar `protected = False` utan Pinnacle.

5. **Devig-bugg i `analysis.py:130-147` & Power vs Shin/OR:**
   - `_power_probs` söker bara $k \in [1{,}0, 10{,}0]$ och misslyckas tyst på börs-underround ($\sum 1/o_i < 1$). Sänk till `lo = 0.05`.
   - Utvärdera **Shin** / **Odds Ratio (Cheung)** mot Power på 3-vägs fotboll (särskilt på SvS 5–8 % marginal), där Power drar ned skrällar och kryss för hårt.

6. **Riktig Portföljoptimering — Submodulär Konkav Nyttomaximering (ny PH3-utmanare):**
   - Nuvarande $P(r)^k \cdot \text{EV}(r)$ är **inte** log-tillväxt (trots docstring `builder.py:1681`), och `pool_portfolio.py:155-158` hade ~50× skalmismatch mellan EV och oviktad täckning.
   - **Lösning:** Definiera portföljnyttan över utfallsscenarier $\omega_m$ (exakt alla $3^8 = 6\,561$ utfall för Topptipset; bitset-MC för 13-matchsspel):
     $$J(S) = \sum_{m} w_m \, U\!\left(B - C + X_m(S)\right), \qquad U(x) = \log(x) \text{ eller } \frac{x^{1-\gamma}}{1-\gamma}$$
     där $X_m(S)$ inkluderar exakt egen utspädning $k\,\mathbb{E}[1/(W+k)]$ och 15 kr-golv. Eftersom $J(S)$ är **monoton och submodulär** har **Lazy Greedy** $(1 - 1/e)$-garanti och ger automatiskt optimal balans mellan EV, Hamming-spridning, träffsäkerhet och egen utspädning med **en enda tolkbar parameter** (effektiv bankrulle $B$).

7. **X-skydd, Big 9 & Bomben:**
   - **X-skydd (`builder.py:61-64, 1164`):** Byt diskreta `total_line <= 2.25` (missar Kambi `2.5` med låg Under-kurs) mot **implicerad måltotal** $\hat{\mu} \le 2{,}30$. Ersätt X-klumpningen (`-sum(row[i]=='X')`) med Lagrangian-skuggpris $\nu_i > 0$ per skyddad match.
   - **Big 9 (`big9_builder.py:138-196, 399-460`):** Lägg in Dixon-Coles $\rho \approx -0{,}08$ i starttabellen före IPF (fixar `XU`/`XO`-kalibrering); optimera fulla system $(C_1, \dots, C_9)$ via koordinatbyte + utfallsberoende portfölj-MC (inkl. 10 kr-golv och egen utspädning).
   - **Bomben (`bomben.py`):** Lägg in Dixon-Coles $\rho$, mata $(\mu_h, \mu_a)$ från `derive.py` (SBOBET AH + Smarkets Ö/U), och låt kolumnvalet pröva värdekvot istället för låst sannolikhetsordning.

### 3.2 Värdeodds, Egen Modell & Statistisk Inferens

1. **Smarkets 1X2-kvalitet (`smarkets.py:273-305`):** Lägg till hårt spread-tak ($\le 200$ bp) + djupkrav + **volymvägt microprice** $p_{\text{micro}} = \frac{Q_{\text{offer}} p_{\text{bid}} + Q_{\text{bid}} p_{\text{offer}}}{Q_{\text{bid}} + Q_{\text{offer}}}$ + testa kommissionsjustering ($c \in \{0, 0{,}01, 0{,}02\}$) i `anchor-v2`.
2. **SBOBET alt-linjer (`sbobet.py:126-128`, `oddset_value.py:193`):** Spara redan parsade AH-altlinjer i `sharp_alt` + `max_bet` (eliminerar informativ censurering i AH-CLV när huvudlinan flyttas 0,25).
3. **Exakt 2D Dixon-Coles i `derive.py:26-116`:** Ersätt linjär 50/50-korsning (median $\neq$ medelvärde) med 2-ekvationslösning på 1 AH-lina + 1 Ö/U-lina med exakt push-settlement och Dixon-Coles $\rho$.
4. **Fixa `oddset_model.py` & `oddset_backtest.py`:**
   - Ersätt ad-hoc `att[t] **= 0.98` (sampeloberoende) med L2-regulariserad MAP-MLE (L-BFGS) med **ClubElo som prior för alla lag**.
   - **Sluta temperera $13\times 13$-matrisen (`oddset_model.py:157-167`)** — $P(i,j)^{1/T}$ blåser upp svansarna och förstör AH/ÖU; använd NegBin/prediktiv varians (eller temperera enbart marginaliserad 1X2).
   - Lägg till säsongsbrottsdämpning ($\gamma_{\text{season}} \in [0{,}5, 0{,}7]$), klipp extrema xG-utfall, och fixa `oddset_backtest.py:185,192` (`fit_iter=40` → `80`, skicka riktig `league`).
   - Satsa i V2.2 på **regulariserad residualmodell ovanpå marknadspriorn** (WP9c vila/spelschema + skador/frånvaro + np-xG).
5. **Statistisk rigor i `oddset_ledger.py` & `pool_system_ledger.py`:**
   - Inför osäkerhetsjusterad edge $e_{\text{cons}} = (\hat{p} - z\sigma_p)o - 1$ vid Kelly-kvalitet `q`.
   - Ta bort BH-FDR-undantaget för `PRIMARY_LEAGUES` (`oddset_ledger.py:747`) och använd **e-värden / alpha-spending** för veckovis sekventiell prövning (`GREEN_NEW_MATCHES` $\ge 30$).
   - Komplettera `_signflip_p` i `pool_system_ledger.py:1002` med lågvarians-mått (kontrafaktisk slutstreck-EV + winsoriserad/log-utility).

### 3.3 Live-modell (`agent/live.py`) & Live-radar (`live_radar.py`)

1. **Aktivera `live-ou-v0.3` (avstå) omedelbart** — `live-ou-v0.2` har förlorat −2 461 kr på ren adverse selection (+20 pp Under-bias, logloss 0,703 vs marknadens 0,601).
2. **Fixa konkret bugg i `spel-ai-kompisen/backend/agent/live.py:231-241`:** Jämför inte ovillkorad `vinst` mot push-betingad `p_mkt` på hel-/kvartslinjer — använd `vinst / (vinst + forlust)`.
3. **Krav för framtida `live-ou-v1.0`:** Utgå från marknadens livepris som prior, modellera **röda kort**, **asymmetriskt 2-lags game state** (Dixon-Robinson), **verklig effektiv matchlängd (~99–101 min inkl. halvtidstillägg)** och **Negativ Binomial** (överdispersion).
4. **Fixa `spelkompisen/backend/app/live_radar.py:756-769, 815-824`:**
   - Byt kumulativ Gambler's Fallacy (`xG - goals`, tidsoberoende trösklar) mot **rullande 15–20 min Bayesiansk xG-takt + game state**.
   - Avdubbla `proxy_index` (idag räknas en stor chans på mål i box fyra gånger samtidigt → `0.553`!).
   - Inför match-klustrat bootstrap-KI och separera `watch` vs `strong` i `live_settlement.py:272, 336-385`.

---

## Spår 4 — Agentsystemet (`spel-ai-kompisen` + `app/spelai/`)

### 4.1 Tre hårda arkitektur-dödlägen (MÅSTE lösas)

1. **Dödläge #1 — `Granskaren` saknar helt schemalagd trigger (`spelkompisen/backend/app/spelai/roller.py:53-59, 308-311`):**
   - `roller.py` kör aldrig Granskaren, och `koordinatorn.md:33-35` förbjuder Koordinatorn från att delegera vid facitrapporter → `live-ou-v0.3`, `live-ou-v0.4`, `P2`, `P3`, `P4` har legat fast i upp till 42 dagar.
   - **Fix:** Lägg till typen `granskning` i `roller.py` (`TYPER`, `due()`, `_prompt()`), triggad automatiskt när en granskningsbegäran väntar i `~/spel-ai-kompisen/agent/granskning/` (eller 1×/dygn när obehandlade poster finns i `strategier.md`/`ko.md`).
2. **Dödläge #2 — Godkända `forslag_forbattring` genomförs aldrig (`spelkompisen/backend/app/spelai/genomforande.py:92`):**
   - `genomforande.py` filtrerar `WHERE i.typ = 'beslut'` och ignorerar helt `typ = 'forslag_forbattring'` — trots att UI:t lovar 24h auto-genomförande och Saman klickat `kor_nu` tre veckor i rad (id 74, 75, 81, 82).
   - **Fix:** Lägg till exekveringsväg för `forslag_forbattring` (efter `kor_nu` eller `skapad + 24h` utan `nej`) med målrepo `~/spel-ai-kompisen` + krav på gröna tester & headless-skärmbild före deploy.
3. **Kontraktsbugg #3 — `inkorg.py:75-110` strippar tyst `"klartext"` och `"foljd"`:**
   - `validera()` droppar både `klartext` (`vad`, `paverkan`, `utan_svar`) och `foljd` per alternativ. Följden blir att agentens mobil-UX saknar klartext **och** `genomforande.py:151` alltid får `valt.get("foljd") == None`!
   - **Fix:** Bevara `klartext` och `foljd` i `inkorg.py:validera()` samt exponera dem i `spelai/api.py`.

### 4.2 Buggar, prestanda & bortslösade tokens i agenten

- **`spel-ai-kompisen/backend/agent_api/parsers.py:445-464`:** `"byte" in nyckel(avsnitt)` sorterar felaktigt in `"Synk av kopian (inget strategibyte)"` och `"Föreslagna byten"` under `Byten`. Matcha exakt på rubrik och separera `aktuella`, `foreslagna`, `byten`, `synk`.
- **`spel-ai-kompisen/backend/agent_api/main.py:39-41, 178-180`:** 456 KB `journal.md` läses + parsas från disk på varje request (och **två gånger** på `/api/agent/journal`). **Fix:** Lägg till `(mtime_ns, size)`-cache + inför månadsrotation (`agent/arkiv/journal-YYYY-MM.md`, håll aktiv `journal.md` ≤ 30 dagar / ~50 KB).
- **`spel-ai-kompisen/backend/agent_api/db.py:443-469`:** N+1 SQL i `live_history()` (~600+ queries/request) → batcha med `IN (...)` / JOIN.
- **`spel-ai-kompisen/backend/agent_api/db.py:130-160`:** Bevara `kand`-fältet i `read_vakt()` så `DriftCard` kan skilja kända fel från akuta larm; lägg till Big 9 (`sp96`) i `POOL_PRODUKTER` / `next_stops()`.
- **`spelkompisen/backend/app/spelai/notis.py:162-177`:** Lägg till `_besvarat`-filter så besvarade beslut aldrig får påminnelser.
- **Stoppa bortslösade körningar & sandbox-krockar:**
  - `spel-ai-kompisen/.claude/agents/driften.md:15`: Skriv in `http://127.0.0.1:8003/api/agent/health` explicit (Driften gissar fel URL varje morgon!).
  - Ta bort trasig `nice -n 10`-instruktion ur `forskaren.md:35`, `CLAUDE.md:122` och `roller.py:270` (`launchd`-plisten sätter redan `Nice=10`!).
  - Uppdatera `anvandaren.md:20-23` till att läsa förproducerade skärmbilder från `skarmbilder.py` i stället för att försöka köra `skarmbild.mjs` mot blockad loopback.
  - Instruera om okedjade kommandon (`git -C ~/spel-ai-kompisen ...` i stället för `cd && git`) och lägg till säkra read-only-mönster i `.claude/settings.json:17-24`.
  - Hoppa över tunga Opus-forskningspass (eller kör lätt Sonnet-check) när `ko.md` saknar oblockerade uppgifter, och batcha icke-brådskande chattbud i `chattbud.py`.

---

## Spår 5 — UI/UX & Frontend (`:5175` Spelkompisen & `:5176` Agenten)

### 5.1 P0 — Kritiska UX-hinder & frontend-buggar

1. **Tämj banners & Pinnacle-alert-fatigue (`AppV3.jsx:263-362`, `PoolInputWarning.jsx:22-55`):**
   - Slå ihop de upp till **9 staplade banners** på `Idag` till **en** kompakt, ihopfällbar statusrad som skiljer *akuta fel* från *känd info*.
   - Visa `PoolInputWarning` högst **en** gång (inte dubbelt på rad 974 och 1027), gör `level === 'info'` till en 1-rads chip, och flytta utvecklarknappen (`"Kopierat — klistra in till Codex eller Claude."`) till `Labb`/felsökning.
2. **Fixa trasig mobil-tabell i `LiveView` (`AppV3.css:1098-1149`, `LiveView.jsx:64-69`):**
   - Med 3 kuponger på 390 px tar fasta kolumner 318 px → lagnamnskolumnen krymper till ~28 px. Byt till kortlayout eller kupongväljare (`K1 / K2 / K3`) på `≤ 760px`.
3. **Fixa falsk `"✓ Kopierad"` & Safari-nedladdning (`App.jsx:590,842,1226`, `Big9View.jsx:39,237-244`):**
   - `await navigator.clipboard.writeText(...)` med riktig `try/catch` + `execCommand`/textruta-fallback över HTTP/LAN.
   - Använd delad `downloadText` ur `lib/egnaRader.js:46-53` (bifoga `<a>` i DOM + uppskjuten `revokeObjectURL`) så iOS Safari inte avbryter Big 9-nedladdningen.
4. **Manuella kuponger & skydd mot oavsiktliga destruktiva klick:**
   - `App.jsx:1014-1020`: Aktivera `"🎟️ Markera som spelad"` även när användaren kryssat i egen kupong (`picks` via `cartesianRows(couponGroups)`). Ersätt `alert()` (rad 871, 874, 887) med inline-felstatus.
   - `MinaKuponger.jsx:63-67` + `PlayedCoupon.jsx:252-253`: Kräv bekräftelse före `DELETE /api/pool/played/${id}` och kontrollera `res.ok`.
   - `BeslutView.jsx:52-86`: Kräv bekräftelse på `"Godkänn driftsättningen"` (triggar produktionsdeploy!), rendera `klartext` + `alt.foljd` precis som Agent-appen, och lägg till en **`Beslut`-flik** (med sifferbadge) i `AppV3.jsx:32-39`.
5. **Överbrygga klyftan mellan `:5175` och `:5176`:**
   - Lägg till `Live` (pool-liverättning) i `spelai/Hem.jsx:9-14` (`TOOLS`), bevara vykontext vid hopp mellan apparna, och byt namn på Agentens flik `"Live"` → `"Livekassa"` (eller `"Liveodds"`) för att eliminera namnkrocken med Spelkompisens `"Live"` (pool-liverättning).

### 5.2 P1 — React-buggar, prestanda, tidszon & flödesfriktion

- **Tidszonsbugg (`spelkompisen/frontend/src/lib/format.js:17-19`):** `fmtClose(iso)` gör `iso.slice(5, 16)` på rå UTC → visar 1–2 timmar fel spelstopp i Poolspel! Använd `Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Stockholm', ... })` (som Agentens `spelai/format.js:5`).
- **Komponenter inuti renderkropp (`oddset/OddsetView.jsx:606-627, 677-694`):** Flytta `DetailChart` och `ModelCompare` till modulnivå (annars avmonteras/nymonteras de på varje render). Ta bort duplicerad död ternary-gren på rad `1091-1092` & `1128-1129`.
- **Bakgrundspolling utan `document.hidden` / `AbortController`:** Lägg till visibility-paus + `AbortController` i `App.jsx:40-47` (`Collection`, 10s), `OddsetView.jsx:383,469` (60s), `LiveView.jsx:34` (5s `setTick` som omrenderar hela vyn i onödan!), `LabbV3.jsx:30`, `HistorikV3.jsx:35`, `BeslutView.jsx:112`, och `spelai/hooks.js:6-46` (`useNow`/`useLoad`).
- **State- & race-buggar:**
  - `Big9View.jsx:349-363`: Egen `buildSequence`-ref så strategibyte under laddning inte överskrivs av gammalt svar.
  - `spelai/Agent.jsx:25,28,41`: Rensa lokal `override` när serverdata kommer tillbaka.
  - `AppV3.jsx:1151-1155`: Lyssna även på `hashchange` (inte bara `popstate`).
  - `spelai/App.jsx:35-42`: Lägg till `<ErrorBoundary>` (saknas helt i Agenten).
  - `components/charts.jsx:74-76`: Lägg till `.catch()` i `MovementChart` så grafen inte fastnar i `"Hämtar historik…"`.
- **Spelarflödesfriktion:**
  - Konsolidera de **tre konkurrerande EV/ROI-blocken** på Pool-sidan (`App.jsx:494-572, 947-993`) på en gemensam omsättningsbas (prognos default).
  - Vänd ordningen i `Big9View.jsx:418-458` så `"Bygg Big 9-system"` ligger *före* `"Egen kupong"`.
  - Gör `Omsättning (mkr)`-fältet (`App.jsx:924`) redigerbart (håll rå sträng i state under inmatning).
  - Fixa motsägelsen i `spelai/Hem.jsx:108` (`"spärr vid 7 500 kr"` → `"golv 0 kr"`).
  - Paginera dagar i `spelai/Live.jsx:151-193` (idag 12 000 px hög på mobil) och kollapsa avslutade block i `spelai/Agent.jsx:150-164` (16 000 px).

### 5.3 P2/P3 — Mobil, Tillgänglighet, Jargong & Kodstädning

- **Mobil:** Lägg till `viewport-fit=cover` i `spelkompisen/frontend/index.html:8`; gör insamlingspricken klickbar på mobil (`AppV3.css:881`); öka `.big9-pickbtn` till $\ge 44$ px; förhindra trängsel i `.sai-table-6` på 390 px.
- **Tillgänglighet (WCAG):**
  - Gör `OddsCell` (`App.jsx:246`), klickbara matchnamn (`App.jsx:306`), `SortableTable` (`SortableTable.jsx:76`) och klickbara `<tr>`/`<td>` i `OddsetView.jsx` tangentbordsåtkomliga (`<button>`, `aria-pressed`, `aria-sort`).
  - Byt `PlayedCouponDetail` (`PlayedCoupon.jsx:427`) till nativt `<dialog>.showModal()` (focus-trap).
  - Lägg till `✓`/`✗`-symboler bredvid färg i `LiveView.jsx:54` (röd-grön färgblindhet) och klickbara popovers istället för 1 100-teckens `title`-tooltips (`PlayRec` `App.jsx:1368`, `InfoDot`, `OddsTip`).
- **Kognitiv last & jargong:** Dölj passiva Betexplorer-rader (`BFX`, `BIA`, `365`) i `OddsetView`-tabellen bakom en toggle (annars 24+ siffror per matchrad); översätt intern jargong (`WP6`, `PH1–PH5`, `V2.2`, `fas E`, `facitsidan`, `dr1-b256-medel`, `docs/...md`) till vanlig svenska.
- **Kodstädning:** Ta bort den döda Spelkompisen-forken ur `spel-ai-kompisen/frontend/src/` (endast `lib/egnaRader.js` används) och ersätt duplicerad `egnaRader*`-kod i `spelkompisen/frontend/src/App.jsx:639-688` med import av `lib/egnaRader.js`.

---

## Exekveringsplan i Arbetspaket (WP-A till WP-F)

Utformad så att en annan AI-modell kan beta av ett arbetspaket i taget, verifiera med automatiska tester och driftsätta säkert.

### WP-A — Akut Drift & Pinnacle-avveckling (`~/spelkompisen`, FÖRE 2026-12-06)
- **Filer:** `backend/app/pinnacle.py`, `backend/scripts/kalltest_ip.py`, `backend/app/vakt.py`, `backend/app/oddset.py`, `backend/app/sharp_service.py`, `backend/app/live_signal_ledger.py`, `backend/app/pool_played.py`, `backend/app/main.py`, `backend/app/pool_health.py`, `backend/app/pool_input_health.py`, `backend/scripts/backup_db.py`, `backend/scripts/snapshot.sh`, `backend/scripts/pool_snapshot.sh`, `tools/spelkompisen_tjanster.py`.
- **Åtgärder:**
  1. Inför `pinnacle.ENABLED = False` (env-styrbar), flytta `pinnacle` till `VECKOPROV`, byt `vakt.py:437` till aktiva källor (`svenskaspel`/`smarkets`), fixa `oddset.passive_sources()`, tysta falska `sharp_link_coverage`-varningar och 403-anrop.
  2. Fixa `backup_db.py` (`gc` före `push`, `GIT_SSH_COMMAND` med IPv4/443 + retries, atomisk `status.json`, 30 s SQLite-timeout).
  3. Fixa `tjanster.sh` `"spelai"`-kollision + exitkoder i `.sh`-skripten.
- **Verifiering:** `tools/kontroll.sh backend`, `cli.py vakt --utan-tester`, `curl -s http://127.0.0.1:8002/api/health` (0 Pinnacle-varningar, 0 backup-fel efter testkörning av backup).

### WP-B — Säkerhet, Dataintegritet, Databas & QA-grund (`~/spelkompisen`)
- **Filer:** `backend/app/storage.py`, `backend/app/main.py`, `backend/app/spelai/tjanst.sb`, `backend/app/spelai/inkorg.py`, `backend/app/kambi.py`, `backend/app/oddset.py`, `backend/app/flashscore.py`, `backend/app/flashscore_data.py`, `backend/app/fotmob.py`, `backend/app/gater.py`, `backend/app/live_settlement.py`, `backend/tests/*.py`.
- **Åtgärder:**
  1. Cacha `Storage.__init__` via `PRAGMA user_version` + `read_only=True` på GET-endpoints.
  2. Täpp till `tjanst.sb` ↔ `localhost:8002` auth-hålet (token / portseparation).
  3. Fixa `flashscore_data._same()` med alias (löser Europacup-rättning), `oddset_save_sharp_alt` (`last_seen_at`), AH `abs(line)`-kollisionen, `kambi.event_markets` `suspended`/`_side`, `oddset.py` observationstid/avsparksvakt, `fotmob.py` MLS/OBOS.
  4. Fixa `gater._ph4_oot(store)` prod-DB-läckan + flytta `if __name__ == "__main__"` till filslutet i alla 8 testfiler + lägg till nya tester.
- **Verifiering:** `tools/kontroll.sh backend` (grönt utan prod-DB-åtkomst), verifiera SQLite-latens och `cli.py vakt`.

### WP-C — Lås upp Agentsystemet & Nödstoppa Live-läckan (`~/spelkompisen` + `~/spel-ai-kompisen`)
- **Filer:** `spelkompisen/backend/app/spelai/{roller.py, genomforande.py, inkorg.py, api.py, notis.py, livekassa.py}`, `spel-ai-kompisen/backend/agent_api/{main.py, db.py, parsers.py}`, `spel-ai-kompisen/backend/agent/live.py`, `spel-ai-kompisen/.claude/agents/{driften.md, forskaren.md, anvandaren.md, granskaren.md}`, `spel-ai-kompisen/agent/ko.md`, `spel-ai-kompisen/tools/kontroll.sh`.
- **Åtgärder:**
  1. Lägg till `granskning`-trigger i `roller.py` → låt Granskaren godkänna `live-ou-v0.3` (avstå) för att stoppa live-blödningen.
  2. Koppla på exekvering av `forslag_forbattring` (`kor_nu` / 24h) mot `~/spel-ai-kompisen`.
  3. Fixa `inkorg.py` (`klartext` + `foljd`), `livekassa.py` (`stake % 50 == 0`), `parsers.py:445` (`parse_strategier`), `agent_api/main.py` (mtime-cache + månadsrotation av `journal.md`), `db.py` (N+1 SQL, `kand` i `read_vakt`, Big 9 i `next_stops`), rollinstruktioner (`driften.md`, ta bort `nice -n 10`, `anvandaren.md`), samt `live.py:231-241` (push-betingad `p_mkt`).
- **Verifiering:** `tools/kontroll.sh` i båda repona + nytt kors-repo-kontraktstest mot Spelkompisens riktiga `spelai/schema.py`.

### WP-D — Skarpa Odds `anchor-v2` & Modellfixar (`~/spelkompisen`, ny förregistrerad `signal_version`)
- **Filer:** `backend/app/smarkets.py`, `backend/app/sbobet.py`, `backend/app/derive.py`, `backend/app/oddset.py`, `backend/app/oddset_value.py`, `backend/app/oddset_model.py`, `backend/app/oddset_backtest.py`, `backend/app/oddset_ledger.py`, `backend/app/live_radar.py`, `backend/app/live_settlement.py`, `backend/app/bomben.py`.
- **Åtgärder:**
  1. Kör `cli.py betexplorer-matning` och dokumentera `anchor-v2` (Smarkets 1X2 med spread-tak + microprice, Smarkets Ö/U som Ö/U-ankare, SBOBET AH med alt-linjer & `max_bet`, BetInAsia/Betfair Ex konsensus).
  2. Uppgradera `derive.py` till 2D Dixon-Coles-invertering (1 AH + 1 Ö/U → skarp 1X2 + Bomben $(\mu_h, \mu_a)$).
  3. Fixa `oddset_model.py` (L2-MLE + ClubElo-prior, ta bort $13\times 13$-temperering, säsongsbrott) och `oddset_backtest.py`; lägg in alpha-spending/e-värden i `oddset_ledger.py`; byt `live_radar.py` till rullande 15-min takt + avdubblad `proxy_index`.
  4. *(Valfritt)* Testkör The Odds API gratisnivå (500 credits) i separat skript för att bedöma om $30/mån för direkt Pinnacle är värt det jämfört med `anchor-v2`.
- **Verifiering:** Walk-forward-utvärdering på låst holdout + ny dokumenterad `signal_version` / förregistrering i `docs/`.

### WP-E — Poolspelens Utdelningsmodell & Submodulär Portföljoptimerare (`~/spelkompisen`, nya PH3-utmanare)
- **Filer:** `backend/app/analysis.py`, `backend/app/builder.py`, `backend/app/pool_mc.py`, `backend/app/pool_portfolio.py`, `backend/app/pool_system_ledger.py`, `backend/app/big9_builder.py`, `backend/app/bomben.py`.
- **Åtgärder:**
  1. Fixa `_power_probs` (`lo = 0.05`) och testa Shin/OR mot Power.
  2. Skapa ny förregistrerad PH3-utmanare som kombinerar: (a) facitbetingad fältträff $\bar{q}_i^{(\text{miss})}$ på 10–12 / 6–8 rätt, (b) exakt Poisson `(-expm1(-λ)/λ)`, (c) 15 kr minimiutdelningsgolv, (d) Dirichlet-streckutjämning $\tilde{q}_i = (1-\alpha)q_i + \alpha p_i$, (e) enhetlig sannolikhetsbas, och (f) submodulär konkav nyttomaximering $J(S)$ via Lazy Greedy (exakt $3^8$ för Topptipset).
  3. Byt X-skyddets tröskel till implicerad $\hat{\mu} \le 2{,}30$, fixa `pool_system_ledger.py:1307`, och lägg till Dixon-Coles $\rho$ före IPF i `big9_builder.py`.
- **Verifiering:** Retroaktiv PIT-ablation (begränsad till historik före brytdatum) + ny PH3-utmanare mätt framåt med ≥ 40 parade omgångar och BH-FDR.

### WP-F — UI/UX-lyft & Frontend-QA (`~/spelkompisen/frontend` & `~/spel-ai-kompisen/frontend`)
- **Filer:** `spelkompisen/frontend/{index.html, src/AppV3.jsx, src/AppV3.css, src/App.jsx, src/oddset/OddsetView.jsx, src/live/LiveView.jsx, src/big9/Big9View.jsx, src/beslut/BeslutView.jsx, src/historik/{MinaKuponger.jsx, PlayedCoupon.jsx}, src/lib/format.js, src/components/charts.jsx}`, `spel-ai-kompisen/frontend/src/spelai/{App.jsx, Hem.jsx, Beslut.jsx, Live.jsx, Agent.jsx, hooks.js, spelai.css}`.
- **Åtgärder:**
  1. Konsolidera `Idag`-banners + diskret `PoolInputWarning` + rensa Pinnacle-texter.
  2. Fixa mobil-buggar (`LiveView` ≤760px, `viewport-fit=cover`, Safari-download, falsk `"✓ Kopierad"`, `fmtClose` svensk tidszon, paginering i `spelai/Live.jsx` & `Agent.jsx`).
  3. Enhetligt beslutsflöde (bekräftelse på deploy + `DELETE`, `klartext`/`foljd` i `BeslutView`, `Beslut`-flik i Spelkompisen, döp om Agentens `Live` → `Livekassa`).
  4. React/prestanda (`DetailChart`/`ModelCompare` ur render, `document.hidden` + `AbortController`, `ErrorBoundary` i Agenten, `Hem.jsx:108` `0 kr`), A11y (`<button>`, `<dialog>`, `✓`/`✗`), och rensa död Spelkompisen-fork i `spel-ai-kompisen/frontend/src/`.
- **Verifiering:** `tools/kontroll.sh frontend` i båda repona + headless Chrome-prov i 390×844 och desktop.
