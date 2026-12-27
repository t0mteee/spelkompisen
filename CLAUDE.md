# Spelkompisen

Personligt lokalt verktyg som kombinerar **SvS kompisen** (poolspels-analys: Stryktipset,
Europatipset, Topptipset, Bomben) med en **Oddset-del**: enskilda matcher i 22 ligor
(klubbar och sedan 2026-10-03 landslag) med
sharp-odds, oddsrörelser, egen modell och värdespels-tips (1X2, asian handicap,
över/under, hörnor på sikt).

**Läge: STATUS-blocket överst i `docs/plan.md` är sanningen — LÄS DET FÖRST i ny
session.** Där står vad som är i drift, vilka versioner som gäller (radar, V2.2-manifest,
modelldata, powerrank, PH3-generation) och vilka mätningar som pågår. Aktiv arbetslista:
`docs/backlog.md` (avsnittet **Aktivt**). Historik: `docs/status-historik.md` och
`docs/overlamningar/`. Granskningsevidens: `docs/granskning-2026-07-13.md`.
Versionsnummer skrivs ALDRIG in här — de driftar (den här filen påstod v9 och v11 samtidigt).

Den här filen är REGLERNA. Evidensen, mätningarna och incidenterna bakom varje regel
ligger ordagrant i `docs/claude-md-bakgrund-2026-09-02.md` (fryst fulltext före
bantningen 2026-09-02) — läs den när du undrar VARFÖR, inte varje session.

## Stående regler ur lägesbeskrivningen

**Regeländringar 2026-12-01 (Saman, nattpasset 2026-11-30):**

- **"Pinnacle" som krav läses "aktivt marknadsankare".** Där en regel kräver Pinnacle
  (färskhet, bekräftelse, sharp-underlag, referens) gäller i stället det aktiva ankaret
  per marknad i den signalversion som körs (`oddset_value.ANCHOR_BY_MARKET`; i anchor-v1
  Smarkets för 1X2 och SBOBET för AH). Pinnacle är avstängd i koden
  (`pinnacle.ENABLED`, env `PINNACLE_ENABLED=1` för att slå på) och provas bara i
  veckoprovet (`data/pinnacle-veckoprov.jsonl`, vaktens `pinnacle_veckoprov`). Ett
  ankarbyte är fortfarande en ny förregistrerad signalversion, aldrig en ändring inne i en
  befintlig `signal_version`/`config_key`.
- **Nödstopp och verifierade buggfixar** (t.ex. att en strategi byts till "avstå", eller en
  rättning med test som visar felet) får aktiveras utan att vänta på Granskaren. Granskaren
  prövar i efterhand, och beslutet loggas med skäl.
- **Rena matematikfel i poolbyggaren** får rättas direkt i en NY versionerad byggare eller
  förregistrerad utmanare, utan månaders väntan. PIT-regeln står kvar: ingen bakfyllning
  av priser, inga ändrade historiska rader, inga blandade kohorter (ny nyckel = ny serie).
- **Skrivande API-anrop kräver admintoken** (sedan 2026-11-30, `app/adminauth.py`): header
  `X-Spelkompisen-Token` = `SPELKOMPISEN_ADMIN_TOKEN` i `backend/.env` (gitignorerad,
  skriv aldrig ut den). Vite-proxyn på 5175 lägger på den server-side; agentens app
  (5176) och anrop med främmande `Origin` nekas med 403. GET-endpoints öppnar databasen
  skrivskyddat (`Storage(read_only=True)`).

- Modellen är en xG-viktad Poisson med DC-korrektion, settlement-ankrad efter T —
  **kalla den inte DC-MLE**. Den är AMBER: sämre än Pinnacle i alla ligor, och det är
  skälet till att den aldrig ger stödchip, lyfter spelkort eller påverkar edge/urval/
  notiser/CLV.
- Historiska hörnpriser får aldrig bakfyllas med dagens modell.
- UI får bara säga `bekräftat kvar` när det oförändrade bokpriset återobserverats efter
  det aktiva marknadsankarets senaste prisändring; vanlig färskhet eller ett gammalt
  cachepris räcker inte.
- **En ny liga i radarscopet ändrar populationen** som kan producera en signal ⇒ ny
  radarversion, aldrig en utökning inne i en löpande version. `live_settlement` vägrar
  settla när radarversionen saknas i dess capture-tidslinje — spärren ska inte tas bort.
- Liveblindtestets pris: SvS/Kambi och Pinnacles live-endpoints frågas vid
  första Följer/Stark. **Ett skarpt ankare (förr Pinnacle) får bara påverka spelet vid
  HTTP Age ≤ 90 s.** Linan väljs först (färskt ankare, annars Kambi), sedan högsta Över-odds på EXAKT samma
  lina. Alla källobservationer sparas i `oddset_live_signal_quote`; priser bakfylls aldrig.
- **Pinnacle spärrar Sverige sedan 2026-11-05 09:30Z** (Cloudflare "you have been blocked",
  även www.pinnacle.com; Saman 2026-11-06: "Pinnacle är nog körd"). Att gå runt spärren
  (VPN, proxy, annan IP) är STÄNGT som för Altenar. Koden och källprovet står kvar som
  stödkälla så att vi ser om den kommer tillbaka; poolens sharp, värdemotorn, CLV och
  liveblindtestets Pinnacle-del står still så länge. **Betfair lämnade Sverige 2025-07-16**
  och spärrar svenska besökare — stängd av samma skäl. Ersättare: Smarkets och SBOBET som
  REFERENSKÄLLOR (insamlade, visade, i `ANCHOR_SOURCES`, aldrig böcker att slå). Att göra
  någon av dem till ANKARE i värdemotorn/poolen är en ny signalversion och ett eget beslut.
- **bet365 är en REFERENSBOK via Betexplorer sedan 2026-11-06** (beslut
  2026-11-06-betexplorer-bet365, val 0): 1X2, Ö/U och handikapp (huvudlinan) samlas och
  VISAS i Oddset-vyn (`365`), med bokens egen ändringstid per tecken (`book_changed_at`).
  Den ligger i `ANCHOR_SOURCES` via `oddset_value.REFERENCE_BOOKS` — aldrig en bok att
  slå, aldrig ett ankare, inte i signalversionen. `/archive-odds/` (prishistoriken) används
  ALDRIG: priser bakfylls inte.
- **Betfair Exchange (`betfair_ex`) och BetInAsia (`betinasia`) är REFERENSBÖCKER via
  SAMMA Betexplorer-svar sedan 2026-11-06** (beslut driften-2026-11-06-betexplorer-per-bok,
  val 0): 1X2, Ö/U EXAKT 2,5 och handikapp (huvudlinan), inga egna anrop — ett anrop per
  match och marknad bär alla böcker, högst ett per timme. Betfair själv är fortfarande
  stängd; här läses Betexplorers publika sammanställning. I `REFERENCE_BOOKS`, aldrig bok
  att slå, aldrig ankare. `cli.py betexplorer-matning` MÄTER dem mot Smarkets (1X2, Ö/U)
  och SBOBET (handikapp, samma lina) as-of observationen — beskrivande, beslutar inget;
  att göra någon av dem till ankare är ett eget beslut och en ny signalversion.
- **Altenar (Ninja Casino/Betinia) är BORTTAGEN som källa helt sedan 2026-11-02** (beslut
  2026-11-02-altenar-pausa, val 1): värden svarade 403 på varje anrop från 2026-10-21, och
  att runda leverantörens skydd är stängt. Ingen insamling, inget källprov, ingen live-
  reserv. Historiska `ninjacasino`-/`ninja`-rader ligger kvar och visas som historik.
- Spelade poolkupongers liverättning: 1X2-kedjan Kambi → Pinnacle (Age ≤ 90 s).
  Saknar båda komplett 1X2 används den märkta ställnings-/tidsmodellen — enbart som
  kupongchans, aldrig som system, värde eller facit. `chance_live_source_counts` visar valet.
- PH5-/maxtestkuponger liverättas via rent läsande `GET /api/pool/systems/live`;
  `events_order` är alltid kanon för kolumnmatchningen. Livebilden skriver aldrig facit.
- **V2.2** är en isolerad sharp-identitetskontroll under fryst manifest (aktuellt nummer i
  plan.md). `feature_version` hashar manifestets EGET experimentnamn — läs ut värdet EFTER
  att den nya manifestfilen finns. En ny kalibrering, en aliasändring i en FIT_POOLS-liga
  (inkl. matarligorna Championship/Serie B/Segunda/2. Bundesliga) eller ändrad
  `MODEL_DATA_VERSION` är en ändrad datagenererande process ⇒ nytt manifest. Äldre manifest
  blandas aldrig in. Det är inte en tränad modell och får inte påverka tips, notiser eller
  CLV. Före träningsgaten måste `p_v22 == p_sharp` exakt.
  **Kohorten v10 (`v22-fed39cbd`) är AVSLUTAD per 2026-11-05 09:30Z** (beslut
  2026-11-06-v22-manifest-pinnacle, val 0: Pinnacle spärrar Sverige, manifestet är fryst
  mot Pinnacles sharp). `oddset_v22.ENDED_COHORTS` (nyckel = shadow_version, manifestfilen
  rörs aldrig): ingen capture, hälsan `ended` utan larm, gater `avslutad`. Missat är missat;
  raderna ändras inte. Ny kohort mot anchor-v1 bara efter ett eget förregistrerat beslut.
- **Bakfyllning är tillåten för RESULTATSTATISTIK** (ett avgjort resultat och dess xG är
  settlade fakta) **men aldrig för priser, live-signaler eller presence**, där
  observationstiden är en del av mätningen.
- Modelligorna poolas MEDVETET INTE med sina matarligor (uppmätt sämre — matarligorna saknar
  xG). T är kalibrerat per liga; sharp-versionen rörs inte av en modellkalibrering.
- `_xg_is_measured()` förkastar xG-par där båda är exakt 0,00 eller där ett lag som GJORDE
  MÅL har 0,00 (Sofascore rapporterar saknad mätning som noll). Ett mållöst lag med 0,00
  lämnas orört: **radera på omöjlighet, aldrig på osannolikhet.**
- `_fd_result_rows(..., div=)` kontrollerar filens EGEN divisionskod.
- `oddset_model.elo_for()` slår upp ClubElo på EXAKT nyckel eller VERIFIERAT alias
  (`ELO_TEAM_ALIAS`, avvisningar i `ELO_REJECTED_LINKS`) — **aldrig fuzzy**. Ett lag utan
  verifierad länk får INGEN Elo: ingen modell är bättre än fel modell.
- Synlig ≠ actionable: cuper och träningsmatcher visas och bär sharp-signaler utan modell.
  `_next_round_for_empty_leagues` visar nästa omgång under säsongsuppehåll.
- `pool-strength-blend-v1`: Pinnacle orörd baslinje, 90/10 enda kandidat, 80/20 diagnostik.
  Modellversion, timing, identitet, blend eller gate ändras aldrig inne i samma
  manifest/shadowversion. **Manifest v2** (`ps-8cbcf320`, fryst 2026-09-24T14:13:13Z,
  Samans beslut 3A) är v1 med ny modellversion `m-6ef4fb7a`; v1 stoppade TYST 2026-08-21
  när Ligue 1 bytte modellversionen. Ett stopp syns nu som `stoppad` i rapport, gater och
  poolhälsan — varje ny modelliga eller omkalibrering stoppar spåret igen.
  `/api/pool/strength-shadow` tar `family=1` (en familjenyckel är
  ett giltigt PRODUKTnamn men filtrerar exakt).
  **Manifest v2 är AVSLUTAT per 2026-11-05 09:30Z** (samma beslut som V2.2 ovan; baslinjen
  är Pinnacle): `pool_strength_shadow.ENDED_COHORTS` stoppar `capture_due`, status
  `avslutad` (ingen `strength_shadow_stopped`-varning), Poolstyrka ligger i testarkivet.
- Powerranken (`powerrank-v2`) mäter poäng, mål och xPts på EXAKT samma matchmängd — de med
  xG; lag utan xG-matcher visas inte. `MIN_MATCHES` prövas mot hela historiken.

**Relationen till syskonprojekten:**
- `/Users/saman/svs` (SvS kompisen, portar 8000/5173) — ursprunget, **FRYST ARKIV sedan
  2026-07-20** (paritet nådd: launchd urlastat, servrar stoppade, DB kvar som arkiv;
  återaktivering via plist i svs/backend/scripts/). RÖR ALDRIG svs härifrån.
- `/Users/saman/vm` (Boll boll kollen, portar 8001/5174) — VM-bevakning, mönsterkälla för
  Oddset-delen (Pinnacle AH/ÖU/hörnor, Kambi-klient, värdescreen, steam, Dixon-Coles, CLV).
  Läs vm-koden som referens vid portning men RÖR den inte.
- Portar här: **backend 8002, byggd frontend 5175, dev 5181** — krockar aldrig med svs/vm.

## Arkitektur

