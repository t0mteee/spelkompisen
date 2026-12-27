# Poolmodell x5, spelråd och måndagsrundan

Gäller från 2026-12-22. Kod: `backend/app/pool_v5.py` (modellen), `pool_rad.py`
(spelråden), `pool_mandag.py` och `mandag_analys.py` (måndagsrundan). Ersätter x4,
payout-v2/v3, PH5, reducedmax och mathmax.

## Kort sagt

Poolspelen lämnar tillbaka 65–70 kr per 100 kr. En bra modell lyfter det till 80–100.
Över 100 blir det bara i omgångar med jackpot eller ovanligt sneda streck.

| Spel och insats | Tillbaka per 100 kr | Utan de tre bästa omgångarna | Full pott |
|---|---|---|---|
| Topptipset 256 kr | 83–96 | 78–87 | 25–29 % |
| Topptipset 512 kr | 81–95 | 79–88 | 37–41 % |
| Stryk/Europa 256 kr | 40–53 | 29–34 | 0,3–0,9 % |
| Stryk/Europa 512 kr | 60–175 | 33–46 | 0,9–1,8 % |
| Stryk/Europa 5 000 kr | 72–121 | 61–81 | 7–10 % |
| Stryk/Europa 20 000 kr | 78–105 | 65–91 | 16–21 % |
| Stryk/Europa 39 366 kr | 77–107 | 68–95 | 23–30 % |

Första talet är med tidiga odds (3 569 respektive 791 omgångar), det andra med odds
vid avspark (765 respektive 329). Kolumnen utan de tre bästa omgångarna är den ärligare:
några få storvinster avgör annars hela snittet. Därför är Topptipset med 256 kr
huvudspelet, och 13-matchsspelen är för nöjes skull eller för andelsspel.

## Vad som var fel i x4 och vad x5 gör

1. **Jackpotten räknades dubbelt.** Svenska Spels `jackpotAmount` är hela toppotten,
   inte ett tillägg. Största av ordinarie pott och jackpot stämde på 36 av 36 avgjorda
   jackpotomgångar (inom 7 % i snitt). Summan låg 51 % för högt.
2. **Krysset var för lågt räknat.** Marknaden gav 24,75 % kryss, utfallet blev 25,94 %
   (30 560 matcher). `CALIBRATION` rättar det.
3. **Modellen trodde för mycket på sig själv.** Byggaren väljer raderna där modell och
   folk är mest oense, och där har modellen oftast fel. `SHRINK` drar sannolikheten en
   bit mot strecken (15 % på 8 matcher, 20 % på 13). Styrkan är vald så att väntad
   återbetalning blir lika med utfallet.
4. **Strecken vid bygget är inte slutstrecken.** `STRECK_WEIGHTS` räknar fram
   slutstrecket ur odds, streck nu och tid kvar. Felet mot det verkliga slutstrecket
   sjönk med 65–75 % på 191 omgångar som inte ingick i träningen.
5. **X-kvoten tog bort bra rader.** Den sänkte chansen till 13 rätt med en tredjedel
   utan mätbar vinst. Kvoten och kryssgolvet är borta.

Radvalet prövar alla 3^8 eller 3^13 rader mot `P(rad)^(1+k) × väntad utdelning`, med
`k = 2·(1 − värdevikt)`. Standard är värdevikt 0,75 (k = 0,5). "Säkrare" är 0,5 (k = 1).

Kontroll med produktionskoden på 260 Topptipsomgångar (120 dagar, byggt 20 minuter före
stopp): lovat 94 per 100, värt 93 vid stopp, utfall 84, och 78 fulla potter mot 71
väntade. Lovat och utfall stämmer alltså inom slumpen. På 13 matcher (51 omgångar) blev
det ingen full pott mot 1,2 väntade, vilket är för lite för att säga något.

**Prövat och förkastat:** vila, kort vila, xG-form, över- och underprestation, målvakt,
sviter, röda kort och inbördes möten tillförde inget utöver oddsen (23 000–44 000
matcher). Dålig poängform var svagt undervärderad, men för lite för att täcka
marginalen. Oddsrörelsen fram till stängning är värd mycket. Därför byggs kupongen sent.

## Spelråden (`poolrad-v2`)

Rådet bygger på en siffra: vad modellen väntar sig tillbaka per 100 kr på 256 kr
(Topptipset) eller 512 kr (Stryk/Europa).

