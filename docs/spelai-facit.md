# Facitsidan för spel-ai-kompisen (fas B)

**Status 2026-10-01:** byggd och testad i worktree `claude/spelai-facit`, inte
driftsatt. Kontraktet ovanför är `docs/spel-ai-kompisen-design.md` (v3, godkänd
2026-10-01); det här dokumentet beskriver exakt hur facitsidan uppfyller det och
är **kontraktet för agentsidan** (`agent.forslag`). Ändras något här ändras
designen först.

Facitsidan är betrodd kod i Spelkompisen (`backend/app/spelai/`). Den fryser,
validerar och rättar agentens poolförslag mot Spelkompisens egen standard.
Agenten kan läsa den men aldrig ändra den, och den kan aldrig skriva i
facitsidans tabeller.

## 1. Flödet

```
pool-tick (var 5:e min, launchd com.saman.spelkompisen.pool)
  └─ _pool_pit_freeze: PH3:s färska draw + sharp (pool-sharp-freshness-v1)
       + movement + jackpot
       ├─ spelai.indata.capture_due → spelai_input   (billigt: inga byggen,
       │                                              egen try, FÖRE PH3)
       └─ pool_system_ledger.freeze_due              (PH3, oförändrad)

spelai-tick (varje minut, launchd com.saman.spelai.schema)
  1. inkorg.las_in            ~/spel-ai-data/utkorg/*.json → spelai_inbox
  2. frysning.process_inputs  paket → standard (alla nivåer) → agent (EN körning)
  3. frysning.mark_missed     fönster utan paket → missat / pausad
  4. ratta.settle             pool_draw_settlement → spelai_pool_result
  5. notis.skicka             ntfy (SPELAI_NTFY_TOPIC), dedup, tysta timmar
```

Varje steg i `spelai-tick` isoleras: ett fel bokförs som `tick_fel` i
`spelai_event` och stoppar inte resten. Ticket tar ett fil-lås
(`backend/data/spelai-tick.lock`) och kör aldrig parallellt med sig självt.

## 2. Nivåer och format (`app/spelai/nivaer.py`)

| Produkt | Nivåer (kr = högsta radantal, radpris 1 kr) |
|---|---|
| stryktipset, europatipset | 256, 512, 5 000, 20 000, 39 366 |
| topptipset, topptipsetstryk, topptipsetextra | 256 |

Produktlistorna läses ur `svenskaspel.GAME_GROUPS`.

* `rows` (alla nivåer utom 39 366): lista av strängar, ett tecken `1`/`X`/`2`
  per match i omgångens matchordning (`events_order` i paketet), 1 till
  nivån rader, inga dubbletter.
* `msystem` (bara och alltid 39 366): `tecken` = en sträng per match med
  tecknens mängd (`"1"`, `"1X"`, `"1X2"` …); exakt 3 matcher med 1 tecken, 1 med
  2 och 9 med 3 (= 2·3⁹ = 39 366 rader). Ordningen inom en match normaliseras.
  Rättningen expanderar till rader.
* `motivering_kort` (valfri) kapas vid 500 tecken.
* Hash = sha256 över de sorterade raderna (ordningsoberoende), 16 tecken.

Valideringsfel ger en mening som orsak, t.ex. `rad 12 (1X2…) är en dubblett`.

## 3. Indatapaketet (`spelai_input`, `app/spelai/indata.py`)

Databasen sparar inte omgångens Draw-payload, så paketet fryses i poolvarvet
bredvid PH3:s `freeze_due`, ur exakt samma underlag. Ett paket per
(produkt, omgång, horisont), aldrig fler.

| Horisont | Fönster för draw-observationen | Frist för frysningen |
|---|---|---|
| `6h` (förhandsversion) | [T−6h, T−5h30] — basvarvet går var 30:e min | 30 min efter observationen |
| `30m` (officiellt) | [T−35m, T−30m] — poolvarvet tickar var 5:e min inom 2 h | 5 min efter observationen |

T = `reg_close_time` tolkad som tid. Observationstiden är `draw.fetched_at`
(när poolvarvet hämtade omgången), aldrig när paketet råkade skrivas.

**Känd marginal (6h):** basvarven ligger på väggklockans 30-minutersslottar,
så exakt ett basvarv observerar normalt draw inne i det 30 minuter breda
6h-fönstret. Hamnar hämtningen några sekunder fel sida om fönstrets kant blir
6h-förslaget `missat`. Bredda 6h-toleransen (t.ex. till 35 min) om missarna
syns i facit.

