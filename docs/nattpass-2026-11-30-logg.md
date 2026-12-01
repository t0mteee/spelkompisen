# Nattpass 2026-11-30 — logg

## ☀️ Morgonsammanfattning (för Saman)

**Klart:** WP-A, WP-B, WP-C, WP-F (delvis), WP-D (förregistrerad, inte aktiv), WP-E (byggstenar + förregistrering). Alla `tools/kontroll.sh` gröna i båda repona. **Inget pushat** (varken origin eller upstream) — vakten visar därför "opushade commits".

Commits — spelkompisen: `f43de7a` A, `189a7cb` B, `91309ed` C, `5f41be4` F, `505f9e8` D, `f982500` E (+ docs-commit). spel-ai-kompisen: `314b40d`, `91eff0d` C, `7ee95cc` F.

**Det du behöver veta / besluta:**
1. **Live-nödstopp:** `live-ou-v0.3` är aktiv och avstår alltid (kassan −2 461 kr efter 300 spel). Granskaren prövar i efterhand.
2. **Admintoken:** skrivande API på 8002 kräver nu `X-Spelkompisen-Token` (i `backend/.env`); appen på 5175 klarar det själv. Egna curl-POST behöver headern.
3. **anchor-v2:** förregistrerad och insamlingen har startat (`oddset_anchor_v2_quote`). BetInAsia utesluten (1–2 dygn gamla priser). **Aktivering = ditt beslut** efter holdouten 2026-12-29 → 2027-01-25 (`docs/anchor-v2-forregistrering.md`).
4. **fotmob MLS/OBOS** inte ändrat — kräver radar v15 (ditt/agentens beslut).
5. **Kvar:** resten av WP-F (OddsetView, pollers, WCAG m.m.), modellfixarna i WP-D, PH3-utmanaren/Lazy Greedy, DC-ρ i Big 9/Bomben och PIT-ablationen i WP-E.
6. CLAUDE.md har dina nya regler (aktivt marknadsankare, nödstopp/buggfixar utan Granskaren, matematikfel i nya versionerade byggare). `docs/plan.md` STATUS uppdaterad.

**Slutkontroll (01:2xZ):** `tools/tjanster.sh status` exit 0, alla tjänster kör (spelai-roller och spelai-genomfor startade igen). 8002 `/api/health`: degraded ['jobb_ej_laddat', 'jobb_ej_laddat']. 8003 `/api/agent/health`: {"ok":true,"tjanst":"agent-api","tid":"2026-12-01T00:22:10Z","repo":true,"databas":true,"vakt":true}.


> Underlag: `docs/granskning-2026-11-30-handoff.md`. Backup-tagg `backup-2026-11-30-fore-nattpass` + SQLite-backup fanns före start.
> Morgonsammanfattningen skrivs överst när passet är klart.

## Start
- Start: 2026-11-30T22:54Z på MacBook-Pro-SERVER.local.
- spelkompisen HEAD före: 8f2f5ce. spel-ai-kompisen HEAD före: b510ec3.
- Tjänster före: allt kör utom `backup` ("stoppad efter fel (1)" — nattens GitHub-push).
- **Pausat under passet:** `spelai-roller` och `spelai-genomfor` stoppade (icke-permanent) 22:58Z så att ingen agent-/genomförandesession committar i repona samtidigt ("en agent i taget"). Startas igen i slutkontrollen.