| Väntat | Topptipset | Stryk/Europa | Liknande Topptipsomgångar gav |
|---|---|---|---|
| minst 105 | Spela | Spela litet | 105 |
| 90–105 | Spela litet | Hoppa över | 94 |
| under 90 | Hoppa över | Hoppa över | 81 |

**"Spela" betyder ungefär jämnt ut, inte vinst.** Det senaste halvåret gav de 72
omgångarna på "Spela" 38 per 100 kr (9 fulla potter mot 10,6 väntade), och "Spela litet"
128 på 86 omgångar. Nivåerna går inte att skilja säkert på så få omgångar. Måndagsrundan
följer upp dem.

Mer än ett dygn före stopp blir rådet "Vänta", eftersom strecken då säger för lite.

**Jackpot (v2, 2026-12-26).** Rådet visar också vad hela omgången är värd: potterna delat med
väntad slutomsättning, alltså vad snittspelaren får tillbaka per 100 kr. En vanlig vecka är
det 60 på Stryktipset och 64 på Europatipset. Lyfter jackpotten det med minst 20 kr säger
rådet "För nöjes skull" där det annars hade stått "Hoppa över". Trösklarna för vår egen
kupong är orörda, och måndagsrundan följer dem som förut. Det hände 3 av 22
Stryktipsomgångar 25 juli–19 december.

## Slutomsättningen (tp3, 2026-12-26)

En jackpot delas av alla som spelar, så rådet står och faller med slutomsättningen. Fram till
2026-12-26 var den medianen av tidigare omgångar, och appen räknade med 31 Mkr på omgång 4985
när försäljningen redan pekade mot omkring 50. Sista dygnet gäller nu takten: omsättningen nu
× medianen av hur mycket jämförbara omgångar vuxit från samma tid före stopp (samma dagtyp och
stopptid, 8 senaste). Medianfel i rullande backtest, gamla metoden → takten:

| Före stopp | Stryktipset | Europatipset | Topptipset |
|---|---|---|---|
| 24 timmar | 19 → 9 % | 17 → 13 % | 67 → 40 % |
| 3 timmar | 19 → 4 % | 18 → 7 % | 53 → 18 % |
| 20 minuter | 19 → 1 % | 18 → 3 % | 25 → 6 % |

På de åtta omgångarna med minst 12 Mkr i jackpot låg den gamla metoden 27 % för lågt tolv timmar
före stopp, takten 10 %. Underlaget är 17, 38 och omkring 255 omgångar. Takten läser bara
försäljningen, aldrig jackpotbeloppet, så grinden `JACKPOT_MODEL_MIN_N` är orörd. Frysningarna
använder samma prognos, så deras värderingsomsättning byter metod vid driftsättningen, precis
som när tp2 infördes.

## Radvalet är för försiktigt på 13 matcher (`x5-b512-djarvare`)

Med k = 0,5 väljer 512-systemet rader som är mer streckade än sin chans. På omgång 4985 var
en sådan rad värd 62 kr per 100 på toppnivån, mot 75 för en genomsnittlig rad i fältet. Radvalet
ändras inte heller av jackpotten: en större pott höjer alla raders värde lika mycket.

Med k = 0,3 (värdevikt 0,85) blir raderna lika streckade som sin chans. Räknat på samma omgång
vid 50 Mkr omsättning: väntat 95 i stället för 69 per 100 kr, men 0,5 i stället för 1,5 % chans
till 13 rätt. Omspel med samma radval:

| Omspel | 13 rätt, fick / väntat | Per 100 kr, k = 0,3 | Per 100 kr, k = 0,5 |
|---|---|---|---|
| 512 rader, tidiga odds (791 omg.) | 7 / 8,6 | 79 (38 utan topp 3) | 60 (33) |
| 5 000 rader, tidiga odds (791 omg.) | 43 / 43,3 | 118 (70) | 72 (61) |
| 5 000 rader, stängningsodds (329 omg.) | 9 / 8,3 | 135 (92) | 121 (81) |
| 20 000 rader, tidiga odds (791 omg.) | 91 / 109,5 | 79 (60) | 78 (65) |

Chansen stämmer med utfallet, men skillnaden i kronor ligger inom slumpen. Därför är k = 0,3 ett
testsystem och inte standard. Vid 512 rader väntas en full pott på omkring 190 omgångar, så
svaret kommer från måndagsrundans omspel och de lägre vinstnivåerna, inte från fullträffarna.