```
backend/  Python 3.13 + FastAPI + httpx (venv i backend/.venv — INTE uv)
  app/svenskaspel.py  SvS pools-API-klient (PRODUCTS, GAME_GROUPS, Draw, family_of)
  app/pinnacle.py     Pinnacle Arcadia (gratis guest-API), + derive.py (1X2 ur spread/total);
                      `match_index` matchar rent mot indexet och fyller `diag` vid avslag
  app/odds_provider.py NAMNREGELN för poolmatcharen, **pool-name-v5 sedan 2026-09-24**
                      (Samans beslut 1A): med känd SvS-avspark prövas bara Pinnacle-
                      kandidater inom 15 min (`POOL_ANCHOR_S`) — ett lag spelar en match i
                      taget, så U21-/landskamper dagen före kan varken störa eller länkas.
                      Nivåer: A exakt/alias båda sidor, B exakt + generiskt delnamn
                      (klubbformsord, belagda undantag i `_POOL_REJECTED_PARTS`), C delnamn
                      båda, F stavning 0,60/0,72; bästa nivån vinner, flera på den ⇒
                      `ambiguous`. ISO-landsnamn BARA för landslag (SvS-namnet är landets
                      svenska namn), landsnamn bara exakt; klubbar med isoCode får aldrig
                      landsnamn (Vestmannaeyja–Valur blev Iceland–Switzerland). SC bevaras
                      (Barcelona ≠ Barcelona SC). Utan SvS-avspark gäller v4-vägen. Globala
                      modellalias orörda. `docs/overlamningar/overlamning-2026-09-24-poolnamn-v5.md`.
                      **v6 sedan 2026-09-24T19:51:01Z:** Pinnacles LIGANAMN ger truppmarkörer (U15–U23,
                      dam, reserv, ungdom) på kandidatens lagnamn i poolmatcharen, så en
                      omärkt U21-/damrad varken blir seniorlag eller gör det tvetydigt.
                      Bomben och vägen utan SvS-avspark får inga ligamarkörer.
                      **v7 sedan 2026-09-29T23:47:34Z:** ligans dammarkör är VETO för landslag
                      (SvS skriver alltid "Dam") men bara SKILJEREGEL för omärkta klubbnamn:
                      en damrad länkas när ingen herrrad kvalificerar inom ankaret, annars
                      vinner herrraden som i v6. SvS egna damformer (Dam, WFC, LFC, Ladies)
                      är truppmarkörer som gäller båda lagen. U-ålder/reserv/ungdom är veto
                      överallt. `docs/overlamningar/overlamning-2026-09-30-poolnamn-v7.md`.
                      **v8 sedan 2026-10-13T20:11:47Z (första poolticken; beslut 2026-10-13, val 0):** nivå D =
                      ena sidan exakt/alias + andra ett icke-generiskt delnamn (PSV/PSV
                      Eindhoven, Inter/Internazionale) inom ankaret; rankas EFTER F, kräver
                      att det exakta laget finns i EN behörig rad och samma trupp på
                      Pinnacles båda sidor. Dammarkören är skiljeregel även för landslag
                      (SvS skrev "USA – Spanien" utan Dam för damlandskampen); U-ålder är
                      fortfarande veto. Kontextaliasen styr sina par ensamma.
                      **v9 sedan driftsättningen 2026-10-15 (beslut koordinatorn-2026-10-15-
                      pinnacle-alias, val 0):** svenska klubbformerna IF, BoIS, FK och BK tas
                      bort vid jämförelsen, och ordet FRAMFÖR formen tappar sitt genitiv-s
                      (Sandviken = Sandvikens IF, Varberg = Varbergs BoIS). Bara de fyra
                      formerna; ett s utan klubbform rörs aldrig (Degerfors, Rangers).
                      **v10 (beslut drift-2026-10-18-pool-perez-zeledon-alias, val 0):**
                      poolaliasen Perez Zeledon → Municipal Perez Zeledon och CS Herediano
                      → Herediano (Topptipset 4394). Inga regeländringar.
                      **v11 (beslut 2026-11-04-europa-2622-slavia, val 0):** poolaliasen
                      Slavia Prag/Prague → Slavia Praha och Sparta Prag/Prague → Sparta
                      Praha (Europatipset 2622). Inga regeländringar.
                      **v12 (beslut drift-2026-11-04-topptipset-4429-alajuelense-alias,
                      val 0):** poolaliaset LD Alajuelense → Alajuelense (Topptipset
                      4429). Inga regeländringar.
                      **v13 (beslut driften-2026-11-07-topptipset-4433-sarmiento-alias,
                      val 0):** kontextaliaset Sarmiento → Sarmiento de Junin bara mot
                      Tigre (Topptipset 4433); `_POOL_CONTEXT_OPPONENTS` bär Pinnacles
                      form av motparten (CA Tigre) för just det paret.
                      **v14 (beslut driften-2026-11-07-topptipset-4436-instituto-newells-
                      alias, val 0):** apostroferna ´ och ’ tas bort före jämförelsen
                      (Newell´s = Newells), och kontextaliaset Instituto de Cordoba →
                      Instituto bara mot Newells Old Boys (Topptipset 4436).
  app/sharp_service.py Pinnacle för poolen: `VarvIndex` = ETT index per basvarv delat av
                      alla produkter och omgångar; avslag bokförs i `pool_match_diagnostic`
  app/pool_capture_refresh.py m20-reserv för PIT: exakt Pinnacle-id, färsk 1X2 + total
                      före as-of, Age verifierad; max 13 försök/12 s startbudget per varv,
                      2 s timeout/nätfas och 240 s cooldown/id. Ingen tips-/shadowinput.
                      Avslag bär namngiven orsak (`REJECT_REASONS`) och en loggrad per
                      försök i pool-snapshot.log; budgeten stoppar bara NYA anrop.
  app/atg.py          ATG:s Big 9 (BIG9) och Nya Big 9 (SP96): publika offering-listan,
                      append-only `atg_offering_capture` (en rad per hämtning) +
                      `atg_round_observation` (SELL_OPEN varje hämtning = presence),
                      egen kadens först i pool-tick (6 h; T−7 h var 30:e min; varje tick
                      i horisontfönstren), tabeller BARA via scripts/migrera_atg.py.
                      `MEASURED` = bara sp96: SP96 ("Premiär!") ÄR Big 9 sedan
                      2026-10-24 (beslut 2026-10-24-sp96-ar-big9, val 0); gamla BIG9
                      samlas in om den dyker upp igen men mäts inte
  app/big9_builder.py Big 9-byggaren (sex celler 1X2×Ö/U; BIG9 med Wild Card och 7–9
                      rätt, SP96 utan Wild Card och 6–9 rätt; minsta utdelning ur
                      posten) — standarden på facitsidan. **ATG tar bara FULLA system**
                      ("Spela enskilda utfall", beslut 2026-11-04-big9-fullt-system):
                      `build_full_system` väljer en cellmängd per match, raderna är hela
                      korsprodukten ≤ budget/0,50 kr. `build_rows` (enskilda värderader)
                      står kvar för BIG9/historiken men är inget spelbart ATG-system
  app/big9_view.py    Big 9 i APPEN (Poolspel → Big 9, beslut 2026-11-04-big9-i-byggaren):
                      `/api/big9/rounds|round|system`, rena läsningar av ATG-tabellerna.
                      Bygger via `spelai.big9.build_payload(horizon=None)` +
                      `round_from_payload` + `big9_builder.build_full_system` — samma väg
                      som standarden, aldrig en parallell byggare. Strategi medel (0,5) /
                      säker (0,2) / hög EV (1,0, "färre rätt, sällsynta stora vinster",
                      aldrig standard, mäts inte på facitsidan; beslut 2026-11-04-big9-
                      hog-ev-i-appen-omforsok), budget 16–1 024 kr, bara öppna omgångar (409 annars),
                      inget BIG9 med Wild Card. Svaret bär `cells` (mängd per match);
                      appen visar KUPONGEN att markera under "Spela enskilda utfall" på
                      atg.se/sport/big9 (ATG tar ingen radfil)
  app/sbobet.py       SBOBET (2026-11-06): referenskälla för 1X2 och asiatiskt handikapp ur
                      de PUBLIKA datumsidorna `/euro/football/<datum>` (od-blocket i sidans
                      HTML; robots.txt: Crawl-delay 5, `/en/data/` och `/en/rdata/` förbjudna
                      och används ALDRIG). Bara djupvarvet, sex dagar framåt, egen
                      observationstid per sida, frånvaro bara inom publicerade dagar.
                      Avspark i GMT+8; handikappets lina är vad hemmalaget GER (lagras som
                      Pinnacle: hemmalagets handikapp). `LEAGUE_IDS` = belagda liga-id:n,
                      aldrig gissade. 1X2-marginal ~15 % (inte skarp), handikapp ~4,7 %
  app/betexplorer.py  bet365 som REFERENSBOK (2026-11-06, beslut 2026-11-06-betexplorer-
                      bet365): ligans publika fixtursida ger Betexplorers event-id,
                      `/match-odds/<id>/0/<1x2|ou|ah>/odds/` (sidans egen JSON, robots
                      tillåter) priserna för ALLA böcker i `BOOKS` ur samma svar:
                      bet365, Betfair Exchange och BetInAsia (beslut driften-2026-11-06-
                      betexplorer-per-bok; Ö/U för de två senare exakt 2,5, `OU_FIXED_LINE`;
                      `data-bookie="betfair exchange"`, aldrig sportboken "betfair").
                      Bara djupvarvet och SIST i det (efter
                      ledgern), ≤ 240 s och 3 s mellan anropen, matcher inom 7 dygn,
                      takt 60 min/≤ 3 h, 115 min/≤ 24 h, 715 min annars (högst ett
                      anrop per match och marknad och timme; takten är gemensam för
                      böckerna). Tider på sidan
                      är svensk tid. `LEAGUE_PATHS` = belagda ligasidor (15), aldrig
                      gissade. Presence-ledger `oddset_betexplorer_capture` (en rad per
                      anrop, marknad och bok, även när boken saknas).
                      `app/betexplorer_matning.py` (`cli.py betexplorer-matning`):
                      Betfair Ex/BetInAsia mot Smarkets/SBOBET, as-of, ≤ 45 min färskhet
  app/betsson.py      Publik Betsson-bootstrap (ej inkopplad; events-table CloudFront-
                      blockerad utanför browser; KRÄVER brotli, se transportregeln)
  app/analysis.py     fair_prob (power-metod), värde, taggar, speltyp, mover-flagga
  app/builder.py      radbyggare: matematiskt/reducerat/garanti/SvS R-system/EV-topp; KAPPA
  app/bomben.py       Poisson-målmodell för Bomben (amber, utanför CLV)
  app/storage.py      SQLite (data/stryktips.db): snapshots, sharp_snapshots, dedup, movement,
                      pool_match_diagnostic (matcharens närmaste avvisade kandidat, ren diagnostik)
  app/oddset.py       Oddset-insamling (LEAGUES, BOOKS, collect, matches_payload)
  app/landslag.py     landslagens identitet: FIFA-landskod ur svenska och engelska namn.
                      Ligor med `landslag: True` kopplas bara på kod (`_resolve_landslag`)
  app/oddset_value.py sharp-värdemotor, ANCHOR_SOURCES, drift_adjust, clv_report
  app/oddset_ledger.py WP5-forskningsfacit: prediktioner frysta vid T−24h/T−3h/T−20m
  app/oddset_model.py xG-viktad Poisson + DC, cached_fit, elo_for, powerrank
  app/oddset_v22.py   isolerad V2.2 feature-/shadowcapture (ej live-tips)
  app/oddset_health.py tystnadsdetektion: Oddset-varv, pool-basvarv, kärnkällor, liveradar
  app/gater.py        alla förregistrerade grindar på ett ställe (cli.py gater)
  app/pool_tests.py   testkatalogen för UI:t (/api/pool/tests): gater-raderna per experiment
  app/pool_settlement.py PH1: immutable poolfacit (append-once, payload-hash; retry_after
                      per rad; läs-API /api/pool/history)
  app/pool_dataset.py PH2: PIT-features per omgång/horisont (pit-v4, enbart observed_pit —
                      no backfill) + presence-ledger och proveniensmärkt pool_draw_snapshot
  app/pool_played.py  SPELADE kuponger (🎟 eller bekräftad import av Egna rader-fil): bokför
                      att SAMAN själv lämnat in kupongen, lägger inga spel. FACIT =
                      settlementlagrets officiella outcome mot PUBLICERAD utdelning.
                      LIVESTATUS ur SvS draw-payload — aldrig facit. match_finished()/
                      regulation_over() är de ENDA definitionerna av "färdigspelad"
  app/pool_system_ledger.py PH3: benchmarksystem frysta T−3h/T−20m, settlade kontrafaktiskt;
                      benchmarks_for(product) är ENDA källan till vad som mäts;
                      research_families_for() (PH5/mathmax/reducedmax) är avslutade
  app/pool_v5.py      POOLMODELL x5: sannolikhet, slutstreck, radval och löfte (docs/poolmodell-x5.md)
  app/pool_rad.py     spelrådet per omgång (GET /api/pool/rad)
  app/pool_mandag.py  MÅNDAGSRUNDAN: löfte mot utfall, omspel med andra reglage, regelstyrda fynd
  app/mandag_analys.py Claude-sessionen efter rapporten: bara läsverktyg (`cli.py mandag-sql`,
                      `cli.py mandag-omspel`), 0–3 förslag, ändrar aldrig något
  app/pool_health.py  poolens änd-till-änd-larm (hämtningar, frysningar, settlement); åldern mäts
                      från senaste läsning (`pool_market_capture`), aldrig senaste ändring
  app/pool_strength_shadow.py pool-strength-blend-v1 (Historik → Poolmodell)
  app/pool_optimizer.py pooloptimerarens radvalskärna (poolopt-topptips256-v1);
                      scripts/optimera_topptips256.py är skalet, PH3:s
                      `poolopt`-armarna (pensionerade 2026-10-18) byggdes av SAMMA rows_for()
  app/pool_portfolio.py experimentell kupongtäckning: offline-screening och explicit
                      manuellt testval (högst 512 kr), ALDRIG standard/automatisk frysning;
                      scripts/prova_pool_portfolio.py använder samma väljare
  app/pool_reference.py pool-reference-v1 (2026-11-06, Samans val "bara visning"):
                      Smarkets/SBOBET 1X2 i Pinnacles ställe i poolanalysen (`Sm`/`SBO`),
                      kopplat EXAKT på Kambi-id, färskt ≤ 45 min och satt före as-of.
                      Räknas i underlagsvarningen (nivå `info` när varje match utan
                      Pinnacle har referens), ALDRIG i sannolikhet, bygge, PH3, PIT,
                      X-skydd, rörelser eller CLV. Smarkets Ö/U-huvudlina
                      (`read_ou_for_draw`; börsens halva linor, båda kontrakten
                      med spread ≤ 4 pp, `smarkets.OU_MAX_SPREAD_BP`) visas under
                      matchen bredvid X-skyddets lina (P/SvS) — också bara visning
  app/pool_reserve.py separat SvS/Kambi-Ö/U-journal; aldrig sharp, PIT eller CLV;
                      aktiveras med scripts/migrera_pool_reserve.py efter onlinebackup;
                      `pool-reserve-ou-v2` sedan 2026-09-24T19:51:01Z: gemensam kö per basvarv (`register`
                      i produktloopen, `run_queue` efter): aldrig kontrollerad → äldst →
                      närmast spelstopp, 15 min cooldown, inget efter spelstopp.
                      **v3 (2026-11-06, pool-draw-risk-v2):** 12 anrop per basvarv, och
                      när en frysning väntar (`freeze_pending`/spelai `capture_pending`)
                      hämtar `refresh_for_build` omgångens linor FÖRE frysningens klocka
                      (5 min återanvändning, ≤ 40 anrop/12 s per varv). `build_totals`
                      (as-of, ≤ 90 min) är ENDA läsningen bygget får använda
  app/vakt.py         DRIFTVAKTEN vakt-v6 (2026-10-01; `cli.py vakt`, launchd
                      `com.saman.spelkompisen.vakt` var 30:e min): källprov, jobb, append-only-
                      insamling, backendloggar, driftkopia mot GitHub, nattlig testsvit i
                      temporär worktree, disk, testkatalog och Oddsets delade identiteter
                      (samma match i en Pinnacle- och en SvS-rad). vakt-v4 (2026-10-13): poolmatch
                      utan Pinnacle 6 h före stopp trots kandidat, agentroll som fallerat två
                      gånger i rad, livespel orättat 3 h efter slut. vakt-v5 (2026-10-14): Sofascore ur
                      källprovet; ett tyst veckoprov (egen logg) säger bara till när den svarar
                      igen. vakt-v6 (2026-12-22): oddskälla som nekar minst hälften av
                      hämtningarna för en liga på 6 h. Ingen AI, inga källanrop, DB
                      `mode=ro` (`Storage(read_only=True)`). Läget i `backend/data/vakt/vakt.json`;
                      `/api/health` visar fel/varningar som `product: "server"` ("Drift att se
                      över" på Idag), info-fynd under `vakt.notes`. Trösklar: `docs/vakt.md`.
                      Kända fel (`KANDA_FEL`: utrett, beslut, sista dag) larmar inte utan
                      listas under `vakt.kanda` och startar ingen larmkörning hos agenten
  app/spelai/         FACITSIDAN för spel-ai-kompisen (i drift 2026-10-01T19:34:31Z,
                      docs/spel-ai-kompisen-design.md + docs/spelai-facit.md): fryser,
                      validerar och rättar agentens poolförslag mot standarden. Tabellerna
                      `spelai_*` skapas BARA av scripts/migrera_spelai.py och är append-only
                      via triggrar. pool-tick sparar indatapaket (`spelai_input`) i 6h-
                      [T−6h, T−5h30] och 30m-fönstret [T−35, T−30]; `cli.py spelai-tick`
                      (launchd com.saman.spelai.schema, varje minut) fryser standard + agent.
                      Standarden ÄR PH3 (`build_config_rows`: dr1-b256/b512-medel,
                      ph5-v4 5000, reducedmax-v2 20000, mathmax-v2 39366), rättning via
                      `counterfactual_settle` — skriv aldrig en parallell byggare.
                      Sist i varje tick lämnar `chattbud.py` beslut, poolförslag och
                      rollkörningar i agentens chatt i Claude-appen (Haiku-bud, låst av
                      PreToolUse-kroken `budkrok.py` till chattsessionen; facit §15).
                      Vilka poolförslag som aviseras (ntfy och chatt) avgör ENBART
                      `notis.aviseras`: ingen 6 h-notis, Topptipset bara med spelstopp
                      12:00–22:00 svensk tid, missade/ogiltiga alltid (2026-10-16).
                      `SPELAI_NOTIS_LANK` är Spelkompisens BASADRESS (Tailscale-IP:n,
                      5175); `notis.lank_for` länkar beslut till `#/beslut/<id>` och
                      övrigt till agentens app på 5176 (2026-10-16, facit § 9)
                      `livekassa.py` (fas E) lägger agentens FIKTIVA livespel mot Svenska
                      Spels liveodds och rättar dem (`agent.live` i sandbox; regler i
                      koden, aldrig hos agenten; facit §16). Inga riktiga spel, aldrig.
                      En gång i timmen hämtas Flashscore-resultat för ALLA matcher med
                      livepriser (`hamta_resultat_alla`, bara `oddset_results`)
                      `big9.py` (2026-10-24): Big 9 från ATG som produkt, nivå 256 kr
                      (512 rader à 0,50 kr, nio tokens `1O`…`2U`, `W` bara i gamla
                      BIG9), mäter SP96, återbetalningsandel ur potterna, rättad mot
                      ATG:s publicerade potter; räknas separat (`per_niva_atg`). Från
                      `nivaer.FULLT_SYSTEM_FRAN` (SP96 554) är standarden
                      `big9-fullsystem-v1-sp96-b256-medel` och agentens rader godtas BARA
                      som fullt system (hela korsprodukten); äldre omgångar behåller
                      `big9-varderader-v1-sp96-b256-medel`. Från SP96 554 mäts även
                      512 kr (≤ 1 024 rader, `-b512-medel`; `nivaer.ATG_NIVAER_FRAN`,
                      `nivaer_for(produkt, omgång)`). facit § 19
  app/live_radar.py   shadow-radar för pågående matcher: Flashscore ankare, FotMob sekundär,
                      Sofascore URKOPPLAD ur radarn (kvar för resultat/frånvaro)
  app/live_signal_ledger.py append-only-journal över första Följer/Stark per match,
                      låst livepris, normaltidsfacit, Över-ROI. Aldrig tipsinput
  app/live_settlement.py radarmomentens facit per signalversion
  app/flashscore.py   liveprovider (pipe-feed + per-match df_sur); brotli KRÄVS
  app/flashscore_data.py Flashscore modelldata parallellt med Sofascore
  app/fotmob.py       liveprovider: live-xG/xGOT/skott, egen presence/source-health
  app/main.py         API-endpoints + PRIZE_PLANS (officiella vinstplaner)
  cli.py              snapshot|pool-tick|live-tick|kallhalsa|gater|lanklucka|v22audit …