## WP-A — Akut drift & Pinnacle-avveckling ✅
- Commit `f43de7a` (spelkompisen).
- `pinnacle.ENABLED` (env `PINNACLE_ENABLED`, av som standard) i oddset-varvet, sharp_service (`skipped: pinnacle_disabled` → ingen falsk `not_listed`), live_signal_ledger (`source_disabled`), pool_played live-1X2, Bomben (`_bomben_pinnacle_index`). Historiska rader orörda.
- Källprovet: Pinnacle ur `CHECKS` → tyst veckoprov `data/pinnacle-veckoprov.jsonl` (första provet 23:09Z: 403). Vakten: ny kontroll `pinnacle_veckoprov` (varnar bara när den svarar igen). `KANDA_FEL` tom.
- `vakt.check_insamling`: Oddsets livstecken = `source IN ('svenskaspel','smarkets')`. `pool_pinnacle_saknas` tyst när avstängd.
- `oddset.passive_sources()`: aktiva ankare (Smarkets 1X2, SBOBET AH) aldrig passiva. `active_sources()` utan Pinnacle (lru_cache borttagen så flaggan läses live).
- Poolhälsan: `sharp_link_coverage` tyst; `pool_input_health` högst `info` + `basis`-text ("SvS 1X2 + Kambis Ö/U-reserv, referens Smarkets/SBOBET N av M"). `backup_not_pushed` > 48 h = **error**.
- `backup_db.py`: gc före ny kopia + i `finally`, `GIT_SSH_COMMAND` (IPv4, BatchMode, keepalive), `GIT_TERMINAL_PROMPT=0`, stdin=DEVNULL, 3 försök 10/30/60 s (försök 2–3 via `ssh.github.com:443`), atomisk `status.json`, SQLite-timeout 30 s.
- `snapshot.sh`/`pool_snapshot.sh`: exitkoden följer cli.py (live-tick körs även om pool-tick fallerar).
- `tjanster.sh`: gruppen heter nu **`spelai-alla`**; `spelai` = bara facitsidans tjänst. `status` ger exit 1 när en tjänst är ohälsosam (t.ex. backup efter fel).
- **Verifiering:** `tools/kontroll.sh backend` ✓. `cli.py vakt --utan-tester` 23:10Z: 0 Pinnacle-fynd (kvar: mina två pausade agentjobb + ocommittat under arbetet). Backup kördes via launchd (`tjanster.sh omstart backup`) 23:10Z: **ok + pushad till GitHub på försök 1 (port 22, IPv4)**, `.git` 606 MB → 304 MB. Grundorsaken till "Undefined error: 0" är inte bevisad — sannolikt IPv6/nätet kl. 04:15 under launchd; nu finns IPv4 + 443-reserv + omförsök.

## WP-B — Säkerhet, dataintegritet, databas & QA ✅ (med en avvikelse)
- Commit `189a7cb` (spelkompisen).
- **Säkerhet:** ny `app/adminauth.py`. 12 skrivande routes kräver `X-Spelkompisen-Token` (hemlighet `SPELKOMPISEN_ADMIN_TOKEN` som jag lade till i `backend/.env`, gitignorad) **och** Origin 5175/5181 om Origin finns. `frontend/vite.config.js` lägger på token server-side i proxyn (dev + preview). `/api/spelai/paus` lämnad öppen (agentappens enda POST). Prov 23:4xZ: direkt POST 8002 utan token → 403; via 5176 med spoofad Origin → 403; via 5175 med Origin 5176 (CSRF) → 403; via 5175 → når handlern (400 på tom body). GET via 5175 och 5176 → 200.
  - **Om du kör egna curl-POST mot 8002** behövs nu headern: `-H "X-Spelkompisen-Token: $(grep ^SPELKOMPISEN_ADMIN_TOKEN backend/.env | cut -d= -f2)"`.
