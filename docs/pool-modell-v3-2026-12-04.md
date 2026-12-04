# Poolmodell v3 (`pool-x3-v1`) — modellbyte 2026-12-04

**Beslut (Saman 2026-12-04):** Byt direkt till modell v3 (`pool-x3-v1`) i både UI-byggaren, PH3-frysningen, maxtesterna och agentens facitsida, med skarp kohortgräns så all historik från Generation 2 (`dr1` / `ph5-v4` / `reducedmax-v2` / `mathmax-v2`) sparas oförändrad som arkiv.

## Bakgrund (obduktion av 40 avgjorda 13-matchsomgångar + 2 120 historiska omgångar)
1. **Hårt 4-helgarderingslås (`EV_UNIVERSE_CAP = 60 000`)**: `ev_candidate_signs` tillät max 4 helgarderingar (`2^9 · 3^4 = 41 472`) och tvingade 4,8–5,6 matcher/omgång till `12`-halvgarderingar (0 % X). 50–52 % av alla stommissar i 256–5 000 kr var `X` (`12 → X`).
2. **Kryss-svält i rankningen (`p^2 / q`)**: `dr1-b256-medel` hade 1,01 X/rad och `reducedmax-v2` (20 000 kr) bara 2,05 X/rad mot verkliga **3,27 X/omgång** (24,6 % X).
3. **Tvångsspik av svaga värdeskrällar i `mathmax-v2`**: `anchor_score` valde `best_sign` på värdescore i stället för ren sannolikhet, vilket spikade `< 50 %`-tecken (träff 30–35 %) och orsakade 60 % av alla `mathmax`-missar på X.
4. **Diskret X-skydd (`total_line <= 2.25`)**: blint mot Kambi 2,5-linor med låga Under-odds; byts till `draw_risk_context_v3` (implicerad måltotal $\hat{\mu} \le 2{,}30$).
5. **Delad sannolikhetsbas**: `_rank_ev_rows` använde `svs` medan övriga byggaren använde `sharp` först; enas nu på skarpast först.

## Vad som ändras i `pool-x3-v1`
- **13-matchsspel (`n > 8`):** beam-search över **hela $3^{13}$** (inget 4-helgarderingslås), mjukare exponent `k = 1.6·(1−vw)`, mild X-balansering (`+0.14` log-bonus per X), enhetlig sharp-först bas, `draw_risk_context_v3`.
- **8-matchsspel (`n <= 8`):** redan fullt $3^8$, mjuk `k = 1.8·(1−vw)`, halv X-balansering (`+0.07`), `draw_risk_context_v3`.
- **`mathmax-v3` (39 366 rader):** spikar väljs på ren sannolikhet först (aldrig värdeskräll), skyddade X-matcher undviks som spik, och halvgarderingen inkluderar alltid `X` när `P(X) ≥ 0,26` eller skyddad.

## Bevarad historik (nyckelbyte 2026-12-04)
- **Pensionerade (Generation 2, t.o.m. Stryktipset 4981 / Europatipset 2630):** `dr1-b256-medel`, `dr1-b256-saker`, `dr1-b512-medel`, `ph5-v4-dr1-b5000-*`, `reducedmax-v2-dr1-b20000-*`, `mathmax-v2-dr1-b39366-*`.
- **Nya aktiva (Generation 3, från 2026-12-04):** `x3-b256-medel` (ny champion), `x3-b256-saker`, `x3-b512-medel`, `ph5-v5-x3-b5000-*`, `reducedmax-v3-x3-b20000-*`, `mathmax-v3-x3-b39366-*`.
- **Agentens facitsida (`spelai/frysning.py`):** `STANDARD_CONFIGS` pekar på `x3`-nycklarna (`standard:x3-*`).