frontend/ React + Vite, mörkt tema.
  src/AppV3.jsx + AppV3.css  APPEN (enda gränssnittet sedan 2026-07-26): skalet,
                      Idag (DashboardV3) och Poolspel (PoolV3); övriga vyer monteras från
  src/historik/       HistorikHub (underflikarna Mina kuponger · Tester · Facit & prognos,
                      2026-09-13), MinaKuponger + PlayedCoupon (livekort/detalj/import) +
                      usePlayedCoupons (trestegsladdning), Tester (katalogen ur
                      /api/pool/tests) + SystemfacitCard + PoolmodellCard, ForwardTestV3
                      (5 000-test/maxtester/poolopt, omgångsvy), HistorikV3 (Facit &
                      prognos), SystemDetail (+ SystemGroupsTable, liverättning)
  src/labb/LabbV3.jsx  Labb = 100 % odds
  src/big9/Big9View.jsx  Poolspel → Big 9 (ATG) + lib/big9.js; fliken ligger i `POOL_TABS`,
                      INTE i `POOL_GAMES` (Idag/produktetiketterna läser den mot SvS)
                      Egen kupong (beslut 2026-11-04-big9-lagg-till-i-kupong-omforsok):
                      rutor per match med streck/modell/kvot (grön > 1, röd < 1),
                      `couponStats` = rader, kostnad, P(9 rätt) och folkets andel ur
                      rundans `cells` — null när underlag saknas, aldrig en gissning
  src/App.jsx + App.css  KOMPONENTBIBLIOTEKET (AnalysisTable, SystemView, CouponPanel,
                      PlayRec m.fl.) — re-exporterar även allt nedan
  src/lib/            ren logik utan React, testad med node --test: format.js,
                      poolEv.js (KAPPA/evalRows/couponStats/systemStats), api.js
                      (get/getDetail/readState), labels.js (produkt-/familjetabeller,
                      LABB_*/HISTORIK_RESEARCH), routes.js (hash-rutter/direktlänkar),
                      coupons.js (kupongstatus/filter/summering), tests.js (testkatalogens
                      status/nyheter), playRec.js, poolSelection.js, sourceHealth.js
  src/components/     ui.jsx (Loading/Empty/ErrorState, ErrBoundary, useStoredBool),
                      SortableTable.jsx, charts.jsx, badges.jsx (MiniSpark/BuildBadge/LabbPill)
  src/oddset/OddsetView.jsx  hela Oddset-vyn (Matcher/Live/Värdespel/Rörelser/Lagstyrka)