### "Större vinst" i byggaren (värdevikt 0,8, k = 0,4)

Ett mellanläge som Saman kan välja på 13 matcher sedan 2026-12-26. Räknat på omgång 4985
kl. 11:38 (512 rader, 48 Mkr väntad omsättning, alla 3^13 utfall för 13 rätt och 40 000
dragna utfall för resten):

| | Säkrare | Standard | Större vinst | Djärvare (test) |
|---|---|---|---|---|
| 13 rätt | 1,8 % | 1,3 % | 0,85 % | 0,3 % |
| Minst 10 rätt | 53 % | 52 % | 42 % | 28 % |
| Insatsen tillbaka eller mer | 7,9 % | 8,9 % | 8,6 % | 6,6 % |
| Minst 50 000 kr | 0,00 % | 0,06 % | 0,15 % | 0,21 % |
| Väntat per 100 kr | 57 | 72 | 87 | 125 |
| Typisk vinst vid 13 rätt | 7 900 | 11 600 | 19 400 | 79 000 |

Chansen att få insatsen tillbaka är alltså i stort sett densamma som för Standard, men mindre
av den går till vinster som delas av tusentals. Omspelet ovan ger 64 mot 60 per 100 kr med
tidiga odds och 185 mot 175 med stängningsodds, vilket ligger inom slumpen. Fullträffarna
blev 9 av 791 mot 14,8 väntade och 3 av 329 mot 2,6. Två andra radval prövades på samma
omgång. Tak på vinsten gav lägre återbetalning vid samma chans. P × (vinst + konstant) gav
mer av båda på papperet (0,76 % och 115 per 100 kr), men genom att blanda de mest spelade
raderna med extrema skrällar: insatsen kom tillbaka i 2,9 % av fallen i stället för 8,6, och
värdet vilar på rader där modellen är minst prövad. Det används inte. Raderna "liknande system har gett" visas bara för Standard, eftersom
det är Standard som är prövat.

## Spridda rader på 13 matcher (förval i byggaren sedan 2026-12-27)

Samans invändning efter omgång 4985: systemet hänger på för många exakta rätt. Det stämde.
De bästa raderna var för sig är nästan kopior av varandra. I 512 rader hade i snitt 3,8
matcher samma tecken på minst 95 % av raderna, och i det gamla Reducerat 5,8. Den spelade
kupongen på 4985 hade fyra sådana matcher och alla fyra missade, så 10 rätt var uteslutet.

`pool_v5.select_rows(..., distance=3)` tar fortfarande raderna i rangordning men hoppar över
varje rad som skiljer sig från en redan vald rad i färre än tre matcher. Modellen, vikterna
och rangordningen är desamma. Prövat på 876 omgångar (793 med tidiga odds, 83 med odds 20 min
före stopp), 512 rader, Standard (k = 0,5):

| | Täta rader | Avstånd 2 | Avstånd 3 | Gamla Reducerat |
|---|---|---|---|---|
| Minst 10 rätt | 52 % | 57 % | **71 %** | 60 % |
| Minst 11 rätt | 29 % | 32 % | **43 %** | 35 % |
| Minst 12 rätt | 9,9 % | 12,3 % | **12,1 %** | 13,8 % |
| 13 rätt, fick / väntat | 14 / 18,5 | 11 / 11,9 | **8 / 5,5** | 20 / – |
| Högst 7 rätt | 12,9 % | 8,7 % | **2,4 %** | 6,2 % |
| Matcher med ett tecken på minst 95 % | 3,8 | 2,5 | **1,0** | 5,8 |
| Insatsen tillbaka eller mer | 7,4 % | 8,2 % | **9,0 %** | 7,5 % |
| Per 100 kr (utan tre bästa) | 61 (33) | 64 (51) | **85 (42)** | 45 (35) |

Minst 10 och minst 11 rätt blev vanligare vid alla åtta prövade storlekar, 64–5 000 rader, för
både Standard och Säkrare. Modellens egen chans stämde: 74 % mot 70 % för minst 10 rätt på de
793 omgångarna och 76 % mot 76 % på de 83. **Priset är chansen till 13 rätt**, som faller till
ungefär en tredjedel (väntat 0,6 i stället för 2,1 % i provet). Skillnaden i kronor avgörs av
få omgångar och är inte belagd. På omgång 4985 hade kupongen fått 8 rätt i stället för 7 och
fortfarande 0 kr.

