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

## Spelråden (`poolrad-v1`)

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

## Testsystemen

| Nyckel | Spel | Vad |
|---|---|---|
| `x5-b256` | alla | standard och champion |
| `x5-b512` | alla | dubbel insats |
| `x5-b256-sakrare` | Topptipset | värdevikt 0,5 |
| `x4-b256-medel` | Topptipset | gamla modellen, referens |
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