start.sh / stop.sh    lokal utveckling (8002 + 5175); biter INTE på serverns KeepAlive
tools/kontroll.sh     hela kontrollen före push; tools/githooks/pre-push kör den
tools/tjanster.sh     drift på MacBook-servern: start/stopp/omstart av alla LaunchAgents
docs/plan.md          STATUS + färdplan — projektets sanning
docs/status-historik.md daterade statusblock (historik, aldrig nuvarande kontrakt)
docs/overlamningar/   alla överlämningar (overlamning-<datum>-<ämne>.md)
docs/backlog.md       AKTIV BACKLOG — ändra prioritet bara med Samans godkännande
docs/forbattringar.md ARKIV: svs-ärvda lärdomar + bokkälls-kartläggning
docs/claude-md-bakgrund-2026-09-02.md  evidensen bakom reglerna i den här filen
```

### Regler per modul (evidens: bakgrundsdokumentet, samma rubriker)

**pool_played.py — resultat och status**
- **POOLREGELN (Saman 2026-08-11): poolspel fastställs på ordinarie 90 minuter, så en
  match i förlängning RÄKNAS SOM KLAR** — `final` = `regulation_over()` (slut ELLER
  förlängning). Osäkerhet om VILKET resultatet är får inte avgöra om matchen är AVGJORD;
  den bärs av `sign_provisional`, och `_decided()` kräver `final` OCH icke-struken OCH
  icke-provisorisk. Ett obelagt tecken redovisas som SPANN (`alive_min/max_per_level`),
  aldrig som en gissning presenterad som faktum.
- Ordinarie tid läses `Fulltime` → `Current` minus `Overtime` → Flashscores `df_sur`
  (`attach_regulation_time`) → `Current` (märkt). Flashscorevärdet får ALDRIG ligga över
  SvS ställning; källfel ändrar aldrig ett tecken.
- **STATUSKODER GISSAS ALDRIG.** Bara observerade koder får ligga i statusmängder
  (`statusId 23` = "Uppskjuten", inte förlängning); klartexten SvS skickar bredvid är
  skyddsnätet (`EXTRA_TIME_STATUS_WORDS`). `match_postponed()` är en egen fråga och
  settlementets omprövning hoppar över den. `FINISHED_STATUS_IDS` bär 32 och 33.
- **FULLTIME-NÄTET FÅR INTE KÖRA ÖVER KLOCKAN.** Nätet finns för OKÄNDA statuskoder, inte
  som bevis: `match_finished`/`regulation_over` tar `now` och nätet gatas av
  `REGULATION_WALL_CLOCK_MIN` = 105 min. Vetot är FYSIK och gäller BARA nätet — en
  uttalad slutstatus vinner alltid. Stoppa när det är omöjligt, aldrig när det bara är
  osannolikt (marginalen är inte settlementets 130).
- **INSTÄLLD OMGÅNG:** `settle_draw` skriver `draw_state='Cancelled'`; ledgern skiljer
  `cancelled` från `unresolvable`. **Att märka räcker inte — konsumenterna måste
  exkludera** (`/api/pool/history` räknar på icke-inställda; `archive_total` separat).
- Live-1X2-källor: Kambi först, Pinnacle sist (Age ≤ 90 s); Ninja/Altenar borttagen
  2026-11-02. Samma-sida krävs; ensidigt namnbevis kräver avspark på båda sidor, ≤ 30 min
  och EN kandidat.

**pool_system_ledger.py — PH3**
- `benchmarks_for(product)` är ENDA källan till vad som mäts. Topptipset-familjen har tak
  512 (3^8 = 6 561 rader; 1 024 vore mattbombning). En `config_key` ändras aldrig i
  efterhand — nya nycklar räcker, ingen migrering. Championen MÅSTE spegla appens
  budgetreglage. Promotion kräver BH-FDR över hela utmanarfamiljen OCH ≥ 40 parade omgångar.
- **GENERATION x5 (Samans beslut 2026-12-22):** testsystemen är bara `X5_CONFIGS_8/13` och
  `x4-b256-medel` som referens på Topptipset. Allt äldre (x4, payout, ph5, reducedmax,
  mathmax inklusive den väntande v4) är pensionerat i `RETIRED_2026_12_22`; raderna ligger
  kvar orörda. Lägg aldrig till ett testsystem utan en fråga som måndagsrundan kan besvara
  på några tiotal omgångar ("höll löftet?"), aldrig "vilket tjänade mest". Varje x5-frysning
  skriver sitt löfte i `pool_system_forecast`. Dolda nycklar finns inte längre: det som inte
  är värt att visa fryses inte. `docs/poolmodell-x5.md`.
- **FÄRSKHETSREGELN I PH3 (datumnot, Samans beslut 2026-09-24):** från 2026-09-24T14:11:09Z
  (första pooltick 14:12Z) fryses alla nycklar med bara färsk Pinnacle; inaktuella priser
  listas i frysningens `build_note`. Nycklarna är OFÖRÄNDRADE (båda sidor i varje par får
  samma rättade underlag) — redovisa regimen vid skörd. Matcharen v5 (14:30:53Z) ger fler
  länkade matcher från samma datum.
  **Andra datumnoten samma dag, 2026-09-24T19:51:01Z:** omsättningsprognosen tp2 (värderingsomsättningen)
  och rörelsen per match (SvS-serien för matcher utan färsk Pinnacle-serie) ändrar
  radvalet för `dr1-*` och poolopt-v1. Nycklarna är oförändrade.
  **Datumnot 2026-11-06 (pool-draw-risk-v2):** från första poolticken efter
  driftsättningen styr Kambis Ö/U-lina X-skyddet där Pinnacle-totalen saknas (Pinnacle
  spärrar Sverige sedan 2026-11-05). Ändrar radvalet för alla X-skyddade nycklar;
  nycklarna är oförändrade, frysningens `build_note` visar regimen — redovisa den vid skörd.
- **SANNOLIKHETSBAS (2026-09-02):** `build_ev_system(prob_base=)` — `"svs"` (SvS-odds
  först, Pinnacle reserv) är byte-identisk standard i appen; `"sharp"` mäts ENBART som
  utmanaren `dr1-b256-medel-sharp` (8-matchsspelen, pensionerad 2026-10-18). En ändrad bas är en ny nyckel,
  aldrig en ändring av championen. Pinnacle är sharp-eligible vid h3 i bara ~20 % av
  Topptipsomgångarna (m20 ~64 %) — h3 är en tunn horisont för allt Pinnacle-baserat där.
- **AVLÄSNINGAR (Samans beslut 2026-09-24):** `poolopt` lästes av vid 40 parade omgångar
  (2026-09-24: ingen cell passerad, `docs/poolopt-v1-avlasning-2026-09-24.md`) och
  pensionerades 2026-10-18 före den sista avläsningen vid 120 — grinden står `avslutad`
  (`RESEARCH_GATES["poolopt"]["closed"]`), ingen sista avläsning görs.
  `dr1-b256-medel-sharp` är pensionerad sedan 2026-10-18; om dess historik läses gäller
  att den primära jämförelsen utesluter omgångar frysta med inaktuellt Pinnacle-underlag
  före färskhetsregeln (regeln låst i `docs/ph3-sannolikhetsbas-v1-2026-09-02.md`;
  8 av 49 vid 180 min och 6 av 49 vid 20 min utesluts).
- **SPELFAMILJ, INTE PRODUKTSLUG:** `champion_report()` grupperar på `family_of()`;
  `_paired_draw_roi` parar på `(produkt, omgång)`. Produktslug, settlementidentitet och
  `config_key` är OFÖRÄNDRADE — familjen styr vad som mäts ihop, aldrig vad något heter.

**live_radar.py / flashscore.py / fotmob.py — liveidentitet**
- Källan väljs på strukturell fälttäckning (aldrig på signalvärdet), därefter fast
  prioritet Flashscore → FotMob. En olänkad färsk providerserie får eget kort; gör aldrig
  livevisningen beroende av att en källa först kan länkas till en annan providers rad.
- **NAMNLÄNKNING I TRE STEG** (`_linked_series`), varje steg kräver EXAKT en kandidat:
  (1) strikt `_same_team` på båda lagen; (2) `_same_team_in_context`; (3)
  `_one_side_candidates` — ETT lag räcker när liga och exakt avspark delas. Steg 2–3 är
  säkra ENBART tack vare anropsstället. Truppmarkörer (U23/B/women) spärrar i ALLA steg.
  `cli.py lanklucka` MÅSTE köra samma regler som länken.
- Träningsmatchspärren (`known_friendly`) styr RÄCKVIDD, inte pris: avspark känd på båda
  sidor, ≤ 15 min ensidigt, två kandidater ⇒ avslag.
- **KLOCKAN SAKNAS ALDRIG:** `STAGE_FROZEN` bär etikett OCH spelad minut för frysta
  stadier; `STAGE_LABEL` visas i klockans ställe, `STAGE_NAME` bara som reserv. Minuten
  HÄRLEDS ur stadiets starttid — okänt stadium ⇒ None.
- Koherensvakten är RIKTAD: ställning äldre än stats = farlig (20 s), stats äldre än
  ställning = konservativ (180 s). Stadiebyte censurerar minuten hellre än låter den
  ticka fel. Lyckad tom lista avslutar presence; transport-/parsefel aldrig.
- Possession läses med `_share`, aldrig `_f`. xG saknas genuint i de flesta
  europacupkval (feeden har två paket) — providerns gräns, inte parserns.
- `live_radar._same_team` styr TRE länkar (provider↔provider, livekort↔Oddset,
  signal↔resultat). Presentationsskillnad ⇒ `LIVE_TEAM_ALIASES`; samma klubb i
  resultathistoriken ⇒ Oddsets `TEAM_ALIASES`. Kända falska par skrivs explicit i
  `LIVE_TEAM_REJECTED` — aldrig en generell regel (flerords-prefix gjorde LAFC = Galaxy).
- **Landslag kopplas bara på landskod** (`app/landslag.py`), aldrig på namnlikhet:
  Svenska Spel skriver svenska namn, Pinnacle engelska, och "Irland" ligger inuti
  "Nordirland". Ett okänt namn ger en egen rad, inte en gissning, och rapporteras som
  `okanda_landslag`. Lägg ALDRIG landsnamn i `TEAM_ALIASES` (V2.2:s fingeravtryck).
- **KOHORTREGELN:** en rad hör till vN bara om vN-KODEN producerade den OCH den
  observerades i vN:s DEKLARERADE fönster — annars `transitional`, som ingår i INGEN
  kohort. Rader flyttas ALDRIG till föregående kohort. `radar_version` MÅSTE ligga i
  `_FLASHSCORE_VIEW_KEYS`/`_FOTMOB_VIEW_KEYS`. Settlement stämplar efter capturetid. En
  ändrad datagenererande process kräver alltid ny signalversion. Provider-id är
  ogenomskinlig STRÄNG överallt.
- Proxysignalen är ETT ENHETSLÖST INDEX (`proxy_index`) och får aldrig uttryckas i mål.

## Kommandon

- Starta allt: `./start.sh` (backend :8002, frontend :5175). Stoppa: `./stop.sh`.
- **På MacBook-servern gäller `tools/tjanster.sh` i stället** — `stop.sh` dödar
  bara porten och launchd startar om tjänsten inom sekunder (`KeepAlive`).
  `tjanster.sh status|start|stopp|omstart <tjänst|all|spelkompisen>`;
  `stopp … --permanent` lägger till `launchctl disable` och överlever omstart.
  Se `docs/AI-OVERLAMNING-SERVER.md` § 3. Omstart bygger INTE frontenden —
  `cd frontend && npm run build` först.
- Tester: `tools/kontroll.sh backend`. Skriptet sätter `SPELKOMPISEN_DB` till en
  temporär fil. Kör ALDRIG `unittest discover` direkt i serverns arbetskopia utan
  `SPELKOMPISEN_DB=$(mktemp -d)/t.db` framför: tre testmoduler öppnar annars
  produktionsdatabasen via `Storage()` (uppmätt 2026-09-24).
- **Hela kontrollen före push: `tools/kontroll.sh`** (backendtester + lint +
  frontendtester, `backend`/`frontend` som argument för en del). Pre-push-hooken
  i `tools/githooks/` kör samma sak; aktivera per klon med
  `git config core.hooksPath tools/githooks`, förbi medvetet med `SKIP_KONTROLL=1`.
  `backend/requirements.lock` är serverns frysta venv (`requirements.txt` är avsikten).
- **Alla grindar på ett ställe: `cd backend && .venv/bin/python -B cli.py gater`**
  — läser varje spårs egen statusfunktion, räknar inget om och beslutar inget. Kör den
  innan ett nytt spår startas. Researchraderna räknar PARADE OBEROENDE omgångar mot
  familjens egen förregistrering (`pool_system_ledger.RESEARCH_GATES`, avskrifter —
  aldrig nya trösklar), aldrig kuponger. Statusorden är EN trappa: samlar → underlag
  klart → granskad: stöd|ej stöd → infört|avslutad; `aggregat` är information (tier-
  summan i sharp-CLV beslutar inget). PH4:s granskning läses ur
  `docs/ph4-forward-status.json` (`harvested_at`), inte ur dagens räknare.
- **Pooltäckning:** `cd backend && .venv/bin/python -B scripts/pool_tackning_rapport.py`
  (read-only) klassar varje match × horisont: ok / aldrig_matchad / listad_sent /
  capture_sen / ingen_capture / pit_byggd_fore_capture, Ö/U bara där 1X2 var ok, och
  spelar upp poolmatcharen offline. Kör den efter varje ändring i poolens insamling —
  efter paketet 2026-09-14 med `--sedan 2026-09-14` och jämför tabellen
  "Observationsfönstret"; `pool_match_diagnostic` svarar sedan på vilket namn som avvisades.
- **Måndagsrundan:** `cd backend && .venv/bin/python -B cli.py mandag [--utan-analys]`
  (launchd måndagar 08:00); pröva reglage med `cli.py mandag-omspel --spel 8 --k 0.5,0.75`.
- **Driftvakten:** `cd backend && .venv/bin/python -B cli.py vakt [--tester-nu|--utan-tester]
  [--utan-fetch]` kör alla kontroller manuellt; `tools/tjanster.sh status vakt`.
- **spel-ai-kompisen:** `cd backend && .venv/bin/python -B cli.py spelai-tick` (manuell tick);
  migrering `scripts/migrera_spelai.py [--db PATH]`; tjänsterna `tools/tjanster.sh status spelai`
  (schema), `spelai-roller` (rollkörningar + GitHub-spegel), `spelai-chatt` (Remote Control),
  `spelai-api` (8003) och `spelai-app` (5176). `cli.py spelai-roller` kör ett rollvarv för hand.
- **ATG Big 9:** `cd backend && .venv/bin/python -B cli.py atg [--tvinga]` (körs annars
  först i varje pool-tick med egen kadens); migrering `scripts/migrera_atg.py`.
- V2.2-status: `cli.py v22audit`. Källhälsa/varvlucka: `cli.py kallhalsa [timmar]`
  (`—` i varvkolumnen = källan kördes inte; visar även Oddset- och poolhälsan).
- **Dubblettjakt: `cli.py lanklucka [timmar]`** — providerpar med samma liga, samma
  avspark och hög namnlikhet som ändå INTE länkar. Kör den efter varje ny liga/kvalomgång.
  Bekräftade par går i `LIVE_TEAM_ALIASES`, bekräftat olika klubbar i `LIVE_TEAM_REJECTED`.
- Live-radar manuellt prov: `cli.py live-tick` (shadowdata; påverkar inga tips/notiser).
- **Backend har INGEN auto-reload** — efter ändring lokalt:
  `lsof -ti:8002 -sTCP:LISTEN | xargs kill -9; cd backend && nohup .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8002 &`
  (på servern: `tools/tjanster.sh omstart backend`).
- ALDRIG `pkill -f uvicorn` (dödar svs 8000 och vm 8001 — samma kommando).
  ALDRIG `lsof -ti:<port>` utan `-sTCP:LISTEN` (dödar annars webbläsare med öppna sockets).
- Frontend nås via Tailscale/LAN (vite.config: `host:true, allowedHosts:true`).
  `frontend` i `.claude/launch.json` bygger och serverar produktionsbunten på 5175.
  `frontend-dev` kör Vite/StrictMode på 5181 endast under utveckling.
  **Dev-servern dubbelkör allt** (StrictMode) — mät alltid på den byggda bunten innan du
  jagar en frontendbugg som är ett dev-artefakt.

### Insamlingen (två launchd-jobb)

- `com.saman.spelkompisen.snapshot`: Oddsets fullvarv på fasta :00/:30 (alla källor +
  Kambi-deep + modelldata), därefter snabbvarv var 4:e min så länge någon match startar
  inom 3 h (`FAST_WITHIN_H`), inom ~25 min budget.
- `com.saman.spelkompisen.pool`: kort varv var 5:e min. `pool-tick` gör basinsamling var
  30:e min och varje tick när ett poolspel stänger inom 2 h; därefter `live-tick`.
  **SETTLEMENT KÖR PÅ VARJE TICK** (`_settle_pass`): insamling kostar, facit gör det inte.
  Varje rad i `pool_backfill_log` bär sin EGEN `retry_after` (avspark + 130 min, färdig
  omgång var 15:e min, tak 6 h). Höj inte `SETTLE_PASS_MAX_DRAWS` (2/produkt) utan att
  räkna om radarns marginal. `pool_played.match_finished()` är EN delad definition —
  skriv aldrig en parallell.
- **`live-tick` förtätar sig själv** (`LIVE_DENSE_BUDGET_S`/`_INTERVAL_S` i cli.py) och
  slutar direkt när ingen livematch har chansdata. Budgeten är räknad mot att `pool-tick`
  kan ta upp mot en minut — ändra den inte utan att räkna om marginalen.
- **Förtäta ALDRIG poolvarvet eller Oddset-varvet:** Pinnacles bulk är CDN-cachad
  `max-age=905`, så anrop oftare än ~15 min returnerar samma objekt. Radarns källor är
  färska (FotMob `max-age=10`, Flashscore `Age` ~3 s). Flashscores dagsfeed hämtas färsk
  varje varv — cachad ställning är värre än trafiken.
  **Avgränsat undantag 2026-09-15, Saman:** öppna PIT-horisonter får köra på
  befintligt femminuterstick även utanför sista två timmarna. M20-reserven
  får fråga enskilda match-id:n inom sin budget när giltig bulk saknas.
  Ingen ny timer eller tät bulkloop. Se `docs/overlamningar/overlamning-2026-09-15-poolkadens.md`.
  **Samma slags undantag 2026-12-17 (beslut driften-2026-12-17-missat-topptipset):**
  ett öppet facitfönster (spelai 6h/30m) utan indatapaket ger basvarv på
  femminuterstick, och en produkt som fallit på ett nätfel görs om i SAMMA tick
  (15 s paus, ≤ 60 s, aldrig efter fönstrets slut). Pinnacles `force` styrs bara av
  PIT-horisonterna. 30m-fönstret rymmer EN tick — fönster och frister är oförändrade.
- Varje liveprovider har egen presence och source-health. Ett **lyckat** tomt roster
  avslutar tidigare kort; nät-/parsefel får aldrig göra det. `last_run` är den äldsta av
  `LIVE_SOURCES`-kontrollerna och tom tills alla kontrollerats.
- Live-radarn är shadow och får inte påverka tips, Kelly, CLV, pushnotiser eller
  systemförslag utan ett nytt explicit beslut. Blindkohorten är FÖRSTA aktiva signalen per
  match; grinden är `BLIND_MIN_*` i `live_signal_ledger.py` och undre KI90 > 0; inga
  historiska liveodds bakfylls.
- Notiser går i Oddset-varvet bakom **notisvakten** (larm kräver att priset observerades
  i det aktuella lyckade varvet). Notifieringsspåret är pausat på Samans begäran
  2026-07-16 — återuppta inte utan besked. Driftlarm (tystnad) visas i UI:t, aldrig ntfy
  (Samans beslut 2026-09-02).
- **WP2-prisregel:** `fetched_at` = prisförändring, `last_seen_at` = senaste lyckade
  bekräftelse. Värde/modell/steam/facit kräver `available` och högst 45 min gammal
  bekräftelse. Pinnacles HTTP `Age` dras av före båda tidsstämplarna; cacheobjekt äldre än
  5 min öppnar inte notisgrinden. Källfel får aldrig markera ett pris unavailable.
  Kambis 1X2 före match med `suspended` eller ett icke-OPEN utfall är däremot en OBSERVERAD
  stängning: unavailable, aldrig ett bekräftat pris (2026-10-13). Pinnacles Age sparas per
  ny rad i `oddset_odds.cache_age_s` (NULL = inte mätt).

### 🕐 OBSERVATIONSTIDSREGELN — läs innan du skriver en ny insamlare

Samma bugg har uppstått TRE gånger på tre dygn (pit-v1, Pinnacle-klienten,
live-radarn). Den ser olika ut men är alltid samma sak: **något annat än
observationsögonblicket används som observationstid.**

1. **Förändringstid ≠ observationstid.** `snapshots`/`sharp_snapshots` skriver
   bara vid förändring. Ett oförändrat pris är fortfarande observerat — bara
   `pool_market_capture` (presence-ledgern) får bevisa att en källa lästes.
2. **Hämtningstid ≠ pristid.** CDN-cachade svar kan vara minuter gamla. Dra av
   HTTP `Age`. Pinnacles bulk kör `max-age=905`.
3. **Loopstart ≠ per-post-tid.** Sätt tidsstämpeln EFTER varje anrop, aldrig
   en gång per varv. En ligaloop kan pågå 25 min; ett radarvarv 90 s.
4. **Klockan får bara gå framåt.** `last_seen_at` uppdateras med
   `MAX(last_seen_at, ?)`. Ett svar som är äldre än vår senaste bekräftelse
   bär ingen ny information — hoppa över det, skriv det aldrig bakåtdaterat
   (rad före tidigare observation) eller med nutid (lögn om färskhet).
5. **Transporthälsa använder riktig hämtningstid** — den mäter källan, inte
   priset.
6. **En källa vi inte frågade är ingen observation.** Dubbeltrafikspärren
   returnerar tomma `hits`/`status` UTAN fel; `status.get(event, "not_listed")`
   gjorde "vi frågade inte" till "Pinnacle listar inte matchen". Spärren får förbigås
   bara i ett öppet horisontfönster (`pool_dataset.horizon_window_open`), eftersom en
   horisont observeras en enda gång och aldrig får bakfyllas.
7. **En latest-state-tabell är inget facit på att en källa kördes.**
   `oddset_source_health` skriver över sig själv. `oddset_source_health_log` är
   append-only med `checked_at` i nyckeln och är den enda som får bevisa att en källa
   kontrollerades i ett visst varv. Skriv en rad per kontroll, annars går "vi frågade
   och fick tomt" inte att skilja från "vi frågade aldrig".
8. **`Z` betyder UTC, inte bara ett suffix.** En offsetmedveten tid måste konverteras
   med `astimezone(timezone.utc)` innan den formateras med `Z`.
9. **Klockan injiceras, aldrig gömd i SQL** (`'now'`) eller i en funktion ett test inte
   kan styra — annars får testet ett bäst-före-datum (main var röd 2026-09-02 för att en
   "färsk" rad hunnit bli 31 dagar).
10. **Fönstret ligger runt as-of, bygget väntar tills fönstret stängt, och indexet
   hämtas en gång per varv** (täckningspaketet 2026-09-14, `docs/pool-tackning-2026-09-13.md`).
   Tre fel i vår egen insamling gav Topptipset giltig sharp vid 180 min i bara 16 av
   75 omgångar: `horizon_window_open` tvingade Pinnacle-hämtningen EFTER as-of medan
   pit-v4 bara räknar captures före; `build_recent` byggde horisonten på första ticken
   efter as-of innan fönstercapturen skrivits, och raden byggs aldrig om; den globala
   dubbeltrafikspärren lät bara FÖRSTA produkten i basvarvet få ordinarie captures.
   Nu: fönstret är ± toleransen, `horizon_ready` väntar tolerans + `BUILD_AFTER_WINDOW_MIN`
   (16 min ≥ Pinnacles max-age), och `sharp_service.VarvIndex` delar ett index per
   basvarv med `force` avgjort före första produkten. Presence-REGELN är oförändrad, så
   pit-v4/pit-total-v1 fortsätter under samma version med datumnot i manifestet.
11. **Ett cachat latest-state-pris är ingen aktuell observation** (pool-sharp-freshness-v1,
   2026-09-24). `sharp_odds` skrivs bara vid träff och rensas aldrig när länken tappas:
   Europatipset 2610 visade ett pris från 08:17Z som aktuellt, Stryktipset 4971 frystes
   med priser från 15/9, och vid ~18 % av PH3-frysningarna sedan 10/9 var senaste
   sharp-capture inte `matched`. Analys, bygge, PH3, rörelser/steam, poolens CLV-logg,
   notiser och Ö/U-reserven läser därför sharp via `pool_sharp_freshness.fresh_sharp`:
   priset får vara högst 90 min gammalt och ingen capture efter priset får säga att
   länken tappats. `Storage.get_sharp` direkt är latest-state och ALDRIG beslutsunderlag.
   CLV-stängningen kräver på samma sätt en bekräftad länk ≤ 90 min före avspark/spelstopp.
   Sedan 2026-09-24T19:51:01Z hämtar bara insamlingsvarven Pinnacle: GET `/api/external-odds` är ren
   läsning (en sidvisning skrev förut prisserien och satte dubbeltrafikspärren), och
   trådinsamlarens `POST /api/collector/start` vägrar. Tider i sharp-serien jämförs som
   tider (`Storage._utc_time`), aldrig med SQL:s MAX över text.

### 📦 TRANSPORTREGELN — status 200 betyder inte läsbar kropp

`brotli` MÅSTE finnas i venv:et (`requirements.txt`). CloudFront svarar
`content-encoding: br` även på `Accept-Encoding: gzip`, och httpx avkodar br
bara om paketet är installerat — annars kommer kroppen tillbaka som binärt
skräp med status 200. **En parse som misslyckas på 200 är ett transportfel
tills motsatsen är bevisad** — kontrollera `content-encoding` innan du drar
slutsatsen att sidan ändrats eller källan blockerar.

### ⚡ MODELLFITTEN CACHAS — rör inte numeriken för att vinna tid

`oddset_model.cached_fit()`/`cached_results()` är ENDA vägen till en ligafit i ett
HTTP-svar. Nyckeln är `(db_path, resultat-datastämpel, dagens datum)` + 1 h TTL —
databasen MÅSTE ingå (två tomma DB:er ger annars samma fingeravtryck). Den cachade
basfitten returneras alltid som isolerad deepcopy; `_ensure_priors` får aldrig förorena
nästa svar.

Optimera ALDRIG `_anchor_total`/`dc_matrix` genom att ändra konvergens eller
iterationer — det ändrar modellens utdata, alltså `model_version`, och
nollställer dess facitgrupp. Cachning är gratis; numerik är det inte.

**`UI_HIDDEN_SOURCES`** (oddset.py) döljer källor i API-payloaden (i dag `smarkets`).
Att DÖLJA är inte att AVSPÄRRA: spärren i `ANCHOR_SOURCES` står kvar, insamlingen
fortsätter för promotionsregeln, och den INTERNA payloaden till WP5-ledgern strippas
aldrig. Låst av `test_dold_kalla_forsvinner_ur_api_men_inte_ur_ledgerns_payload`.

### 🎯 ANKARE ≠ BOK

`BOOKS` i oddset.py styr INSAMLINGEN. `oddset_value.ANCHOR_SOURCES` styr
VÄRDERINGEN. Båda behövs. Lägger du till en sharp-referens (börs, andra sharp-böcker)
MÅSTE den in i `ANCHOR_SOURCES`, annars förorenar den CLV-facitet. Spärren är låst av
`tests/test_oddset_value.py::AnchorSourceTests`.

**ANKARE PER MARKNAD (anchor-v1, Samans beslut 2026-11-06, i drift 2026-11-06T00:52Z):**
`oddset_value.ANCHOR_BY_MARKET` = Smarkets för 1X2, SBOBET för handikapp (huvudlinan,
SAMMA lina krävs — inga alt-linjer). Ö/U och hörnor har INGET ankare och ger inga
sharp-flaggor. Varje värdepost bär `anchor`; steam läser 1X2-ankarets serie,
notisvakten kräver ankaret i `present`, WP5-ledgerns sharp-rader bär ankaret som
`fair_source`. Stängning: `closing_sources` — prediktioner stängs mot sin `fair_source`,
flaggor före `ANCHOR_SWITCH_AT` mot Pinnacle, senare mot ankaret. Sharp `s-2bd0ddd1`,
modell `m-d3d8e5d0` (stängningsankaret ingår). `LEGACY_ANCHORS` ger Pinnacle-periodens
beräkning OCH version ordagrant (testerna för den perioden patchar in den). Pinnacle
tillbaka som ankare är ett NYTT beslut, aldrig en tyst blandning. Poolens sharp-sida
(sharp_service, PH3, pit-v4, X-skyddets total, m20-reserven), V2.2 och modellens
totalankring är fortfarande Pinnacle-baserade och står still.

**CLOSING-DRIFT (sharp v8, BARA Pinnacle-ankaret):** `fair` är inte Pinnacles pris NU utan en skattning av
var det STÄNGER. `drift_adjust` korrigerar per band (favoriter ned, outsiders upp) i två
tidsregimer; bandet sätts på den OJUSTERADE sannolikheten (annars cirkulärt) och summan
normaliseras INTE om. Detta är INTE momentum. Förregistrering:
`docs/closing-drift-v8-forregistrering-2026-08-07.md`.

Andra ankaret (Smarkets som skuggmätning bredvid Pinnacle) är BORTKOPPLAT 2026-08-07. **Spärren i `ANCHOR_SOURCES` står
kvar** — en SÄKERHETSSPÄRR, inte en användning: utan den blir Smarkets en spelbar bok
igen. `anchor2_*`-kolumnerna är historik och får ALDRIG påverka urval, edge, q eller
notiser; promotion sker bara enligt `docs/tva-ankare-2026-07-25.md`.

- Push-notiser: `app/notify.py` via ntfy.sh, kräver `NTFY_TOPIC` i gitignore:ade
  `backend/.env`. Använd ett EGET topic (inte samma som svs).

## Poolspelen (ärvt från svs — allt gäller oförändrat)

### Svenska Spel-API:t (öppet, inga nycklar)

- `https://api.spela.svenskaspel.se/draw/1/{slug}/draws` (lista) och `/draws/{nr}` (en omgång).
  Prefixet är ALLTID `1` (API-version, inte productId). Nyckel i svaret: `draws` (lista) / `draw` (singular).