Två andra sätt prövades. Ett tak för hur stor andel av raderna ett tecken får ha gav färre av
allt (minst 10 rätt på 27 % av de 83 omgångarna vid tak 80 %), eftersom det tvingar in flera skrällar på samma rad.
Avstånd 2 ger en klart mindre effekt.

Topptipset betalar bara för 8 rätt. Där sänker spridningen bara chansen, så radvalet är orört.

- **Byggaren:** `spread=true` i `/api/system`. "Täta rader" är det gamla radvalet. Det gamla
  Reducerat erbjuds bara på Topptipset.
- **Spelrådet:** `poolrad-v3` räknar på den spridda kupongen på 13 matcher. Trösklarna är orörda.
- **Testsystem:** `x5-b512-spridd`, från 2026-12-27. De äldre nycklarna har kvar sitt radval.
- **Måndagsrundan:** facit för råden, jämförelsen med spelade kuponger och omspelet använder
  den spridda kupongen på 13 matcher.

Större vinst (k = 0,4) har inte prövats spridd på gamla omgångar, så där visas ingen historik.

## Testsystemen

| Nyckel | Spel | Vad |
|---|---|---|
| `x5-b256` | alla | standard och champion |
| `x5-b512` | alla | dubbel insats |
| `x5-b256-sakrare` | Topptipset | värdevikt 0,5 |
| `x4-b256-medel` | Topptipset | gamla modellen, referens |
| `x5-b512-spridd` | Stryk/Europa | appens förslag: minst tre matcher mellan två rader, från 2026-12-27 |
| `x5-b512-djarvare` | Stryk/Europa | värdevikt 0,85, från 2026-12-26 |
| `x5-b5000`, `x5-b5000-sakrare` | Stryk/Europa | andelsspel |
| `x5-b20000`, `x5-b39366` | Stryk/Europa | andelsspel, max |

De fryses 180 och 20 minuter före stopp. Löftet (chans, typisk vinst, väntat tillbaka)
sparas samtidigt i `pool_system_forecast`. Alla äldre system är pensionerade
(`RETIRED_2026_12_22`), och deras rader ligger kvar orörda. mathmax-v4, som väntade på
granskning, startas aldrig.

"Vilket system tjänade mest" kräver tusentals omgångar. "Höll löftet" går att bedöma på
några tiotal, och det är frågan som måndagsrundan ställer.

## Måndagsrundan

`com.saman.spelkompisen.mandag` kör `cli.py mandag` måndagar 08:00.

1. **Rapporten** (`pool_mandag.build`) räknas ur databasen: testsystemen mot sina löften,
   spelråden mot utfallet, spelade kuponger bredvid standardsystemet, kryss, slutstreck
   och jackpotregel var för sig, och ett omspel av 120 dagar med andra värdevikter.
   En justering flaggas bara när måttet ligger utanför slumpen (z minst 2,5).
2. **Analysen** (`mandag_analys.kor`) är en Claude-session som läser rapporten, prövar
   två eller tre egna frågor och föreslår noll till tre justeringar. Den får bara läsa:
   `cli.py mandag-sql` (SELECT, högst 200 rader) och `cli.py mandag-omspel` (gamla
   omgångar med andra reglage). Den ändrar ingen kod och inga inställningar.

Filerna ligger i `backend/data/mandag/` och hamnar aldrig i git, eftersom de innehåller
spelade kuponger. De visas i Historik (`GET /api/pool/mandag`).

Kör om för hand:

```bash
cd backend && .venv/bin/python -B cli.py mandag
```

Pröva reglage:

```bash
cd backend && .venv/bin/python -B cli.py mandag-omspel --spel 8 --k 0.5,0.75 --krympning 0.1,0.2
```

## Regler

- Konstanterna är låsta under `MODEL_VERSION`. Nya värden ger ny version och nya
  `config_key`:er, aldrig en ändring i `pool-x5-v1`.
- En justering kräver minst 100 omgångar i omspelet, t minst 2,5 på skillnaden i värde,
  och ett utfall som inte pekar åt andra hållet.
- Lägre k och lägre krympning ser alltid bättre ut i "värt" men lovar mer än de ger. De
  får prövas som testsystem, men blir aldrig standard på omspelet ensamt.
- Tabellen i `pool_rad.HISTORY` är omspel i efterhand, inte spelade kuponger. Texten till
  användaren ska säga det.