- **Storage:** `PRAGMA user_version` = `SCHEMA_VERSION` (sha256 av `_SCHEMA` + 37 migreringar). DDL/ALTER/`UPDATE oddset_odds` körs bara vid ny version. 42 GET-endpoints läser via `_read_store()` (`mode=ro`). Testspärr: `Storage()` skrivbar mot prod-sökvägen i en testprocess → RuntimeError. Rök-prov av 40 GET: alla 200/422, 0 "readonly database"-fel.
- `gater._ph4_oot(store)` → `main.turnover_prognos_for(store)` (bevisat: testet läste prod-DB, 102 OOT-omgångar).
- B1 Europacup: `flashscore_data.RESULT_TEAM_ALIASES` (Atl. Madrid, Viking Stavanger, Inter Club d'Escaldes, Köpenhamn) i livekassans ensidiga steg + sista steg i `livekassa._resultat` (båda lagen via verifierade alias, exakt en kandidat). Radarns signaljournal och modelldatans `_find` orörda.
- B2 `oddset_save_sharp_alt`: äldre svar hoppas över (ingen nutidsstämpel). B3 AH på hemmalagets signerade lina (Kambi + Pinnacle alt). B4 `event_markets` suspended/OPEN + `_side` exakt-före-prefix. B5 avsparksvakt mot anropets tid, källhälsan stämplas per anrop.
- `live_settlement`: nycklar bara inom fönstret, en transaktion.
- `if __name__ == "__main__"` flyttat i **14** testfiler (fler än de 8 i granskningen).
- Nya tester: `test_adminauth.py`, `test_kambi_event_markets.py`, `test_storage_schemaversion.py`, + tester i alt_lines, flashscore_data, spelai_livekassa.
- `tools/kontroll.sh backend` ✓.
- **Avvikelse — fotmob MLS/OBOS ej ändrad:** DB visar 0 FotMob-rader någonsin för `mls`/`obosligaen`, så felet är verkligt. Men att börja täcka två ligor med FotMob ändrar radarns datagenererande process ⇒ kräver **radar v15** (precedens: v14 för cuprubrikerna) och rubrikerna ska AVLÄSAS ur FotMobs flöde, inte gissas. Båda säsongerna är slut nu. → Beslut för dig/agenten, inte gjort i natt.

## WP-C — Lås upp agentsystemet & nödstoppa live-läckan ✅
- Commits: `314b40d` + `91eff0d` (spel-ai-kompisen), `91309ed` (spelkompisen). Inget pushat.
- **Nödstopp live:** `live-ou-v0.3` aktiv (AKTIV_VERSION) — v0.2 med w = 0, EV = p_mkt·odds − 1 < 0 ⇒ avstår alltid. Aktiverad som nödstopp enligt den nya regeln (Granskaren prövar i efterhand; strategier.md har versionsraden + Granskarens 6 frågor besvarade). Kassan stod på **−2 461 kr efter 300 spel** (v0.2: 255 spel, −1 787,5 kr). Push-betingad p_mkt rättad bara för nya versioner (v0.1/v0.2 orörda).
- **Granskaren** har nu trigger i `roller.py` (begäran i `agent/granskning/*.md` eller markören "väntar på granskaren" i strategier/kö, högst en om dagen).
- **Förbättringsförslag genomförs:** `genomforande.py` kör `forslag_forbattring` efter "kör nu" eller 24 h utan nej (bara poster skapade efter 2026-11-15, så gamla förslag startar inte plötsligt). Körs i agentrepot med tester + 390×844-skärmbild, commit utan push; driftsättning begärs som beslut i inkorgen (ingen självdriftsättning).
- **Inkorg:** `klartext` + `foljd` bevaras. **Produktionsmigrering** spelai-schema-v2 (`spelai_inbox.klartext_json`), backup `data/backups/stryktips-2026-11-30-fore-spelai.db`, integrity ok, skyddade tabeller oförändrade (docs/db-atgarder.md).
- livekassa: insats måste vara jämna 50 kr. notis: besvarade beslut får ingen påminnelse.
- **Agent-API:** strategier grupperas exakt (byten 0, föreslagna 2, synk 1 — förr visades 3 falska "byten"); journalen cachas per (mtime, storlek) + månadsrotation `agent.journal_arkiv` (Driften kör den den 1:a; inget flyttat i natt eftersom UTC-datumet fortfarande var 11-30 — första rotationen flyttar oktober, 2 566 rader, till `agent/arkiv/journal-2026-10.md`); live-historik utan N+1 (300 spel, 43 ms); vaktens `kand` bevaras och visas grått; Big 9 (SP96) bland nästa stopp (ingen öppen omgång observerad just nu).
- Roller: Driften har exakt hälsoadress, `nice -n 10` bort, Användaren läser färdiga skärmbilder. Agentens `tools/kontroll.sh` rensar gits repomiljö.
- **Kors-repo-kontraktstest** `tests/test_spelai_kontrakt_agent.py`: agentens riktiga `agent.forslag` på ett riktigt indatapaket ger standardens `rows_hash`; `agent_api.db` läser produktionens kolumnnamn (körningar, paus, livehistorik med huvudlina).
- **Verifiering:** `tools/kontroll.sh backend` ✓ (spelkompisen), `tools/kontroll.sh` backend + frontend ✓ (agent). Omstart backend, spelai-api, spelai-app (efter `npm run build`). 8003 health ok, 5176 200, 8002 `degraded` bara p.g.a. de två jobb jag pausat.

## WP-F — UI/UX-lyft ✅ (delvis — se "kvar")
- Commits: `5f41be4` (spelkompisen), `7ee95cc` (spel-ai-kompisen).
- **Spelkompisen:** Idag-banners → en larmruta + en ihopfälld notisrad. Underlagsvarningen med Pinnacle av = en lugn rad, visas en gång. `lib/clipboard.js`: ärlig kopiering ("Kunde inte kopiera" över http/LAN) + Safari-säker nedladdning (Big 9). Beslut-flik med badge; klartext + följd visas; "Godkänn driftsättningen" kräver andra tryck; "glöm kupong" kräver bekräftelse och kontrollerar svaret. Live (pool) ≤760 px: K1/K2/K3-väljare, ✓/✗ bredvid färg. `fmtClose` i svensk tid. MovementChart-fel, hashchange, viewport-fit.
- **Agenten:** "Live" → "Livekassa", Hem länkar Spelkompisens Live, ErrorBoundary per flik, livehistorik 7 dagar åt gången, pausens override, "golv vid 0 kr", föreslagna byten separat, kända vaktfel grått. **Död Spelkompisen-kopia borttagen** ur agentens `frontend/src` (bara `lib/egnaRader.js` användes).
- **Verifiering:** `tools/kontroll.sh frontend` ✓ i båda, `npm run build` + omstart av frontend och spelai-app, headless-skärmbilder 390×844 (Idag, Beslut, Live, agentens Livekassa/Agent/Hem) + desktop 1440 — ingen horisontell scroll (scrollWidth = 390).
- **Kvar (inte gjort i natt):** `DetailChart`/`ModelCompare` ut ur renderkroppen i OddsetView, AbortController/visibility i alla pollers, Big 9 `buildSequence`-ref, de tre EV/ROI-blocken i Pool, Omsättning-fältet, Big 9-knappordning, kollaps i Agent-fliken, WCAG-knappar/`<dialog>`, Betexplorer-toggle i Oddset-tabellen, jargongöversättning. Mindre risk, mycket yta — lämpligt som ett eget pass.

## WP-D — anchor-v2 (Spår A, 0 kr/mån) ✅ förregistrerad, ⏸ aktivering = ditt beslut
- **betexplorer-matning-v1 körd** (mode=ro, 4 s): Betfair Exchange följer Smarkets tätt (1X2 |Δ| 0,83 pp, Ö/U 0,20 pp, AH mot SBOBET 0,58 pp; prisålder 8–14 min). **BetInAsia på Betexplorer är 1–2 dygn gammal** (median 1 463–2 898 min) ⇒ utesluten som ankare. Hela tabellen i `docs/anchor-v2-forregistrering.md`.
- **anchor-v2 förregistrerad** (`app/anchor_v2.py`, INTE aktiv — `ANCHOR_BY_MARKET` orörd): Smarkets 1X2 bara med spread ≤ 200 bp, microprice, konsensus med Betfair Ex inom 2 pp annars avstå; Smarkets Ö/U som Ö/U-ankare; SBOBET AH med alla linor + max_bet. Låst holdout 2026-12-29 → 2027-01-25, grind på CLV + falska flaggor.
- **Insamling startar nu** (ingen bakfyllning): ny tabell `oddset_anchor_v2_quote` (ändringspunkter) — Smarkets orderbokstopp med volym, SBOBET alla AH-linor med max_bet. Felisolerad: ett fel fäller aldrig anchor-v1.
- **`derive.dc_invert` (derive-dc2d-v1):** 2D Dixon-Coles-invertering ur EN AH-lina + EN Ö/U-lina → (μ_h, μ_a) → 1X2/Bomben. Rättar median≠medel-felet. Gamla `derive_1x2` orörd.
- **Inte gjort:** modellfixarna i `oddset_model`/`oddset_backtest`/`oddset_ledger`/`live_radar` (ändrar körande versioner ⇒ var sin ny förregistrering med holdout). The Odds API-provet hoppat (du valde Spår A).

## WP-E — poolens utdelningsmatematik ✅ byggstenar + förregistrering, ⏸ utmanaren ej startad
- `app/pool_payout_v2.py` (testad, används av INGEN körande byggare): `q_miss` (fältträff på missad match), `share_exact` (E[P/(W+1)] = P(1−e^−λ)/λ; plug-in underskattar 21–23 % vid λ 1–3), `share_with_floor` (15 kr-golvet), `shrink_streck` (α = 0,10), Poisson-binomial för fältets träffar.
- `_power_probs`: **inte** ändrad — den körs på Smarkets mid i anchor-v1 (underround ⇒ proportionell normering), så en global rättning hade ändrat en körande signalversion. Rättad variant `power_probs_v2` för nya versioner.
- **Rättat direkt (visning):** `pool_system_ledger.system_detail` visade X-skyddet `protected = False` för varje omgång utan Pinnacle; nu samma bas som byggaren (skarpt först, annars SvS fair). Inga lagrade rader ändrade. Nytt test.
- Förregistrering `docs/ph3-payout-v2-forregistrering.md` (Lazy Greedy över log-nytta, B = 20 × budget, ≥ 40 parade omgångar + BH-FDR).
- **Inte gjort:** registrering av utmanaren i ledgern + Lazy Greedy-byggaren, DC-ρ i Big 9/Bomben (nya versionerade byggare), X-skydd på implicerad μ̂, den retroaktiva PIT-ablationen. Ärligt: för stort för att göras säkert i samma natt som A–D och F.