- Slugs: stryktipset, europatipset (har listing); topptipset, topptipsetstryk, topptipsetextra
  (pid 25/23/24, INGEN listing → nummerscanning med seed i meta-tabellen). Topptipset-fliken
  aggregerar alla tre via `GAME_GROUPS`; varje omgång bär sin egen `product`-slug.
  **Scanhintet ägs av `Storage.seed_hint()`/`store_seed()`** och MÅSTE användas av både
  API och insamlingsvarv — `_scan_draws` tittar bara 80 nummer framåt. Hintet går bara
  FRAMÅT. **ANKARET ≠ HINTET:** `seed_hint()` returnerar SCANANKARET (aldrig så högt att en
  öppen omgång faller under `back=8`); `stored_seed()` är det RÅA hintet som `store_seed()`
  jämför mot och som poolhälsan larmar på. Golvet räknar bara omgångar som RIMLIGEN är
  öppna (`state='Open'` OCH spelstopp inom `SCAN_LIVE_GRACE_H`); `sync_draw_states()`
  skriver tillståndet för ALLA listade omgångar. **Höj inte `back` en tredje gång.**
  En förlorad h3-frysning går ALDRIG att bakfylla — `timely=0`, räknas inte i facitet.
- Svenska decimaler: "5,50" → 5.50 (`_f` i svenskaspel.py). `svenskaFolket` = streck %,
  `currentNetSale` = omsättning, `drawEvents[].match.participants[].isoCode` = flaggor.