**Ett försök per fönster, och omförsöket (beslut
driften-2026-12-17-missat-topptipset):** 30m-fönstret är fem minuter brett och
rymmer EN femminuterstick (en tidigare version av den här texten sade "sex
poolvarv", vilket var fel). Föll produkten i den ticken på ett nätfel blev
fönstret `missat`. Topptipset-familjen saknar listnings-API och scannar ~12
omgångsnummer per varv (Stryk/Europa gör ett anrop), så den fälls oftare av ett
kort avbrott: Topptipset Extra 1893 missades 2026-12-16 när ticken 18:57Z fick
timeout/DNS-fel för Stryk och Extra medan Europa 2634 hann frysas. Sedan dess:

* en produkt som föll i poolvarvet görs om i samma tick (paus
  `FACIT_RETRY_PAUSE_S` = 15 s, högst `FACIT_RETRY_BUDGET_S` = 60 s) när ett
  av dess fönster är öppet och saknar paket (`indata.pending_windows`, läser
  `draws`). Inget försök startas efter fönstrets slut;
* ett öppet fönster utan paket ger basvarv på varje femminuterstick
  (`pool_tick_due(facit_pending=)`), så 6h-fönstret får fler försök om dess
  enda basvarv föll för just den produkten.

Fönstren, fristerna och regeln att observationen ska ligga i fönstret är
oförändrade, och missat bakfylls fortfarande aldrig. Ett nätavbrott som täcker
hela fönstret (Topptipset 4400 6h, 2026-10-22: DNS-fel i över 45 min) blir
fortfarande `missat`. Topptipset 4410 (2026-10-26) var en inställd omgång,
inget insamlingsfel.

Paketets JSON (`schema: "spelai-indata-v1"`), som agenten får som fil:

```json
{
  "schema": "spelai-indata-v1",
  "input_id": 17,
  "product": "stryktipset", "draw_number": 4973, "horizon": "30m",
  "observed_at": "2026-10-03T13:27:41Z", "captured_at": "2026-10-03T13:27:41Z",
  "reg_close_time": "2026-10-03T13:59:00Z",
  "window": {"start": "2026-10-03T13:24:00Z", "end": "2026-10-03T13:29:00Z"},
  "nivaer": [256, 512, 5000, 20000, 39366],
  "n_matches": 13, "events_order": [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
  "draw": { "...": "dataclasses.asdict(Draw) — svenskaspel.Draw/Match/Outcome" },
  "sharp": {"1": {"odds": {"1": 1.9, "X": 3.6, "2": 4.1}, "total": {"line": 2.5, "O": 1.9, "U": 1.95}, "...": "..."}},
  "sharp_stale_events": [7],
  "movement": [[1, "1", {"first": 2.0, "last": 1.9, "steam_pp": 1.2}], "..."],
  "turnover": {"live": 21500000.0, "used": 26659136.0, "basis": "projected"},
  "jackpot": {"value": null, "source": "verified_endpoint"},
  "underlag_tider": {"svs": "…Z", "omsattning": "…Z", "sharp": "…Z"}
}
```

* `draw` går tur och retur: `indata.draw_from_payload(payload["draw"])` ger en
  identisk `Draw` (testat).
* `sharp` är redan filtrerad av pool-sharp-freshness-v1; nycklar är
  eventnummer som strängar (`indata.decode_sharp` ger int-nycklar).
* `movement` är listan `[event, tecken, värde]` (`indata.decode_movement` ger
  `{(event, tecken): värde}` som `analyze_draw` vill ha).
* `turnover.used` = `_valuation_turnover` (prognosen om den är högre än live),
  samma tal som PH3 värderar mot. `jackpot.value` är poolvarvets jackpot.
* `underlag_tider`: odds, streck och omsättning kommer ur SAMMA draw-läsning
  (`svs`); `sharp` är senaste Pinnacle-observationen (presence eller
  förändring) — observationstidsregeln. De sparas på varje förslagsrad.

Standarden återskapar analysen exakt som PH3: `analyze_draw(draw, sharp,
movement)`, `turnover = max(live, used)`, `jackpot = max(0, value or 0)`.

## 4. Agentkontraktet (`app/spelai/sandbox.py`, `agent.sb`)

Facitsidan anropar agenten EN gång per (omgång, horisont), för alla nivåer:

```
/usr/bin/nice -n 10 /usr/bin/sandbox-exec -D HOME=… -D AGENT_DATA=… -D DB_SHM=… \
    -f backend/app/spelai/agent.sb \
    <agent_python> -B -m agent.forslag --indata <fil.json> --nivaer 256,512,5000,20000,39366
```

* Arbetskatalog: `~/spel-ai-kompisen/backend` (`SPELAI_AGENT_DIR`).
  `PYTHONPATH` = arbetskatalogen och repots rot, så paketet `agent` får ligga
  i `backend/agent/` eller i `~/spel-ai-kompisen/agent/`.
* `<agent_python>` = `~/spel-ai-kompisen/backend/.venv/bin/python`
  (`SPELAI_AGENT_PYTHON`).
* Miljön är tom utom `PATH=/usr/bin:/bin`, `HOME`, `LANG`, `TMPDIR` (egen
  temporär katalog), `PYTHONDONTWRITEBYTECODE=1`, `PYTHONPATH` och `SPELAI_DB`
  (sökvägen till `stryktips.db`, för läsning med `mode=ro`).
* `--nivaer` är produktens nivåer (Topptipset-familjen bara `256`).
* **Tidsgräns** 180 s, dock aldrig längre än till fristen (30m: observation +
  5 min). Under 10 s kvar ⇒ agenten körs inte och raden blir `missat`.
* **Svar på stdout** (allt annat ska till stderr):

```json
{"version": "<strategi-id>",
 "forslag": {
   "256":   {"format": "rows", "rows": ["1X21X21X21X21", "…"], "motivering_kort": "…"},
   "512":   {"format": "rows", "rows": ["…"]},
   "5000":  {"format": "rows", "rows": ["…"]},
   "20000": {"format": "rows", "rows": ["…"]},
   "39366": {"format": "msystem", "tecken": ["1", "X", "2", "1X", "1X2", "…"],
             "motivering_kort": "…"}}}
```

| Utfall | Agentradens status |
|---|---|
| sandbox, profil, agentkatalog, agentens python eller `~/spel-ai-data` saknas | `saknas` för alla nivåer — **ingen agentkod körs** (fail closed) |
| exit ≠ 0, timeout, ogiltig JSON, inget objekt, saknad `version`/`forslag` | `ogiltigt` för alla nivåer, orsak + stderr (sista 2 000 tecken) |
| en nivå saknas eller är ogiltig | `ogiltigt` för just den nivån |
| giltig nivå | `fryst` |
| agenten svarade efter fristen | `missat` |

Standarden fryses ALLTID, före agentkörningen, även när agenten fallerar.
Strategibyten är fria: `version` sparas per rad (`strategy_version`).

### Sandboxen (`backend/app/spelai/agent.sb`)

`(allow default)` följt av: `deny network*`; `deny file-write*` utom
`~/spel-ai-data`, `/private/tmp`, `/private/var/folders`, `stryktips.db-shm` och
`/dev/null|zero|dtracehelper|tty`; `deny file-read* file-write*` för `~/.ssh`,
`~/svs`, `~/vm`, `*/.env` och `*/.env.*` (designens lista) plus `~/.config/gh`,
`~/.aws`, `~/.gnupg`, `~/.claude`, `~/Library/Keychains`, `~/.netrc` och
`~/.git-credentials` — agentkoden saknar nät här, men det den läser kan den
skriva till `~/spel-ai-data`, som agenten senare läser MED nät. Vägar ut ur
sandboxen via andra processer är stängda: `deny appleevent-send`, exec av
`launchctl`, `osascript`, `open`, `ssh` och `sandbox-exec`, samt mach-lookup
av LaunchServices och Apple Events. I SBPL vinner sista matchande regel.

**Gränsprov på servern 2026-10-01** (macOS 15.7.9, `/usr/bin/sandbox-exec`,
`backend/tests/test_spelai_sandbox.py` + torrkörningen):

| Prov | Utfall |
|---|---|
| skriva i `~/spelkompisen`, i `~/spelkompisen/backend/data/`, i `~` | nekat (EPERM) |
| skriva i `~/spel-ai-data` och i temp | tillåtet |
| läsa `~/.ssh`, `backend/.env` | nekat |
| läsa `stryktips.db` med `mode=ro` medan facitsidan håller den öppen | fungerar |
| skriva i databasen via SQL (`mode=ro`) | nekat: `attempt to write a readonly database` |
| skriva direkt i `stryktips.db-wal` | nekat |
| nätverk ut (1.1.1.1:443) och till 127.0.0.1:8002 | nekat |
| läsa `~/.claude`, `~/Library/Keychains` | nekat |
| exec av `osascript` och `open` | nekat; `/bin/ls` fungerar |
| läsa Spelkompisens kod (`~/spelkompisen/CLAUDE.md`) | tillåtet (avsiktligt) |

`launchctl submit` provades inte (uppdraget förbjöd launchctl); exec av
`/bin/launchctl` nekas av profilen.

**WAL-fyndet (designens öppna fråga 14.2):** en `mode=ro`-läsare i sandboxen
kan inte skapa `-wal`/`-shm`. När ingen annan process har databasen öppen finns
filerna inte, och läsningen misslyckas med `unable to open database file`. När
facitsidan håller en anslutning öppen (det gör `spelai-tick` under hela
agentkörningen) lyckas läsningen. Agenten ska därför läsa databasen BARA under
facitsidans anrop, eller i övrigt via sitt eget agent.db; paketet bär allt som
standarden använder. Att ge sandboxen skrivrätt på `-wal` vore farligt (agenten
kunde korrumpera databasen) och görs inte.

## 5. Standarden

Standarden = Spelkompisens byggare på samma budget, strategi medel, samma paket.
Den byggs med PH3:s egen byggväg `pool_system_ledger.build_config_rows` (utbruten
ur `freeze_due` 2026-10-01, ren refaktor) och configs som hämtas ur PH3:s
förregistrerade familjer — aldrig en kopia:

| Nivå | Config (`config_key`) | Familj | Byggare |
|---|---|---|---|
| 256 | `dr1-b256-medel` | PH3-championen | `build_ev_system`, draw-risk |
| 512 | `dr1-b512-medel` | PH3-gridens 512 medel | `build_ev_system`, draw-risk |
| 5 000 | `ph5-v4-dr1-b5000-medel` | PH5 forward (värderader) | `build_ev_system`, draw-risk |
| 20 000 | `reducedmax-v2-dr1-b20000-ev50` | reducerat max, EV medel | `build_ev_system`, fullt 3¹³-universum |
| 39 366 | `mathmax-v2-dr1-b39366-ev50` | matematiskt max, EV medel | `build_max_math_system` → M-system |

Alla har `strategy="medel"`, `value_weight=0.5`. 39 366-standarden sparas som
M-systemets tecken (kontrollerat att raderna är exakt den kartesiska
produkten). `strategy_version` = `standard:<config_key>`. Testet
`StandardLikaPH3Tests` fryser samma draw med PH3 och jämför radmängderna för
alla fem nivåer.

## 6. Status och tidsregler (`spelai_pool_proposal`)

En rad per (produkt, omgång, nivå, horisont, roll) — `UNIQUE`, så frysningen är
idempotent. Status: `fryst`, `ogiltigt`, `saknas`, `missat`, `pausad`.

* **missat** — (a) inget paket observerades i fönstret när fönstret passerat
  (+2 min marginal för ett pågående poolvarv), (b) paketet bearbetades efter
  fristen, (c) agenten svarade efter fristen. Missat bakfylls aldrig.
* **pausad** — paus (`spelai_state` nyckel `paus`) gällde när paketet skulle
  frysas eller när fönstret passerade utan paket. Ingen agentkod körs.
* **facit_start** — skrivs av migreringen. Fönster som öppnade före den räknas
  aldrig som missade (gamla `Open`-rader i `draws` finns kvar sedan juni).
* Inställda omgångar (`state` innehåller `cancel`) hoppas över.

Varje fryst rad bär `input_id`, `input_observed_at`, `obs_svs_at`,
`obs_sharp_at`, `obs_turnover_at`, `frozen_at`, `code_version` (git-hash) och
för agenten `agent_stderr`.

## 7. Rättning (`app/spelai/ratta.py`)

PH3:s kontrafaktiska rättning, nu utbruten som
`pool_system_ledger.counterfactual_settle` och använd av både PH3:s
`settle_pending` och facitsidan: officiellt utfall per eventNumber ur
`pool_event_settlement` (struken match = SvS fastställda tecken), publicerade
vinnare och belopp ur `pool_payout_tier`, egen utspädning
(`counterfactual_payout`). En nivå med 0 officiella vinnare = rullpott okänd ⇒
`payout_complete=0`, `payout_kr`/`roi` NULL — aldrig noll. Inställd omgång ⇒
`CANCELLED_NOTE`. Agent och standard rättas identiskt. Append-once i
`spelai_pool_result` (`settlement_version = spelai-v1/counterfactual-v2`).

## 8. Inkorg, svar, paus och kvot

**Utkorgsfil** (`~/spel-ai-data/utkorg/*.json`, högst 64 kB):

```json
{"id": "koord-2026-10-02-kvot", "typ": "beslut", "kalla": "Koordinatorn",
 "rubrik": "Höj taket till 10 körningar", "varfor": "…",
 "alternativ": [{"text": "Behåll 8", "rekommenderas": false, "kvot": 8},
                {"text": "Höj till 10", "rekommenderas": true, "kvot": 10}],
 "sista_tid": "2026-10-02T18:00:00Z"}
```

`typ` ∈ `beslut`, `forslag_forbattring`, `forslag_spelrad`; `id` (A–Z, 0–9,
`._:-`, högst 100) deduplicerar — samma id igen läses inte in en gång till
(filen flyttas till `inlasta/`, händelse `inkorg_dubblett`). Beslut kräver
minst ett alternativ; högst ett får rekommenderas; `sista_tid` måste ha
tidszon. Ogiltig fil ⇒ `utkorg/avvisade/<namn>` + `<namn>.orsak.txt`.

**Svar** (`POST /api/spelai/inbox/{id}/svar`, `{"val": "1", "kommentar": "…"}`):
beslut besvaras med alternativets index eller `kommentar`; förslag med `kor_nu`,
`nej` eller `kommentar`. Sparas med tid, User-Agent, X-Forwarded-For och
klientadress. **Ett svar utan webbläsar-User-Agent (`Mozilla/`) märks
`misstankt`, ger händelsen `svar_misstankt` och räknas aldrig.** Status
härleds: `besvarad` (första icke misstänkta svar som inte bara är kommentar),
`utgangen` (sista tid passerad), annars `vantar`.

**Paus:** `POST /api/spelai/paus {"paus": true|false}` — ny rad i
`spelai_state`; senaste gäller. En ändring utan webbläsar-User-Agent gäller
(att stanna är alltid säkert) men ger händelsen `paus_misstankt`.

**Klientadressen:** Vite-proxyn på 5175 (`frontend/vite.config.js`) sätter inte
`X-Forwarded-For`, så alla svar via webben kommer i dag från `127.0.0.1` utan
XFF. "Svar från servern själv" går därför ännu inte att skilja från ett
webbsvar på adressen — bara på User-Agent. Förslag: `xfwd: true` i båda
proxyblocken (fas G).

**Kvot:** `MAX_KORNINGAR_ABS = 12` per svenskt dygn står i koden
(`tillstand.py`). Godkänt tak = det senast besvarade beslutet vars valda
alternativ bär `kvot` (klippt mot 12), annars 8. Används av fas F.

## 9. Notiser (`app/spelai/notis.py`)

ntfy med ämnet i `SPELAI_NTFY_TOPIC` (gitignorerade `backend/.env`); valfri länk i
`SPELAI_NOTIS_LANK`. Utan ämne bokförs bara `spelai_event` (kind `notis`,
`skickad: false`). En notis per spel och tidpunkt (samlad för alla nivåer), per
nytt beslut och per missat förslag. **Färre poolnotiser sedan 2026-10-16** (beslut
koordinatorn-2026-10-16-notiser-pool, val 0; `notis.aviseras`): 6 h-versionen ger
ingen notis i någon kanal, och Topptipset-familjen (Topptipset, Extra, Stryk)
aviseras bara när spelstoppet ligger 12:00–22:00 svensk tid, inklusive (okänt
spelstopp aviseras inte). Stryktipset och Europatipset som förut. Missade eller
ogiltiga förslag (agentens förslag saknas eller är ogiltigt på någon nivå)
aviseras alltid, även vid 6 h. Regeln sitter i `notis.kandidater` och gäller därför
både ntfy och chattbudet; frysning, facit och mätning är orörda. Tysta timmar 23–07 svensk tid utom beslut
med sista tid; uppskjutna notiser skickas efter 07 om spelstoppet inte
passerat. Aldrig rader, insatser eller loggar. Dedup via
`spelai_event.dedup_key = notis:<händelse>`. Spelkompisens `NTFY_TOPIC` rörs inte.

**Länken sedan 2026-10-16** (beslut koordinatorn-2026-10-16-notislank, val 0):
`SPELAI_NOTIS_LANK` är Spelkompisens basadress, i drift
`http://100.106.151.124:5175/` (serverns Tailscale-IP, byggd frontend). Förut
pekade den på agentens app (`…ts.net:5176/`), så ett nytt beslut öppnade inte
beslutssidan. `notis.lank_for` bygger nu länken per notis: beslut och genomförda
beslut öppnar `#/beslut/<inkorgs-id>` på 5175 (svar tas bara emot därifrån),
poolförslag, missade förslag, rollkörningar och dagens tak agentens app på samma
värd, port 5176. Bas med sökväg/hash ignoreras; ogiltig bas ger ingen länk.
**Telefonen behöver Tailscale påslaget**, hemma som borta (hemma går trafiken
direkt över LAN ändå). Tailscale-IP:n valdes framför MagicDNS-namnet
(`macbook-pro-server.tail71ffdc.ts.net`) eftersom den inte kräver att iOS-appen
använder Tailscales DNS. Utan Tailscale hemma fungerar `http://192.168.50.100:5175/#/beslut`
för hand. `cli.py spelai-testnotis [inkorgs-id]` skickar en testnotis med
beslutssidans länk och bokför provet i journalen (`spelai_event` kind
`notis_test`, med `lank`, `bas` och `skickad`).

## 10. API (backend 8002)

| Väg | Vad |
|---|---|
| `GET /api/spelai/pool?product=&limit=` | omgångar → nivåer → horisonter → `agent`/`standard` med status, orsak, version, rader, underlagstider, facit; `per_niva` = parade officiella omgångar (siffror, aldrig "förbättring" under 40) |
| `GET /api/spelai/inbox` | poster med härledd status, effektivt svar, kommentarer; `vantar` = väntande beslut |
| `POST /api/spelai/inbox/{id}/svar` | se 8 |
| `POST /api/spelai/spelat` | `{"typ": "pool", "forslag_id": N, "not": "…"}` eller `{"typ": "live", "spel_id": N}` — bokför bara |
| `POST /api/spelai/paus` | se 8 |
| `GET /api/spelai/korningar` | `spelai_run` + dagens kvot + paus |

GET svarar `{"tabeller": false, …}` när tabellerna saknas. POST svarar 503.

## 11. Tabeller och migrering

`backend/scripts/migrera_spelai.py [--db PATH] [--backup-dir DIR]`: onlinebackup
med SQLite:s backup-API (`<db>-<datum>-fore-spelai.db`), sedan
`CREATE TABLE/INDEX/TRIGGER IF NOT EXISTS` i en transaktion, kontroll att
skyddade tabellers antal är oförändrade, `facit_start` första gången och
`integrity_check`. Idempotent. Ingen annan kod skapar tabellerna — `Storage`
känner inte till dem.

Tabeller: `spelai_state`, `spelai_event`, `spelai_input`,
`spelai_pool_proposal`, `spelai_pool_result`, `spelai_run`, `spelai_inbox`,
`spelai_inbox_answer`, `spelai_played` samt livetabellerna `spelai_live_price`,
`spelai_live_bet`, `spelai_live_result` (fas E, oanvända). **Append-only är
tekniskt:** varje tabell har triggrar som avbryter UPDATE och DELETE.

## 12. Torrkörning 2026-10-01 (produktionsdata, read-only)

Produktionsdatabasen öppnades `mode=ro` och kopierades med backup-API:t till en
temporär katalog; migrering och ticks kördes mot kopian, som sedan raderades.
Draw rekonstruerades ur kopians snapshots (bara i torrkörningen), sharp och
movement med poolvarvets funktioner, klockan simulerad.

* Stryktipset 4973 (stopp 2026-10-03T13:59Z): 6h-fönster 07:59–08:29Z,
  30m-fönster 13:24–13:29Z. Standarden byggdes för alla fem nivåer: 256, 512,
  5 000, 20 000 rader och M-systemet 39 366 (3 spikar, 1 halv, 9 hela), 4,4 s
  per tick. Agenten i den riktiga sandboxen gav `ogiltigt` (sidoprojektet
  saknade ännu `agent.forslag`); en falsk agent i samma sandbox gav `fryst`
  på alla nivåer.
* Topptipset Extra 1871 och Topptipset 4361: standard 256 rader på båda.
* Notiser utan ämne: bara händelser.

## 13. Utelämnat i fas B

Rollkörningar (`claude -p`) startades inte i fas B — se avsnitt 14 (fas F).
Livedelen (fas E), nya UI:t och Idag-bannern (fas G) ingår inte.

## 14. Rollkörningar (fas F)

**Status 2026-10-01:** byggd och testad i worktree `claude/spelai-roller`
(falsk körare, lokala repon, Chrome-gränsprov), inte driftsatt. `claude` har
aldrig körts av koden.

Facitsidan är klockan (princip 2). `cli.py spelai-roller` (launchd
`com.saman.spelai.roller`, var 5:e min, `Nice` 10) gör i tur och ordning:

```
spelai-roller
  1. spegel.spegla      eget lås (spelai-spegel.lock); launchd startar ingen ny
                        instans medan en körs, så under en lång rollkörning
                        (≤ 40 min) väntar spegeln till nästa varv
  2. rollåset (spelai-roller.lock) taget, annars tyst slut ("körning pågår")
     a. roller.stada_avbrutna   roll_start utan spelai_run-rad → rad med status fel
     b. roller.due              kandidater i prioritetsordning (nedan)
     c. skarmbilder.ta          bara före en veckogenomgång
     d. roller.run              HÖGST EN körning per varv
```

Notiserna skickas av `spelai-tick` som förut (avsnitt 9), ur journalen.

### Vad som är due (`app/spelai/roller.py`)

| Prioritet | Uppgift (stabil nyckel) | Roll | Modell | Effort | Tid | Turer | När |
|---|---|---|---|---|---|---|---|
| 1 | `motivering:<produkt>:<omgång>:<horisont>` | forskaren | sonnet | medium | 10 min | 25 | agentens förslag (6h/30m, `fryst`) frystes de senaste 2 h och har annan `rows_hash` än standarden på minst en nivå (båda `fryst`) |
| 2 | `larm:<kind>:<key>` | driften | sonnet | medium | 20 min | 40 | `level: error` i vaktens `vakt.json` med `since` EFTER `facit_start`; högst 3 larmkörningar per svenskt dygn |
| 3 | `morgonrunda:<YYYY-MM-DD>` | driften | sonnet | medium | 20 min | 40 | 07:00 ≤ svensk tid < 22:00, en per dygn |
| 4 | `forskningspass:<YYYY-MM-DD>` | forskaren | opus | high | 40 min | 80 | 10:00 ≤ svensk tid < 22:00, en per dygn |
| 5 | `veckogenomgang:<ISO-år>-W<vv>` | anvandaren | sonnet | medium | 15 min | 30 | söndag 11:00 ≤ svensk tid < 22:00, en per vecka |

* **Effort skickas alltid uttryckligen** (`--effort`, sedan 2026-10-05). Utan
  flaggan gällde modellens standard i Claude Code: de första körningarna
  2026-10-01 (Sonnet 5) fick high, alla därefter (Opus 5.5 och Sonnet 5.5)
  medium. Vilken modell `sonnet`/`opus` pekar på följer Claude Code-versionen;
  exakt modell per körning står i `spelai_run.usage_json` (`modelUsage`) och
  nivån i `roll_start`. När chatten startar en roll som underagent gäller i
  stället rollfilens `effort:` i agentrepots `.claude/agents/` (Forskaren och
  Granskaren high, Driften och Användaren medium). Med `--agent` ignorerar
  Claude Code den raden. Chattens egen nivå väljs i appen.
* Så länge agenten kör `standard-v1` (samma rader som standarden) blir det
  inga motiveringar.
* Inget är due vid paus (`spelai_state` `paus`), när rollåset hålls av en
  annan process, eller när `tillstand.kvot_idag(...)["kvar"] == 0`. Då loggas
  `kvot_slut` (dedup `kvot_slut:<dag>`) med de väntande uppgifterna — bara när
  något faktiskt väntar. Taket är det besvarade beslutets `kvot` klippt mot
  `MAX_KORNINGAR_ABS = 12`, annars 8 (avsnitt 8). Kvoten räknar
  `spelai_run`-rader per svenskt dygn, så motiveringar och larm ingår.
* **En uppgift körs högst en gång:** `roll_start` skrivs FÖRE processen med
  `dedup_key = roll_start:<dedup>`; `dedup` = uppgiften, för larm uppgiften +
  `since` (ett larm som försvinner och kommer tillbaka med ny `since` är ett
  nytt larm). En körning som misslyckats görs inte om samma dag.
* Vaktens meddelande går in i larmprompten kapat till 300 tecken och märkt
  som data, inte instruktioner. Fynd om rollernas eget jobb (`key`
  `spelai-roller`, t.ex. `jobb_ej_laddat` strax efter driftsättningen) ger
  ingen körning: kör jobbet inte kan inget larm köras, och kör det är fyndet
  inaktuellt.
* Prompterna är betrodd text i koden, på svenska, med svensk tid och UTC
  injicerade, och pekar på rollbeskrivningen i agentrepots
  `.claude/agents/<roll>.md`. Alla slutar med kravet på EN rad
  `SAMMANFATTNING:` (högst 200 tecken, inga kuponger, rader eller insatser).
  Motiveringen skrivs till `~/spel-ai-data/motiveringar/<produkt>-<omgång>-<horisont>.md`
  (högst 120 ord; katalogen skapas av facitsidan före körningen).

### En körning (`roller.run`)

`roll_start` → köraren → **exakt en** `spelai_run`-rad (role, task, started_at,
ended_at, status `klar`/`fel`/`timeout`, model, usage_json, cost_usd, note) →
`roll_klar` (status klar) eller `roll_fel` (fel/timeout), båda med
`dedup_key = roll_slut:<dedup>`.

* Svaret tolkas ur `--output-format json`: `result`, `is_error`, `subtype`,
  `num_turns`, `total_cost_usd`, `usage` (`usage_json` bär `usage`,
  `num_turns`, `subtype`, `duration_ms`, `session_id`, `modelUsage`).
  `is_error`, `subtype` som börjar med `error` (t.ex. `error_max_turns`) eller
  exit ≠ 0 ⇒ `fel`. Inget JSON ⇒ `fel` med stderr (sista 300 tecken).
* `note` = SAMMANFATTNING-raden (den sista om flera; markdown tål), eller
  felet. Teckenföljder som liknar rader (`[1X2]{8,}`) ersätts med `[rad]`.
* En process som dör utan slutrad (strömavbrott, SIGKILL) får sin rad i
  efterhand av `stada_avbrutna`: status `fel`, `ended_at` NULL, not
  `avbruten: …`. Den räknas då i kvoten — den kostade ändå.

**Den riktiga köraren:** `claude -p --agent <roll> --model <model>
--permission-mode acceptEdits --permission-prompts none --output-format json
--max-turns <n> "<prompt>"`, arbetskatalog `~/spel-ai-kompisen`, egen
processgrupp (`start_new_session`), hela gruppen får TERM och efter 10 s KILL
vid tidsgränsen. Miljön är REN: `HOME`, `USER`, `LOGNAME`, `SHELL`, `LANG`,
`TMPDIR` och `PATH=$HOME/.local/bin:/usr/bin:/bin` — Spelkompisens `.env`
laddas in i facitsidans process och får aldrig ärvas av agenten (testat).
SIGTERM från launchd dödar körningens grupp och ger raden `fel`/`avbruten`.
Körs aldrig i `sandbox-exec` (claude behöver nyckelringen och nät); agentens
Bash isoleras av Claude Codes sandbox enligt agentrepots `.claude/settings.json`.

### Skärmbilder åt Användaren (`app/spelai/skarmbilder.py`)

Agentens Bash når inte 127.0.0.1 (gränsprovet), så facitsidan tar bilderna
före varje `veckogenomgang`: `#/`, `#/pool`, `#/beslut`, `#/live`, `#/agent`
som `hem|pool|beslut|live|agent-390x844.png` och `…-hel.png` i
`~/spel-ai-data/skarmbilder/<YYYY-MM-DD>/`. Filnamnen (eller att inga bilder
kunde tas) står i prompten. Händelse `skarmbilder` i journalen.

Skriptet är facitsidans **betrodda kopia** `tools/spelai/skarmbild.mjs` av
agentens `tools/skarmbild.mjs` (a2fbc12), granskad rad för rad. Originalet
öppnade en DevTools-port (9300–9899) och gav sidan fri tillgång till
loopback — en sida som agenten skriver kunde alltså ha POST:at till valfri
lokal port eller tagit över webbläsaren via porten. Kopian:

* godtar bara URL:er med exakt ursprunget `SKARMBILD_ORIGIN`
  (`http://127.0.0.1:5176`, satt av Python-sidan);
* ger Chrome en död proxy (`127.0.0.1:9`) och `--proxy-bypass-list=<-loopback>;127.0.0.1:5176`
  — senare regler går före tidigare, så ordningen är avgörande;
* talar DevTools över pipe (`--remote-debugging-pipe`), ingen TCP-port;
* stänger av Chromes bakgrundstrafik och WebRTC utanför proxyn;
* skriver bara `<ut.png>` (profilen är en temporär katalog som tas bort),
  validerar sidans scrollmått och kapar helsidan vid 16 000 px.

Miljön till node är ren (`PATH=/usr/bin:/bin`, `HOME`, `LANG`, `TMPDIR`,
`SKARMBILD_ORIGIN`, `CHROME`).

**Gränsprov på servern 2026-10-01** (Chrome headless, en "app" på port A vars
sida försökte nå en annan lokal port B med `fetch` POST no-cors, `fetch` via
`localhost`, `<img>`, `sendBeacon`, `WebSocket` och DevTools-portarna
9300–9309):

| Bypass-lista | A (ursprunget) | B (annan lokal port) |
|---|---|---|
| ingen proxy (agentens original) | sidan laddas | **nås**: img, POST, beacon, WebSocket |
| `127.0.0.1:A;<-loopback>` | nekas (`ERR_PROXY_CONNECTION_FAILED`) | nekas |
| `<-loopback>;127.0.0.1:A` (kopian) | sidan och `/self` laddas | **inget** |

En URL mot 8002 avvisas med exit 2 innan Chrome startar. Riktiga bilder av
agentens app (5176, `#/pool` och `#/` som helsida) togs till `/tmp` och visar
sidan med data via appens egen proxy.

**Kvarstående (ej skärmbildernas):** agentens app på 5176 proxar
`/api/spelai` till 8002 och tjänstesandboxen `tjanst.sb` tillåter det, så
agentens egen serverkod kan redan i dag skicka ett "svar" med webbläsar-
User-Agent till beslutssidan (avsnitt 8, `xfwd`-förslaget i fas G). Det
absoluta taket begränsar skadan för kvoten.

### Spegling till GitHub (`app/spelai/spegel.py`)

Högst var 10:e minut (mätt på spegelns `FETCH_HEAD`): `git fetch` FRÅN
`~/spel-ai-kompisen` med `+refs/heads/main:refs/heads/main` till den betrodda
bara spegeln `~/spel-ai-spegel.git` (skapas vid behov, `spegel_skapad`), och om
`main` skiljer sig från senast pushade (`refs/spegel/pushad` i spegeln):
`git push git@github.com:t0mteee/spel-ai-kompisen.git refs/heads/main:refs/heads/main`
FRÅN spegeln, sedan `spegel_push` i journalen.

* git körs aldrig med agentrepot som arbetskatalog (bara `--git-dir=<spegel>`,
  cwd `~`) och alltid med `-c core.hooksPath=/dev/null` (testat: krokar i både
  spegeln och agentrepot körs inte). Miljön är ren, `GIT_TERMINAL_PROMPT=0`,
  `GIT_CONFIG_NOSYSTEM=1`, ssh i `BatchMode`.
* Push är bara fast-forward. Skriver agenten om `main` (t.ex. `reset` vid en
  återställning) avvisar GitHub pushen: `spegel_fel` loggas en gång per huvud
  och spegeln står still tills Saman bestämt (force-push eller ny gren).
* En misslyckad push görs om nästa varv, eftersom `refs/spegel/pushad` bara
  flyttas efter en lyckad push. Testat mot lokala repon, aldrig mot GitHub.

### Notiser

`notis.kandidater` läser även journalen: `roll_klar` ⇒ "Agenten: morgonrunda
klar" + sammanfattningen (kapad vid 180 tecken, radliknande följder bort),
`roll_fel` ⇒ "Agenten: forskningspass misslyckades/avbröts" utan felutskrift,
`kvot_slut` ⇒ "Agenten: dagens tak nått" (en per dygn). Samma tysta timmar
(23–07, skjuts upp) och dedup (`notis:roll:<dedup>`, `notis:kvot_slut:<dag>`).

### Drift

| Vad | Plats |
|---|---|
| launchd | `backend/scripts/com.saman.spelai.roller.plist` (StartInterval 300, RunAtLoad, Nice 10) |
| loggar | `backend/data/spelai-roller.out.log` / `.err.log` (en rad per varv där något hänt) |
| lås | `backend/data/spelai-roller.lock`, `backend/data/spelai-spegel.lock` |
| tjänst | `spelai-roller` i `tools/spelkompisen_tjanster.py` (projekt spel-ai-kompisen, ingår i gruppen `spelai`) och i vaktens `JOBS` |

Driftsättning: deploya, `cp backend/scripts/com.saman.spelai.roller.plist
~/Library/LaunchAgents/`, `tools/tjanster.sh start spelai-roller`. Första
varvet (RunAtLoad) skapar spegeln och pushar agentens `main`, och om klockan
är 07–22 startar det morgonrundan direkt. Vakten larmar `jobb_ej_laddat` för
`spelai-roller` från deploy tills plisten är laddad.

**Utelämnat i fas F:** Användarens korta körningar vid 6 h- och
30 min-förslagen (designens avsnitt 6; bara söndagens genomgång är
schemalagd), forskningspasset 15:00 från vecka 2, chattsessionen
(`com.saman.spelai.chatt`; i drift sedan 2026-10-02 utan tmux, och rapporterna
dit beskrivs i avsnitt 15) och visning av rollernas
status i API/UI (finns redan i `GET /api/spelai/korningar`).

## 15. Chattbudet: rapporterna i agentens chatt (2026-10-02)

Saman läser agenten i Claude-appen, i Remote Control-chatten `spel-ai-kompisen`.
Han har inte satt upp ntfy och väntade sig rapporterna i chatten (besked
2026-10-02). Därför lämnar `app/spelai/chattbud.py` samma händelser som notiserna
bygger på i chatten. Det sker som sista steget i `spelai-tick`. ntfy-notiserna
är orörda.

| Vad | Hur |
|---|---|
| Händelser | `notis.kandidater`: nya beslut som inte besvarats, officiella poolförslag enligt `notis.aviseras` (avsnitt 9: ingen 6 h-version, Topptipset bara med spelstopp 12–22), missade och ogiltiga förslag, rollkörningar klara eller misslyckade, dagens tak |
| Samling | Allt som väntar i ett tick blir ETT meddelande. Det viktigaste kommer först (beslut, fel, missat, pool, tak, klart), med högst 8 poster. Första raden står för sig själv, eftersom appen bara visar den tills man fäller ut |
| Mottagare | `claude agents --json`: den äldsta interaktiva sessionen i `~/spel-ai-kompisen` vars namn börjar med `spel-ai-kompisen`, alltså den chattservern skapar vid start. Finns ingen sådan görs inget modellanrop, och händelserna väntar |
| Budet | `claude -p --model haiku --restricted --strict-mcp-config --tools SendMessage --permission-mode acceptEdits --permission-prompts none --no-session-persistence --name Facitsidan`, med ren miljö, katalogen `~/.spelai-bud` och tidsgränsen 90 s |
| Låsning | PreToolUse-kroken `app/spelai/budkrok.py <mottagare>` stoppar (exit 2) varje SendMessage till någon annan och varje prenumeration (`notify_when_idle`). Provad skarpt 2026-10-02: fel mottagare stoppades, och budet hade bara SendMessage och inga MCP-servrar |
| Kvitto | Leveransen räknas när stream-json visar minst ett SendMessage till mottagaren med `success: true`. Annars bokförs `chatt_fel`, och nästa försök görs tidigast efter 10 min |
| Journal | `chatt` per händelse (dedup `chatt:<id>`), `chatt_leverans` (mottagare, nycklar, antal levererade, kostnad, sekunder) och `chatt_fel` |
| Tysta timmar | 23–07 som notiserna; beslut med sista tid går fram ändå |

**Behörighetsläget måste vara detsamma som chattens.** Chattens läge är acceptEdits,
satt i `com.saman.spelai.chatt`. Med olika lägen håller mottagaren meddelandet för
Samans godkännande. Byts chattens läge måste budets bytas samtidigt.

**Kostnad.** Budet kostar under en cent per leverans (Haiku). Varje leverans väcker
dessutom Koordinatorn (Opus) i chatten. En kall tur är cirka 63 000 tokens
cacheskrivning, mätt på provmeddelandet 2026-10-02. Därför går 6 h-förslagen inte
till chatten (utom missade eller ogiltiga, se avsnitt 9).

**Koordinatorns svar** styrs av agentrepots `.claude/agents/koordinatorn.md`:
högst två rader och inget arbete för en rapport. **Pushen till telefonen sköts av
ntfy** (`notis.py`). Koordinatorn skickar ingen PushNotification för
rapporter, så att Saman inte får samma sak två gånger.

**Agentens egna sessioner får inte skicka meddelanden till andra sessioner.**
`SendMessage` nekas i agentrepots `.claude/settings.json` sedan 2026-10-02. Claude
Codes meddelanden mellan sessioner når alla sessioner på servern, även Home
Assistant (`rahbari-f6`) och Claude Desktop-sessionen i Spelkompisen. Budet är den
enda avsändaren, och det tillhör facitsidan.

## 16. Livekassan (fas E, 2026-10-03)

Saman valde beslut 3 ("bygg fas E") 2026-10-03, med agentens livekontrakt.
`app/spelai/livekassa.py` lägger agentens fiktiva livespel mot Svenska Spels
liveodds och rättar dem. **Inga riktiga spel läggs, aldrig.**

### Reglerna (designens avsnitt 7, i facitsidans kod)

| Regel | Värde | Var |
|---|---|---|
| Startkassa | 10 000 kr | `START_KR` |
| Insats | 50–200 kr | `MIN_INSATS_KR`, `MAX_INSATS_KR` |
| Per match | högst 3 spel och 600 kr | `MAX_SPEL_PER_MATCH`, `MAX_INSATS_PER_MATCH_KR` |
| Spärr | inget spel som tar tillgänglig kassa under 0 kr (7 500 kr till och med 2026-10-18; beslut koordinatorn-2026-10-18-livekassa-till-noll, val 0) | `SPARR_KR` |
| Pris | Svenska Spels livepris, öppet och högst 60 s gammalt vid bokföringen | `MAX_PRIS_ALDER_S` |
| Samma lina | samma lina och tecken spelas bara en gång per match | `prova` |
| Marknad | Ö/U på fulltid (`ou`); sida kommer när agenten har en modell för den | `MARKNADER` |

Kassan räknas ur tabellerna, aldrig ur ett sparat saldo: saldo = 10 000 + avgjort
netto, tillgängligt = saldo − insatser i öppna spel.

### Varvet (`varv`, steget `livespel` i spelai-tick)

1. Utan någon Oddset-match med Kambi-id och avspark inom [nu − 3 h, nu + 5 min]
   görs inga anrop alls.
2. `kambi.live_lagen()` ger Svenska Spels livelista med eget matchläge (minut och
   ställning) i ett anrop. Snittet med Oddsets matcher är varvets pågående matcher.
3. Varje match högst en gång per 110 s (radarns kadens är 2–3 min) och högst
   12 matcher per tick. Den match som väntat längst går först.
4. `kambi.live_ou_lines()` ger ALLA fulltidslinor för Ö/U, öppna och stängda. Varje
   lina och tecken bokförs i `spelai_live_price` med observationstid efter anropet
   minus HTTP Age (Kambis liveflöde har ingen Age). Funktionen är medvetet skild
   från `live_total`/`live_events`, som radarns versionerade prisprocess använder.
5. Agenten körs i samma sandbox som poolförslagen (`sandbox.live_runner_for`:
   `agent.live --indata`, inget nät, databasen mode=ro). Indata följer kontraktet i
   beslut 3: `nu`, `match_ref` (Kambi-id), `lage` (Svenska Spels, så att agenten
   kan jämföra med Flashscore och avstå om ställningarna skiljer), `priser`,
   `lagda_spel` och `kassa_kr` (tillgängligt).
6. Varje föreslaget spel prövas mot reglerna (`prova`) och bokförs i
   `spelai_live_bet`, eller avvisas med skäl (`live_avvisat` i journalen). Agentfel
   bokförs som `live_agentfel`, högst en gång per match och timme.
7. Pausen (Pausa i appen) stoppar nya spel; rättningen fortsätter.

### Rättningen (`ratta`, steget `liverattning`)

Ett spel rättas tidigast 110 min efter avspark, när matchens normaltidsresultat
finns. Källan och matchningen är radarns: `flashscore_data.refresh_recent_results`
(med egen spärr, högst var tionde minut, metanyckeln `spelai_live_resultat_at`),
`oddset_data.merged_results` och `live_signal_ledger._result_for`. Landslag
matchas på landskod (radarns v13). Europacupernas ligafas ingår sedan radarns
v14 (2026-10-15, beslut koordinatorn-2026-10-15-flashscore-cuper); tidigare
saknades den i Flashscores feed hos oss och cupspelen kunde bara rättas av
modelldatan. Asian-reglerna (`ou_utfall`) ger vinst,
halv vinst, push, halv förlust och förlust; för över är de låsta mot radarns
`_over_profit`. `next_price_*` är nästa öppna pris på samma lina och tecken
efter spelet: prisrörelsen, inte facit.

**Namnalias och larm (2026-10-13, beslut drift-2026-10-12-live-orattade, val 0).**
Svenska Spels och Pinnacles lagnamn skiljer sig ibland från resultatens kanon
(football-data "Ath Madrid", "Nott'm Forest", "Charlton"), och då fick spel 13 och
26 aldrig facit (spel 9 rättades 2026-10-13T09:03Z när football-data-raden kom).
`livekassa.RESULTAT_ALIAS` översätter de namnen, men BARA när de råa namnen inte gav
något resultat. Radarns `_same_team` och Oddsets `TEAM_ALIASES` rörs inte (de styr
signalversioner och V2.2). Spelen rättas i efterhand av samma `ratta` som alltid,
med `settled_at` = rättningstiden. Inget bakfylls: resultatet är settlat fakta.
Vakten larmar rött (`livespel_orattat`) när ett spel är öppet mer än 3 h efter
förväntat slut (avspark + 110 min), se `docs/vakt.md`.

**Sabah och Dortmund (2026-10-21, beslut livekassa-alias-sabah-dortmund-2026-10-20,
val 0).** Spel 80 (Sabah FK–Borussia Dortmund, Champions League 2026-10-20) låg orättat:
Flashscores resultat heter "Sabah Baku"/"Dortmund". `RESULTAT_ALIAS` fick `borussia
dortmund` → `dortmund` och `sabah` → `sabah baku` (`norm_team` tar bort klubbformen FK,
så "Sabah FK" slås upp som `sabah`; `sabah fk` står med för fullständighet). Samma regel
som förut: aliaset prövas bara när de råa namnen inte gav något resultat.

**Sporting Lissabon (2026-11-04, beslut drift-2026-11-03-alias-sporting-lissabon,
val 0).** Spel 173 (Shakhtar Donetsk–Sporting Lissabon, Champions League 2026-11-03)
låg orättat: Flashscores resultat heter "Sporting CP" (0–1). `RESULTAT_ALIAS` fick
`sporting lissabon` → `sporting cp`; spelet rättas av nästa `ratta`, inga historiska
rader ändras.

**Manchester United och Roma (2026-11-04, beslut
drift-2026-11-04-alias-manchester-united, val 0).** Spel 174 (Manchester United–Roma,
Champions League 2026-11-03) låg orättat: Flashscores resultat heter "Manchester Utd"–
"AS Roma" (3–2). `RESULTAT_ALIAS` fick `manchester united` → `manchester utd` och `roma`
→ `as roma`; spelet rättas av nästa `ratta`, inga historiska rader ändras. Serie A:s
`roma` (football-data och Flashscore) träffar på de råa namnen och når aldrig aliaset.

**Råa providernamn sist (2026-11-23, beslut driften-2026-11-23-livespel-245-orattat,
val 0).** Spel 245 (Racing Santander–Real Sociedad, La Liga 2026-11-22, under 4,5) låg
orättat fast Flashscores rad fanns (3–2) med EXAKT Oddsets namn: `merged_results`
kanoniserar namnen mot football-data ("santander"/"sociedad"), och radarns strikta
`_same_team` når inte dit. `_resultat` prövar nu som SISTA steg, efter kanon och alias,
resultatradernas egna `home_raw`/`away_raw` med samma `_result_for` (samma namnregel,
samma ±1-dygnsfönster och samma tvetydighetsspärr). Inget alias behövs när providern
redan skriver Oddsets namn. Spelet rättas av nästa `ratta` (−50 kr); inga historiska
rader ändras och radarns namnregel är orörd.

**Manuell rättning (2026-11-26, beslut driften-2026-11-26-livespel-257-orattat, val 2).**
När insamlingen aldrig får ett resultat rättas spelet på ett slutresultat som Saman
verifierat: `livekassa.ratta_manuellt` via `scripts/ratta_livespel_manuellt.py`
(torrkörning som standard, backup före `--skarp`, post i `docs/db-atgarder.md`). Samma
`ou_utfall` och `_nasta_pris` som `ratta`; alla öppna spel på matchen rättas, journalens
`live_rattat` bär `kalla: manuellt` och beslutets id. Vägrar före förväntat slut, för
redan rättade spel och utan beslut. `oddset_results` rörs inte. Första gången: spel 257
(Atlético Madrid–Viking Stavanger 2–0, över 4,5) → förlust −50 kr. Andra gången: spel 275
(Inter Club d'Escaldes–FC Köpenhamn 2–0, under 2,5, beslut
driften-2026-11-27-livespel-275-saknar-resultat, val 1) på resultatet ur öppna källor
(ESPN, Flashscores matchrapport, 365scores) → vinst +45,50 kr.

**Matcher över svensk midnatt (2026-10-25, beslut
livekassa-saknat-resultat-nyrb-miami-2026-10-25, val 0).** Spel 111 (New York Red
Bulls–Inter Miami CF, MLS, avspark 2026-10-24 21:30Z enligt Flashscore) låg orättat
trots att färdigraden fanns (2–0, stadium 3). Det var varken alias eller fönster: matchen
korsade svensk midnatt och Flashscore listade den i BÅDE dagsfeed −1 och 0 med samma id
(`ClLZAU5M`). `refresh_recent_results` lade båda kopiorna i kandidatlistan, och
entydighetskravet (`_finished_signal`/`_one_side_finished`: exakt en träff) avvisade
matchen. Nu slår `flashscore_data._unique_finished` ihop kopior med samma id OCH samma
liga, lag, avspark, stadium och ställning till en observation; skiljer de sig behålls
båda och matchen avvisas som förut. Gäller samma väg för radarns signaljournal (facit,
inte signal). Iakttagelse, ej ändrad: xG-kompletteringen (`refresh_xg`) och
frånvaroläsningen (`refresh_absences`) läser också flera dagsfeeder utan att slå ihop
kopior, så en midnattsmatch kan bli tvetydig även där.

**Resultat för alla livematcher (2026-10-15, beslut
forskaren-2026-10-15-resultat-alla-livematcher, val 0).** Hämtningen ovan gäller
bara matcher med öppna spel, så i ligor utan football-data fanns resultat nästan
bara där agenten spelade (68 av 209 matcher med livepriser 10-03–10-13 saknade
resultat). Steget `liveresultat` (`livekassa.hamta_resultat_alla`, efter
`liverattning`) skickar högst en gång i timmen (metanyckeln
`spelai_live_resultat_alla_at`) varje match med en rad i `spelai_live_price` och
avspark 100 min–36 h bakåt till samma `refresh_recent_results` (ensidig, samma
dagsfeeder offset −2..0). Resultaten hamnar bara i `oddset_results`; rättningen och
spelens tiominutersspärr är orörda. Landskamper kan fortfarande missa när
Flashscores engelska namn inte matchar Svenska Spels svenska: hämtningen jämför
namn, inte landskod.

### API och app

`GET /api/spelai/live` returnerar `kassa`, `graf` (saldot efter varje rättat spel),
`oppna`, `avgjorda` (senaste 50), `per_marknad` (antal, insats, netto, ROI) och
`regler`. Agentens app (5176) proxar `/api/spelai/*` hit och visar det under Live.

### Agentens del

Modellen `live-ou-v0` ligger i agentrepot (`backend/agent/live.py`). Den lägger
högst ett spel per match om 50 kr, mellan minut 10 och 80, vid minst 10 %
förväntat värde. Den avstår när matchläget är äldre än 5 min, priset äldre än
60 s eller ställningen skiljer mellan Svenska Spel och Flashscore. **Ingen fördel
är visad:** spelen finns för att facit ska kunna mäta. Agenten går igenom
gårdagens livespel i morgonrundan. Inga notiser skickas per spel.

### Prov före driftsättning

- 20 egna tester.
- Ett läsprov mot riktig data 2026-10-03 cirka 12:40: 21 pågående matcher hos
  Svenska Spel, linorna 1,5 och 2,5 lästa med öppna priser.
- `agent.live` körd i den riktiga sandboxen. Den svarade giltigt och avstod
  ("matchen finns inte i Spelkompisens schema").

## 17. Driftsättning via beslutssidan (2026-10-13)

Beslut koordinatorn-2026-10-13-driftsattning-via-beslut (Saman, val 0). Agenten
kan inte driftsätta själv (sandboxen nekar launchctl, Chrome och SSH-nyckeln). Den
lägger i stället en **driftsättningsbegäran** i utkorgen. Saman godkänner eller
avvisar den på Spelkompisens beslutssida (`#/beslut`), och facitsidan kör de
fasta stegen. Kod: `app/spelai/driftsattning.py`, sandboxprofilen
`app/spelai/bygg.sb`, steget `driftsattning` i `spelai-tick` (före chatten).

### Begärans format (agentens fil i `~/spel-ai-data/utkorg/`)

```json
{"id": "koordinatorn-2026-10-14-drift-live-flik",
 "typ": "driftsattning",
 "kalla": "Koordinatorn",
 "rubrik": "Ny Live-flik med kassan per dag",
 "varfor": "Vad som ändrats, i klartext för Saman (högst 4 000 tecken).",
 "commit": "325e3be3eea69e5e664e85e5279e8feb8126c88d",
 "steg": ["bygg_app", "omstart_api", "push"],
 "sista_tid": "2026-10-15T18:00:00Z"}
```

- `commit`: HELA hashen (40 tecken, gemener). Den måste vara agentrepots `main`
  när stegen körs, annars avbryts allt före bygget.
- `steg`: en icke-tom delmängd av den fasta listan. Ordningen spelar ingen roll,
  eftersom de alltid körs som nedan:
  - `bygg_app`: bygg appen ur en ren `git archive` av commiten (aldrig ur
    arbetskopian) med `vite build` i sandboxprofilen `bygg.sb` (inget nät, ingen
    git, skrivning bara i byggkatalogen). Sedan byts `frontend/dist`, förra
    bygget sparas, och spelai-app (5176) startas om.
  - `omstart_api`: starta om spelai-api (8003). Kräver att varje spårad fil under
    `backend/` i arbetskopian är byte-identisk med commiten, eftersom tjänsten
    kör arbetskopian.
  - `push`: pusha `main` till GitHub via den betrodda spegeln (`spegel.py`,
    samma väg som rollkörningarna). Pushen görs bara vid grön hälsa.
- `alternativ` får INTE anges. Kortet får alltid de fasta valen 0 = "Godkänn: kör
  stegen" och 1 = "Avvisa". Okända steg, dubbletter, en kort hash eller egna
  alternativ gör att filen avvisas, med orsak i `utkorg/avvisade/`.
- Inget fritt kommando finns. Stegen rör aldrig Spelkompisen eller dess
  databas, och git körs aldrig med agentrepot som arbetskatalog.

### Körning efter Godkänn

Bara ett effektivt svar 0 från beslutssidan räknas: Origin 5175/5181 och en
webbläsare (misstänkta svar räknas aldrig). Varje begäran körs högst en gång
(`driftsattning_start:<inbox-id>` i `spelai_event`), en åt gången, i
spelai-ticken före chattsteget. Stegen körs i den här ordningen:

1. **Commitkontroll:** `main` hämtas till spegeln och måste vara exakt `commit`.
2. **Bygge och installation** (`bygg_app`).
3. **Omstart** av de berörda tjänsterna (`tools/spelkompisen_tjanster.py`).
4. **Hälsa:** 8003 `/api/agent/health` och 5176 `/` ska svara 200 inom 45 s.
5. **Skärmbild** av appens Hem i 390×844 med den betrodda `tools/spelai/skarmbild.mjs`.
6. **Röd hälsa:** förra `dist` läggs tillbaka, tjänsterna startas om och hälsan
   prövas igen. Status `aterstalld` (grön igen) eller `rod`. Ingen push.
   API-koden kan inte återställas av facitsidan (agentrepot rörs aldrig med git),
   så en röd API-hälsa efter återställningen är agentens att rätta.
7. **Push** (`push`) vid grön hälsa.

### Resultatet (läses av agenten)

`~/spel-ai-data/driftsattning/<id>/`:
- `resultat.json`: `status` (`gron`, `gron_utan_push`, `aterstalld`, `rod` eller
  `avbruten`), `orsak`, `commit`, `steg`, `godkand`, `start`, `slut`, `halsa`
  (+ `halsa_efter_aterstallning`), `skarmbild`, `push` och `logg`, en rad per
  steg med tid.
- `hem-390x844.png`: skärmbilden.
- `bygg.log`: vites utskrift.
- `dist-forra/`: bygget före driftsättningen.

Samma sammanfattning skrivs som `driftsattning_klar` i `spelai_event` och visas
på kortet under Besvarade.

## 18. Besvarade beslut genomförs automatiskt (2026-10-15)

Beslut koordinatorn-2026-10-14-genomfor-beslut-automatiskt (Saman, val 1: "Ja,
genomför allt automatiskt utan undantag"). Ditt svar på beslutssidan är
godkännandet. Kod: `backend/app/spelai/genomforande.py`, jobb
`cli.py spelai-genomfor` (launchd `com.saman.spelai.genomfor`, var 2:a min,
tjänsten `spelai-genomfor`).

**Vad som körs.** Ett beslut (`typ: "beslut"`, inte driftsättning eller förslag)
med ett giltigt svar: från webbläsaren, inte misstänkt, ett alternativ (inte bara
en kommentar) och besvarat efter 2026-10-14T23:00Z. Äldsta svaret först, en
session åt gången. Sessionen är en huvudlös `claude -p` (Opus, effort high) i
`~/spelkompisen` med Spelkompisens CLAUDE.md, behörighetsläge `auto` och 90 min
tidsgräns. Den räknas inte mot agentens tak och skriver ingen `spelai_run`-rad.

**Uppdraget** är det valda alternativet och din kommentar. Beslutets text är
agentens och skickas som data inom `<beslut>`. Sessionen arbetar i ett eget
worktree, kör kontrollen, committar med beslutets id, fast-forwardar `main`,
pushar genom hooken, driftsätter och kontrollerar hälsan; röd hälsa ⇒ `git
revert`, push och omstart. Kräver valet ingen ändring ändras inget.

**Resultat.** Sista raden `RESULTAT: {"status", "commit", "sammanfattning"}`
med status `genomfort`, `ingen_andring`, `misslyckades` eller `aterstallt`;
jobbet lägger till `timeout`, `avbruten`, `fel` och `oklart` (ingen
resultatrad). Det skrivs till `~/spel-ai-data/genomforande/<id>/` (`resultat.json`,
`uppdrag-<n>.txt`, `session-<n>.json`) och som `genomforande_klar:<id>:<n>` i
`spelai_event`, visas under Besvarade på beslutssidan (som uppdateras var 30:e s
medan något genomförs) och går som notis och till chatten.

**Nya försök.** Ett fel innan något gjorts (användningsgräns, inloggning, inget
svar) prövas igen efter 1 h, högst tre försök; bara slutresultatet rapporteras.
Allt annat väntar på dig. En session som dog utan resultat märks `avbruten` och
prövas inte igen.

## 19. Big 9 från ATG (2026-10-24)

Beslut driften-2026-10-24-big9-atg (Saman, val 0): samla in Big 9 från ATG och
lägg Big 9 som produkt på facitsidan, nivå 256 kr, standard = byggaren för Big 9
(samma budget, strategi medel), frysning 6 h och 30 min före spelstopp. SP96
samlas in samtidigt men **mäts inte** förrän Saman sagt att det räknas som Big 9.

**Källan** (`backend/app/atg.py`): `GET https://www.atg.se/services/sports-info-offering/api/v1/offering`,
publikt JSON utan inloggning, cookies eller utmaning (källgränsen). Ett svar
innehåller alla ATG:s sportspel. BIG9- och SP96-posterna sparas append-only i
`atg_round_observation` (`SELL_OPEN` vid varje hämtning som presence, andra lägen
bara när innehållet är nytt), och varje hämtning, även en misslyckad, ger en rad i
`atg_offering_capture`. Tabellerna skapas bara av `scripts/migrera_atg.py`, som
också skriver `facit_start_big9`. Kadensen (`atg.fetch_due`) körs först i
`cli.py pool-tick`, har eget skyddsnät och fäller aldrig poolvarvet. Den hämtar var
6:e timme, från T−7 h var 30:e minut, varje tick (≥ 4 min) inne i ett
horisontfönster och efter spelstopp var 30:e minut tills omgången är
FINALIZED/CANCELED (högst 48 h). Manuellt: `cli.py atg [--tvinga]`. Driftvakten
varnar (`insamling_star_still`, key `atg`) när ingen lyckad hämtning skett på 13 h.

**Indatapaketet** (`app/spelai/big9.py`, schema `spelai-indata-big9-v1`) sparas i
`spelai_input` när en BIG9-omgång observeras `SELL_OPEN` inne i 6h- eller
30m-fönstret, med samma fönster och frister som Svenska Spels paket.
`draw_number` = ATG:s `serialNumber`, `reg_close_time` = `startTime`. Paketet bär
`omgang` (matcher med lag, avspark, odds 1X2/Ö/U, `streck` = `betDistribution`
med sex celler och Wild Card-andel, Kambi- och Sportradar-id), `turnover` (live,
median av de 8 senaste slutomsättningarna, used = max), `jackpot` (toppottens
överskott över vinstplanen) och `rader` (radpris och tokens). ATG skickar
platshållarresultat (0–0, kryss/under) även för ospelade matcher; `result`,
`score` och `liveData` tas därför bort ur paketet.

**Nivå och format** (`nivaer.py`): bara 256 kr, radpris 0,50 kr (`unitStake` 50
öre, ATG:s regler), alltså högst 512 rader. Format `rows`; en rad är nio tokens
med mellanslag i matchordning: `1O`, `1U`, `XO`, `XU`, `2O`, `2U` (1X2 + över/under
2,5) eller `W` (Wild Card). I BIG9 ska varje rad ha exakt ett `W`. Exempel:
`1O XU W 2O 1U 1O XO 2U 1O`. Agentsvaret har samma form som för poolspelen:
`{"version": …, "forslag": {"256": {"format": "rows", "rows": [...]}}}`.

**Standarden** (`config_key` `big9-varderader-v1-b256-medel`,
`backend/app/big9_builder.py`, version `big9-varderader-v1`) är `build_ev_system`s
metod (värderader) överförd till sex celler. ATG:s 1X2- och Ö/U-odds devigas var
för sig med power-metoden. Ett Poissonsamband (total ur Ö/U, fördelning ur 1X2)
anpassas exakt till båda marknaderna (IPF). Saknas odds används folkets
fördelning. Fältets träffchans på en match är w + (1 − w) · streck(cell) med
Wild Card-andelen w. Potterna är omsättning × 65 % × 40/20/40 % (7/8/9 rätt) plus
jackpot på 9 rätt. EV räknas med Poisson-binomial för oss och fältet, κ = 1 och
0 kr under minimiutdelningen 15 kr. Strategi medel ger score = P(rad) · EV(rad).
Kandidaterna är de bästa cellerna på p²/q, med Wild Card prövat på varje match
och ett universum på högst 60 000. SvS-byggarens X-skydd gäller inte. Bygget
tar ≈ 0,4 s.

**Rättning** (`big9.settle`, i steget `rattning`, `settlement_version`
`spelai-big9-v1`) sker mot ATG:s FINALIZED-post. Bara `status DECIDED` är ett
resultat; en struken match (`CANCELED`/`canceledAt`) är rätt för alla, och
Wild Card är rätt. Utdelningen per egen vinnande rad är potten / (publicerade
vinnande enheter + våra), nedåt till hela kronor, och 0 under minimiutdelningen.
Regeln återger ATG:s publicerade belopp i alla 101 avgjorda omgångar
(2025-02-01–2026-10-17) utan en enda avvikelse. En grupp utan vinnare har ändå
sin pott publicerad, så facit blir komplett. En inställd omgång (CANCELED) ger
`omgången ställdes in`. Append-once i `spelai_pool_result`.

**Missat** räknas bara för fönster som öppnade efter `facit_start_big9`; de 101
gamla omgångarna i första hämtningen är inga missar. **API:** `/api/spelai/pool`
visar Big 9-omgångarna som andra produkter. `per_niva` gäller bara Svenska Spel,
och Big 9 räknas separat i `per_niva_atg` (aldrig ihop med SvS 256).
`/api/spelai/pool/forslag/<id>` ger andel per token och match.

**Viktigt läge 2026-10-24.** ATG:s egen nyhet ("Nya Big 9 ger högre återbetalning
och fler vinstchanser") säger att Nya Big 9 har premiär 2026-10-24: Wild Card tas
bort, fyra vinstgrupper 6–9 rätt (35/15/15/35 %), återbetalning 75 % och
uppskjuten match rättad som vinst för alla. Det är `gameType` SP96 ("Premiär!").
Ingen BIG9-omgång har varit öppen sedan 2026-10-17. Fortsätter ATG bara med SP96
fryser facitsidan inga Big 9-förslag förrän Saman avgör att SP96 räknas som Big 9.
Då behövs bara `atg.MEASURED` plus SP96:s vinstregler (9 rätt utan vinnare går
till 8 rätt) i rättningen, och insamlingen har redan dess data.

### 19.1 SP96 är Big 9 (2026-10-24)

Beslut 2026-10-24-sp96-ar-big9 (Koordinatorn, Samans val 0): SP96 ("Premiär!")
är nya Big 9 och mäts på facitsidan — 256 kr först, standard = byggaren för SP96,
samma budget, strategi medel, frysning 6 h och 30 min före spelstopp. Gamla BIG9
samlas in om den dyker upp igen men mäts inte (inga nivåer, inga missar).

* `atg.MEASURED = ("sp96",)`. Facitsidan visar SP96 som **Big 9** och BIG9 som
  "Gamla Big 9 (BIG9)".
* **Format:** nio celler `1O`…`2U` med mellanslag, **inget Wild Card** — `W` är
  en ogiltig token i SP96 (`nivaer.atg_symboler`). Paketets `rader.tokens` och
  facitsidans andelar har bara de sex cellerna. Radpris 0,50 kr (`unitStake` 50
  öre), högst 512 rader. Radpriset är härlett ur svaret; ATG:s regelsida gick inte
  att läsa ur publika sidor 2026-10-24.
* **Standarden** har en egen nyckel, `big9-varderader-v1-sp96-b256-medel`
  (BIG9:s `big9-varderader-v1-b256-medel` står kvar för historiken). Byggaren är
  densamma (`big9-varderader-v1`) med `wildcard=False` och vinstgrupperna
  6/7/8/9 = 35/15/15/35 %. **Återbetalningsandelen** läses ur omgångens
  publicerade potter för de lägre grupperna (`big9.payout_ratio`): pott /
  (omsättning × andel), när grupperna är eniga inom 0,5 procentenheter och andelen
  inte överstiger 1 − uttag; annars 1 − uttag. Omgång 517 gav 72,75 % (= 75 % ×
  0,97) i stället för uttagets 75 %; BIG9 ger 65 % = uttaget. Andelen och källan
  står i paketets `omgang.aterbetalning` och i standardens not. Jackpoten är som
  förut toppottens överskott över vinstplanen. Minsta utdelning läses ur posten
  (10 kr i SP96). Paketschemat heter `spelai-indata-big9-v2` (fältet
  `aterbetalning` tillkom; inga v1-paket finns).
* **Rättningen** är oförändrad (`spelai-big9-v1`): varje vinstgrupps publicerade
  pott delad med (publicerade vinnande enheter + våra), nedåt till hela kronor, 0
  under minimiutdelningen; 6 rätt ingår. **Öppen punkt:** regeln är ommätt mot 101
  BIG9-omgångar men inte mot SP96. Om SP96 flyttar en tom grupps pott till en
  annan grupp (anteckningen ovan om 9 → 8 rätt är inte belagd) syns det som
  skillnad mellan `payout_kr` och `published_payout_kr` vid den första rättningen
  och ska då utredas.
* **Missat:** fönster som öppnade efter `facit_start_big9` (2026-10-24T12:14:54Z).
  Omgång 517:s 6h-fönster öppnade 08:00Z och räknas inte; dess 30m-fönster
  (13:25–13:30Z) var det första som kunde frysas.

### 19.2 Bara fulla system (2026-11-04)

Beslut 2026-11-04-big9-fullt-system (Koordinatorn, Samans val 0). Saman
kontrollerade ATG:s Big 9-kupong: det går inte att reducera eller ladda upp egna
rader. Det som finns är Harry Boy, andelsspel och **Spela enskilda utfall**, där
man markerar valfria av de sex cellerna `1O 1U XO XU 2O 2U` per match. Standarden
`big9-varderader-v1-sp96-b256-medel` valde 512 enskilda rader, ett reducerat urval
som inte går att lämna in.

* **Fullt system.** En cellmängd (1–6 celler) per match. Raderna är hela
  korsprodukten, och antalet (produkten av mängdernas storlek) är högst nivån /
  0,50 kr: 256 kr ⇒ ≤ 512 rader, t.ex. 2⁹, 4·4·2⁵ eller 3·1·3·1·3·2·3·1·3 = 486.
* **Från omgång 554** (`nivaer.FULLT_SYSTEM_FRAN = {"sp96": 554}`). Omgång 546:s
  6h-fönster öppnade 13:45Z, minuter efter driftsättningen, utan tid för agenten
  att ställa om sin strategi. Hela 546 körs därför under de gamla reglerna, och
  ingen omgång byter mitt i. Historiska frysta rader ändras inte.
* **Standarden** har nyckeln `big9-fullsystem-v1-sp96-b256-medel` och versionen
  `big9-fullsystem-v1` (`big9_builder.build_full_system`). Sannolikheter, folk,
  potter, EV och score (P(rad)^k · EV(rad), medel k = 1) är desamma som förut.
  Systemets värde är summan över dess rader. Grovsteget utgår från att
  toppgruppens utdelning ≈ pott / (fält · Q(rad)). Då faktoriserar summan till
  Π Σ p^(k+1)/q, och för en given storlek per match är de främsta cellerna på
  p^(k+1)/q bäst. Varje maximal storleksvektor (ingen match kan växa inom budgeten)
  rankas så, och likaså på ren täckning (Π Σ p), eftersom 6–8 rätt belönar
  täckning. De bästa kandidaterna ur båda rankningarna (högst 120 vardera, färre vid
  stor budget) värderas med full EV över alla rader, och högst summa vinner.
  Bygget tar ≈ 0,8 s vid 256 kr. SP96 536 (6h) gav 1·2·4·3·3·3·1·3·1 = 486 rader,
  EV 541 kr; de gamla värderaderna (512 rader) gav 514 kr. Båda valen rankas på
  score, inte på EV, så EV-skillnaden är ingen kvalitetsjämförelse. Jämför aldrig
  `big9-fullsystem-v1-*` och `big9-varderader-v1-*` som en och samma serie.
* **Agentens förslag** har oförändrat format `rows` (nio tokens per rad). Från
  omgång 554 godtas de bara om raderna är **exakt hela korsprodukten** av en
  cellmängd per match (`big9_builder.full_system_cells`). Annars blir förslaget
  `ogiltigt` med orsaken "… rader är inget fullt system: … cellerna per match ger
  a·b·… = N rader". Paketet säger det i `rader.fullt_system` (true) och i
  `rader.format`. Schemat heter `spelai-indata-big9-v3`; 546:s paket bär
  `fullt_system: false`.
* **Appen** (Poolspel → Big 9) bygger med samma `build_full_system`.
  `/api/big9/system` svarar med `cells` och `form`. Vyn visar **kupongen att
  markera hos ATG**: sex rutor per match med de valda ifyllda, och formeln
  "a × b × … = N rader à 0,50 kr". Texten (en rad per match) går att kopiera.
  Raderna (korsprodukten) visas som kontroll; ATG tar ingen radfil. Gamla BIG9 med
  Wild Card byggs inte.
* **Rättningen** är oförändrad: ett fullt system rättas rad för rad som förut.

### 19.3 512 kr från omgång 554 (2026-11-05)

Beslut 2026-11-04-big9-niva-512-omforsok (Koordinatorn, Samans val 0; första
försöket stoppades av veckotaket och gjordes aldrig). Saman spelar Big 9 större än
256 kr, så facitsidan mäter nu även **512 kr = högst 1 024 rader à 0,50 kr**.
Nivån 1 024 kr mäts inte.

* **Från omgång 554** (`nivaer.ATG_NIVAER_FRAN = {"sp96": {512: 554}}`, samma
  omgång som `FULLT_SYSTEM_FRAN`). `nivaer.nivaer_for(produkt, omgång)` ger
  (256, 512) från 554 och (256,) före. En omgång har samma nivåer i båda
  horisonterna. Äldre omgångar (517, 536, 546) får ingen 512-rad i efterhand och
  räknas inte som missade på 512.
* **Standarden** är samma byggare (`big9_builder.build_full_system`, medel, värdevikt
  0,5) med budgeten 512 kr och nyckeln `big9-fullsystem-v1-sp96-b512-medel`
  (`big9.SYSTEM_KEYS`). Prov på 546:s 30m-paket: 1·3·3·3·2·3·1·2·3 = 972 rader,
  ≈ 1,5 s (256 kr: 486 rader, ≈ 0,9 s).
* **Agenten** får nivåerna i paketet (`nivaer: [256, 512]`) och i
  `--nivaer 256,512`, och svarar med `forslag["512"]` på samma sätt som för 256:
  `rows`, fullt system, högst 1 024 rader. En nivå som saknas i svaret blir
  `ogiltigt` bara för den nivån.
* **Facit** räknas per nivå i `per_niva_atg`; 256 och 512 jämförs aldrig som en serie.
  Appens byggare märker ett bygge med strategi medel på 512 kr som standarden.

### 19.4 Valet "hög EV" i appen (2026-11-05)

Beslut 2026-11-04-big9-hog-ev-i-appen-omforsok (Koordinatorn, Samans val 0; första
försöket stoppades av veckotaket och gjordes aldrig). Appens Big 9-byggare har ett
tredje val, **hög EV** = värdevikt 1,0 (`big9_view.STRATEGY_VALUE_WEIGHT`): cellerna
rankas på p/q och systemet väljs på ren EV, med samma `build_full_system`. Märkt
**"färre rätt, sällsynta stora vinster"** (`STRATEGY_NOTES`, i `/api/big9/rounds`
och i byggsvaret). Retroaktivt (11 BIG9 + 2 SP96, slutstreck och slutodds) gav det
1,6–2,0 färre rätt i snitt än medel; ingen förbättring påstås.

* **Medel förblir standard** i appen och på facitsidan. Ett hög EV-bygge bär aldrig
  `standard_key`.
* **Facitsidan mäter inte hög EV**: ingen ny nyckel, ingen frysning, standarden och
  agentens nivåer är orörda. Skuggan på varje SP96-omgång följer **Forskaren** i
  agentens eget repo (beslutets text); Spelkompisen bakfyller inget och räknar inte
  in den i `per_niva_atg`.