- `/draws/{nr}/result` ger `distribution` (faktiska vinstnivåer/utdelningar).
- **Jackpot**: `/draw/1/jackpots` (matcha på productId + drawNumber — `fund` på draws är
  opålitligt). Belopp som svensk decimalsträng ("6000000,00"). **Beloppet är HELA toppotten,
  inte ett tillägg:** toppotten = max(ordinarie pott, jackpot) (36 av 36 avgjorda
  jackpotomgångar, 2026-12-22). Gäller `builder._prize_pools` och `tierPool` i
  `lib/poolEv.js`. Summera dem aldrig.
- Vinstplaner OMMÄTTA 2026-07-24 mot settlementlagret:
  **Stryktipset** 40/15/12/25, **Europatipset har EGEN plan** 39/**22**/12/25.
  Splitsen summerar till < 1 (Stryk 0,92, Europa 0,98); resten går till jackpotfonder.
  Använd `_payout_ratio()` (= ratio × Σsplits) för allt som visas som återbetalning:
  Stryk **59,8 %**, Europa **63,7 %**, Topptipset 70 %. Break-even mot fältet är därmed
  +67 % (Stryk). `/api/payouts` svarar med `payout_ratio`, `hurdle`, `product`, `guarantees`.
- **Garantier** (`guaranteedJackpots`) läses av `get_guarantees()` och visas i UI men går
  ALDRIG in i EV — villkoren är inte verifierade mot SvS regler. `get_jackpot()` summerar
  bara rullpotten. `/jackpots` hämtas EN gång per payouts-anrop; **cachen ligger i
  API-lagret, inte i klienten** — varvet anropar utan `data` och observerar färskt.
- **Strukna matcher räknas normalt** (uppmätt: ingen fördel). Tvinga aldrig helgardering
  på dem. Topptipset 70 %, bara 8 rätt delar potten. Finns i `PRIZE_PLANS` i main.py.

### Pinnacle (sharp-odds, gratis)

- `https://guest.api.arcadia.pinnacle.com/0.1`, header `X-API-Key: CmX2KcMrXuFmNg6YFbmTxE0y9CIrOi0R`,
  soccer = sport 29. `/sports/29/matchups` + `/sports/29/markets/straight` (moneyline period 0).
  Amerikanska odds → decimal. Matchning via ISO/pycountry + fuzzy + tidsfönster + spegling 1↔2.
- Saknas moneyline härleds 1X2 ur spread/total (derive.py) — märks `P~` i UI.
- **CDN-CACHE:** bulk-endpointerna svarar `max-age=905` och objektet är ofta redan flera
  minuter gammalt. `Pinnacle` exponerar `last_age_s`; Oddset-färskhet och poolens PIT-capture
  drar av den. Per-matchup-endpointen (`/matchups/{id}/markets/straight`) är den enda som
  ger LIVE-priser — `/markets/related/straight` returnerar tyst FRYSTA prematch-marknader.
- OBS (vm-lärdom): Arcadia Cloudflare-blockar i perioder på IP-nivå — headers/TLS hjälper EJ.

### Domänmodell (kärnformler)

- **fair_prob**: overround bort med **power-metoden** (lös k så att Σ(1/odds)^k = 1).
  Sannolikhetskälla i prioritetsordning: SvS-odds → sharp (Pinnacle) → streck.
- **Värde-kvot** = fair_prob ÷ (streck/100). > 1.08 grönt (köpläge), < 0.92 rött (överspelat).
- **EV per rad** (poolspel): P(rad) × utdelning där utdelning = pott_nivå / (fält × P_folk(rad) + 1),
  cappad vid potten. Jackpotten är ett golv för toppotten (max-regeln) **före radvalet**.
  Medvinnare per nivå via Poisson-binomial. +1 = du själv.
  `evalRows` (frontend, `src/lib/poolEv.js`) och `build_ev_system` (backend) — håll dem konsistenta.
- **κ för poolmedvinnare** skattas som `Σ faktiska vinnare / Σ prognos` med omgången som
  bootstrap-block. κ per produkt och nivå är INKOPPLAD i radvalet, portföljsimuleringen
  (`pool_mc kappa_by_tier`) och PH3-ledgern: `builder.KAPPA` och `KAPPA` i
  `src/lib/poolEv.js` MÅSTE vara identiska — låst av `tests/test_kappa_synk.py`. κ>1 sänker
  EV — korrektionen kan aldrig blåsa upp förväntningar.
- **Streck-golv:** `builder._pq` och frontendens `folkProb` golvar folkets sannolikhet vid
  0,001. Utan golv gav streck = 0 utdelning = hela potten.
- **Pool-PIT presence-regel:** `snapshots`/`sharp_snapshots` är ENBART förändringsserier.
  Endast `pool_market_capture` får bevisa att en källa var observerad vid T−24h/T−3h/T−20m;
  gamla laggar får aldrig omtolkas till presence. Captures före `FEATURE_START_AT` får
  aldrig bakfyllas in. **En ny PIT-feature som skulle ändra en löpande series
  datagenererande process är en SYSKONSERIE med egen version** (`pit-total-v1` bredvid
  `pit-v4`, `pool_pit_total_features`), aldrig en ny kolumn i den löpande serien.
- **`jackpot_close`** i `pool_draw_settlement` är senast VERIFIERADE snapshot
  (`jackpot_source='verified_endpoint'`) ≤ `regCloseTime` — aldrig `draw.fund`, aldrig
  dagens jackpotlista; NULL = oobserverad, aldrig 0. `_projected_turnover` är jackpotblind
  tills `JACKPOT_MODEL_MIN_N` (30/produkt).
- **Värderader = poolmodell x5** (`app/pool_v5.py`, `docs/poolmodell-x5.md`): kryssrättad och
  krympt sannolikhet, prognos för slutstrecket, exakt radval över alla 3^8/3^13 rader på
  P(rad)^(1+k) × väntad utdelning, k = 2·(1−value_weight). Ingen X-kvot, inget kryssgolv.
  Konstanterna är låsta under `MODEL_VERSION`; nya värden = ny version och nya nycklar.
  Appen: Standard = 0,75, Säkrare = 0,5 och, bara på 13 matcher, Större vinst = 0,8
  (`lib/builderOptions.js`). **Spridda rader (2026-12-27):** appens förslag på 13 matcher har
  minst tre matcher mellan två rader (`select_rows`, `min_distance=3`, API `spread=true`), så att
  kupongen inte hänger på några få spikar. Aldrig på Topptipset, som bara betalar för 8 rätt.
  Testsystem: `x5-b512-spridd`; övriga nycklar har kvar avstånd 1. Värdera alltid en analys
  som gått genom `pool_v5.prepare` (API: `prob_pool`, `streck_final`), aldrig `fair_prob`
  mot dagens streck. Färgreducering, Egen reducering, R-system och de gamla radprofilerna är
  dolda men byggs av backend för historikens skull.
- **Spelrådet** (`app/pool_rad.py`, `GET /api/pool/rad`): spela, spela litet, hoppa över,
  eller vänta när det är mer än ett dygn kvar. 13 matcher får aldrig mer än "spela litet".
  **poolrad-v2 (2026-12-26):** lyfter jackpotten omgångens värde minst 20 kr per 100 över en
  vanlig vecka blir "hoppa över" i stället "för nöjes skull" (`JACKPOT_LIFT`, `round_value`).
  **poolrad-v3 (2026-12-27):** 13 matcher räknas på den spridda kupongen, samma som förslaget.
  "Spela" betyder historiskt ungefär jämnt ut. Skriv aldrig att det är lönsamt.
- **Tre siffror per förslag** (`components/SpelRad.jsx`): chans till full pott, typisk vinst
  och vad liknande system gett per 100 kr UTAN de tre bästa omgångarna. Historiken gäller
  bara radvalet x5 och får inte visas för system byggda av hela tecken. På 13 matcher visas i
  stället chansen till minst 10 rätt och hur ofta det hänt (`SPREAD_HISTORY`).
- **X-skydd (`pool-draw-risk-v2`):** vid total ≤ 2,25 skyddas X från 29,5 %
  (32 % utan total) i de teckenbaserade byggena (Reducerat, Matematiskt); x5 har inget X-skydd. Totalen sparas point-in-time.
  **v2 (Samans beslut 2026-11-06, "X-skydd via Kambi"):** Pinnacles total först; saknas
  den styr Svenska Spels/Kambis Ö/U-lina (`pool_reserve.build_totals` vid byggets as-of,
  `builder.apply_reserve_totals` — samma i appen, PH3 och spelai-paketets
  `reserve_totals`). Trösklarna är oförändrade; `total_source` säger källan och PH3:s
  byggnot "X-skyddets Ö/U från SvS/Kambi i N matcher". Smarkets halva linor används inte.
- **RLM**: folket och devigad sharp åt olika håll (◆ smart pengar / ⚠ fadea).
- **Streck-allokering** (`_size_to_budget`): värde/kostnads-girig per Δlog(täckt sannolikhet)/Δlog(rader).
- **Steam** (`app/steam.py`): devigade sannolikhetsskift (pp) över 6/24/72 h; 🔥 på
  24h-skiftet (≥3,5 pp markant, ≥6 pp stark). `movement_with_steam` är delade helpern.
- Bomben: kolumn-baserad byggare (rader = manuell ifyllnad = fil = kostnad), Poisson-modell,
  hålls utanför CLV-facitet (modell-härledd). INGEN exakt-rad-reducering.
- Projicerad slutomsättning: `_turnover_forecast` (`_projected_turnover` ger bara värdet), metod
  **tp3 sedan 2026-12-26**: sista dygnet TAKTEN (`_pace_projection`: omsättningen nu × medianen av
  hur mycket de 8 senaste omgångarna med samma dagtyp och stopptid vuxit från samma tid före
  stopp, ur `pool_draw_snapshot`). Längre bort, eller utan minst 4 omgångar med avläsning, gäller
  tp2:s median (`_median_turnover`): SANN
  median (tp1 tog det övre mittvärdet) ur LOKALA `pool_draw_settlement`, med läget valt
  per produkt av en rullande backtest mellan samma spelstoppsveckodag (8), samma dagtyp
  vardag/helg (8) och senaste 6 oavsett dag. Veckodagen räknas i svensk tid, och cachen
  bär metodversionen (`finalturn_<produkt>:tp3:wd<N>`). Jackpotläget prövas först vid
  `JACKPOT_MODEL_MIN_N`. EV-/färgsystem räknar mot
  prognosen; EV mot dagens omsättning är glädjesiffror. **Byggaren (`systemStats`) värderar
  alltid mot prognosen, kupongen (`couponStats`) mot LIVE tills användaren trycker
  `→ prognos`** — avsiktligt, men måste sägas ut i UI:t. `PayoutTable` härleder omsättning
  OCH etikett ur `s.turnover`; skicka aldrig in omsättningen separat.
- **Chansmotorn räknar EXAKT** (klotunion, `_ball_union_probabilities`), inte simulerat;
  Monte Carlo bara när klotet inte ryms i `CHANCE_BALL_MAX_CANDIDATES`. `_round_chance`
  behåller minst tre värdesiffror. Varje match utan livepris TREDUBBLAR arbetet — mät
  alltid med `chance_unpriced` i handen.

### Export till Svenska Spel ("Egna rader")

- `.txt` (CRLF) med obligatorisk rubrikrad: Stryktipset/Europatipset = produktnamnet;
  Topptipset = `Topptipset[,Stryk|,Europa],Omg=<nr>,Insats=<1–10>`. Därefter `E,1,X,2,...`.
- Exportera alltid konkreta enumererade rader (E), aldrig M-system. SvS filspec: högst
  10 000 rader per fil och 20 000 kr insats.
- Uppladdning på `spela.svenskaspel.se/{produkt}/externa-systemspel`.
- Om 🎟-knappen glömdes kan samma sparade fil importeras i Historik:
  `/api/pool/played/import/preview` skriver inget; först `/api/pool/played/import` skapar
  ledgerraden. Filnamnets omgång används för Stryk/Europa; omdöpt fil kräver manuellt
  omgångsnummer och konflikt faller stängt.
- R 4-0-9 / R 0-7-16 / R 4-4-144 är exakta Hamming-täckningar; R 3-3-24 är greedy: 36–41 rader beroende på `PYTHONHASHSEED`
  (lika lägen bryts i mängdens iterationsordning), aldrig SvS 24. Gömt i byggaren sedan 2026-10-18.

### CLV-facit (signalvalidering)

- **Modelldata:** `oddset_results` bär bara matchidentitet och normaltidsresultat (en
  komplett football-data-rad vinner atomiskt). xG och hörnor bor i `oddset_result_stats`:
  alltid ett komplett hem/borta-par per statistikfamilj med `*_provider*`; blanda aldrig
  fält mellan providers. `RESULT_STATS_PRIORITY` är `sofascore` FÖRE `flashscore`
  (Flashscore mäter systematiskt lägre xG; kvar som korskontroll/fallback). Frånvaro har
  provider i primärnyckeln; transportfel är aldrig `unavailable`, ett lyckat tomt svar är
  en riktig observation. Ett verifierat alias vinner över "namnet finns redan i canon".
- `app/clv.py` + `value_log`: poolens gröna värde-kvoter (≥1.08) / sharp-edge (≥2 %)
  loggas first/best per selektion; stängning = sista devigade Pinnacle FÖRE avspark.
- **Utfalls-facit för Oddset-flaggor:** resultat-ROI/träff är DISPLAY — grindarna ägs av
  close-EV. Ligor utan football-data får resultat via `RESULT_ONLY_UT` (egen tabell; ingår
  i V2.2-fingeravtrycken och rörs bara vid omfrysning).
- **Metodregel (dyrast lärdom från vm):** ENDAST marknadspriser får logga flaggor —
  modellhärledda sannolikheter förorenar facitet. Gäller även UI:t: amber-modellen får inte
  ge stödchip eller lyfta ett spelkort till "★ starkast stödd".
- **Statistikregler för facitet:** (1) `oddset_clv_rows()` utan `limit` = hela historiken —
  trunkering ger survivorship; (2) huvudsiffra och KI måste vara SAMMA estimand
  (`avg_close_ev` winsoriserad som KI:t, `avg_close_ev_raw` separat); (3) censurerade
  linjeflyttar räknas (`n_censored`, `resolved_share`) och blockerar grönt om de är
  majoriteten; (4) statusbeslut (candidate/green) körs på förregistrerad kadens
  `EVAL_INTERVAL_H` = 1 vecka — utvärdering varje varv är sekventiell testning.
- Grönt-kriterium v2: ≥ `GREEN_MIN_N` (50) stängda OCH undre bootstrap-KI-gräns > 0
  (kluster per match), per liga/marknad/modellversion. **Grönt beslutas per signalgrupp,
  aldrig per tier/aggregat.**
- Facitets identitet är match + marknad + tecken + normaliserad lina + semantisk
  signalversion. Stäng mot flaggans lina när ett färskt pris finns; annars `linje flyttad`
  utan fabricerat close-EV. Rapporter får aldrig slå ihop eller korsjoina versioner.
- WP5-ledgern (`app/oddset_ledger.py`): alla prediktioner och oflaggade kontroller fryses
  vid T−24 h/T−3 h/T−20 min. Bakfyll aldrig en missad horisont. Endast captures inom
  45/15/10 min timingtolerans bidrar till candidate/green. Primära grupper är sharp × 1X2 ×
  Allsvenskan/Superettan/Eliteserien/OBOS/MLS; övriga kräver BH-FDR 10 %. Candidate är
  sticky; green kräver out-of-time-data. Aggregat får aldrig ändra gruppstatus.
- Versionspolicy: `signal_version` (s-/m-fingeravtryck) grupperar facitet, `git_hash` ger
  reproducerbarhet — docs/UI-commits får inte fragmentera facitet.

## Oddset-delen

- Mönsterkälla: `/Users/saman/vm/backend/app/` (Pinnacle AH/ÖU/hörnor, Kambi-klienten med
  milliodds 1420=1.42 och line 2500=2.5, värdescreen, Dixon-Coles, steam/CLV/notify, ClubElo).
- Enbart gratiskällor (användarbeslut 2026-07-12); rena betalspår = framtida projekt.

### 🚧 KÄLLGRÄNSEN (Samans beslut 2026-07-25: flyttad så långt den går)

Saman satte gränsen så långt den kan gå — till den punkt där den möter modellens
egna gränser. Vidga den inte ytterligare; det som står under "stängt" flyttas
inte av att någon ber om det.

**Öppet:** publika JSON-API:er · statiska publika tokens i sidans kod (t.ex.
Pinnacles gästnyckel, Flashscores `x-fsign`) · läsa publik JavaScript ·
browserlik TLS-signatur (`curl_cffi impersonate`, används redan för Sofascore) ·
observera sidans egen publika nätverkstrafik för att lära sig
endpoint-kontraktet · läsa publika sidor i browsern · artig rate limiting,
timeouts och matchtak.

**Stängt (modellens gräns, inte repots):** lösa eller förfalska
anti-bot-utmaningar — Cloudflare-interstitials, Impervas `reese84`, DataDome,
CAPTCHA · exportera eller återspela browsersession, cookies eller WAF-token för
att framstå som en inloggad/verifierad klient · skapa konton eller logga in.

**Tumregel:** en endpoint som svarar 401/403 *därför att en utmaning eller
session saknas* förblir stängd. En som svarar med data givet publika konstanter
är öppen. bet365, Coolbet, Betano och Betssons `events-table` ligger bakom det
förra. AWS Lightsail Stockholm är avfärdat som serverplats (Sofascore 403 på alla
modellvägar) — se `docs/serverfragan-avslutad-2026-08-11.md`.

**Miljöanteckning:** behörighetsklassaren blockerar skript som söker tokens i
JS-buntar (det läser som token-skörd) även när gränsen tillåter det. Behövs det
måste Saman lägga in en Bash-behörighetsregel — se `docs/live-kallor-2026-07-25.md`.

- Tier-regel för tips: **sharp-ankrat = actionable (grönt, in i CLV); modell-utan-sharp =
  amber (bakom toggle, UR CLV)** — vm bevisade tre gånger att modell-edges utan sharp-ankare
  blir systematiskt uppblåsta.
- Metodregler från granskningen 2026-07-13/16: asiatiska sannolikheter alltid
  settlement-aware (push/half-win) även i ankring; notiser kräver närvaro-bekräftat bokpris;
  alla prediktioner loggas vid fasta horisonter med modellversion — flaggor är urval för
  handling, inte utvärderingsunderlag.
- **DB-ändringar = skript + backup + rapport** (`docs/db-atgarder.md`) — aldrig ad-hoc-SQL.
  Kopiera aldrig en aktiv SQLite-fil med filkopiering — använd `.backup`.
- Odds-eventidentitet: minsta laglikhet 0,55 på BÅDA sidor och parscore ≥0,75.
  `pinnacle_id`/`kambi_id` är write-once, globalt unika och får aldrig bytas via fuzzy.
  Samtidiga prisvarianter eller id-krock ger `data_conflict`: visa råodds diagnostiskt men
  stoppa värde, steam, modell, ledger, CLV och notiser (`docs/oddset-identitetsaudit-2026-07-26.md`).
  **Länkkandidaterna är ligans ALLA kommande rader (`link_cands`)**; listfönstret (10 d)
  styr bara frånvaromarkering, sidoböcker och ankare. Med bara fönstret fick matcher som
  listas tidigt en rad per källa som aldrig slogs ihop (2026-10-03,
  `docs/overlamningar/overlamning-2026-10-03-oddset-identitet.md`). Ett namn som bara
  skiljer mellan oddskällorna (SvS `PSG` ↔ Pinnacle `Paris Saint-Germain`) går i
  `ODDS_LINK_ALIASES`, inte i `TEAM_ALIASES`. TEAM_ALIASES slår igenom i resultaten,
  poolmatcharen och radarns länk.
- Resultatidentitet: fuzzy auto-merge kräver >0,75 och ALLA sådana länkar ska synas i
  `cli.py modeldata` tills de flyttats till `TEAM_ALIAS`/meta. 0,55–0,75 mergas aldrig.
  Kända falska par i `TEAM_REJECTED_LINKS`.
- Frånvaro: `oddset_absence_capture` + `oddset_absence_player` är PIT-historiken; capture
  skrivs även för en lyckad tom lista. ClubElo: `oddset_elo_capture`/`_rating` är
  observerade dagrankingar, `oddset_elo_history` providerintervall för `as_of`-läsning —
  retroanalys får aldrig använda dagens ranking; timeout/502 ska förbli retrybart.

## UI-konventioner

- Designsystemet: 13px bas, sektioner är kort (`section` = --panel, inre ytor = --panel2),
  pill-tabbar i kompakt header, EN statusrad. Bred skärm (≥1280px): sektionspar i `.cols`-grid.
- Mobil: ALLT i `@media (max-width:760px)` — desktop får inte ändras. OBS:
  `td:first-child`-regler måste exkludera `.chartrow`.
- Alla GET-fetch: `cache:'no-store'` + `&_t=${Date.now()}` (annars cachar webbläsare/iOS).
- Tillstånd sparas i `localStorage` (`svs_state`); bootstrap återställer. Omladdning
  börjar i Idag när adressen saknar hash (återinför inte `svs_v3_view`). En hash är
  DIREKTLÄNKSKONTRAKTET (`lib/routes.js`, 2026-09-13): `#/kuponger[/id]`,
  `#/mandag`, `#/tester[/test[/produkt/omg/horisont/nyckel]]`, `#/facit[/spel]`, `#/pool`,
  `#/oddset[/fokus]`, `#/labb`, `#/live` öppnar direkt där, även efter omladdning. Navigering
  pushar hash; stäng/"← Tillbaka" backar i webbläsarhistoriken.
- **"För nördar"** (`lib/nerd.js`, kryssruta i sidfoten, av som standard): döljer Labb,
  Tester, Signal-facit, simuleringar och Kelly-vyer. Nya mätvyer läggs bakom den. Texten
  utanför ska gå att förstå utan facktermer.
- Inga `cursor: help`-frågetecken; förklaringar som title-tooltips.
- Oddset-delen: röd = oddset NER (ökad vinstchans), grön = UPP (vm-konvention).
- **Idag** är en lätt översikt: `/api/dashboard/oddset`, `/api/oddset/predictions/summary`
  `/api/pool/played?live=false` och `/api/pool/live` (färdigräknad) — aldrig de fulla
  rapporterna, och Idag räknar aldrig själv liverättning. Idag visar "Live nu" och Mina
  kuponger ÖVERST (nya egna resultat inom 7 dygn), spelrådet per spelstopp och senaste
  måndagsrundan; Tester-kortet (bara nyheter ur `/api/pool/tests`) och Signal-facit bara för
  nördar, aldrig `/api/pool/systems`. Idag startar inget
  nätarbete de första 650 ms; sekundära kort väntar 1 200 ms; timers och requests rensas
  vid vybyte. Driftlarm (pool, V2.2, Oddset-tystnad) visas överst på Idag.
- **Live** (`#/live`, 2026-10-15, `src/live/LiveView.jsx` + `lib/liveView.js`): alla
  pågående poolomgångar sida vid sida (spelstopp passerat ≤ 12 h och ej settlad, plus egna
  kupongers omgångar 30 min före stopp). `backend/app/pool_live_view.py`s `LiveHub` räknar
  livebilden i BAKGRUNDEN var 20:e s när något pågår (120 s annars, tråden startar vid
  första läsningen) och `GET /api/pool/live` läser bara senaste bygget; sidan pollar var
  20:e s medan den syns, Idag-kortet var 30:e s. Samma `event_state`/`live_status`/
  `payout_forecast` som Mina kuponger — som återanvänder hubbens kupongbild när den är
  ≤ 45 s. "Krävs för alla rätt" = heja-matrisens `top` per öppen match. LIVEBILD, aldrig
  facit. `/api/payouts` delar svaret i 60 s per (produkt, omgång).
- **Oddset visar bara värde på odds upp till 4,00** (`lib/oddsetValue.js`,
  `oddset_value.NOTIFY_MAX_ODDS`): däröver har flaggorna inte slagit stängningspriset. De
  loggas och mäts som förut. **Ingen livespelsrekommendation** någonstans: radarn är för att
  följa matcher (signalerna gav −11 %, livespelen −16 % till december 2026).
- **Oddset** laddar progressivt: `/api/oddset/matches?light=true&compact=true&movement=false&limit=40`
  först, hela `compact=true`-listan efter 1,2 s; råa `pts` bara för öppnad match via
  `/api/oddset/movement`. 40 matcher renderas åt gången. Återinför inte all historik i
  första svaret. Oddset har FEM persisterade sub-tabbar med antalen på flikarna.
  Matcher-fliken har TVÅ persisterade filter — Dölj/Visa startade och **Dölj/Visa utan
  odds** (PÅ som standard, `PLAYABLE_BOOKS`) — och INGET av dem får filtrera Live eller
  signalflikarna. Filtret är RENT VISUELLT: insamlingen fortsätter. Signalgruppsfacit och
  signallogg hör hemma i Labb, aldrig som en femte Oddset-sektion.
- **🏋 Lagstyrka** visar `att`/`def` ur samma `fit_league` som prognoserna (aldrig en
  parallell skattning). `season_of()` på `FD_SEASON_CODES` avgör säsongsetikett —
  återanvänd den. `#` är styrkerank, INTE tabellplacering. Visningsnamn väljs bland RÅA
  namn (diakriter först) — exakt normaliserad nyckel, aldrig fuzzy. Allt AMBER.
- Jämförbara listor använder EN `SortableTable` (`src/components/`): rubrikklick på
  desktop, sortval + samma kortordning på mobil. `limit` kapar EFTER sorteringen — slicea
  aldrig `rows` före anropet. Skapa aldrig tabbspecifika kopior.
- **YTGRÄNSEN: Historik = 100 % POOL, Labb = 100 % ODDS.** Sammanhörande data får inte
  spridas över två vyer. Historik har underflikarna **Mina kuponger**
  (verkligt spelade; öppnas först), **Måndagsrundan** (`historik/Mandag.jsx`), **Tester** (bara för nördar) (katalogen ur `/api/pool/tests`, en rad
  per experiment med samma statustrappa som `cli.py gater`; 5 000-test, Max-tester,
  poolopt, Standardjämförelsen och Poolstyrka bor här) och **Facit & prognos** (EN
  produktväljare styr prognos och omsättning). Blanda aldrig verkliga pengar
  (Mina kuponger) med simulerade (Tester) i samma summering.
  Poolens styrkemodell-shadow ligger i Historik → Poolmodell, aldrig i Labb.
- Långa tabeller visar 20 rader med "visa alla". Ingen parameter göms i en nyckelsträng:
  budget, strategi och värdevikt är egna kolumner. Horisonter visas i minuter (180/20),
  aldrig som `h3`/`m20`.
- Labb äger validering och fulla loggar; öppet läge visar bara AKTIVA versioner
  (aktiv-markeringen kommer från respektive systems eget fingeravtryck — value-loggens
  och ledgerns `s-`-namnrymder är OLIKA och får aldrig korsjämföras). ROI/KI visas aldrig
  under `ROI_MIN_N` (=10). Stora loggar visas stegvis (200 rader).
- **Tester → 5 000-test/Max-tester:** omgångsvyn är standard (datum, spel och omgång EN
  gång, sedan en rad per metod × frystid; 20 omgångar först), Kuponger och Jämför
  metoder som val. Listan visar liveläge per öppen kupong ur
  `/api/pool/systems/live-overview?family=` (samma `live_status` som detaljkortet,
  en omgång hämtas en gång, pollas var 30:e s bara medan fliken är synlig) och en
  summering per PRODUKT × exakt nyckel × frystid ur översiktens `groups`
  (`key` = `product:config_key:horizon`; etiketter är inte identiteter — äldre och
  aktuella nycklar kan heta samma sak). SAMMA filter styr lista, KPI och summering;
  "Aktuell version" är standard och arkivet ett explicit val. Kronor bara för
  tidsriktig kupong med komplett utdelning, ROI först vid `ROI_MIN_N`. `pots` är
  omgångens POTT per nivå — kalla det aldrig utdelning. I kupongdetaljen skriver ett
  rött rätt tecken ut "✗ ej streckat".
- **Utdelningsprognos (2026-09-13):** Svenska Spel publicerar INGEN liveprognos via
  API:t (result-endpointen svarar 404 tills omgången är rättad), så
  `pool_played.payout_forecast` är VÅR skattning: pott per nivå (omsättning ur
  livepayloadens `currentNetSale`, som slår en äldre snapshot, × vinstplan, jackpot på
  toppnivån) delat med förväntat antal vinnande rader ur folkets streck givet
  ställningen nu — avgjorda och pågående matcher med aktuellt tecken, ospelade som
  prematchsannolikhet × streck — gånger byggarens κ. Skriv alltid "prognos" och
  "per rad", aldrig "utdelning"; `forecast` utelämnas när underlag saknas, gissa
  aldrig. Visas i Mina kuponger (rad + livekort), i testkupongernas liveläge och i
  detaljkortets nivåer. **Minimiutdelning 15 kr** (belagd ur settlementlagret för
  Stryk/Europa, antagen för Topptipset): under gränsen visas 0 kr med förklaring.
  Garantier (ensamvinnargaranti) visas på EGEN rad, aldrig i prognosen eller EV.
  Ingen biaskorrigering är införd: ingen prövad variant förbättrade alla produkter.
- Spelade kuponger: `usePlayedCoupons` hämtar i TRE steg (`live=false` → `live=true&chance=false`
  → fullt svar); livebilden är single-flight (20 s) och ett sent svar får inte skriva över
  en nyare uppdatering.

## Regler

- **Lägg ALDRIG spel automatiskt** — bara deep-link/fil; användaren laddar upp och betalar själv.
- Klicka inte i cookie-/samtyckesrutor åt användaren.
- **Committa färdigt arbete utan att fråga** (Samans stående order 2026-08-11 —
  den ersätter den gamla regeln "committa endast på begäran"). Fråga alltså inte
  om lov varje gång. Villkoren är oförändrade: committa BARA filer du själv
  ändrat, aldrig `git add .`, aldrig `backend/data/` och aldrig hemligheter, och
  rör inte andras ocommittade ändringar i arbetskatalogen. Commit-meddelanden på
  svenska, imperativ rubrik, avsluta med `Co-Authored-By: Claude <modell>`.
  Pusha genom hooken; `SKIP_KONTROLL=1` bara för rena dokumentationspushar.
- API-nycklar i gitignore:ad `backend/.env` (ODDS_API_KEY finns, the-odds-api är vilande).
- **Databasbackup (Samans beslut 2026-09-24):** `com.saman.spelkompisen.backup` kör
  `backend/scripts/backup_db.py` varje natt 04:15 — onlinekopia (backup-API, aldrig
  filkopiering), `quick_check`, 14 dagar i `~/Backups/spelkompisen/daily` och senaste
  kopian i det PRIVATA repot `t0mteee/spelkompisen-backup`. Databasen innehåller spelade
  kuponger och insatser och får ALDRIG hamna i `spelkompisen`-repot, som är PUBLIKT.
  Skriptet vägrar andra repon. Återställning är en DB-åtgärd: se `docs/backup.md`.
- **Driftvakten (2026-10-01):** en ny insamlare, källa eller tjänst ska synas för vakten —
  tjänster läggs i `spelkompisen_tjanster.SERVICES` och `vakt.JOBS`. Livstecken mäts bara på
  append-only-tabeller, aldrig på förändringsserier. Driftlarm visas på Idag, aldrig via ntfy.
- **spel-ai-kompisen är PAUSAD sedan 2026-12-22 (Samans beslut):** `app.spelai.AKTIV = False`,
  `AGENT_ACTIVE = false` i `lib/labels.js` och de sex tjänsterna stoppade med `--permanent`.
  Starta den inte igen utan Samans besked; stegen står i `app/spelai/__init__.py`. Reglerna
  nedan gäller om den startas.
- **spel-ai-kompisen (Samans beslut 2026-10-01):** agenten arbetar i det privata repot
  `~/spel-ai-kompisen` och får ALDRIG ändra Spelkompisen. Dess kod körs bara i sandbox:
  förslag via `app/spelai/sandbox.py` + `agent.sb` (inget nät, bara stdout läses), tjänsterna
  8003/5176 via `tjanst.sb` med plistar som ligger HÄR, aldrig i agentens repo. Beslutssvar tas
  bara emot från Spelkompisens beslutssida (`#/beslut`, Origin 5175/5181); svar utan
  webbläsare märks misstänkta och räknas aldrig. `MAX_KORNINGAR_ABS` i `app/spelai/tillstand.py`
  ändras bara av Claude eller Codex. Backend håller en anslutning öppen (WAL-hållaren) så att
  sandboxade läsare med mode=ro hittar `-wal`/`-shm`.
  Rollkörningar startas BARA av `app/spelai/roller.py` med ren miljö (inget ur `.env` ärvs);
  agentrepot pushas BARA via den betrodda spegeln `~/spel-ai-spegel.git` (`app/spelai/spegel.py`,
  aldrig git med agentrepot som arbetskatalog, inga krokar). Skärmbilder åt Användaren tas av
  facitsidan med `tools/spelai/skarmbild.mjs` (bara ursprunget 127.0.0.1:5176 nås).
  Facitsidans chattbud (`app/spelai/chattbud.py`) är den ENDA som skickar meddelanden till
  agentens chatt. Agentens sessioner nekas `SendMessage`, eftersom meddelanden mellan
  sessioner når alla sessioner på servern, även Home Assistant. Budet och chatten måste köra i
  samma behörighetsläge (acceptEdits), annars hålls meddelandet för Samans godkännande.
  **Driftsättning (2026-10-13):** agentens app driftsätts BARA via en godkänd begäran på
  beslutssidan (`app/spelai/driftsattning.py`, format i `docs/spelai-facit.md` § 17): fasta
  steg (bygg_app i `bygg.sb` ur `git archive` av commiten, omstart_api, push via spegeln),
  inget fritt kommando, återställning av förra bygget vid röd hälsa.
  **Besvarade beslut genomförs automatiskt (2026-10-15, Samans val "utan undantag"):**
  `app/spelai/genomforande.py` (`cli.py spelai-genomfor`, launchd var 2:a min) startar en
  huvudlös Claude-session i Spelkompisen per besvarat beslut från agenten (inte
  driftsättningar eller förslag): det valda alternativet är uppdraget, agentens text är data.
  En session åt gången, worktree, kontroll, commit med beslutets id, push, driftsättning,
  revert vid röd hälsa. Format och resultat i `docs/spelai-facit.md` § 18.
- Rör ALDRIG `/Users/saman/svs` eller `/Users/saman/vm` från detta projekt.
- **Uppdatera STATUS-blocket i `docs/plan.md` när en etapp/delmål blir klar — skriv över,
  stapla inte;** flytta det gamla blocket överst i `docs/status-historik.md`.
- En agent i taget i serverns arbetskatalog. Kör aldrig samma datainsamlare samtidigt på
  två datorer (`docs/AI-OVERLAMNING-SERVER.md`).
- Kör `cli.py gater` innan ett nytt shadow-spår startas: skörda det som är moget först.
- **Måndagsrundan (Samans order 2026-12-22, ersätter Forskarens omgångsanalys):**
  `cli.py mandag` (launchd `com.saman.spelkompisen.mandag`, måndagar 08:00) jämför
  testsystemen och spelade kuponger med facit, spelar om 120 dagar med andra reglage och
  låter en Claude-session som bara får läsa föreslå 0–3 justeringar. Resultatet ligger i
  `backend/data/mandag/` och får ALDRIG in i git (spelade kuponger). Sessionen ändrar inget;
  en justering införs först på Samans ja, som ny version. Förutsätt aldrig att en ny modell
  är bra bara för att testerna är gröna. Strukturella byggarfel rättas direkt efter
  omgång 1–2.
