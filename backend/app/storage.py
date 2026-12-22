"""SQLite-lagring av snapshots.

Varje gång vi pollar Svenska Spel sparar vi ett "snapshot" per utfall.
Det gör att vi kan rita oddsrörelse och streckrörelse över tid fram till
matchstart — själva kärnan i att upptäcka tecken som stärks sent.

Tabeller
--------
draws       : en rad per (product, draw_number) vi sett
snapshots   : en rad per (draw, event, sign, mättidpunkt)
"""
from __future__ import annotations

import contextlib
import datetime as dt
import hashlib
import json
import os
import sqlite3
from pathlib import Path
from typing import Optional

from .svenskaspel import Draw

# `SPELKOMPISEN_DB` sätts av tools/kontroll.sh till en temporär fil, så att en
# testkörning i serverns arbetskopia (pre-push-hooken) aldrig öppnar
# produktionsdatabasen. Tre testmoduler gjorde det via Storage() före
# 2026-09-24. Launchd-jobben och API:t sätter aldrig variabeln.
def _utc_time(value) -> Optional[dt.datetime]:
    """ISO-tid som UTC. Databasen blandar `Z`, `+00:00` och mikrosekunder;
    tider jämförs därför som tider, aldrig som strängar."""
    if not value:
        return None
    try:
        parsed = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt.timezone.utc)
    return parsed.astimezone(dt.timezone.utc)


PROD_DB = Path(__file__).resolve().parent.parent / "data" / "stryktips.db"
DEFAULT_DB = Path(os.environ.get("SPELKOMPISEN_DB") or PROD_DB)


def _guard_tests_against_prod(path: Path, read_only: bool) -> None:
    """Säkerhetsspärr (nattpasset 2026-11-30, WP-B): en testkörning får aldrig
    öppna produktionsdatabasen skrivbar. `tools/kontroll.sh` sätter
    SPELKOMPISEN_DB; den som kör `unittest discover` utan den stoppas här i
    stället för att skriva i stryktips.db."""
    import sys
    if read_only or "unittest" not in sys.modules:
        return
    # Bara när processen ÄR en testkörning (python -m unittest / pytest / en
    # testfil), aldrig för att ett bibliotek råkar ha importerat unittest.
    main = sys.modules.get("__main__")
    spec = getattr(getattr(main, "__spec__", None), "name", "") or ""
    argv0 = Path(sys.argv[0]).name if sys.argv and sys.argv[0] else ""
    if not (spec.startswith("unittest") or "pytest" in sys.modules
            or argv0.startswith("test_") or argv0 in ("unittest", "__main__.py")):
        return
    if os.environ.get("SPELKOMPISEN_ALLOW_PROD_IN_TESTS") == "1":
        return
    try:
        same = path.resolve() == PROD_DB.resolve()
    except OSError:
        return
    if same:
        raise RuntimeError(
            "Testkörning mot produktionsdatabasen stoppad — kör tools/kontroll.sh "
            "eller sätt SPELKOMPISEN_DB=$(mktemp -d)/t.db")

RESULT_STATS_SCHEMA = """
-- Providerstatistik hålls skild från resultatets identitet. En match kan ha
-- observationer från flera källor. Läsningen väljer ett komplett xG-par och
-- ett komplett hörnpar var för sig enligt en versionsstyrd providerordning.
-- Därmed blandas aldrig hem/borta inom samma statistikfamilj och
-- `oddset_results.source` fortsätter enbart betyda resultatkälla.
CREATE TABLE IF NOT EXISTS oddset_result_stats (
    league             TEXT NOT NULL,
    date               TEXT NOT NULL,
    home               TEXT NOT NULL,
    away               TEXT NOT NULL,
    provider           TEXT NOT NULL,
    provider_event_id  TEXT,
    -- Observationstid hör till statistikfamiljen, inte provider-raden som
    -- helhet. xG och hörnor kan kompletteras vid olika hämtningar.
    xg_observed_at      TEXT,
    corners_observed_at TEXT,
    match_start_at     TEXT,
    final_home_score   INTEGER,
    final_away_score   INTEGER,
    xg_h               REAL,
    xg_a               REAL,
    cor_h              REAL,
    cor_a              REAL,
    PRIMARY KEY (league, date, home, away, provider)
);
CREATE INDEX IF NOT EXISTS idx_oddset_result_stats_provider
    ON oddset_result_stats (provider, league, date);
"""

PREDICTION_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_prediction_capture (
    match_id       TEXT NOT NULL,
    horizon        TEXT NOT NULL,          -- h24 | h3 | m20
    tier           TEXT NOT NULL,          -- sharp | model
    signal_version TEXT NOT NULL,
    base_version   TEXT NOT NULL,
    match_start    TEXT NOT NULL,
    target_at      TEXT NOT NULL,
    captured_at    TEXT NOT NULL,
    offset_minutes REAL NOT NULL,          -- faktisk tid kvar till avspark
    delay_minutes  REAL NOT NULL,          -- hur sent efter nominell horisont
    row_count      INTEGER NOT NULL,
    PRIMARY KEY (match_id, horizon, tier, signal_version)
);

CREATE TABLE IF NOT EXISTS oddset_prediction_log (
    match_id       TEXT NOT NULL,
    horizon        TEXT NOT NULL,
    tier           TEXT NOT NULL,
    market         TEXT NOT NULL,
    sign           TEXT NOT NULL,
    line           REAL,
    line_key       INTEGER NOT NULL,
    league         TEXT,
    description    TEXT,
    match_start    TEXT NOT NULL,
    target_at      TEXT NOT NULL,
    captured_at    TEXT NOT NULL,
    offset_minutes REAL NOT NULL,
    fair_prob      REAL NOT NULL,
    fair_source    TEXT NOT NULL,           -- pinnacle | derived | model
    fair_available INTEGER NOT NULL,
    fair_fresh     INTEGER NOT NULL,
    model_anchored INTEGER,
    book           TEXT,
    book_odds      REAL,
    book_available INTEGER NOT NULL,
    book_fresh     INTEGER NOT NULL,
    edge           REAL,
    eligible       INTEGER NOT NULL,        -- får ingå i signalutvärdering
    is_flag        INTEGER NOT NULL,        -- förregistrerad regel vid capture
    signal_version TEXT NOT NULL,
    base_version   TEXT NOT NULL,
    git_hash       TEXT,
    closing_fair   REAL,
    closing_odds   REAL,
    closing_line   REAL,
    line_delta     REAL,
    line_move_score REAL,
    closing_note   TEXT,
    PRIMARY KEY (match_id, horizon, tier, market, sign, signal_version)
);
CREATE INDEX IF NOT EXISTS idx_prediction_open
    ON oddset_prediction_log (match_start, closing_fair, closing_note);
CREATE INDEX IF NOT EXISTS idx_prediction_group
    ON oddset_prediction_log (tier, league, market, signal_version, is_flag);

CREATE TABLE IF NOT EXISTS oddset_prediction_group_state (
    tier           TEXT NOT NULL,
    league         TEXT NOT NULL,
    market         TEXT NOT NULL,
    signal_version TEXT NOT NULL,
    status         TEXT NOT NULL DEFAULT 'amber',
    candidate_at   TEXT,
    green_at       TEXT,
    PRIMARY KEY (tier, league, market, signal_version)
);
"""

ABSENCE_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_absence_capture (
    match_id        TEXT NOT NULL,
    captured_at     TEXT NOT NULL,
    provider        TEXT NOT NULL,
    status          TEXT NOT NULL CHECK (status IN ('observed', 'unavailable')),
    source_event_id TEXT,
    match_start     TEXT,
    confirmed       INTEGER NOT NULL,
    payload_hash    TEXT NOT NULL,
    home_missing    INTEGER NOT NULL,
    away_missing    INTEGER NOT NULL,
    missing_count   INTEGER NOT NULL,
    PRIMARY KEY (match_id, captured_at, provider)
);
CREATE INDEX IF NOT EXISTS idx_absence_capture_match
    ON oddset_absence_capture (match_id, captured_at);

CREATE TABLE IF NOT EXISTS oddset_absence_player (
    match_id        TEXT NOT NULL,
    captured_at     TEXT NOT NULL,
    provider        TEXT NOT NULL,
    side            TEXT NOT NULL CHECK (side IN ('home', 'away')),
    player_key      TEXT NOT NULL,
    player_id       TEXT,
    name            TEXT NOT NULL,
    position        TEXT,
    reason_code     INTEGER,
    reason          TEXT,
    description     TEXT,
    expected_end    TEXT,
    appearances     INTEGER,
    rating          REAL,
    PRIMARY KEY (match_id, captured_at, provider, side, player_key)
);
CREATE INDEX IF NOT EXISTS idx_absence_player_identity
    ON oddset_absence_player (player_id, captured_at);
"""

ELO_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_elo_capture (
    captured_at   TEXT PRIMARY KEY,
    requested_date TEXT NOT NULL,
    source        TEXT NOT NULL,
    payload_hash  TEXT NOT NULL,
    row_count     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_elo_capture_current
    ON oddset_elo_capture (source, captured_at);

CREATE TABLE IF NOT EXISTS oddset_elo_rating (
    captured_at TEXT NOT NULL,
    club_key    TEXT NOT NULL,
    club_raw    TEXT NOT NULL,
    country     TEXT,
    level       INTEGER,
    elo         REAL NOT NULL,
    valid_from  TEXT,
    valid_to    TEXT,
    PRIMARY KEY (captured_at, club_key)
);
CREATE INDEX IF NOT EXISTS idx_elo_rating_club
    ON oddset_elo_rating (club_key, captured_at);

CREATE TABLE IF NOT EXISTS oddset_elo_history (
    club_key         TEXT NOT NULL,
    valid_from       TEXT NOT NULL,
    valid_to         TEXT NOT NULL,
    club_raw         TEXT NOT NULL,
    country          TEXT NOT NULL,
    level            INTEGER,
    elo              REAL NOT NULL,
    first_fetched_at TEXT NOT NULL,
    last_fetched_at  TEXT NOT NULL,
    PRIMARY KEY (club_key, valid_from)
);
CREATE INDEX IF NOT EXISTS idx_elo_history_asof
    ON oddset_elo_history (valid_from, valid_to, club_key);
"""

V2_FEATURE_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_v2_feature_capture (
    match_id            TEXT NOT NULL,
    horizon             TEXT NOT NULL,
    model_signal_version TEXT NOT NULL,
    feature_version     TEXT NOT NULL,
    captured_at         TEXT NOT NULL,
    match_start         TEXT NOT NULL,
    capture_mode        TEXT NOT NULL,       -- live | reconstructed
    payload_hash        TEXT NOT NULL,
    payload_json        TEXT NOT NULL,
    created_at          TEXT NOT NULL,
    PRIMARY KEY (match_id, horizon, model_signal_version, feature_version)
);
CREATE INDEX IF NOT EXISTS idx_v2_feature_version
    ON oddset_v2_feature_capture (feature_version, captured_at, match_id);
"""

V22_SHADOW_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_v22_shadow_capture (
    match_id             TEXT NOT NULL,
    horizon              TEXT NOT NULL,
    shadow_version       TEXT NOT NULL,
    feature_version      TEXT NOT NULL,
    sharp_signal_version TEXT NOT NULL,
    model_signal_version TEXT NOT NULL,
    league               TEXT NOT NULL,
    match_start          TEXT NOT NULL,
    target_at            TEXT NOT NULL,
    captured_at          TEXT NOT NULL,
    offset_minutes       REAL NOT NULL,
    delay_minutes        REAL NOT NULL,
    state                TEXT NOT NULL,
    eligible             INTEGER NOT NULL,
    fallback_reason      TEXT NOT NULL,
    issues_json          TEXT NOT NULL,
    sharp_p1             REAL,
    sharp_px             REAL,
    sharp_p2             REAL,
    v22_p1               REAL,
    v22_px               REAL,
    v22_p2               REAL,
    feature_payload_hash TEXT NOT NULL,
    created_at           TEXT NOT NULL,
    PRIMARY KEY (match_id, horizon, shadow_version)
);
CREATE INDEX IF NOT EXISTS idx_v22_shadow_version
    ON oddset_v22_shadow_capture
       (shadow_version, league, horizon, captured_at, match_id);
"""

TEAM_EVENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_sofa_team (
    team_id           INTEGER PRIMARY KEY,
    team_key          TEXT NOT NULL,
    name              TEXT NOT NULL,
    country_code      TEXT,
    sport             TEXT NOT NULL,
    venue_id          INTEGER,
    venue_name        TEXT,
    venue_city        TEXT,
    venue_lat         REAL,
    venue_lon         REAL,
    first_seen_at     TEXT NOT NULL,
    last_seen_at      TEXT NOT NULL,
    detail_fetched_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sofa_team_key
    ON oddset_sofa_team (team_key, team_id);

CREATE TABLE IF NOT EXISTS oddset_sofa_team_scope (
    team_id       INTEGER NOT NULL,
    league        TEXT NOT NULL,
    season_id     INTEGER NOT NULL,
    first_seen_at TEXT NOT NULL,
    last_seen_at  TEXT NOT NULL,
    PRIMARY KEY (team_id, league, season_id)
);
CREATE INDEX IF NOT EXISTS idx_sofa_team_scope_league
    ON oddset_sofa_team_scope (league, season_id, team_id);

CREATE TABLE IF NOT EXISTS oddset_sofa_team_event_capture (
    team_id         INTEGER NOT NULL,
    captured_at     TEXT NOT NULL,
    policy_version  TEXT NOT NULL,
    page_count      INTEGER NOT NULL,
    raw_event_count INTEGER NOT NULL,
    event_count     INTEGER NOT NULL,
    oldest_start    TEXT,
    newest_start    TEXT,
    payload_hash    TEXT NOT NULL,
    PRIMARY KEY (team_id, captured_at)
);
CREATE INDEX IF NOT EXISTS idx_sofa_team_event_capture_latest
    ON oddset_sofa_team_event_capture (team_id, captured_at);

CREATE TABLE IF NOT EXISTS oddset_sofa_team_event (
    event_id             INTEGER PRIMARY KEY,
    start_at             TEXT NOT NULL,
    status               TEXT NOT NULL,
    home_team_id         INTEGER NOT NULL,
    away_team_id         INTEGER NOT NULL,
    tournament_id        INTEGER,
    unique_tournament_id INTEGER,
    tournament_name      TEXT,
    tournament_slug      TEXT,
    country_code         TEXT,
    home_score           INTEGER,
    away_score           INTEGER,
    first_seen_at        TEXT NOT NULL,
    last_seen_at         TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sofa_team_event_home
    ON oddset_sofa_team_event (home_team_id, start_at);
CREATE INDEX IF NOT EXISTS idx_sofa_team_event_away
    ON oddset_sofa_team_event (away_team_id, start_at);
CREATE INDEX IF NOT EXISTS idx_sofa_team_event_pit
    ON oddset_sofa_team_event (first_seen_at, start_at);

-- PIT-förändringsserie för avsparkstid (granskningsfix F5a 2026-07-26):
-- upserten ovan skriver över start_at vid ombokning, så en as-of-läsning
-- behöver tiden SOM DEN VAR KÄND vid as_of. En rad per observerad ändring.
CREATE TABLE IF NOT EXISTS oddset_sofa_team_event_start (
    event_id INTEGER NOT NULL,
    start_at TEXT NOT NULL,
    seen_at  TEXT NOT NULL,
    PRIMARY KEY (event_id, seen_at)
);
"""

# PH1 (2026-07-24): immutable settlementlager för poolspelen. Append-once:
# första lyckade settlement-läsningen är kanon (payload_hash), avvikande
# omhämtningar loggas som divergens i pool_backfill_log utan overwrite.
# Kohort (observed_pit/final_only) lagras INTE här — den stämplas i PH2.
POOL_SETTLEMENT_SCHEMA = """
CREATE TABLE IF NOT EXISTS pool_draw_settlement (
    product        TEXT NOT NULL,
    draw_number    INTEGER NOT NULL,
    draw_state     TEXT NOT NULL,
    reg_close_time TEXT,
    net_sale       REAL,
    row_price      REAL,
    n_events       INTEGER,
    n_cancelled    INTEGER NOT NULL DEFAULT 0,
    product_name   TEXT,
    source_version TEXT NOT NULL,
    payload_hash   TEXT NOT NULL,
    fetched_at     TEXT NOT NULL,
    PRIMARY KEY (product, draw_number)
);

CREATE TABLE IF NOT EXISTS pool_event_settlement (
    product        TEXT NOT NULL,
    draw_number    INTEGER NOT NULL,
    event_number   INTEGER NOT NULL,
    description    TEXT,
    home           TEXT,
    away           TEXT,
    match_start    TEXT,
    outcome        TEXT,
    cancelled      INTEGER NOT NULL DEFAULT 0,
    streck_one     INTEGER,
    streck_x       INTEGER,
    streck_two     INTEGER,
    start_odds_one REAL,
    start_odds_x   REAL,
    start_odds_two REAL,
    PRIMARY KEY (product, draw_number, event_number)
);

CREATE TABLE IF NOT EXISTS pool_payout_tier (
    product     TEXT NOT NULL,
    draw_number INTEGER NOT NULL,
    tier_name   TEXT NOT NULL,
    correct     INTEGER,
    winners     INTEGER,
    amount      REAL,
    PRIMARY KEY (product, draw_number, tier_name)
);

CREATE TABLE IF NOT EXISTS pool_backfill_log (
    product      TEXT NOT NULL,
    draw_number  INTEGER NOT NULL,
    attempted_at TEXT NOT NULL,
    status       TEXT NOT NULL,
    detail       TEXT,
    -- Tidigaste meningsfulla omprövning, härledd ur draw-payloaden (2026-08-08).
    -- NULL = ingen åsikt, då gäller settle_recent:s fasta backoff.
    retry_after  TEXT,
    PRIMARY KEY (product, draw_number, attempted_at)
);
CREATE INDEX IF NOT EXISTS idx_pool_backfill_latest
    ON pool_backfill_log (product, draw_number, attempted_at DESC);
"""

# PH2/PH3 (2026-07-24): PIT-dataset + systemledger för poolspelen.
# pool_draw_snapshot är den FRAMÅTRIKTADE omsättnings-/jackpottserien
# (fanns inte historiskt — turnover_asof är därför null för äldre omgångar).
# pool_pit_* fryser features per omgång/horisont ur snapshots-kohorten
# (observed_pit ENBART — final_only har per definition inga horisonter).
# pool_system_ledger fryser byggarens konkreta förslag före spelstopp
# (förregistrerad benchmarkmatris) och settlas mot pool_draw_settlement.
POOL_PIT_SCHEMA = """
CREATE TABLE IF NOT EXISTS pool_draw_snapshot (
    product     TEXT NOT NULL,
    draw_number INTEGER NOT NULL,
    fetched_at  TEXT NOT NULL,
    net_sale    REAL,
    jackpot     REAL,
    jackpot_source TEXT NOT NULL DEFAULT 'missing',
    PRIMARY KEY (product, draw_number, fetched_at)
);

-- Presence-ledger: en rad per lyckad källäsning och event, även när pris/
-- streck INTE ändrades. snapshots/sharp_snapshots fortsätter vara kompakta
-- förändringsserier; den här tabellen är observationsklockan för PIT.
CREATE TABLE IF NOT EXISTS pool_market_capture (
    product         TEXT NOT NULL,
    draw_number     INTEGER NOT NULL,
    source          TEXT NOT NULL CHECK (source IN ('svs', 'sharp')),
    event_number    INTEGER NOT NULL,
    fetched_at      TEXT NOT NULL,
    status          TEXT NOT NULL,
    odds_complete   INTEGER NOT NULL,
    streck_complete INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (product, draw_number, source, event_number, fetched_at)
);
CREATE INDEX IF NOT EXISTS idx_pool_market_capture_asof
    ON pool_market_capture
       (product, draw_number, source, event_number, fetched_at DESC);

-- MATCHARENS AVSLAG (2026-09-14, beslut e): närmaste Pinnacle-kandidat med
-- sidopoäng när poolmatcharen sa not_listed. Gör klassen "Pinnacles namnform
-- okänd" i täckningsrapporten mätbar. Diagnostik: ingår i INGEN serie, läses
-- aldrig av byggare, PIT eller UI-tips. En rad per (event, kandidat), räknar
-- hur många varv kandidaten var närmast.
CREATE TABLE IF NOT EXISTS pool_match_diagnostic (
    product        TEXT NOT NULL,
    draw_number    INTEGER NOT NULL,
    event_number   INTEGER NOT NULL,
    svs_home       TEXT,
    svs_away       TEXT,
    match_start    TEXT,
    cand_home      TEXT NOT NULL,
    cand_away      TEXT NOT NULL,
    cand_start     TEXT,
    side_home      REAL,
    side_away      REAL,
    score          REAL,
    swapped        INTEGER NOT NULL DEFAULT 0,
    first_seen_at  TEXT NOT NULL,
    last_seen_at   TEXT NOT NULL,
    n_seen         INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (product, draw_number, event_number, cand_home, cand_away)
);

CREATE TABLE IF NOT EXISTS pool_pit_draw_features (
    product         TEXT NOT NULL,
    draw_number     INTEGER NOT NULL,
    horizon         TEXT NOT NULL,
    feature_version TEXT NOT NULL,
    cohort          TEXT NOT NULL,
    asof            TEXT NOT NULL,
    computed_at     TEXT NOT NULL,
    n_events        INTEGER,
    n_covered_svs   INTEGER,
    n_covered_sharp INTEGER,
    n_covered_streck INTEGER,
    entropy_folk    REAL,
    entropy_market  REAL,
    favorite_pressure REAL,
    difficulty      REAL,
    turnover_asof   REAL,
    jackpot_asof    REAL,
    timing_policy   TEXT,
    PRIMARY KEY (product, draw_number, horizon, feature_version)
);

CREATE TABLE IF NOT EXISTS pool_pit_match_features (
    product         TEXT NOT NULL,
    draw_number     INTEGER NOT NULL,
    horizon         TEXT NOT NULL,
    event_number    INTEGER NOT NULL,
    feature_version TEXT NOT NULL,
    asof            TEXT NOT NULL,
    svs_lag_min     REAL,
    sharp_lag_min   REAL,
    svs_eligible    INTEGER NOT NULL DEFAULT 0,
    sharp_eligible  INTEGER NOT NULL DEFAULT 0,
    p_svs_1 REAL, p_svs_x REAL, p_svs_2 REAL,
    p_sharp_1 REAL, p_sharp_x REAL, p_sharp_2 REAL,
    streck_1 INTEGER, streck_x INTEGER, streck_2 INTEGER,
    move_svs_pp_1 REAL, move_svs_pp_x REAL, move_svs_pp_2 REAL,
    move_sharp_pp_1 REAL, move_sharp_pp_x REAL, move_sharp_pp_2 REAL,
    gap_1 REAL, gap_x REAL, gap_2 REAL,
    reversal_sign   TEXT,
    PRIMARY KEY (product, draw_number, horizon, event_number, feature_version)
);

-- pit-total-v1 (2026-09-02): Pinnacles huvudtotal per poolmatch vid samma
-- horisonter som pit-v4, byggd ur sharp_total_snapshots (förändringsserie
-- sedan 2026-08-31) och pool_market_capture (presence). En SYSKONSERIE med
-- egen version: pit-v4:s datagenererande process rörs inte, så PH4:s
-- Stryk-/Europa-grindar fortsätter fyllas under sin egen version. Aldrig
-- bakfylld; en horisont utan capture får ingen rad. NULL = oobserverad.
CREATE TABLE IF NOT EXISTS pool_pit_total_features (
    product         TEXT NOT NULL,
    draw_number     INTEGER NOT NULL,
    horizon         TEXT NOT NULL,
    event_number    INTEGER NOT NULL,
    feature_version TEXT NOT NULL,
    asof            TEXT NOT NULL,
    computed_at     TEXT NOT NULL,
    total_lag_min   REAL,
    total_eligible  INTEGER NOT NULL DEFAULT 0,
    line            REAL,
    over_odds       REAL,
    under_odds      REAL,
    p_over          REAL,
    p_under         REAL,
    PRIMARY KEY (product, draw_number, horizon, event_number, feature_version)
);

CREATE TABLE IF NOT EXISTS pool_system_ledger (
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    horizon       TEXT NOT NULL,
    config_key    TEXT NOT NULL,
    frozen_at     TEXT NOT NULL,
    lag_min       REAL NOT NULL,
    timely        INTEGER NOT NULL,
    code_version  TEXT NOT NULL,
    budget        REAL NOT NULL,
    strategy      TEXT NOT NULL,
    value_weight  REAL NOT NULL,
    row_price     REAL,
    n_rows        INTEGER NOT NULL,
    cost_kr       REAL NOT NULL,
    events_order  TEXT NOT NULL,
    rows_text     TEXT NOT NULL,
    rows_hash     TEXT NOT NULL,
    n_events_covered INTEGER,
    turnover_used REAL,
    turnover_basis TEXT,
    jackpot_used  REAL,
    jackpot_source TEXT NOT NULL DEFAULT 'missing',
    build_note    TEXT,
    settled_at    TEXT,
    correct_max   INTEGER,
    correct_dist  TEXT,
    payout_kr     REAL,
    published_payout_kr REAL,
    payout_complete INTEGER,
    settlement_version TEXT,
    roi           REAL,
    settle_note   TEXT,
    PRIMARY KEY (product, draw_number, horizon, config_key)
);
CREATE INDEX IF NOT EXISTS idx_pool_system_open
    ON pool_system_ledger (settled_at, product, draw_number);
-- LÖFTET bakom varje x5-frysning (2026-12-22): vad modellen väntade sig när
-- systemet frystes, så att måndagsrundan kan jämföra lovat med utfall.
-- `model_json` = per match [sannolikhet, streck nu, väntat slutstreck].
-- Append-once med samma nyckel som pool_system_ledger.
CREATE TABLE IF NOT EXISTS pool_system_forecast (
    product         TEXT NOT NULL,
    draw_number     INTEGER NOT NULL,
    horizon         TEXT NOT NULL,
    config_key      TEXT NOT NULL,
    model_version   TEXT NOT NULL,
    frozen_at       TEXT NOT NULL,
    minutes_left    REAL NOT NULL,
    p_full          REAL,
    typical_win_kr  REAL,
    expected_kr     REAL,
    cost_kr         REAL NOT NULL,
    model_json      TEXT NOT NULL,
    PRIMARY KEY (product, draw_number, horizon, config_key)
);

-- VERKLIGT SPELADE KUPONGER (2026-07-25). Skild från pool_system_ledger med
-- avsikt: ledgern innehåller KONTRAFAKTISKA benchmarksystem som aldrig lämnades
-- in, och därför späds deras vinst ut mot observerad nivåpott. En kupong Saman
-- faktiskt spelat ligger redan i potten — SvS publicerade belopp per vinnare
-- inkluderar honom. Utdelningen är alltså `andel_rader_på_nivån × publicerat
-- belopp`, RAKT, utan utspädningskorrigering. Att blanda de två hade gett fel
-- siffra i båda riktningarna.
CREATE TABLE IF NOT EXISTS pool_played_coupon (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    played_at     TEXT NOT NULL,
    label         TEXT,
    build_kind    TEXT,                -- värderader | reducerat | garanti | ...
    strategy      TEXT,
    value_weight  REAL,
    budget        REAL,
    row_price     REAL NOT NULL,
    n_rows        INTEGER NOT NULL,
    cost_kr       REAL NOT NULL,
    events_order  TEXT NOT NULL,       -- eventnummer i radernas ordning
    rows_text     TEXT NOT NULL,       -- en rad per spelrad, tecken utan skiljetecken
    rows_hash     TEXT NOT NULL,
    code_version  TEXT,
    note          TEXT,
    settled_at    TEXT,
    correct_max   INTEGER,
    correct_dist  TEXT,
    payout_kr     REAL,
    payout_complete INTEGER,
    roi           REAL,
    settle_note   TEXT,
    UNIQUE (product, draw_number, rows_hash)
);
CREATE INDEX IF NOT EXISTS idx_pool_played_open
    ON pool_played_coupon (settled_at, product, draw_number);
"""

# Förregistrerat pool-strength-shadow: Pinnacle som baslinje mot små linjära
# blandningar med målmodellens lagstyrka. En rad per poolmatch och fast
# horisont, även när den inte är eligible, så täckningsbortfall förblir synligt.
POOL_STRENGTH_SHADOW_SCHEMA = """
CREATE TABLE IF NOT EXISTS pool_strength_shadow_capture (
    product              TEXT NOT NULL,
    draw_number          INTEGER NOT NULL,
    horizon              TEXT NOT NULL,
    event_number         INTEGER NOT NULL,
    shadow_version       TEXT NOT NULL,
    model_signal_version TEXT NOT NULL,
    captured_at          TEXT NOT NULL,
    target_at            TEXT NOT NULL,
    delay_min            REAL NOT NULL,
    match_start          TEXT,
    league_raw           TEXT,
    league               TEXT,
    home                 TEXT,
    away                 TEXT,
    eligible             INTEGER NOT NULL DEFAULT 0,
    issue                TEXT,
    p_sharp_1 REAL, p_sharp_x REAL, p_sharp_2 REAL,
    p_model_1 REAL, p_model_x REAL, p_model_2 REAL,
    p_blend10_1 REAL, p_blend10_x REAL, p_blend10_2 REAL,
    p_blend20_1 REAL, p_blend20_x REAL, p_blend20_2 REAL,
    PRIMARY KEY
      (product, draw_number, horizon, event_number, shadow_version)
);
CREATE INDEX IF NOT EXISTS idx_pool_strength_shadow_report
    ON pool_strength_shadow_capture
       (shadow_version, product, horizon, eligible, captured_at);
"""

# Live-radar (2026-07-25): observerade, kumulativa matchstats i shadow mode.
# Tabellen lagrar källobservationer, inte spelrekommendationer. Signalen kan
# därmed ändras/versioneras och utvärderas i efterhand utan att rådata skrivs om.
LIVE_RADAR_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_live_capture (
    event_id          INTEGER NOT NULL,
    captured_at       TEXT NOT NULL,
    capture_version   TEXT NOT NULL,
    league            TEXT NOT NULL,
    tournament        TEXT,
    home              TEXT NOT NULL,
    away              TEXT NOT NULL,
    start_at          TEXT,
    status            TEXT NOT NULL,
    minute            INTEGER,
    home_score        INTEGER NOT NULL,
    away_score        INTEGER NOT NULL,
    xg_home           REAL,
    xg_away           REAL,
    big_chances_home  INTEGER,
    big_chances_away  INTEGER,
    shots_home        INTEGER,
    shots_away        INTEGER,
    shots_on_home     INTEGER,
    shots_on_away     INTEGER,
    shots_inside_home INTEGER,
    shots_inside_away INTEGER,
    touches_box_home  INTEGER,
    touches_box_away  INTEGER,
    corners_home      INTEGER,
    corners_away      INTEGER,
    radar_version     TEXT,              -- koden som producerade raden
    PRIMARY KEY (event_id, captured_at, capture_version)
);
CREATE INDEX IF NOT EXISTS idx_oddset_live_capture_recent
    ON oddset_live_capture (captured_at DESC, event_id);

-- FotMob-livecaptures i EGEN tabell (2026-07-25). xG blandas ALDRIG mellan
-- providers (WP9a-regeln): FotMobs id-rymd, fältuppsättning och xG-modell är
-- sina egna, och en radarserie för en match måste hålla sig till en provider —
-- annars mäter xG-deltat mellan två ticks skillnaden mellan två modeller.
-- Sofascore saknar xG helt för Allsvenskan, vilket är hela skälet att källan
-- finns. Shadow: aldrig tips, Kelly, notiser, CLV eller modellinput.
CREATE TABLE IF NOT EXISTS oddset_live_fotmob (
    fotmob_id         INTEGER NOT NULL,
    captured_at       TEXT NOT NULL,     -- hämtningstid − HTTP Age
    capture_version   TEXT NOT NULL,
    league            TEXT NOT NULL,
    tournament        TEXT,
    home              TEXT NOT NULL,
    away              TEXT NOT NULL,
    start_at          TEXT,
    minute            INTEGER,
    home_score        INTEGER,
    away_score        INTEGER,
    xg_home           REAL,
    xg_away           REAL,
    xgot_home         REAL,
    xgot_away         REAL,
    xg_open_home      REAL,
    xg_open_away      REAL,
    big_chances_home  REAL,
    big_chances_away  REAL,
    shots_home        REAL,
    shots_away        REAL,
    shots_on_home     REAL,
    shots_on_away     REAL,
    shots_inside_home REAL,
    shots_inside_away REAL,
    radar_version     TEXT,              -- koden som producerade raden
    PRIMARY KEY (fotmob_id, captured_at, capture_version)
);
CREATE INDEX IF NOT EXISTS idx_oddset_live_fotmob_recent
    ON oddset_live_fotmob (captured_at DESC, fotmob_id);

-- Flashscore (2026-08-01): radarns PRIMÄRA statistikkälla efter mätning som
-- visade xG där FotMob bara hade skott eller ingenting. EGEN tabell av samma
-- skäl som FotMob har en: providrar blandas ALDRIG inom en serie — klocka,
-- ställning och chansmått kommer alltid från samma källa. Id:t är Flashscores
-- egen sträng (t.ex. 'SKg88Q3T'), inte ett heltal.
CREATE TABLE IF NOT EXISTS oddset_live_flashscore (
    flashscore_id     TEXT NOT NULL,
    captured_at       TEXT NOT NULL,     -- hämtningstid − HTTP Age
    capture_version   TEXT NOT NULL,
    league            TEXT NOT NULL,
    tournament        TEXT,
    home              TEXT NOT NULL,
    away              TEXT NOT NULL,
    start_at          TEXT,
    minute            INTEGER,           -- härledd ur stadiets starttid
    home_score        INTEGER,
    away_score        INTEGER,
    xg_home           REAL,
    xg_away           REAL,
    xgot_home         REAL,
    xgot_away         REAL,
    big_chances_home  REAL,
    big_chances_away  REAL,
    shots_home        REAL,
    shots_away        REAL,
    shots_on_home     REAL,
    shots_on_away     REAL,
    shots_inside_home REAL,
    shots_inside_away REAL,
    corners_home      REAL,
    corners_away      REAL,
    -- 2026-08-06: fält feeden alltid burit men parsern inte läste
    shots_off_home     REAL,
    shots_off_away     REAL,
    shots_blocked_home REAL,
    shots_blocked_away REAL,
    touches_box_home   REAL,
    touches_box_away   REAL,
    saves_home         REAL,
    saves_away         REAL,
    possession_home    REAL,
    possession_away    REAL,
    stage_label        TEXT,              -- "Paus"; visas I KLOCKANS STÄLLE
    stage_name         TEXT,              -- alla kända stadier; RESERV utan minut
    radar_version     TEXT,              -- koden som producerade raden
    PRIMARY KEY (flashscore_id, captured_at, capture_version)
);
CREATE INDEX IF NOT EXISTS idx_oddset_live_flashscore_recent
    ON oddset_live_flashscore (captured_at DESC, flashscore_id);

-- Settlement per capture-ÖGONBLICK (2026-07-26, steg 2–3 i den förregistrerade
-- planen docs/live-radar-2026-07-25.md). VARJE capture-rad settlas — signal
-- eller inte — eftersom kontrollgruppen för den villkorade basraten är just
-- icke-signal-ögonblicken. Signalen räknas om deterministiskt ur radens råa
-- fält med SAMMA funktion som API:t (live_radar.radar_signal); providrar
-- blandas aldrig (varje Sofascore/FotMob/Flashscore-serie settlas mot sig själv).
-- Append-once: INSERT OR IGNORE på naturlig nyckel — en settlad rad skrivs
-- ALDRIG om. NULL-utfall betyder censorerat (orsak i egen kolumn), aldrig 0.
-- Shadow: läses bara av radar-facit, aldrig av tips/Kelly/notiser/CLV/modell.
CREATE TABLE IF NOT EXISTS oddset_live_moment_settlement (
    provider          TEXT NOT NULL,      -- sofascore | fotmob | flashscore
    event_id          TEXT NOT NULL,      -- ogenomskinligt id; FS är alfanumeriskt
    captured_at       TEXT NOT NULL,
    capture_version   TEXT NOT NULL,
    league            TEXT,
    minute            INTEGER,
    score_diff        INTEGER,            -- hemma − borta vid ögonblicket
    signal            INTEGER NOT NULL,   -- 0/1, omräknad ur råa capturefält
    signal_type       TEXT,               -- radar_signal-kind: xg/proxy/no_stats/no_clock
    signal_version    TEXT NOT NULL,
    outcome_15min     INTEGER,            -- utfall A: mål inom 15 min SPELTID (NULL = censur)
    outcome_more_before_ft INTEGER,       -- utfall B: fler mål före full tid (NULL = censur)
    censored_15min    TEXT,               -- orsak när outcome_15min är NULL
    censored_ft       TEXT,               -- orsak när outcome_more_before_ft är NULL
    settled_at        TEXT NOT NULL,
    PRIMARY KEY (provider, event_id, captured_at, capture_version)
);
CREATE INDEX IF NOT EXISTS idx_live_moment_settlement_facit
    ON oddset_live_moment_settlement (signal_type, signal, league);

-- Det användaren faktiskt såg som signal (2026-07-31). Till skillnad från
-- momenttabellen ovan sparas bara FÖRSTA förekomsten per match × typ × nivå.
-- Det gör raden till ett reproducerbart beslutstillfälle i stället för att en
-- tvåminuterssignal räknas som 20 separata "spel". Live-Ö/U ligger ENDAST här
-- och kan därför aldrig förorena prematch-serien i oddset_odds.
CREATE TABLE IF NOT EXISTS oddset_live_signal (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    match_key           TEXT NOT NULL,
    match_id            TEXT,
    provider            TEXT NOT NULL,
    provider_event_id   TEXT NOT NULL,   -- ogenomskinlig per provider:
                                         -- Flashscores id är alfanumeriskt
    captured_at         TEXT NOT NULL,
    capture_version     TEXT NOT NULL,
    signal_version      TEXT NOT NULL,
    league              TEXT NOT NULL,
    tournament          TEXT,
    home                TEXT NOT NULL,
    away                TEXT NOT NULL,
    start_at            TEXT,
    minute              INTEGER,
    home_score          INTEGER,
    away_score          INTEGER,
    signal_level        TEXT NOT NULL,       -- watch | strong
    signal_type         TEXT NOT NULL,       -- xg | proxy
    signal_team         TEXT,
    signal_side         TEXT,
    signal_score        REAL,
    chance_gap          REAL,
    total_gap           REAL,
    recent_xg           REAL,
    proxy_index         REAL,
    remaining_min       INTEGER,
    reason              TEXT,
    xg_home             REAL,
    xg_away             REAL,
    big_chances_home    REAL,
    big_chances_away    REAL,
    shots_on_home       REAL,
    shots_on_away       REAL,
    shots_inside_home   REAL,
    shots_inside_away   REAL,
    odds_source         TEXT,
    odds_observed_at    TEXT,
    ou_line             REAL,
    over_odds           REAL,
    under_odds          REAL,
    odds_status         TEXT NOT NULL,
    recorded_at         TEXT NOT NULL,
    clock_source        TEXT,  -- vems minut/ställning raden bär: providern,
                               -- 'sofascore' (allt lånat) eller
                               -- 'fotmob+sofascore' (bara saknade fält lånade)
    clock_observed_at   TEXT,  -- de lånade fältens egen observationstid
                               -- (Sofascore-kortets captured_at); NULL = inget lån
    UNIQUE (match_key, signal_version, signal_type, signal_level)
);
CREATE INDEX IF NOT EXISTS idx_live_signal_recent
    ON oddset_live_signal (captured_at DESC, signal_type, signal_level);

-- Varje källa som faktiskt frågades i signalögonblicket. Huvudraden ovan
-- bär det valda bästa priset; denna append-only-tabell bevarar jämförelsen,
-- inklusive saknad match, suspension, källfel, stale cache och annan lina.
CREATE TABLE IF NOT EXISTS oddset_live_signal_quote (
    signal_id          INTEGER NOT NULL,
    source             TEXT NOT NULL,       -- svenskaspel | pinnacle | ninja (historik)
    provider_event_id  TEXT,
    observed_at        TEXT,
    checked_at         TEXT NOT NULL,
    status             TEXT NOT NULL,
    line               REAL,
    over_odds          REAL,
    under_odds         REAL,
    selected           INTEGER NOT NULL DEFAULT 0,
    age_s              INTEGER,
    PRIMARY KEY (signal_id, source),
    FOREIGN KEY (signal_id) REFERENCES oddset_live_signal(id)
);
CREATE INDEX IF NOT EXISTS idx_live_signal_quote_source
    ON oddset_live_signal_quote (source, status, checked_at);

-- Append-once-resultat för signalraden. Det separata lagret gör att
-- signalögonblicket aldrig behöver uppdateras i efterhand och att vi kan skilja
-- "inget resultat ännu" från ett verkligt nollutfall.
CREATE TABLE IF NOT EXISTS oddset_live_signal_result (
    signal_id               INTEGER PRIMARY KEY,
    settled_at              TEXT NOT NULL,
    final_home_score        INTEGER NOT NULL,
    final_away_score        INTEGER NOT NULL,
    goals_after_signal      INTEGER,
    outcome_15min           INTEGER,
    outcome_more_before_ft  INTEGER,
    censored_15min          TEXT,
    censored_ft             TEXT,
    over_result             TEXT,
    over_profit             REAL,
    result_source           TEXT,
    result_key              TEXT,
    FOREIGN KEY (signal_id) REFERENCES oddset_live_signal(id)
);
"""

MATCHBOOK_SCHEMA = """
-- Matchbook (2026-07-27): TREDJE oberoende marknadsreferensen — ENDAST
-- skugginsamling i snabbfönstret (docs/bookmaker-kallplan-2026-07-25.md).
-- Oddsen ligger i oddset_odds (source='matchbook'); denna tabell bär den
-- TILLGÄNGLIGA back-likviditeten (EUR, vid bästa back-odds) per selektion,
-- ur SAMMA källsvar som priset (en observationstid). Append-serie med
-- monotonisk seen_at: nytt belopp = ny rad; oförändrat belopp flyttar
-- senaste radens seen_at framåt; ett svar äldre än senaste observation
-- skrivs aldrig (klockan går bara framåt). Läses av inget runtime-flöde —
-- bara det kommande frysta shadow-facitet (>= 28 dagar). Tunn likviditet
-- får ALDRIG bekräfta eller underkänna en edge.
CREATE TABLE IF NOT EXISTS oddset_matchbook_liquidity (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id  TEXT NOT NULL,
    sign      TEXT NOT NULL,             -- 1/X/2
    available REAL,                      -- EUR vid bästa tillgängliga back-odds
    seen_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_oddset_matchbook_liq
    ON oddset_matchbook_liquidity (match_id, sign, seen_at);
"""

BETEXPLORER_SCHEMA = """
-- Betexplorer (beslut 2026-11-06-betexplorer-bet365, val 0): bet365 som
-- REFERENSBOK. Priset ligger i oddset_odds (source='bet365', vår
-- observationstid); denna append-only-tabell är presence-ledgern: EN rad per
-- anrop och marknad, även när boken saknades (`listed`=0) eller anropet föll
-- (`ok`=0) — rule 7: utan den går "vi frågade och fick tomt" inte att skilja
-- från "vi frågade aldrig". `changed_at` är BOKENS egen ändringstid per tecken
-- enligt Betexplorer (JSON), aldrig vår observationstid; historiska priser
-- (/archive-odds/) hämtas aldrig. `event_id` är Betexplorers ogenomskinliga
-- sträng-id.
CREATE TABLE IF NOT EXISTS oddset_betexplorer_capture (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id     TEXT NOT NULL,
    event_id     TEXT NOT NULL,
    book         TEXT NOT NULL,          -- vår källnyckel ('bet365')
    market       TEXT NOT NULL,          -- 1x2 | ou | ah
    observed_at  TEXT NOT NULL,          -- efter anropet, minus HTTP Age
    ok           INTEGER NOT NULL,       -- 0 = transport-/parsefel
    listed       INTEGER NOT NULL DEFAULT 0,
    line         REAL,                   -- vald huvudlina (ou/ah)
    n_lines      INTEGER,
    prices       TEXT,                   -- JSON {tecken: odds} på huvudlinan
    changed_at   TEXT,                   -- JSON {tecken: UTC} bokens ändringstid
    error        TEXT,
    UNIQUE (match_id, book, market, observed_at)
);
CREATE INDEX IF NOT EXISTS idx_oddset_betexplorer_capture
    ON oddset_betexplorer_capture (match_id, book, market, observed_at);
"""

# anchor-v2 (nattpasset 2026-11-30, förregistrerad i docs/anchor-v2-forregistrering.md,
# INTE aktiv): orderbokens topp hos Smarkets (1X2) och SBOBET:s alla AH-linor med
# max_bet. Ändringspunkter: nytt värde = ny rad, oförändrat = last_seen_at flyttas.
# Insamlingen börjar 2026-12-01; inget bakfylls.
ANCHOR_V2_SCHEMA = """
CREATE TABLE IF NOT EXISTS oddset_anchor_v2_quote (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id     TEXT NOT NULL,
    source       TEXT NOT NULL,          -- 'smarkets' | 'sbobet'
    market       TEXT NOT NULL,          -- '1x2' | 'ah'
    line         REAL,                   -- ah: hemmalagets tecken; 1x2: NULL
    sign         TEXT NOT NULL,          -- 1/X/2 | H/A
    bid          REAL,                   -- smarkets: sannolikhet 0–1
    offer        REAL,
    bid_qty      REAL,
    offer_qty    REAL,
    odds         REAL,                   -- sbobet: decimalodds
    max_bet      REAL,                   -- sbobet: maxinsats på linan
    observed_at  TEXT NOT NULL,          -- värdet sågs först
    last_seen_at TEXT NOT NULL           -- senaste svar som bar samma värde
);
CREATE INDEX IF NOT EXISTS idx_oddset_anchor_v2_quote
    ON oddset_anchor_v2_quote (match_id, source, market, line, sign, id);
"""

_SCHEMA = """
CREATE TABLE IF NOT EXISTS draws (
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    state         TEXT,
    reg_close_time TEXT,
    PRIMARY KEY (product, draw_number)
);

CREATE TABLE IF NOT EXISTS snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    event_number  INTEGER NOT NULL,
    sign          TEXT NOT NULL,
    odds          REAL,
    start_odds    REAL,
    streck        INTEGER,
    fetched_at    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_snap_lookup
    ON snapshots (product, draw_number, event_number, sign, fetched_at);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS sharp_snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    event_number  INTEGER NOT NULL,
    sign          TEXT NOT NULL,
    odds          REAL,
    fetched_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sharpsnap_lookup
    ON sharp_snapshots (product, draw_number, event_number, sign, fetched_at);

-- Poolens point-in-time huvudtotal från exakt samma Pinnacle-payload som
-- 1X2. Separat tabell: en total får aldrig bakfyllas eller härledas ur ett
-- senare odds bara för att en systemfrysning vill ha mer data.
CREATE TABLE IF NOT EXISTS sharp_total_snapshots (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    event_number  INTEGER NOT NULL,
    line          REAL NOT NULL,
    over_odds     REAL,
    under_odds    REAL,
    fetched_at    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sharptotal_lookup
    ON sharp_total_snapshots (
        product, draw_number, event_number, fetched_at);

CREATE TABLE IF NOT EXISTS sharp_odds (
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    event_number  INTEGER NOT NULL,
    bookmaker     TEXT,
    one           REAL,
    x             REAL,
    two           REAL,
    total_line    REAL,
    over_odds     REAL,
    under_odds    REAL,
    confidence    REAL,
    matched       TEXT,
    fetched_at    TEXT,
    PRIMARY KEY (product, draw_number, event_number)
);

-- Flaggade värdetecken (CLV-facit): first/best per selektion + devigad
-- Pinnacle-stängning före avspark + facit. Positiv snitt-CLV = signalen äkta.
CREATE TABLE IF NOT EXISTS value_log (
    product       TEXT NOT NULL,
    draw_number   INTEGER NOT NULL,
    event_number  INTEGER NOT NULL,
    sign          TEXT NOT NULL,
    description   TEXT,
    match_start   TEXT,
    flag_type     TEXT,
    first_at      TEXT,
    first_odds    REAL,
    first_prob    REAL,
    prob_src      TEXT,
    first_streck  INTEGER,
    first_ratio   REAL,
    best_ratio    REAL,
    best_at       TEXT,
    closing_prob  REAL,
    closing_odds  REAL,
    closing_note  TEXT,
    outcome       INTEGER,
    PRIMARY KEY (product, draw_number, event_number, sign)
);

-- Oddset-delen (enskilda matcher, se app/oddset.py)
CREATE TABLE IF NOT EXISTS oddset_matches (
    id           TEXT PRIMARY KEY,      -- 'pin:<matchupId>' | 'svs:<eventId>'
    league       TEXT NOT NULL,         -- nyckel i oddset.LEAGUES
    home         TEXT NOT NULL,
    away         TEXT NOT NULL,
    start        TEXT,                  -- UTC ISO
    pinnacle_id  TEXT,
    kambi_id     TEXT,
    status       TEXT,
    updated_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_oddset_matches_start ON oddset_matches (start);
-- En extern provideridentitet får höra till exakt en canonical match.
-- Indexen skapades på prod-DB först efter backup + audit/sanering via
-- scripts/sanera_oddset_identitetskrockar.py (2026-07-26).
CREATE UNIQUE INDEX IF NOT EXISTS uq_oddset_matches_pinnacle_id
    ON oddset_matches (pinnacle_id) WHERE pinnacle_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_oddset_matches_kambi_id
    ON oddset_matches (kambi_id) WHERE kambi_id IS NOT NULL;

CREATE TABLE IF NOT EXISTS oddset_odds (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id    TEXT NOT NULL,
    source      TEXT NOT NULL,          -- 'pinnacle' | 'derived' | 'svenskaspel'
    market      TEXT NOT NULL,          -- '1x2' | 'ah' | 'ou'
    sign        TEXT NOT NULL,          -- 1x2: 1/X/2 · ah: H/A · ou: O/U
    line        REAL,                   -- handikapp (hemmaperspektiv) / totallinje
    odds        REAL,
    fetched_at  TEXT NOT NULL,          -- när just detta pris/denna linje först sågs
    last_seen_at TEXT NOT NULL,         -- senaste lyckade svar som fortfarande bar priset
    available   INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_oddset_odds
    ON oddset_odds (match_id, source, market, sign, fetched_at);

CREATE TABLE IF NOT EXISTS oddset_source_health (
    source       TEXT NOT NULL,
    league       TEXT NOT NULL,
    scope        TEXT NOT NULL,          -- 1x2 | markets | deep
    checked_at   TEXT NOT NULL,
    ok           INTEGER NOT NULL,
    event_count  INTEGER NOT NULL DEFAULT 0,
    error        TEXT,
    PRIMARY KEY (source, league, scope)
);

-- Append-only historik bredvid latest-state-tabellen ovan. Den senare skriver
-- över sig själv vid varje kontroll och kan därför bara svara "vad sa källan
-- sist", aldrig "kördes källan alls i varv N". Det är samma lucka som
-- observationstidsregeln handlar om: utan en rad per kontroll går det inte att
-- i efterhand skilja "vi frågade och fick tomt" från "vi frågade aldrig".
-- Append-once per observationstid, så en omkörning aldrig dubblerar.
CREATE TABLE IF NOT EXISTS oddset_source_health_log (
    source       TEXT NOT NULL,
    league       TEXT NOT NULL,
    scope        TEXT NOT NULL,
    checked_at   TEXT NOT NULL,          -- observationstid, aldrig loopstart
    ok           INTEGER NOT NULL,
    event_count  INTEGER NOT NULL DEFAULT 0,
    error        TEXT,
    PRIMARY KEY (source, league, scope, checked_at)
);
CREATE INDEX IF NOT EXISTS idx_oddset_source_health_log_at
    ON oddset_source_health_log (checked_at);

CREATE TABLE IF NOT EXISTS oddset_results (
    league    TEXT NOT NULL,
    date      TEXT NOT NULL,            -- YYYY-MM-DD
    home      TEXT NOT NULL,            -- normaliserat (oddset.norm_team)
    away      TEXT NOT NULL,
    home_raw  TEXT,
    away_raw  TEXT,
    hg INTEGER, ag INTEGER,
    xg_h REAL, xg_a REAL,
    cor_h REAL, cor_a REAL,
    source    TEXT,
    PRIMARY KEY (league, date, home, away)
);

-- Sharpens ALLA linjer per parmarknad (alt-linjer): möjliggör samma-linje-
-- jämförelse när boken visar en annan lina än huvudlinan (steg-upp 2026-07-20).
-- Endast Pinnacle — fair-sidan. Dedup per (match, marknad, linje, tecken);
-- oförändrat pris flyttar last_seen_at; linje borta ur lyckat svar => available=0.
CREATE TABLE IF NOT EXISTS oddset_sharp_alt (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id     TEXT NOT NULL,
    market       TEXT NOT NULL,          -- 'ah' | 'ou' | 'cor'
    line         REAL NOT NULL,          -- ah: hemmaperspektiv; ou/cor: total
    sign         TEXT NOT NULL,          -- H/A | O/U
    odds         REAL,
    fetched_at   TEXT NOT NULL,          -- när priset senast ändrades
    last_seen_at TEXT NOT NULL,          -- senaste lyckade svar som bar priset
    available    INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_oddset_sharp_alt
    ON oddset_sharp_alt (match_id, market, line, sign, fetched_at);

CREATE TABLE IF NOT EXISTS oddset_value_log (
    match_id     TEXT NOT NULL,
    market       TEXT NOT NULL,
    sign         TEXT NOT NULL,
    line         REAL,
    line_key     INTEGER NOT NULL,       -- round(line*1000), sentinel för 1X2
    league       TEXT,
    description  TEXT,
    match_start  TEXT,
    first_at     TEXT,
    first_odds   REAL,
    first_fair   REAL,
    first_edge   REAL,
    best_edge    REAL,
    best_at      TEXT,
    closing_fair REAL,
    closing_odds REAL,
    closing_line REAL,
    line_delta   REAL,
    line_move_score REAL,                -- >0 = linan rörde sig med selektionen
    closing_note TEXT,
    book         TEXT,
    tier         TEXT DEFAULT 'sharp',
    model_version TEXT NOT NULL DEFAULT 'legacy',
    git_hash     TEXT,
    -- ANDRA ANKARET (skuggmätning, 2026-07-25): påverkar ALDRIG urval, edge,
    -- notiser eller signal_version. Finns bara för att kunna svara på frågan
    -- "är edgen marknadens eller devigmetodens?" — devigvalet rör ~3 pp medan
    -- flaggtröskeln är 2 pp. Skrivs vid first (aldrig omskrivet) + vid stängning.
    anchor2_source       TEXT,
    anchor2_fair         REAL,
    anchor2_edge         REAL,
    anchor2_closing_fair REAL,
    anchor2_note         TEXT,
    -- UTFALLS-FACIT (P2, 2026-07-28): resultatbaserad ROI som KOMPLEMENT till
    -- close-EV. Grindarna (grönt-kriteriet) ägs fortsatt av close-EV; utfallet
    -- är display/validering. Settlas endast för 1X2 i v1 (par-marknaders
    -- push-/kvartslinjelogik är en egen fråga). NULL = ej settlad än.
    outcome      INTEGER,
    outcome_key  TEXT,
    PRIMARY KEY (match_id, market, sign, line_key, model_version)
);
""" + RESULT_STATS_SCHEMA + PREDICTION_SCHEMA + ABSENCE_SCHEMA + ELO_SCHEMA + V2_FEATURE_SCHEMA + V22_SHADOW_SCHEMA + TEAM_EVENT_SCHEMA + POOL_SETTLEMENT_SCHEMA + POOL_PIT_SCHEMA + POOL_STRENGTH_SHADOW_SCHEMA + LIVE_RADAR_SCHEMA + MATCHBOOK_SCHEMA + BETEXPLORER_SCHEMA + ANCHOR_V2_SCHEMA


# Additiva migreringar för befintliga DB:er (körs bara vid ny schemaversion).
_MIGRATIONS: tuple[str, ...] = ("ALTER TABLE oddset_value_log ADD COLUMN book TEXT",
                    "ALTER TABLE oddset_value_log ADD COLUMN tier TEXT DEFAULT 'sharp'",
                    "ALTER TABLE oddset_value_log ADD COLUMN model_version TEXT",
                    "ALTER TABLE oddset_value_log ADD COLUMN git_hash TEXT",
                    "ALTER TABLE oddset_odds ADD COLUMN last_seen_at TEXT",
                    "ALTER TABLE oddset_odds ADD COLUMN available INTEGER NOT NULL DEFAULT 1",
                    # Poolens aktuella totalcache. Själva point-in-time-serien
                    # ligger i sharp_total_snapshots och skapas av schemat.
                    "ALTER TABLE sharp_odds ADD COLUMN total_line REAL",
                    "ALTER TABLE sharp_odds ADD COLUMN over_odds REAL",
                    "ALTER TABLE sharp_odds ADD COLUMN under_odds REAL",
                    # andra ankaret (skuggmätning) — additivt och nullbart:
                    # gamla flaggor får NULL och räknas som "ej mätt", aldrig
                    # som "ankarna var eniga". Ingen bakfyllning är möjlig:
                    # Smarkets-serien börjar 2026-07-24.
                    "ALTER TABLE oddset_value_log ADD COLUMN anchor2_source TEXT",
                    "ALTER TABLE oddset_value_log ADD COLUMN anchor2_fair REAL",
                    "ALTER TABLE oddset_value_log ADD COLUMN anchor2_edge REAL",
                    "ALTER TABLE oddset_value_log ADD COLUMN anchor2_closing_fair REAL",
                    "ALTER TABLE oddset_value_log ADD COLUMN anchor2_note TEXT",
                    # utfalls-facitet (P2, 2026-07-28) — additivt och nullbart:
                    # gamla flaggor settlas i efterhand när resultat finns
                    "ALTER TABLE oddset_value_log ADD COLUMN outcome INTEGER",
                    "ALTER TABLE oddset_value_log ADD COLUMN outcome_key TEXT",
                    # signaljournalens klockproveniens (2026-08-01) — additiva
                    # och nullbara; tabellen hade 1 rad när kolumnerna infördes
                    "ALTER TABLE oddset_live_signal ADD COLUMN clock_source TEXT",
                    "ALTER TABLE oddset_live_signal ADD COLUMN clock_observed_at TEXT",
                    # radarversionen PÅ RADEN (2026-08-05). Rekonstruktion ur
                    # `RADAR_*_STARTED_AT` var roten till kohortglidningen:
                    # konstanten är handskriven och har inget orsakssamband med
                    # när koden faktiskt började köra. Nya rader bär versionen
                    # själva; NULL = historik som får härledas ur journalens
                    # observerade växlingar (live_radar.cohort_for).
                    "ALTER TABLE oddset_live_capture ADD COLUMN radar_version TEXT",
                    "ALTER TABLE oddset_live_fotmob ADD COLUMN radar_version TEXT",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN radar_version TEXT",
                    # Mått som Flashscore ALLTID skickat men vi aldrig läste
                    # (mätt över 12 livematcher 2026-08-06). `touches_box`
                    # ingick redan i radarns täckningsrankning utan att någon
                    # källa kunde fylla det. Additiva och nullbara — NULL
                    # betyder oobserverad, aldrig mätt noll.
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN shots_off_home REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN shots_off_away REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN shots_blocked_home REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN shots_blocked_away REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN touches_box_home REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN touches_box_away REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN saves_home REAL",
                    # Jackpot vid spelstopp (2026-09-02): senast VERIFIERADE
                    # jackpotobservation ≤ regCloseTime ur pool_draw_snapshot.
                    # Resultatpayloaden bär ingen jackpot, så kolumnen kan bara
                    # fyllas för omgångar med snapshot (serien börjar juni 2026)
                    # och ALDRIG ur draw.fund. NULL = oobserverad, aldrig 0.
                    # Observationstiden sparas bredvid: värdet är en observation
                    # före stängning, inte fonden i stängningsögonblicket.
                    "ALTER TABLE pool_draw_settlement ADD COLUMN jackpot_close REAL",
                    "ALTER TABLE pool_draw_settlement ADD COLUMN jackpot_close_observed_at TEXT",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN saves_away REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN possession_home REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN possession_away REAL",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN stage_label TEXT",
                    "ALTER TABLE oddset_live_flashscore ADD COLUMN stage_name TEXT",
                    "ALTER TABLE pool_backfill_log ADD COLUMN retry_after TEXT",
                    # Pinnacles HTTP Age per prisrad (2026-10-13, beslut granskaren-
                    # 2026-10-11-kambi-suspended). fetched_at är redan bakåtdaterad
                    # med Age; utan Age gick det inte att se när en rörelse blev
                    # KÄND (fetched_at + cache_age_s = hämtningstid). Additiv och
                    # nullbar: NULL = inte mätt (äldre rader och andra källor).
                    "ALTER TABLE oddset_odds ADD COLUMN cache_age_s INTEGER")

# Schemaversionen (nattpasset 2026-11-30, WP-B). Förut körde VARJE skrivbar
# Storage() hela DDL:en, 34 misslyckade ALTER TABLE och en oindexerad
# `UPDATE oddset_odds` på 1,8 GB — även för en GET i API:t. Nu stämplas
# databasen med `PRAGMA user_version` = fingeravtrycket av schemat och
# migreringarna; finns stämpeln körs inget av det. Ändras _SCHEMA eller
# _MIGRATIONS ändras fingeravtrycket och allt körs en gång till (idempotent).
SCHEMA_VERSION = int(hashlib.sha256(
    (_SCHEMA + "\n".join(_MIGRATIONS)).encode("utf-8")).hexdigest()[:7], 16) or 1


class Storage:
    ODDSET_ELO_COUNTRIES = frozenset(
        {"SWE", "NOR", "ENG", "ITA", "ESP", "GER"})
    ODDSET_NO_LINE_KEY = 2_147_483_647

    def __init__(self, db_path: Path | str = DEFAULT_DB, *, read_only: bool = False):
        self.db_path = Path(db_path)
        self._bulk = False
        self.read_only = read_only
        if read_only:
            # Rena läsare (driftvakten, app/vakt.py): `mode=ro`, ingen mkdir,
            # inget schema och inga migreringar. En skrivning ger
            # OperationalError i stället för att röra databasen.
            self.conn = sqlite3.connect(
                f"{self.db_path.resolve().as_uri()}?mode=ro", uri=True, timeout=10)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA busy_timeout=10000")
            return
        _guard_tests_against_prod(self.db_path, read_only)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # WP0 (granskningen): WAL = läsare blockeras inte av skrivare (API:t +
        # 25-min-smartpasset kör parallellt); busy_timeout i stället för
        # "database is locked" vid krock.
        self.conn = sqlite3.connect(self.db_path, timeout=10)
        self.conn.row_factory = sqlite3.Row
        # Resultatlagret pekar på sin append-only-signal. Kontrollen måste vara
        # aktiv på VARJE anslutning; SQLite har foreign_keys av som default och
        # ett rent `foreign_key_check` skyddar inte framtida felskrivningar.
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=10000")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        if self.conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION:
            return          # schema och migreringar redan körda för denna version
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(_SCHEMA)
        for mig in _MIGRATIONS:
            try:   # migreringar för befintliga DB:er
                self.conn.execute(mig)
            except sqlite3.OperationalError:
                pass
        # Befintliga prisrader saknar observationsklocka. Första migreringen
        # utgår konservativt från prisets egen tid; nästa lyckade poll flyttar
        # last_seen_at utan att skapa en falsk rörelsepunkt.
        self.conn.execute(
            "UPDATE oddset_odds SET last_seen_at=fetched_at WHERE last_seen_at IS NULL")
        self.conn.execute(f"PRAGMA user_version={int(SCHEMA_VERSION)}")
        self._commit()

    def close(self) -> None:
        self.conn.close()

    def _commit(self) -> None:
        """Commit per operation — utom inne i bulk(), då committas allt på slutet."""
        if not self._bulk:
            self.conn.commit()

    @contextlib.contextmanager
    def bulk(self):
        """Batcha många skrivningar i EN transaktion (WP0) — commit per rad gav
        ~1 700 commits per football-data-refresh. Rollback vid fel.

        Nestning får inte committa den yttre transaktionen i förtid: V2.2
        skriver ledger, features och shadowrad som en gemensam enhet.
        """
        outermost = not self._bulk
        if outermost:
            self._bulk = True
        try:
            yield
            if outermost:
                self.conn.commit()
        except Exception:
            if outermost:
                self.conn.rollback()
            raise
        finally:
            if outermost:
                self._bulk = False

    def save_snapshot(self, draw: Draw) -> int:
        """Spara hela omgången som ett snapshot. Returnerar antal rader."""
        self.conn.execute(
            "INSERT INTO draws(product, draw_number, state, reg_close_time) "
            "VALUES(?,?,?,?) ON CONFLICT(product, draw_number) "
            "DO UPDATE SET state=excluded.state, reg_close_time=excluded.reg_close_time",
            (draw.product, draw.draw_number, draw.state, draw.reg_close_time),
        )
        rows = 0
        for m in draw.matches:
            for sign, o in m.outcomes.items():
                self.conn.execute(
                    "INSERT INTO snapshots(product, draw_number, event_number, sign, "
                    "odds, start_odds, streck, fetched_at) VALUES(?,?,?,?,?,?,?,?)",
                    (draw.product, draw.draw_number, m.event_number, sign,
                     o.odds, o.start_odds, o.streck, draw.fetched_at),
                )
                rows += 1
        self._commit()
        return rows

    def _latest_values(self, product: str, draw_number: int) -> dict[tuple[int, str], tuple]:
        """Senast lagrade (odds, streck) per (event, sign) för en omgång."""
        rows = self.conn.execute(
            "SELECT event_number, sign, odds, streck FROM snapshots s "
            "WHERE product=? AND draw_number=? AND fetched_at = ("
            "  SELECT MAX(fetched_at) FROM snapshots WHERE product=s.product "
            "  AND draw_number=s.draw_number AND event_number=s.event_number AND sign=s.sign)",
            (product, draw_number)).fetchall()
        return {(r["event_number"], r["sign"]): (r["odds"], r["streck"]) for r in rows}

    def save_snapshot_if_changed(self, draw: Draw) -> int:
        """Spara bara de utfall som ändrats (odds eller streck) sedan senast.

        Returnerar antal sparade rader (0 = inget nytt). Håller DB:n liten
        även vid tät pollning."""
        prev = self._latest_values(draw.product, draw.draw_number)
        self.conn.execute(
            "INSERT INTO draws(product, draw_number, state, reg_close_time) "
            "VALUES(?,?,?,?) ON CONFLICT(product, draw_number) "
            "DO UPDATE SET state=excluded.state, reg_close_time=excluded.reg_close_time",
            (draw.product, draw.draw_number, draw.state, draw.reg_close_time),
        )
        rows = 0
        for m in draw.matches:
            for sign, o in m.outcomes.items():
                if prev.get((m.event_number, sign)) == (o.odds, o.streck):
                    continue  # oförändrat -> hoppa
                self.conn.execute(
                    "INSERT INTO snapshots(product, draw_number, event_number, sign, "
                    "odds, start_odds, streck, fetched_at) VALUES(?,?,?,?,?,?,?,?)",
                    (draw.product, draw.draw_number, m.event_number, sign,
                     o.odds, o.start_odds, o.streck, draw.fetched_at),
                )
                rows += 1
        self._commit()
        return rows

    def history(self, product: str, draw_number: int,
                event_number: int, sign: Optional[str] = None) -> list[dict]:
        q = ("SELECT event_number, sign, odds, streck, fetched_at FROM snapshots "
             "WHERE product=? AND draw_number=? AND event_number=?")
        args: list = [product, draw_number, event_number]
        if sign:
            q += " AND sign=?"
            args.append(sign)
        q += " ORDER BY fetched_at"
        return [dict(r) for r in self.conn.execute(q, args).fetchall()]

    # --- nyckel/värde-meta ---
    def meta_get(self, key: str) -> Optional[str]:
        r = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return r["value"] if r else None

    def meta_set(self, key: str, value: str) -> None:
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))
        self._commit()

    # --- scanhint för produkter UTAN listnings-API (topptipset-familjen) ---
    #
    # Topptipsets omgångar hittas genom nummerscanning från ett hint, och
    # `_scan_draws` tittar bara 80 nummer framåt. Hintet MÅSTE därför följa med
    # verkligheten. Det gjorde det bara i API-vägen: `main.py` läste och skrev
    # det, medan insamlingsvarvet i `cli.py` körde på kodens statiska seed
    # (4177). När Topptipset Dagens passerade 4248 låg dagens omgångar utanför
    # scanfönstret — appen visade dem, varvet såg dem inte, och Dagens slutade
    # tyst få snapshots och systemfrysningar 2026-08-04. Metoderna bor här så
    # att båda vägarna delar EN definition och varvet självt håller hintet
    # färskt även om ingen öppnar appen.
    # Hur långt under hintet ankaret får dras av en öppen omgång. Bounden finns
    # bara som skydd mot en omgång som fastnat `Open` i vår tabell utan att
    # kunna hämtas igen; den ska aldrig vara den bindande gränsen i drift.
    SCAN_ANCHOR_MAX_BACK = 40

    def seed_hint(self, product: str) -> Optional[int]:
        """Ankare för nummerscanningen (`_scan_draws` börjar `back` nummer före).

        Hintet är HÖGSTA sedda omgång och går bara framåt. När Svenska Spel
        publicerar långt i förväg växer avståndet mellan högsta publicerade och
        lägsta ännu ÖPPNA omgång — och då faller de öppna ur scanfönstret.

        Uppmätt 2026-08-14: hintet stod på 4275 medan Topptipset 4264 var öppen
        och stängde samma dag. Elva nummer, mot `back=8`. Omgångarna 4264–4266
        blev osynliga för varvet: inga snapshots och NOLL PH3-frysningar, medan
        appen visade dem som vanligt. Exakt samma fel som 2026-07-24, då `back`
        höjdes 4 → 8.

        Att höja `back` igen vore att gissa om SvS publiceringstakt — och
        gissningen har redan slagit fel två gånger. Golvet här är i stället
        MÄTT: en omgång vi själva sett som öppen får aldrig falla ur fönstret.
        Det självläker, för så fort omgången hämtas och visar sig avgjord
        slutar den dra ner ankaret.

        Ligger i `seed_hint` och inte hos anroparna för att API:t och varvet
        MÅSTE scanna lika. Att de läste olika hint var hela orsaken till det
        tysta bortfallet 2026-08-04.
        """
        hint = self.stored_seed(product)
        if hint is None:
            return None
        lowest_open = self._lowest_live_draw(product)
        if lowest_open is None:
            return hint
        return max(min(hint, lowest_open), hint - self.SCAN_ANCHOR_MAX_BACK)

    # Hur länge efter spelstopp en omgång får hålla scanfönstret öppet. Täcker
    # settlementets eftersläpning med marginal; en omgång som stängde för mer
    # än så länge sedan behöver vi inte scanna för att hitta.
    SCAN_LIVE_GRACE_H = 24

    def _lowest_live_draw(self, product: str) -> Optional[int]:
        """Lägsta omgång som RIMLIGEN fortfarande är öppen.

        Inte bara `state='Open'`: en omgång vars spelstopp passerade för länge
        sedan ÄR inte öppen, oavsett vad vår rad säger. Sådana spökrader
        uppstår när en omgång stänger medan den ligger utanför scanfönstret —
        61 av dem fanns i Topptipset 2026-08-14 — och utan tidsvillkoret skulle
        en enda av dem pinna ankaret på sin bound för alltid.

        Tidsjämförelsen görs i Python: `reg_close_time` bär svensk offset
        (+01/+02) och strängjämförelse mot en UTC-tid ljuger under sommartid.
        """
        grans = (dt.datetime.now(dt.timezone.utc)
                 - dt.timedelta(hours=self.SCAN_LIVE_GRACE_H))
        lagsta = None
        for nummer, close in self.conn.execute(
                "SELECT draw_number, reg_close_time FROM draws "
                "WHERE product=? AND state='Open'", (product,)):
            if close:
                try:
                    naar = dt.datetime.fromisoformat(str(close).replace("Z", "+00:00"))
                except ValueError:
                    naar = None
                if naar is not None:
                    if naar.tzinfo is None:
                        naar = naar.replace(tzinfo=dt.timezone.utc)
                    if naar < grans:
                        continue          # spökrad: stängde för länge sedan
            if lagsta is None or nummer < lagsta:
                lagsta = int(nummer)
        return lagsta

    def sync_draw_states(self, product: str, listed) -> int:
        """Skriv observerat tillstånd för ALLA listade omgångar, inte bara öppna.

        `save_snapshot*` skriver bara de omgångar varvet hämtar i sin helhet,
        alltså de ÖPPNA. En omgång som stänger medan den ligger utanför
        scanfönstret behåller därför `Open` i vår tabell för alltid — Topptipset
        4262 och 4263 satt kvar som öppna 45 respektive 19 timmar efter
        spelstopp 2026-08-14.

        Det är inte kosmetiskt: `seed_hint()` golvar scanankaret på lägsta
        öppna omgång, så en enda sådan spökrad pinnar ankaret permanent och
        varvet scannar 49 nummer i stället för 12. Listningen bär redan
        tillståndet, så att skriva det kostar inte ett enda extra anrop — och
        först med detta blir golvet självläkande på riktigt.
        """
        n = 0
        for d in (listed or []):
            nummer = d.get("draw_number") if isinstance(d, dict) \
                else getattr(d, "draw_number", None)
            state = d.get("state") if isinstance(d, dict) \
                else getattr(d, "state", None)
            if not nummer or not state:
                continue
            close = d.get("reg_close_time") if isinstance(d, dict) \
                else getattr(d, "reg_close_time", None)
            self.conn.execute(
                "INSERT INTO draws(product, draw_number, state, reg_close_time) "
                "VALUES(?,?,?,?) ON CONFLICT(product, draw_number) "
                "DO UPDATE SET state=excluded.state, "
                "reg_close_time=COALESCE(excluded.reg_close_time, draws.reg_close_time)",
                (product, int(nummer), state, close))
            n += 1
        if n and not self._bulk:
            self.conn.commit()
        return n

    def stored_seed(self, product: str) -> Optional[int]:
        """RÅA hintet: högsta omgångsnummer vi någonsin sett.

        Skild från `seed_hint`, som är scanANKARET och kan ligga lägre. Blandar
        man ihop dem backar hintet: `store_seed` jämför mot detta värde för att
        bara flytta framåt, och med ett sänkt ankare som utgångspunkt skulle
        ett kort scanresultat kunna skriva ner det permanent.
        """
        value = self.meta_get(f"latest_{product}")
        try:
            return int(value) if value else None
        except (TypeError, ValueError):
            return None

    # --- omgångslistning per SLUG (dyr: topptipset = nummerscanning) ---
    #
    # `/api/draws` cachade tidigare per GRUPP med 5 min TTL. Ett kallt
    # `draws?product=topptipset` mättes till 1 616 ms (tre slugs × scanning)
    # mot 20 ms varmt — och eftersom TTL:n är fem minuter betalade varje
    # appstart efter en paus den kostnaden mitt på kritiska vägen, som ett av
    # ~15 samtidiga anrop.
    #
    # Insamlingsvarvet gör REDAN samma listning var femte minut. Cachen ligger
    # därför per slug: varvet skriver det den ändå hämtat, och API:t sätter
    # ihop gruppen gratis. Ingen extra uppströmstrafik — bara ett slut på att
    # göra samma arbete två gånger.
    def draws_cache_get(self, slug: str, ttl_s: float) -> Optional[list]:
        import json as _json
        raw = self.meta_get(f"draws_slug:{slug}")
        if not raw:
            return None
        try:
            obj = _json.loads(raw)
            at = dt.datetime.fromisoformat(obj["at"])
            age = (dt.datetime.now(dt.timezone.utc) - at).total_seconds()
        except (ValueError, KeyError, TypeError):
            return None
        return obj["rows"] if 0 <= age < ttl_s else None

    def draws_cache_put(self, slug: str, rows: list) -> None:
        import json as _json
        try:
            self.meta_set(f"draws_slug:{slug}", _json.dumps(
                {"at": dt.datetime.now(dt.timezone.utc).isoformat(),
                 "rows": rows}))
        except (TypeError, ValueError):
            pass          # cachefel får aldrig fälla varvet eller svaret

    def store_seed(self, product: str, draws) -> None:
        """Flytta fram hintet. Bara FRAMÅT — ett kort scanresultat får aldrig
        backa hintet och göra nästa varv ännu blindare."""
        numbers = [d.draw_number if hasattr(d, "draw_number")
                   else (d or {}).get("draw_number") for d in (draws or [])]
        numbers = [int(n) for n in numbers if n]
        if not numbers:
            return
        # RÅA hintet, inte scanankaret — annars kan ett kort scanresultat
        # skriva ner hintet permanent och göra nästa varv blindare.
        previous = self.stored_seed(product)
        newest = max(numbers + ([previous] if previous else []))
        if newest != previous:
            self.meta_set(f"latest_{product}", str(newest))

    def meta_delete(self, key: str) -> None:
        self.conn.execute("DELETE FROM meta WHERE key=?", (key,))
        self._commit()

    # --- sharp-odds (cache från the-odds-api) ---
    def save_sharp(self, product: str, draw_number: int, hits: list[dict]) -> int:
        """Spara/uppdatera sharp-odds per match. `hits` är poster med
        event_number, bookmaker, odds{1,X,2}, confidence, matched."""
        n = 0
        for h in hits:
            o = h.get("odds") or {}
            total = h.get("total") or {}
            self.conn.execute(
                "INSERT INTO sharp_odds(product, draw_number, event_number, bookmaker, "
                "one, x, two, total_line, over_odds, under_odds, confidence, "
                "matched, fetched_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(product, draw_number, event_number) DO UPDATE SET "
                "bookmaker=excluded.bookmaker, one=excluded.one, x=excluded.x, "
                "two=excluded.two, "
                # Samma cacheprincip som för sharpserien: en lyckad 1X2-
                # träff utan total är inte bevis för att det senast faktiskt
                # observerade totalpriset upphört att vara känt.
                "total_line=COALESCE(excluded.total_line,sharp_odds.total_line), "
                "over_odds=COALESCE(excluded.over_odds,sharp_odds.over_odds), "
                "under_odds=COALESCE(excluded.under_odds,sharp_odds.under_odds), "
                "confidence=excluded.confidence, "
                "matched=excluded.matched, fetched_at=excluded.fetched_at",
                (product, draw_number, h["event_number"], h.get("bookmaker"),
                 o.get("1"), o.get("X"), o.get("2"), total.get("line"),
                 total.get("O"), total.get("U"), h.get("confidence"),
                 h.get("matched"), h.get("fetched_at")),
            )
            n += 1
        self._commit()
        return n

    def sharp_latest_observations(self, product: str, draw_number: int) -> dict:
        """Monoton klocka även när bara totalen ändrats eller 1X2 stått still.

        Senaste observationen väljs som TID, inte med SQL:s MAX över text:
        tabellerna blandar `…Z` och `…+00:00` med mikrosekunder, och inom
        samma sekund sorterar 'Z' efter '.' (statusauditen 2026-09-24).
        Värdet är den ursprungliga tidssträngen."""
        latest: dict[int, tuple[dt.datetime, str]] = {}
        for event, fetched_at in self.conn.execute(
                "SELECT event_number,fetched_at FROM sharp_snapshots WHERE product=? AND draw_number=? "
                "UNION ALL SELECT event_number,fetched_at FROM sharp_total_snapshots WHERE product=? AND draw_number=? "
                "UNION ALL SELECT event_number,fetched_at FROM pool_market_capture "
                "WHERE product=? AND draw_number=? AND source='sharp'",
                (product, draw_number) * 3):
            at = _utc_time(fetched_at)
            if at is not None and (event not in latest or at > latest[event][0]):
                latest[event] = (at, fetched_at)
        return {event: raw for event, (_, raw) in latest.items()}

    def save_sharp_snapshot(self, product: str, draw_number: int, hits: dict[int, dict],
                            fetched_at: str) -> int:
        """Lägg till en tidsserie-punkt för sharp-odds (Pinnacle) per utfall, men
        bara om oddset ändrats sedan senaste punkten (håller serien liten)."""
        # Föregående punkt per (match, tecken) väljs som TID, inte som text.
        latest_prev: dict[tuple[int, str], tuple[dt.datetime, float]] = {}
        for r in self.conn.execute(
                "SELECT event_number, sign, odds, fetched_at FROM sharp_snapshots "
                "WHERE product=? AND draw_number=?", (product, draw_number)).fetchall():
            at = _utc_time(r["fetched_at"])
            key = (r["event_number"], r["sign"])
            if at is not None and (key not in latest_prev or at >= latest_prev[key][0]):
                latest_prev[key] = (at, r["odds"])
        prev = {key: odds for key, (_, odds) in latest_prev.items()}
        n = 0
        newest = self.sharp_latest_observations(product, draw_number)
        this_time = _utc_time(fetched_at)
        for ev, h in hits.items():
            newest_time = _utc_time(newest.get(ev))
            if newest_time and this_time and this_time < newest_time:
                continue  # en återläst bulkcache får inte backa en färsk matchobservation
            o = h.get("odds") or {}
            for sign in ("1", "X", "2"):
                val = o.get(sign)
                if val is None or prev.get((ev, sign)) == val:
                    continue
                self.conn.execute(
                    "INSERT INTO sharp_snapshots(product, draw_number, event_number, sign, odds, fetched_at) "
                    "VALUES(?,?,?,?,?,?)", (product, draw_number, ev, sign, val, fetched_at))
                n += 1
            total = h.get("total") or {}
            if all(total.get(key) is not None for key in ("line", "O", "U")):
                previous = self.conn.execute(
                    "SELECT line,over_odds,under_odds FROM sharp_total_snapshots "
                    "WHERE product=? AND draw_number=? AND event_number=? "
                    "ORDER BY fetched_at DESC,id DESC LIMIT 1",
                    (product, draw_number, ev),
                ).fetchone()
                values = (float(total["line"]), float(total["O"]),
                          float(total["U"]))
                old = (tuple(previous) if previous is not None else None)
                if old != values:
                    self.conn.execute(
                        "INSERT INTO sharp_total_snapshots(product,draw_number,"
                        "event_number,line,over_odds,under_odds,fetched_at) "
                        "VALUES(?,?,?,?,?,?,?)",
                        (product, draw_number, ev, *values, fetched_at),
                    )
        self._commit()
        return n

    def sharp_movement(self, product: str, draw_number: int) -> dict[tuple[int, str], dict]:
        rows = self.conn.execute(
            "SELECT event_number, sign, odds, fetched_at FROM sharp_snapshots "
            "WHERE product=? AND draw_number=? AND odds IS NOT NULL ORDER BY fetched_at",
            (product, draw_number)).fetchall()
        agg: dict[tuple[int, str], dict] = {}
        for r in rows:
            k = (r["event_number"], r["sign"]); a = agg.get(k)
            if a is None:
                agg[k] = {"first": r["odds"], "first_t": r["fetched_at"],
                          "last": r["odds"], "last_t": r["fetched_at"], "n": 1,
                          "min": r["odds"], "max": r["odds"]}
            else:
                a["last"], a["last_t"], a["n"] = r["odds"], r["fetched_at"], a["n"] + 1
                a["min"], a["max"] = min(a["min"], r["odds"]), max(a["max"], r["odds"])
        return agg

    def sharp_history_all(self, product: str, draw_number: int) -> list[dict]:
        """Hela sharp-serien för en omgång (alla matcher/tecken, tidsordnad) —
        underlag för steam-beräkningen (devigade skift över tidsfönster)."""
        rows = self.conn.execute(
            "SELECT event_number, sign, odds, fetched_at FROM sharp_snapshots "
            "WHERE product=? AND draw_number=? AND odds IS NOT NULL ORDER BY fetched_at",
            (product, draw_number)).fetchall()
        return [dict(r) for r in rows]

    def sharp_history(self, product: str, draw_number: int, event_number: int) -> list[dict]:
        rows = self.conn.execute(
            "SELECT sign, odds, fetched_at FROM sharp_snapshots WHERE product=? AND draw_number=? "
            "AND event_number=? ORDER BY fetched_at", (product, draw_number, event_number)).fetchall()
        return [dict(r) for r in rows]

    def get_sharp(self, product: str, draw_number: int) -> dict[int, dict]:
        """RÅ latest-state ur `sharp_odds`: senaste träff per match, aldrig
        rensad när länken tappas. Analys och beslut läser den via
        `pool_sharp_freshness.fresh_sharp` (pool-sharp-freshness-v1), aldrig
        direkt — annars kan ett dagar gammalt eller länktappat pris användas."""
        rows = self.conn.execute(
            "SELECT event_number, bookmaker, one, x, two, total_line, "
            "over_odds, under_odds, confidence, matched, fetched_at "
            "FROM sharp_odds WHERE product=? AND draw_number=?",
            (product, draw_number)).fetchall()
        return {r["event_number"]: {
            "odds": {"1": r["one"], "X": r["x"], "2": r["two"]},
            "total": ({"line": r["total_line"], "O": r["over_odds"],
                       "U": r["under_odds"]}
                      if r["total_line"] is not None else None),
            "bookmaker": r["bookmaker"], "confidence": r["confidence"],
            "matched": r["matched"], "fetched_at": r["fetched_at"]}
            for r in rows}

    def movement(self, product: str, draw_number: int) -> dict[tuple[int, str], dict]:
        """Per (event, sign): odds vid första vs senaste snapshot, antal punkter,
        samt min/max. Underlag för rörelsesignalen (stärks/försvagas över tid)."""
        rows = self.conn.execute(
            "SELECT event_number, sign, odds, fetched_at FROM snapshots "
            "WHERE product=? AND draw_number=? AND odds IS NOT NULL ORDER BY fetched_at",
            (product, draw_number)).fetchall()
        agg: dict[tuple[int, str], dict] = {}
        for r in rows:
            k = (r["event_number"], r["sign"])
            a = agg.get(k)
            if a is None:
                agg[k] = {"first": r["odds"], "first_t": r["fetched_at"],
                          "last": r["odds"], "last_t": r["fetched_at"],
                          "n": 1, "min": r["odds"], "max": r["odds"]}
            else:
                a["last"], a["last_t"], a["n"] = r["odds"], r["fetched_at"], a["n"] + 1
                a["min"], a["max"] = min(a["min"], r["odds"]), max(a["max"], r["odds"])
        return agg

    def streck_movement(self, product: str, draw_number: int) -> dict[tuple[int, str], dict]:
        """Per (event, sign): folkets streck vid första vs senaste snapshot.
        Underlag för att flagga matcher där folket svängt markant."""
        rows = self.conn.execute(
            "SELECT event_number, sign, streck, fetched_at FROM snapshots "
            "WHERE product=? AND draw_number=? AND streck IS NOT NULL ORDER BY fetched_at",
            (product, draw_number)).fetchall()
        agg: dict[tuple[int, str], dict] = {}
        for r in rows:
            k = (r["event_number"], r["sign"]); a = agg.get(k)
            if a is None:
                agg[k] = {"first": r["streck"], "first_t": r["fetched_at"],
                          "last": r["streck"], "last_t": r["fetched_at"],
                          "n": 1, "min": r["streck"], "max": r["streck"]}
            else:
                a["last"], a["last_t"], a["n"] = r["streck"], r["fetched_at"], a["n"] + 1
                a["min"], a["max"] = min(a["min"], r["streck"]), max(a["max"], r["streck"])
        return agg

    def odds_series(self, product: str, draw_number: int) -> dict[tuple[int, str], dict]:
        """Hela oddsserien per (event, sign) för både SvS och Pinnacle —
        underlag för rörelse-tooltipen (alla mätpunkter + min/max)."""
        out: dict[tuple[int, str], dict] = {}
        for r in self.conn.execute(
            "SELECT event_number, sign, odds, fetched_at FROM snapshots "
            "WHERE product=? AND draw_number=? AND odds IS NOT NULL ORDER BY fetched_at",
            (product, draw_number)).fetchall():
            out.setdefault((r["event_number"], r["sign"]),
                           {"svs": [], "pinnacle": []})["svs"].append(
                {"t": r["fetched_at"], "odds": r["odds"]})
        for r in self.conn.execute(
            "SELECT event_number, sign, odds, fetched_at FROM sharp_snapshots "
            "WHERE product=? AND draw_number=? AND odds IS NOT NULL ORDER BY fetched_at",
            (product, draw_number)).fetchall():
            out.setdefault((r["event_number"], r["sign"]),
                           {"svs": [], "pinnacle": []})["pinnacle"].append(
                {"t": r["fetched_at"], "odds": r["odds"]})
        return out

    # --- CLV-facit: flaggade värdetecken vs devigad stängningslinje ---
    def log_value_flag(self, r: dict, at: str) -> None:
        """first/best per selektion: insert vid ny flagga, uppdatera best om
        värde-kvoten är bättre än tidigare bästa."""
        cur = self.conn.execute(
            "SELECT best_ratio FROM value_log WHERE product=? AND draw_number=? "
            "AND event_number=? AND sign=?",
            (r["product"], r["draw_number"], r["event_number"], r["sign"])).fetchone()
        if cur is None:
            self.conn.execute(
                "INSERT INTO value_log(product, draw_number, event_number, sign, "
                "description, match_start, flag_type, first_at, first_odds, first_prob, "
                "prob_src, first_streck, first_ratio, best_ratio, best_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (r["product"], r["draw_number"], r["event_number"], r["sign"],
                 r.get("description"), r.get("match_start"), r.get("flag_type"),
                 at, r.get("odds"), r.get("prob"), r.get("prob_src"),
                 r.get("streck"), r.get("ratio"), r.get("ratio"), at))
        elif (r.get("ratio") or 0) > (cur["best_ratio"] or 0):
            self.conn.execute(
                "UPDATE value_log SET best_ratio=?, best_at=? WHERE product=? "
                "AND draw_number=? AND event_number=? AND sign=?",
                (r.get("ratio"), at, r["product"], r["draw_number"],
                 r["event_number"], r["sign"]))
        self._commit()

    def unresolved_closings(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM value_log WHERE closing_prob IS NULL AND closing_note IS NULL "
            "AND match_start IS NOT NULL").fetchall()
        return [dict(r) for r in rows]

    def set_closing(self, product: str, draw_number: int, event_number: int, sign: str,
                    prob: Optional[float] = None, odds: Optional[float] = None,
                    note: Optional[str] = None) -> None:
        self.conn.execute(
            "UPDATE value_log SET closing_prob=?, closing_odds=?, closing_note=? "
            "WHERE product=? AND draw_number=? AND event_number=? AND sign=?",
            (prob, odds, note, product, draw_number, event_number, sign))
        self._commit()

    def draws_missing_outcome(self) -> list[tuple[str, int]]:
        rows = self.conn.execute(
            "SELECT DISTINCT product, draw_number FROM value_log WHERE outcome IS NULL").fetchall()
        return [(r["product"], r["draw_number"]) for r in rows]

    def set_outcomes(self, product: str, draw_number: int, facit: dict[int, str]) -> int:
        n = 0
        for r in self.conn.execute(
                "SELECT event_number, sign FROM value_log WHERE product=? AND draw_number=? "
                "AND outcome IS NULL", (product, draw_number)).fetchall():
            f = facit.get(r["event_number"])
            if f:
                self.conn.execute(
                    "UPDATE value_log SET outcome=? WHERE product=? AND draw_number=? "
                    "AND event_number=? AND sign=?",
                    (1 if r["sign"] == f else 0, product, draw_number,
                     r["event_number"], r["sign"]))
                n += 1
        self._commit()
        return n

    def clv_rows(self, product: Optional[str] = None, limit: int = 300) -> list[dict]:
        q, args = "SELECT * FROM value_log", []
        if product:
            q += " WHERE product=?"
            args.append(product)
        q += " ORDER BY first_at DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.conn.execute(q, args).fetchall()]

    def last_snapshot(self) -> Optional[str]:
        r = self.conn.execute("SELECT MAX(fetched_at) AS m FROM snapshots").fetchone()
        return r["m"]

    def snapshot_count(self) -> int:
        r = self.conn.execute(
            "SELECT COUNT(DISTINCT fetched_at) AS c FROM snapshots").fetchone()
        return r["c"]

    def snapshot_times(self, product: str, draw_number: int) -> list[str]:
        rows = self.conn.execute(
            "SELECT DISTINCT fetched_at FROM snapshots WHERE product=? AND draw_number=? "
            "ORDER BY fetched_at", (product, draw_number)).fetchall()
        return [r["fetched_at"] for r in rows]

    # ---------------- Oddset (enskilda matcher, app/oddset.py) ----------------

    ODDSET_SIGNS = {"1x2": ("1", "X", "2"), "ah": ("H", "A"), "ou": ("O", "U"),
                    "cor": ("O", "U")}

    @staticmethod
    def _line_key(line: float) -> int:
        return int(round(float(line) * 1000))

    ANCHOR_V2_FIELDS = ("bid", "offer", "bid_qty", "offer_qty", "odds", "max_bet")

    def anchor_v2_save_quotes(self, match_id: str, source: str, market: str,
                              rows: list[dict], at: str) -> int:
        """anchor-v2-underlag (ANCHOR_V2_SCHEMA): en rad per ändrat värde.

        rows = [{line?, sign, bid?, offer?, bid_qty?, offer_qty?, odds?, max_bet?}].
        Volymer rundas till hela enheter så att småbrus i boken inte blir nya rader.
        Returnerar antalet nya rader."""
        def value(row: dict) -> tuple:
            out = []
            for f in self.ANCHOR_V2_FIELDS:
                v = row.get(f)
                if v is None:
                    out.append(None)
                elif f.endswith("_qty") or f == "max_bet":
                    out.append(float(round(float(v))))
                else:
                    out.append(round(float(v), 6))
            return tuple(out)

        n = 0
        for row in rows:
            line = row.get("line")
            sign = row.get("sign")
            if not sign:
                continue
            new = value(row)
            if all(v is None for v in new):
                continue
            last = self.conn.execute(
                "SELECT id, bid, offer, bid_qty, offer_qty, odds, max_bet, last_seen_at "
                "FROM oddset_anchor_v2_quote WHERE match_id=? AND source=? AND market=? "
                "AND line IS ? AND sign=? ORDER BY id DESC LIMIT 1",
                (match_id, source, market, line, sign)).fetchone()
            if last is not None and tuple(last[f] for f in self.ANCHOR_V2_FIELDS) == new:
                if at > last["last_seen_at"]:
                    self.conn.execute("UPDATE oddset_anchor_v2_quote SET last_seen_at=? "
                                      "WHERE id=?", (at, last["id"]))
                continue
            self.conn.execute(
                "INSERT INTO oddset_anchor_v2_quote (match_id, source, market, line, sign, "
                "bid, offer, bid_qty, offer_qty, odds, max_bet, observed_at, last_seen_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (match_id, source, market, line, sign, *new, at, at))
            n += 1
        return n

    def anchor_v2_latest(self, match_ids: list[str]) -> dict[str, dict]:
        """Senaste anchor-v2-underlag per match: Smarkets 1X2-bokdjup + SBOBET AH-linor."""
        if not match_ids:
            return {}
        ph = ",".join("?" for _ in match_ids)
        rows = self.conn.execute(
            f"SELECT q.match_id, q.source, q.market, q.line, q.sign, "
            f"q.bid, q.offer, q.bid_qty, q.offer_qty, q.odds, q.max_bet, "
            f"q.observed_at, q.last_seen_at "
            f"FROM oddset_anchor_v2_quote q "
            f"JOIN (SELECT match_id, source, market, line, sign, MAX(id) AS max_id "
            f"      FROM oddset_anchor_v2_quote WHERE match_id IN ({ph}) "
            f"      GROUP BY match_id, source, market, line, sign) latest "
            f"ON q.id = latest.max_id",
            match_ids).fetchall()
        out: dict[str, dict] = {}
        for r in rows:
            m = out.setdefault(r["match_id"], {})
            if r["source"] == "smarkets" and r["market"] == "1x2":
                m.setdefault("smarkets_1x2", {})[r["sign"]] = {
                    "bid": r["bid"], "offer": r["offer"],
                    "bid_qty": r["bid_qty"], "offer_qty": r["offer_qty"],
                    "observed_at": r["observed_at"], "last_seen_at": r["last_seen_at"],
                }
            elif r["source"] == "sbobet" and r["market"] == "ah" and r["line"] is not None:
                lk = self._line_key(r["line"])
                slot = m.setdefault("sbobet_ah", {}).setdefault(
                    lk, {"line": r["line"], "last_seen_at": r["last_seen_at"],
                         "max_bet": r["max_bet"]})
                slot[r["sign"]] = r["odds"]
                if r["last_seen_at"] and (not slot.get("last_seen_at")
                                          or r["last_seen_at"] < slot["last_seen_at"]):
                    slot["last_seen_at"] = r["last_seen_at"]
                if r["max_bet"] is not None and (slot.get("max_bet") is None
                                                 or r["max_bet"] < slot["max_bet"]):
                    slot["max_bet"] = r["max_bet"]
        return out

    def anchor_v2_sbobet_ah_before(self, match_id: str, before_iso: str) -> list[dict]:
        """SBOBET AH-altlinor ur oddset_anchor_v2_quote observerade före `before_iso`."""
        rows = self.conn.execute(
            "SELECT line, sign, odds, max_bet, observed_at, last_seen_at "
            "FROM oddset_anchor_v2_quote "
            "WHERE match_id=? AND source='sbobet' AND market='ah' "
            "AND observed_at <= ? ORDER BY id ASC",
            (match_id, before_iso)).fetchall()
        return [dict(r) for r in rows]

    def oddset_save_sharp_alt(self, match_id: str, market: str,
                              pairs: list[dict], at: str) -> int:
        """Sharpens ALLA linjer för en parmarknad efter ett LYCKAT svar.
        pairs = [{'a','b','line'}] där a/b följer ODDSET_SIGNS[market].
        Oförändrat pris flyttar last_seen_at utan historikpunkt; linjer som
        försvunnit ur svaret markeras unavailable (plockade/suspenderade)."""
        signs = self.ODDSET_SIGNS.get(market, ())
        if len(signs) != 2:
            return 0
        prev: dict[tuple, dict] = {}
        for r in self.conn.execute(
                "SELECT id, line, sign, odds, available, last_seen_at FROM oddset_sharp_alt s "
                "WHERE match_id=? AND market=? AND fetched_at=("
                " SELECT MAX(fetched_at) FROM oddset_sharp_alt WHERE match_id=s.match_id"
                " AND market=s.market AND line=s.line AND sign=s.sign)",
                (match_id, market)):
            prev[(self._line_key(r["line"]), r["sign"])] = dict(r)
        n = 0
        seen: set[tuple] = set()
        for p in pairs:
            if p.get("line") is None:
                continue
            for sign, odds in ((signs[0], p.get("a")), (signs[1], p.get("b"))):
                if odds is None:
                    continue
                key = (self._line_key(p["line"]), sign)
                seen.add(key)
                old = prev.get(key)
                if old and old["odds"] == odds:
                    # Monotonispärr, samma skäl som i oddset_odds: CDN-Age gör
                    # observationstiden bakåtdaterad och den får inte backa.
                    self.conn.execute(
                        "UPDATE oddset_sharp_alt "
                        "SET last_seen_at=MAX(last_seen_at, ?), available=1 "
                        "WHERE id=?", (at, old["id"]))
                    continue
                # OBSERVATIONSTIDSREGELN 4 (nattpasset 2026-11-30, B2): ett svar
                # äldre än vår senaste bekräftelse bär ingen ny information —
                # hoppa över det. Förut var vakten död (SELECT saknade
                # last_seen_at) och raden fick vår senaste tid, en lögn om
                # färskhet.
                if old and old.get("last_seen_at") and at < old["last_seen_at"]:
                    continue
                self.conn.execute(
                    "INSERT INTO oddset_sharp_alt(match_id, market, line, sign, "
                    "odds, fetched_at, last_seen_at) VALUES(?,?,?,?,?,?,?)",
                    (match_id, market, p["line"], sign, odds, at, at))
                n += 1
        for key, old in prev.items():
            if old.get("last_seen_at") and at < old["last_seen_at"]:
                continue          # ett äldre svar får inte plocka en nyare linje
            if key not in seen and old["available"]:
                self.conn.execute(
                    "UPDATE oddset_sharp_alt SET available=0 WHERE id=?",
                    (old["id"],))
        self._commit()
        return n

    def oddset_sharp_alt_latest(self, ids: list[str]) -> dict[str, dict]:
        """{match_id: {market: {line_key: {sign: odds, 'line', 'last_seen_at',
        'available'}}}} — senaste raden per (match, marknad, linje, tecken)."""
        if not ids:
            return {}
        marks = ",".join("?" * len(ids))
        out: dict[str, dict] = {}
        for r in self.conn.execute(
                f"SELECT * FROM oddset_sharp_alt s WHERE match_id IN ({marks}) "
                "AND fetched_at=(SELECT MAX(fetched_at) FROM oddset_sharp_alt "
                "WHERE match_id=s.match_id AND market=s.market AND line=s.line "
                "AND sign=s.sign)", ids):
            slot = out.setdefault(r["match_id"], {}) \
                .setdefault(r["market"], {}) \
                .setdefault(self._line_key(r["line"]), {"line": r["line"]})
            slot[r["sign"]] = r["odds"]
            prev_seen = slot.get("last_seen_at")
            if prev_seen is None or r["last_seen_at"] < prev_seen:
                slot["last_seen_at"] = r["last_seen_at"]   # äldsta av paren styr
            slot["available"] = min(slot.get("available", 1), r["available"])
        return out

    def oddset_sharp_alt_before(self, match_id: str, market: str,
                                before_iso: str) -> list[dict]:
        """Alt-linje-historik före en tidpunkt, i tidsordning (för stängning)."""
        return [dict(r) for r in self.conn.execute(
            "SELECT sign, odds, line, fetched_at, last_seen_at, available "
            "FROM oddset_sharp_alt WHERE match_id=? AND market=? AND fetched_at<? "
            "AND odds IS NOT NULL ORDER BY fetched_at",
            (match_id, market, before_iso))]

    def oddset_upsert_match(self, m: dict, prefer_names: bool = False) -> None:
        """Inkrementell upsert: None skriver aldrig över. prefer_names=True låter
        källans namn (Kambis svenska) ersätta befintliga visningsnamn."""
        now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.conn.execute(
            "INSERT INTO oddset_matches(id, league, home, away, start, pinnacle_id, "
            "kambi_id, status, updated_at) VALUES(?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET "
            + ("home=excluded.home, away=excluded.away, "
               if prefer_names else
               "home=COALESCE(oddset_matches.home, excluded.home), "
               "away=COALESCE(oddset_matches.away, excluded.away), ")
            + "start=COALESCE(excluded.start, oddset_matches.start), "
              "pinnacle_id=COALESCE(oddset_matches.pinnacle_id, excluded.pinnacle_id), "
              "kambi_id=COALESCE(oddset_matches.kambi_id, excluded.kambi_id), "
              "status=COALESCE(excluded.status, oddset_matches.status), "
              "updated_at=excluded.updated_at",
            (m["id"], m["league"], m.get("home"), m.get("away"), m.get("start"),
             m.get("pinnacle_id"), m.get("kambi_id"), m.get("status"), now))
        self._commit()

    def oddset_matches(self, since: Optional[str] = None,
                       until: Optional[str] = None) -> list[dict]:
        q, args = "SELECT * FROM oddset_matches WHERE 1=1", []
        if since:
            q += " AND start >= ?"
            args.append(since)
        if until:
            q += " AND start <= ?"
            args.append(until)
        q += " ORDER BY start"
        return [dict(r) for r in self.conn.execute(q, args).fetchall()]

    def oddset_team_names(self, league: str) -> list[str]:
        """Lagnamn som oddskällorna skrev dem, för en liga.

        Resultatkällan (football-data) strippar diakriter för en del klubbar
        ("Djurgarden"), medan oddssidan skriver dem ("Djurgårdens IF"). Båda
        är OBSERVERADE namn — det här är alltså inte en gissad rekonstruktion
        utan ett val mellan två källor som faktiskt skrivit namnet.
        """
        rows = self.conn.execute(
            "SELECT DISTINCT home AS name FROM oddset_matches WHERE league=? "
            "UNION SELECT DISTINCT away FROM oddset_matches WHERE league=?",
            (league, league)).fetchall()
        return [r["name"] for r in rows if r["name"]]

    def oddset_match(self, match_id: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM oddset_matches WHERE id=?", (match_id,)).fetchone()
        return dict(row) if row else None

    def oddset_match_by_source_id(
            self, id_field: str, source_id) -> Optional[dict]:
        """Globalt one-to-one-uppslag; får inte begränsas av UI-tidsfönstret."""
        if id_field not in {"pinnacle_id", "kambi_id"}:
            raise ValueError(f"otillåtet käll-id-fält: {id_field}")
        row = self.conn.execute(
            f"SELECT * FROM oddset_matches WHERE {id_field}=?",
            (str(source_id),)).fetchone()
        return dict(row) if row else None

    def oddset_identity_conflicts(
            self, match_ids: list[str]) -> dict[str, list[str]]:
        """Härled identitetskollisioner som måste karantänsättas i läs-API:t.

        Detta är medvetet en ren läsning: även innan en sanering hunnit köras
        får en förorenad match aldrig skapa värdekort, modellfacit eller
        prediktionscaptures. Tre oberoende invariants kontrolleras:
        självbärande pin:/svs:-id, unikt externt id och två olika priser från
        samma källa/marknad/tecken vid exakt samma observationstid.
        """
        if not match_ids:
            return {}
        wanted = set(match_ids)
        marks = ",".join("?" for _ in match_ids)
        conflicts: dict[str, list[str]] = {}

        def add(mid: str, reason: str) -> None:
            if mid in wanted and reason not in conflicts.setdefault(mid, []):
                conflicts[mid].append(reason)

        matches = [dict(row) for row in self.conn.execute(
            f"SELECT id, pinnacle_id, kambi_id FROM oddset_matches "
            f"WHERE id IN ({marks})", match_ids)]
        for match in matches:
            mid = match["id"]
            if (mid.startswith("pin:") and match.get("pinnacle_id") is not None
                    and mid[4:] != str(match["pinnacle_id"])):
                add(mid, "Pinnacle-id stämmer inte med matchens canonical-id")
            if (mid.startswith("svs:") and match.get("kambi_id") is not None
                    and mid[4:] != str(match["kambi_id"])):
                add(mid, "SvS-id stämmer inte med matchens canonical-id")

        for field, label in (("pinnacle_id", "Pinnacle"),
                             ("kambi_id", "SvS")):
            rows = self.conn.execute(
                f"SELECT {field}, GROUP_CONCAT(id) AS ids, COUNT(*) AS n "
                f"FROM oddset_matches WHERE {field} IS NOT NULL "
                f"GROUP BY {field} HAVING COUNT(*)>1").fetchall()
            for row in rows:
                for mid in str(row["ids"]).split(","):
                    add(mid, f"{label}-id delas av flera matcher")

        rows = self.conn.execute(
            f"SELECT match_id, source, market, sign, fetched_at, "
            f"COUNT(DISTINCT CAST(odds AS TEXT) || '|' || "
            f"COALESCE(CAST(line AS TEXT), '')) AS variants "
            f"FROM oddset_odds WHERE match_id IN ({marks}) "
            f"GROUP BY match_id, source, market, sign, fetched_at "
            f"HAVING variants>1", match_ids).fetchall()
        for row in rows:
            add(row["match_id"],
                f"{row['source']} har flera priser för samma matchögonblick")
        return conflicts

    def _oddset_latest_values(self, match_id: str, source: str,
                              market: str) -> dict[str, dict]:
        rows = self.conn.execute(
            "SELECT id, sign, odds, line, fetched_at, last_seen_at, available "
            "FROM oddset_odds s WHERE match_id=? AND source=? AND market=? "
            "AND id=(SELECT id FROM oddset_odds WHERE match_id=s.match_id "
            "AND source=s.source AND market=s.market AND sign=s.sign "
            "ORDER BY fetched_at DESC, id DESC LIMIT 1)",
            (match_id, source, market)).fetchall()
        return {r["sign"]: dict(r) for r in rows}

    def oddset_save_market(self, match_id: str, source: str, market: str,
                           rows: dict, fetched_at: str,
                           cache_age_s: Optional[int] = None) -> int:
        """Registrera ett lyckat marknadssvar.

        rows = {sign: {'odds': float, 'line': float|None}}. Ett oförändrat pris
        flyttar last_seen_at utan ny historikpunkt. Saknade tecken markeras som
        unavailable; metoden ska därför bara anropas när källsvaret lyckades.
        `cache_age_s` (Pinnacle) sparas på den NYA raden: Age vid den
        observation som först såg priset.
        """
        prev = self._oddset_latest_values(match_id, source, market)
        n = 0
        for sign in self.ODDSET_SIGNS.get(market, ()):
            val = rows.get(sign)
            if not val or val.get("odds") is None:
                if sign in prev:
                    self.conn.execute(
                        "UPDATE oddset_odds SET available=0 WHERE id=?",
                        (prev[sign]["id"],))
                continue
            cur = (val.get("odds"), val.get("line"))
            old = prev.get(sign)
            if old and (old["odds"], old["line"]) == cur:
                # MONOTONISPÄRR (2026-07-25): observationstiden är sedan
                # CDN-fixen bakåtdaterad med HTTP Age, och olika CDN-noder kan
                # svara med olika ålder. Utan MAX() kunde ett senare svar med
                # större Age flytta färskhetsklockan BAKÅT — då blir raden
                # osynlig för "senaste"-sorteringen, nästa varv jämför mot fel
                # föregående rad och skriver samma pris igen som en falsk
                # rörelsepunkt. Klockan får bara gå framåt.
                self.conn.execute(
                    "UPDATE oddset_odds SET last_seen_at=MAX(last_seen_at, ?), "
                    "available=1 WHERE id=?",
                    (fetched_at, old["id"]))
                continue
            # FÖRÅLDRAT CACHEOBJEKT: har vi redan bekräftat en observation
            # SENARE än det här svarets ursprungstid bär svaret ingen ny
            # information om nuvarande pris — det är ett gammalt pris vi ser
            # sent. Att skriva det bakåtdaterat skapar en rad före en tidigare
            # observation; att skriva det med nutid vore en lögn om färskhet.
            # Hoppa över det helt.
            if old and old.get("last_seen_at") and fetched_at < old["last_seen_at"]:
                continue
            self.conn.execute(
                "INSERT INTO oddset_odds(match_id, source, market, sign, line, odds, "
                "fetched_at, last_seen_at, available, cache_age_s) "
                "VALUES(?,?,?,?,?,?,?,?,1,?)",
                (match_id, source, market, sign, val.get("line"), val.get("odds"),
                 fetched_at, fetched_at, cache_age_s))
            n += 1
        self._commit()
        return n

    def oddset_mark_market_unavailable(self, match_id: str, source: str,
                                       market: str) -> None:
        """Markera senaste raderna som plockade/suspenderade efter ett lyckat svar."""
        prev = self._oddset_latest_values(match_id, source, market)
        if prev:
            self.conn.executemany(
                "UPDATE oddset_odds SET available=0 WHERE id=?",
                [(r["id"],) for r in prev.values()])
            self._commit()

    def oddset_save_odds(self, match_id: str, source: str,
                         odds: dict, fetched_at: str,
                         cache_age_s: Optional[int] = None) -> int:
        """Bekvämlighet för 1X2."""
        rows = {s: {"odds": odds.get(s), "line": None} for s in ("1", "X", "2")}
        return self.oddset_save_market(match_id, source, "1x2", rows, fetched_at,
                                       cache_age_s)

    def oddset_save_matchbook_liquidity(self, match_id: str, liquidity: dict,
                                        seen_at: str) -> int:
        """Matchbooks tillgängliga back-likviditet (EUR) per selektion — ren
        skuggserie (se MATCHBOOK_SCHEMA). Append/upsert med monotonisk seen_at:
        nytt belopp = ny rad, oförändrat belopp flyttar senaste radens seen_at
        framåt med MAX(), och ett svar äldre än senaste observationen bär ingen
        ny information och skrivs aldrig (observationstidsregeln p.4)."""
        n = 0
        for sign in ("1", "X", "2"):
            value = liquidity.get(sign)
            if value is None:
                continue
            prev = self.conn.execute(
                "SELECT id, available, seen_at FROM oddset_matchbook_liquidity "
                "WHERE match_id=? AND sign=? ORDER BY seen_at DESC, id DESC "
                "LIMIT 1", (match_id, sign)).fetchone()
            if prev and seen_at < prev["seen_at"]:
                continue      # föråldrat svar — klockan går bara framåt
            if prev and prev["available"] == value:
                self.conn.execute(
                    "UPDATE oddset_matchbook_liquidity "
                    "SET seen_at=MAX(seen_at, ?) WHERE id=?",
                    (seen_at, prev["id"]))
                continue
            self.conn.execute(
                "INSERT INTO oddset_matchbook_liquidity"
                "(match_id, sign, available, seen_at) VALUES(?,?,?,?)",
                (match_id, sign, value, seen_at))
            n += 1
        self._commit()
        return n

    def oddset_save_betexplorer_capture(
            self, match_id: str, event_id: str, book: str, market: str,
            observed_at: str, ok: bool, listed: bool = False,
            line: Optional[float] = None, n_lines: Optional[int] = None,
            prices: Optional[dict] = None, changed_at: Optional[dict] = None,
            error: Optional[str] = None) -> None:
        """En rad per Betexplorer-anrop och marknad (BETEXPLORER_SCHEMA).
        Append-once per observationstid: en omkörning dubblerar aldrig."""
        self.conn.execute(
            "INSERT OR IGNORE INTO oddset_betexplorer_capture(match_id, event_id, "
            "book, market, observed_at, ok, listed, line, n_lines, prices, "
            "changed_at, error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (match_id, str(event_id), book, market, observed_at, int(ok),
             int(listed), line, n_lines,
             json.dumps(prices, sort_keys=True) if prices else None,
             json.dumps(changed_at, sort_keys=True) if changed_at else None,
             (error or "")[:240] or None))
        self._commit()

    def oddset_betexplorer_state(self, match_ids: list[str], book: str) -> dict:
        """Senaste anrop per match: {match_id: {"event_id", "asked_at",
        "markets": {marknad: {"observed_at", "listed", "line", "changed_at"}}}}.
        `asked_at` = senaste försöket (även misslyckat) och styr insamlarens
        takt; marknaderna bär bara lyckade svar."""
        where, args = self._oddset_ids_clause(match_ids)
        out: dict[str, dict] = {}
        for r in self.conn.execute(
                f"SELECT match_id, MAX(observed_at) AS asked_at FROM "
                f"oddset_betexplorer_capture WHERE {where} AND book=? "
                f"GROUP BY match_id", [*args, book]).fetchall():
            out[r["match_id"]] = {"asked_at": r["asked_at"], "markets": {}}
        for r in self.conn.execute(
                f"SELECT match_id, event_id, market, observed_at, listed, line, "
                f"changed_at FROM oddset_betexplorer_capture WHERE id IN ("
                f"SELECT MAX(id) FROM oddset_betexplorer_capture WHERE {where} "
                f"AND book=? AND ok=1 GROUP BY match_id, market)",
                [*args, book]).fetchall():
            st = out.setdefault(r["match_id"], {"asked_at": r["observed_at"],
                                                "markets": {}})
            st["event_id"] = r["event_id"]
            st["markets"][r["market"]] = {
                "observed_at": r["observed_at"], "listed": bool(r["listed"]),
                "line": r["line"],
                "changed_at": json.loads(r["changed_at"]) if r["changed_at"] else {}}
        return out

    @staticmethod
    def _oddset_ids_clause(ids: list[str]) -> tuple[str, list]:
        if not ids:
            return "1=0", []
        return f"match_id IN ({','.join('?' * len(ids))})", list(ids)

    def oddset_latest(self, ids: list[str]) -> dict[str, dict]:
        """Senaste pris + observationsstatus per marknad.

        fetched_at är senaste prisförändringen, last_seen_at den äldsta senaste
        bekräftelsen bland marknadens obligatoriska tecken. derived viks in
        under Pinnacle men vinner bara när den direkta 1X2-marknaden inte är
        tillgänglig.
        """
        where, args = self._oddset_ids_clause(ids)
        rows = self.conn.execute(
            f"SELECT id, match_id, source, market, sign, odds, line, fetched_at, "
            f"last_seen_at, available FROM oddset_odds s WHERE {where} AND id=("
            f"SELECT id FROM oddset_odds WHERE match_id=s.match_id "
            f"AND source=s.source AND market=s.market AND sign=s.sign "
            f"ORDER BY fetched_at DESC, id DESC LIMIT 1)", args).fetchall()
        raw: dict[str, dict] = {}
        for r in rows:
            m = raw.setdefault(r["match_id"], {}).setdefault(r["source"], {}) \
                   .setdefault(r["market"], {"_selections": {}})
            m[r["sign"]] = r["odds"]
            if r["line"] is not None:
                m["line"] = r["line"]
            m["_selections"][r["sign"]] = {
                "available": bool(r["available"]),
                "last_seen_at": r["last_seen_at"],
                "fetched_at": r["fetched_at"],
                "line": r["line"],
            }

        def finalize(market: str, m: dict) -> dict:
            signs = self.ODDSET_SIGNS.get(market, ())
            states = m.pop("_selections", {})
            complete = all(s in states for s in signs)
            lines = {states[s]["line"] for s in signs if s in states}
            line_ok = market == "1x2" or (complete and len(lines) == 1 and None not in lines)
            m["available"] = bool(
                complete and line_ok and all(states[s]["available"] for s in signs))
            seen = [states[s]["last_seen_at"] for s in signs
                    if s in states and states[s]["last_seen_at"]]
            changed = [states[s]["fetched_at"] for s in signs
                       if s in states and states[s]["fetched_at"]]
            m["last_seen_at"] = min(seen) if seen else None
            m["fetched_at"] = max(changed) if changed else None
            m["selections"] = states
            return m

        for sources in raw.values():
            for markets in sources.values():
                for market, m in list(markets.items()):
                    markets[market] = finalize(market, m)

        out: dict[str, dict] = {}
        for mid, sources in raw.items():
            target = out.setdefault(mid, {})
            for source, markets in sources.items():
                if source == "derived":
                    continue
                target[source] = markets
            derived = sources.get("derived", {}).get("1x2")
            if derived:
                direct = target.setdefault("pinnacle", {}).get("1x2")
                if direct is None or (not direct.get("available") and derived.get("available")):
                    target["pinnacle"]["1x2"] = {**derived, "derived": True}
        return out

    def oddset_record_source_health(self, source: str, league: str, scope: str,
                                    checked_at: str, ok: bool, event_count: int = 0,
                                    error: Optional[str] = None) -> None:
        self.conn.execute(
            "INSERT INTO oddset_source_health(source, league, scope, checked_at, ok, "
            "event_count, error) VALUES(?,?,?,?,?,?,?) ON CONFLICT(source,league,scope) "
            "DO UPDATE SET checked_at=excluded.checked_at, ok=excluded.ok, "
            "event_count=excluded.event_count, error=excluded.error",
            (source, league, scope, checked_at, int(ok), event_count,
             (error or "")[:240] or None))
        # Samma observation även i den append-only historiken. OR IGNORE: två
        # kontroller med identisk tidsstämpel är samma observation, inte två.
        self.conn.execute(
            "INSERT OR IGNORE INTO oddset_source_health_log(source, league, scope, "
            "checked_at, ok, event_count, error) VALUES(?,?,?,?,?,?,?)",
            (source, league, scope, checked_at, int(ok), event_count,
             (error or "")[:240] or None))
        self._commit()

    def oddset_source_health_history(self, source: Optional[str] = None,
                                     scope: Optional[str] = None,
                                     since: Optional[str] = None,
                                     limit: int = 500) -> list[dict]:
        """Kontrollhistorik, nyast först. Bevisar ATT en källa lästes."""
        where, args = [], []
        if source:
            where.append("source = ?"); args.append(source)
        if scope:
            where.append("scope = ?"); args.append(scope)
        if since:
            where.append("checked_at >= ?"); args.append(since)
        sql = ("SELECT source, league, scope, checked_at, ok, event_count, error "
               "FROM oddset_source_health_log")
        if where:
            sql += " WHERE " + " AND ".join(where)
        sql += " ORDER BY checked_at DESC, source, league, scope LIMIT ?"
        args.append(int(limit))
        return [dict(r) | {"ok": bool(r["ok"])}
                for r in self.conn.execute(sql, args).fetchall()]

    def pool_match_diagnostic_record(self, product: str, draw_number: int,
                                     events: dict[int, dict], observed_at: str) -> int:
        """Bokför högst fem avvisade sökledtrådar per event (append/upsert).

        `events`: {event_number: {svs_home, svs_away, match_start, cand_home,
        cand_away, cand_start, side_home, side_away, score, swapped}}."""
        expanded = []
        for event, detail in events.items():
            seen = set()
            for candidate in (detail.get("candidates") or [detail])[:5]:
                key = (candidate.get("cand_home"), candidate.get("cand_away"))
                if key in seen:
                    continue
                seen.add(key)
                expanded.append((event, {**detail, **candidate}))
        rows = [(product, int(draw_number), int(event), d.get("svs_home"), d.get("svs_away"),
                 d.get("match_start"), d["cand_home"], d["cand_away"], d.get("cand_start"),
                 d.get("side_home"), d.get("side_away"), d.get("score"),
                 int(bool(d.get("swapped"))), observed_at, observed_at)
                for event, d in expanded if d.get("cand_home") and d.get("cand_away")]
        if not rows:
            return 0
        before = self.conn.total_changes
        with self.bulk():
            self.conn.executemany(
                "INSERT INTO pool_match_diagnostic (product, draw_number, event_number, "
                "svs_home, svs_away, match_start, cand_home, cand_away, cand_start, "
                "side_home, side_away, score, swapped, first_seen_at, last_seen_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                "ON CONFLICT(product, draw_number, event_number, cand_home, cand_away) "
                "DO UPDATE SET last_seen_at=excluded.last_seen_at, "
                "n_seen=pool_match_diagnostic.n_seen+1, side_home=excluded.side_home, "
                "side_away=excluded.side_away, score=excluded.score, "
                "swapped=excluded.swapped, cand_start=excluded.cand_start", rows)
        return self.conn.total_changes - before

    def oddset_prune_source_health_log(self, keep_days: int = 30,
                                       now: dt.datetime | None = None) -> int:
        """Beskär historiken. 84 kombinationer × varje varv växer annars fort.

        Gränsen räknas från ett injicerat `now`, aldrig från SQL:ens egen
        klocka: ett test med fasta datum får annars ett bäst-före-datum och
        blir rött den dag raderna hunnit bli äldre än `keep_days`.
        """
        now = now or dt.datetime.now(dt.timezone.utc)
        if now.tzinfo is not None:
            now = now.astimezone(dt.timezone.utc)
        cutoff = (now - dt.timedelta(days=int(keep_days))).strftime("%Y-%m-%dT%H:%M:%SZ")
        cur = self.conn.execute(
            "DELETE FROM oddset_source_health_log WHERE checked_at < ?", (cutoff,))
        self._commit()
        return cur.rowcount or 0

    def oddset_source_health(self) -> list[dict]:
        return [dict(r) | {"ok": bool(r["ok"])} for r in self.conn.execute(
            "SELECT source, league, scope, checked_at, ok, event_count, error "
            "FROM oddset_source_health ORDER BY source, league, scope").fetchall()]

    def oddset_save_live_capture(self, capture: dict) -> int:
        """Spara en observerad livebild idempotent; inga härledda signaler."""
        required = ("event_id", "captured_at", "capture_version", "league",
                    "home", "away", "status", "home_score", "away_score")
        if any(capture.get(key) is None for key in required):
            raise ValueError("live-capture saknar obligatoriskt fält")
        columns = (
            "event_id", "captured_at", "capture_version", "league",
            "tournament", "home", "away", "start_at", "status", "minute",
            "home_score", "away_score", "xg_home", "xg_away",
            "big_chances_home", "big_chances_away", "shots_home",
            "shots_away", "shots_on_home", "shots_on_away",
            "shots_inside_home", "shots_inside_away", "touches_box_home",
            "touches_box_away", "corners_home", "corners_away",
            "radar_version",
        )
        cur = self.conn.execute(
            f"INSERT OR IGNORE INTO oddset_live_capture({','.join(columns)}) "
            f"VALUES({','.join('?' for _ in columns)})",
            tuple(self._with_radar_version(capture).get(key)
                  for key in columns))
        self._commit()
        return cur.rowcount

    LIVE_FOTMOB_COLUMNS = (
        "fotmob_id", "captured_at", "capture_version", "league", "tournament",
        "home", "away", "start_at", "minute", "home_score", "away_score",
        "xg_home", "xg_away", "xgot_home", "xgot_away", "xg_open_home",
        "xg_open_away", "big_chances_home", "big_chances_away", "shots_home",
        "shots_away", "shots_on_home", "shots_on_away", "shots_inside_home",
        "shots_inside_away", "radar_version",
    )

    @staticmethod
    def _with_radar_version(capture: dict) -> dict:
        """Stämpla koden som producerar raden, om anroparen inte gjort det.

        Rekonstruktion ur `RADAR_*_STARTED_AT` var roten till att journalen och
        settlementet hamnade i olika kohorter: konstanten är en handskriven
        avsikt, inte en observation av vad som kördes. Versionen ska följa med
        raden — samma princip som presence-ledgern och source-health-loggen.
        """
        if capture.get("radar_version"):
            return capture
        from .live_radar import RADAR_VERSION
        return {**capture, "radar_version": RADAR_VERSION}

    def live_fotmob_save(self, capture: dict) -> int:
        """Append-once per (match, observationstid, version) — egen tabell så
        FotMobs xG aldrig kan blandas med Sofascores."""
        cols = self.LIVE_FOTMOB_COLUMNS
        cur = self.conn.execute(
            f"INSERT OR IGNORE INTO oddset_live_fotmob({','.join(cols)}) "
            f"VALUES({','.join('?' for _ in cols)})",
            tuple(self._with_radar_version(capture).get(key) for key in cols))
        self._commit()
        return cur.rowcount

    def live_fotmob_captures(self, since: Optional[str] = None,
                             capture_version: Optional[str] = None) -> list[dict]:
        query = "SELECT * FROM oddset_live_fotmob WHERE 1=1"
        args: list = []
        if since:
            query += " AND captured_at>=?"
            args.append(since)
        if capture_version:
            query += " AND capture_version=?"
            args.append(capture_version)
        query += " ORDER BY fotmob_id, captured_at"
        return [dict(row) for row in self.conn.execute(query, args)]

    LIVE_FLASHSCORE_COLUMNS = (
        "flashscore_id", "captured_at", "capture_version", "league",
        "tournament", "home", "away", "start_at", "minute", "home_score",
        "away_score", "xg_home", "xg_away", "xgot_home", "xgot_away",
        "big_chances_home", "big_chances_away", "shots_home", "shots_away",
        "shots_on_home", "shots_on_away", "shots_inside_home",
        "shots_inside_away", "corners_home", "corners_away",
        "shots_off_home", "shots_off_away",
        "shots_blocked_home", "shots_blocked_away",
        "touches_box_home", "touches_box_away",
        "saves_home", "saves_away",
        "possession_home", "possession_away", "stage_label", "stage_name",
        "radar_version",
    )

    def live_flashscore_save(self, capture: dict) -> int:
        """Append-once per (match, observationstid, version) — egen tabell så
        Flashscores xG aldrig kan blandas med FotMobs eller Sofascores."""
        cols = self.LIVE_FLASHSCORE_COLUMNS
        cur = self.conn.execute(
            f"INSERT OR IGNORE INTO oddset_live_flashscore({','.join(cols)}) "
            f"VALUES({','.join('?' for _ in cols)})",
            tuple(self._with_radar_version(capture).get(key) for key in cols))
        self._commit()
        return cur.rowcount

    def live_flashscore_captures(
            self, since: Optional[str] = None,
            capture_version: Optional[str] = None) -> list[dict]:
        query = "SELECT * FROM oddset_live_flashscore WHERE 1=1"
        args: list = []
        if since:
            query += " AND captured_at>=?"
            args.append(since)
        if capture_version:
            query += " AND capture_version=?"
            args.append(capture_version)
        query += " ORDER BY flashscore_id, captured_at"
        return [dict(row) for row in self.conn.execute(query, args)]

    def live_provider_series(self, provider: str, event_id,
                             capture_version: str) -> list[dict]:
        """En providers råserie för signal-settlement, aldrig en källblandning."""
        if provider == "flashscore":
            # Flashscores id är en sträng, inte ett heltal — konverteras aldrig.
            return [dict(row) for row in self.conn.execute(
                "SELECT * FROM oddset_live_flashscore WHERE flashscore_id=? "
                "AND capture_version=? ORDER BY captured_at",
                (str(event_id), capture_version))]
        if provider == "sofascore":
            table, id_column = "oddset_live_capture", "event_id"
        elif provider == "fotmob":
            table, id_column = "oddset_live_fotmob", "fotmob_id"
        else:
            raise ValueError(f"okänd liveprovider: {provider}")
        return [dict(row) for row in self.conn.execute(
            f"SELECT * FROM {table} WHERE {id_column}=? AND capture_version=? "
            "ORDER BY captured_at",
            # Provider-id:n är ogenomskinliga även när en källa råkar använda
            # bara siffror i dag. SQLite matchar strängen mot INTEGER-affinitet
            # i de två äldre råtabellerna utan att applikationen behöver tolka
            # eller begränsa id-formatet.
            (str(event_id), capture_version))]

    def oddset_live_captures(
            self, since: Optional[str] = None,
            capture_version: Optional[str] = None) -> list[dict]:
        query = "SELECT * FROM oddset_live_capture WHERE 1=1"
        args: list = []
        if since:
            query += " AND captured_at>=?"
            args.append(since)
        if capture_version:
            query += " AND capture_version=?"
            args.append(capture_version)
        query += " ORDER BY event_id, captured_at"
        return [dict(row) for row in self.conn.execute(query, args).fetchall()]

    LIVE_SETTLEMENT_COLUMNS = (
        "provider", "event_id", "captured_at", "capture_version", "league",
        "minute", "score_diff", "signal", "signal_type", "signal_version",
        "outcome_15min", "outcome_more_before_ft", "censored_15min",
        "censored_ft", "settled_at",
    )

    def live_settlement_save(self, row: dict) -> int:
        """Append-once per ögonblick — en settlad rad skrivs aldrig om."""
        cols = self.LIVE_SETTLEMENT_COLUMNS
        if row.get("event_id") is None:
            raise ValueError("moment-settlement saknar provider-event-id")
        values = {**row, "event_id": str(row["event_id"])}
        cur = self.conn.execute(
            f"INSERT OR IGNORE INTO oddset_live_moment_settlement"
            f"({','.join(cols)}) VALUES({','.join('?' for _ in cols)})",
            tuple(values.get(key) for key in cols))
        self._commit()
        return cur.rowcount

    def live_settlement_keys(self, since: Optional[str] = None) -> set[tuple]:
        """Naturliga nycklar för redan settlade ögonblick (aldrig omskrivning).

        `since` (nattpasset 2026-11-30): bara nycklar från fönstret som ska
        settlas — förut lästes hela den växande tabellen in i minnet varje tick."""
        sql = ("SELECT provider, event_id, captured_at, capture_version "
               "FROM oddset_live_moment_settlement")
        args: tuple = ()
        if since:
            sql += " WHERE captured_at >= ?"
            args = (since,)
        return {(r["provider"], str(r["event_id"]), r["captured_at"],
                 r["capture_version"])
                for r in self.conn.execute(sql, args)}

    def live_settlement_rows(self) -> list[dict]:
        rows = [dict(row) for row in self.conn.execute(
            "SELECT * FROM oddset_live_moment_settlement "
            "ORDER BY provider, event_id, captured_at")]
        # Samma kontrakt även under den korta övergången innan prodtabellen
        # har migrerats från INTEGER-affinitet till TEXT.
        for row in rows:
            row["event_id"] = str(row["event_id"])
        return rows

    LIVE_SIGNAL_COLUMNS = (
        "match_key", "match_id", "provider", "provider_event_id",
        "captured_at", "capture_version", "signal_version", "league",
        "tournament", "home", "away", "start_at", "minute", "home_score",
        "away_score", "signal_level", "signal_type", "signal_team",
        "signal_side", "signal_score", "chance_gap", "total_gap", "recent_xg",
        "proxy_index", "remaining_min", "reason", "xg_home", "xg_away",
        "big_chances_home", "big_chances_away", "shots_on_home",
        "shots_on_away", "shots_inside_home", "shots_inside_away",
        "odds_source", "odds_observed_at", "ou_line", "over_odds",
        "under_odds", "odds_status", "recorded_at", "clock_source",
        "clock_observed_at",
    )
    LIVE_SIGNAL_QUOTE_COLUMNS = (
        "signal_id", "source", "provider_event_id", "observed_at",
        "checked_at", "status", "line", "over_odds", "under_odds",
        "selected", "age_s",
    )

    def live_signal_locked_key(self, signal_version: str,
                               identities: list[tuple[str, str]]
                               ) -> Optional[str]:
        """Först bokförda match_key för någon av providertidentiteterna.

        Nyckellåset (2026-08-01): match_key får ALDRIG byta identitet för
        samma fysiska match — annars dubbleras blindkohorten när kanonisk
        länkning dyker upp mitt i matchen eller kortet byter bärande källa."""
        for provider, event_id in identities:
            row = self.conn.execute(
                "SELECT match_key FROM oddset_live_signal "
                "WHERE provider=? AND provider_event_id=? AND signal_version=? "
                "ORDER BY id LIMIT 1",
                (provider, str(event_id), signal_version)).fetchone()
            if row:
                return row["match_key"]
        return None

    def live_signal_recent_keys(self, signal_version: str,
                                since: str) -> list[dict]:
        """Nyliga journalnycklar med provider/lag/starttid — för lagbaserat
        nyckellås när providrarna inte delar event-id (fotmob↔sofascore-flip).
        Provider och start_at behövs som spärrar: samma provider utan
        id-träff är bevisat en ANNAN match, och starttiden skiljer
        dubbelmöten åt."""
        return [dict(row) for row in self.conn.execute(
            "SELECT DISTINCT match_key, provider, league, home, away, start_at "
            "FROM oddset_live_signal WHERE signal_version=? AND captured_at>=?",
            (signal_version, since))]

    def live_signal_exists(self, match_key: str, signal_version: str,
                           signal_type: str, signal_level: str) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM oddset_live_signal WHERE match_key=? "
            "AND signal_version=? AND signal_type=? AND signal_level=?",
            (match_key, signal_version, signal_type, signal_level)).fetchone() \
            is not None

    def live_signal_save(self, row: dict, quotes: Optional[list[dict]] = None) -> int:
        """Append-once signal + dess källjämförelse i en transaktion."""
        cols = self.LIVE_SIGNAL_COLUMNS
        if row.get("provider_event_id") is None:
            raise ValueError("live-signal saknar provider-event-id")
        values = {**row, "provider_event_id": str(row["provider_event_id"])}
        with self.bulk():
            cur = self.conn.execute(
                f"INSERT OR IGNORE INTO oddset_live_signal({','.join(cols)}) "
                f"VALUES({','.join('?' for _ in cols)})",
                tuple(values.get(key) for key in cols))
            if cur.rowcount:
                signal_id = int(cur.lastrowid)
                qcols = self.LIVE_SIGNAL_QUOTE_COLUMNS
                for quote in quotes or []:
                    qvalues = {**quote, "signal_id": signal_id}
                    self.conn.execute(
                        f"INSERT INTO oddset_live_signal_quote({','.join(qcols)}) "
                        f"VALUES({','.join('?' for _ in qcols)})",
                        tuple(qvalues.get(key) for key in qcols))
        return cur.rowcount

    def live_signal_quotes(self, signal_ids: Optional[list[int]] = None
                           ) -> list[dict]:
        query = "SELECT * FROM oddset_live_signal_quote"
        args: list = []
        if signal_ids is not None:
            if not signal_ids:
                return []
            query += f" WHERE signal_id IN ({','.join('?' for _ in signal_ids)})"
            args.extend(int(signal_id) for signal_id in signal_ids)
        query += " ORDER BY signal_id,source"
        return [dict(row) for row in self.conn.execute(query, args)]

    def live_signal_rows(self, limit: Optional[int] = None) -> list[dict]:
        query = "SELECT * FROM oddset_live_signal ORDER BY captured_at,id"
        args: list = []
        if limit is not None:
            query = ("SELECT * FROM (SELECT * FROM oddset_live_signal "
                     "ORDER BY captured_at DESC,id DESC LIMIT ?) "
                     "ORDER BY captured_at,id")
            args.append(int(limit))
        return [dict(row) for row in self.conn.execute(query, args)]

    def live_unsettled_signals(self) -> list[dict]:
        return [dict(row) for row in self.conn.execute(
            "SELECT s.* FROM oddset_live_signal s "
            "LEFT JOIN oddset_live_signal_result r ON r.signal_id=s.id "
            "WHERE r.signal_id IS NULL ORDER BY s.captured_at,s.id")]

    LIVE_SIGNAL_RESULT_COLUMNS = (
        "signal_id", "settled_at", "final_home_score", "final_away_score",
        "goals_after_signal", "outcome_15min", "outcome_more_before_ft",
        "censored_15min", "censored_ft", "over_result", "over_profit",
        "result_source", "result_key",
    )

    def live_signal_result_save(self, row: dict) -> int:
        """Append-once: ett signalresultat skrivs aldrig om."""
        cols = self.LIVE_SIGNAL_RESULT_COLUMNS
        cur = self.conn.execute(
            f"INSERT OR IGNORE INTO oddset_live_signal_result({','.join(cols)}) "
            f"VALUES({','.join('?' for _ in cols)})",
            tuple(row.get(key) for key in cols))
        self._commit()
        return cur.rowcount

    def live_signal_results(self) -> list[dict]:
        return [dict(row) for row in self.conn.execute(
            "SELECT * FROM oddset_live_signal_result ORDER BY signal_id")]

    def live_signal_facit_rows(self) -> list[dict]:
        rows = [dict(row) for row in self.conn.execute(
            "SELECT s.*,r.settled_at,r.final_home_score,r.final_away_score,"
            "r.goals_after_signal,r.outcome_15min,r.outcome_more_before_ft,"
            "r.censored_15min,r.censored_ft,r.over_result,r.over_profit,"
            "r.result_source,r.result_key FROM oddset_live_signal s "
            "LEFT JOIN oddset_live_signal_result r ON r.signal_id=s.id "
            "ORDER BY s.captured_at,s.id")]
        quotes_by_signal: dict[int, list[dict]] = {}
        for quote in self.live_signal_quotes([row["id"] for row in rows]):
            quotes_by_signal.setdefault(quote["signal_id"], []).append(quote)
        for row in rows:
            row["odds_quotes"] = quotes_by_signal.get(row["id"], [])
        return rows

    def oddset_movement(self, ids: list[str]) -> dict[str, dict]:
        """Rörelse (first/last/min/max/n + punktserie) för alla givna matcher i en
        fråga. -> {match_id: {source: {market: {sign: agg}}}}. 'derived' → 'pinnacle'.
        Punkterna bär linjen (AH/ÖU/hörnor) — first_l/last_l visar linjeflytt."""
        where, args = self._oddset_ids_clause(ids)
        rows = self.conn.execute(
            f"SELECT match_id, source, market, sign, odds, line, fetched_at "
            f"FROM oddset_odds "
            f"WHERE {where} AND odds IS NOT NULL ORDER BY fetched_at", args).fetchall()
        out: dict[str, dict] = {}
        for r in rows:
            src = "pinnacle" if r["source"] == "derived" else r["source"]
            agg = out.setdefault(r["match_id"], {}).setdefault(src, {}) \
                     .setdefault(r["market"], {})
            a = agg.get(r["sign"])
            o, t, ln = r["odds"], r["fetched_at"], r["line"]
            if a is None:
                agg[r["sign"]] = {"first": o, "last": o, "min": o, "max": o, "n": 1,
                                  "first_t": t, "last_t": t, "first_l": ln, "last_l": ln,
                                  "pts": [{"t": t, "o": o, "l": ln}]}
            else:
                a["last"], a["last_t"], a["n"] = o, t, a["n"] + 1
                a["last_l"] = ln
                a["min"], a["max"] = min(a["min"], o), max(a["max"], o)
                a["pts"].append({"t": t, "o": o, "l": ln})
        return out

    # SOFASCORE FÖRE FLASHSCORE FÖR RESULTATSTATISTIK (Samans beslut
    # 2026-08-21). Flashscore stod först sedan den blev radarns ANKARE — men
    # det argumentet gäller LIVE, där Sofascore rapporterade xG som 0.0 i
    # stället för att utelämna det. För settlad resultatstatistik finns inget
    # sådant problem (`_xg_is_measured` fångar 0.0-paren), och de två mäter
    # bevisligen inte samma sak:
    #
    #   47 matcher där båda mätt: Flashscore − Sofascore = −0,19 xG per lag
    #   i snitt (median 0,00, sd 0,38, största avvikelse 1,99). Bara 63 % av
    #   värdena ligger inom ±0,10.
    #
    # Med Flashscore först vann den ALLA 47, och eftersom den började samla
    # 2026-08-06 låg de uteslutande på de NYASTE matcherna — 45 % av
    # Allsvenskans 40 senaste, 42 % av Eliteseriens, 55 % av MLS. Fitten är
    # tidsviktad, så exakt de tyngst vägande matcherna bytte skala mitt i
    # serien och modellen läste ett anfallstapp som bara var ett källbyte.
    #
    # Sofascore bär 6 541 av 6 611 xG-rader och hela modellsidans historik.
    # Att låta den vinna gör serien ENKÄLLIG; Flashscore står kvar som
    # korskontroll och som fallback när Sofascore genuint saknar matchen,
    # alltid stämplad med provider så en blandad rad går att se.
    RESULT_STATS_PRIORITY = (
        "sofascore", "flashscore", "football_data", "legacy",
    )

    @staticmethod
    def _result_source(source: Optional[str]) -> Optional[str]:
        """Resultatproveniens utan gamla statistiktaggar.

        `+fs` användes kort som xG-proveniens och gjorde därmed en football-
        data-rad osynlig för identitetsmergens fd-kanon. Nya statistikfält har
        en egen tabell; resultatkällan får aldrig överlastas igen.
        """
        if source is None:
            return None
        cleaned = str(source).replace("+fs", "")
        return cleaned or None

    @staticmethod
    def _inferred_stats_provider(row: dict) -> str:
        explicit = row.get("stats_provider")
        if explicit:
            return str(explicit)
        source = str(row.get("source") or "")
        if "+fs" in source:
            return "flashscore"
        if source == "sofa":
            return "sofascore"
        if (source == "fd" and row.get("xg_h") is None
                and row.get("xg_a") is None):
            return "football_data"
        return "legacy"

    def oddset_save_result_stats(self, row: dict) -> int:
        """Spara en providers statistikobservation, utan källblandning.

        En provider får komplettera NULL-fält men aldrig skriva om en redan
        observerad siffra. Olika providers får varsin rad och kan därför
        jämföras i efterhand; valet till modellen sker först vid läsning.
        """
        if all(row.get(key) is None for key in
               ("xg_h", "xg_a", "cor_h", "cor_a")):
            return 0
        provider = str(row["provider"])
        has_xg = row.get("xg_h") is not None or row.get("xg_a") is not None
        has_corners = (row.get("cor_h") is not None or
                       row.get("cor_a") is not None)
        # Äldre anrop skickar ett gemensamt `observed_at`. Det får bara
        # appliceras på de familjer som faktiskt finns i just detta anrop.
        xg_observed_at = (row.get("xg_observed_at") or row.get("observed_at")
                          if has_xg else None)
        corners_observed_at = (
            row.get("corners_observed_at") or row.get("observed_at")
            if has_corners else None)
        cur = self.conn.execute(
            "INSERT INTO oddset_result_stats(league,date,home,away,provider,"
            "provider_event_id,xg_observed_at,corners_observed_at,match_start_at,"
            "final_home_score,final_away_score,xg_h,xg_a,cor_h,cor_a) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(league,date,home,away,provider) DO UPDATE SET "
            "provider_event_id=COALESCE(oddset_result_stats.provider_event_id,"
            "excluded.provider_event_id), "
            # Om ett gammalt delpar kompletteras nu ska tiden beskriva när
            # det kompletta paret faktiskt blev tillgängligt. Redan kompletta
            # par och deras tider är write-once.
            "xg_observed_at=CASE WHEN oddset_result_stats.xg_h IS NOT NULL "
            "AND oddset_result_stats.xg_a IS NOT NULL THEN "
            "oddset_result_stats.xg_observed_at WHEN "
            "COALESCE(oddset_result_stats.xg_h,excluded.xg_h) IS NOT NULL "
            "AND COALESCE(oddset_result_stats.xg_a,excluded.xg_a) IS NOT NULL "
            "THEN excluded.xg_observed_at ELSE "
            "COALESCE(oddset_result_stats.xg_observed_at,"
            "excluded.xg_observed_at) END, "
            "corners_observed_at=CASE WHEN oddset_result_stats.cor_h IS NOT NULL "
            "AND oddset_result_stats.cor_a IS NOT NULL THEN "
            "oddset_result_stats.corners_observed_at WHEN "
            "COALESCE(oddset_result_stats.cor_h,excluded.cor_h) IS NOT NULL "
            "AND COALESCE(oddset_result_stats.cor_a,excluded.cor_a) IS NOT NULL "
            "THEN excluded.corners_observed_at ELSE "
            "COALESCE(oddset_result_stats.corners_observed_at,"
            "excluded.corners_observed_at) END, "
            "match_start_at=COALESCE(oddset_result_stats.match_start_at,"
            "excluded.match_start_at), "
            "final_home_score=COALESCE(oddset_result_stats.final_home_score,"
            "excluded.final_home_score), "
            "final_away_score=COALESCE(oddset_result_stats.final_away_score,"
            "excluded.final_away_score), "
            "xg_h=COALESCE(oddset_result_stats.xg_h,excluded.xg_h), "
            "xg_a=COALESCE(oddset_result_stats.xg_a,excluded.xg_a), "
            "cor_h=COALESCE(oddset_result_stats.cor_h,excluded.cor_h), "
            "cor_a=COALESCE(oddset_result_stats.cor_a,excluded.cor_a)",
            (row["league"], row["date"], row["home"], row["away"], provider,
             row.get("provider_event_id"), xg_observed_at,
             corners_observed_at,
             row.get("match_start_at"), row.get("final_home_score"),
             row.get("final_away_score"), row.get("xg_h"), row.get("xg_a"),
             row.get("cor_h"), row.get("cor_a")))
        self._commit()
        return cur.rowcount

    def oddset_result_stats(self, league: Optional[str] = None,
                            since: Optional[str] = None,
                            provider: Optional[str] = None) -> list[dict]:
        clauses, args = [], []
        if league is not None:
            clauses.append("league=?")
            args.append(league)
        if since is not None:
            clauses.append("date>=?")
            args.append(since)
        if provider is not None:
            clauses.append("provider=?")
            args.append(provider)
        query = "SELECT * FROM oddset_result_stats"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY date, home, away, provider"
        return [dict(row) for row in self.conn.execute(query, args)]

    def oddset_fill_xg(self, r: dict, tag: str = "+fs") -> int:
        """Kompatibilitetsväg: lagra Flashscore som en separat observation.

        `tag` ignoreras avsiktligt. Resultatets `source` ändras aldrig av en
        statistikprovider; äldre anrop får ändå rätt nya semantik.
        """
        return self.oddset_save_result_stats({
            **r, "provider": r.get("provider") or "flashscore",
        })

    def oddset_save_result(self, r: dict) -> None:
        """Upserta resultatskelettet och routa statistik till providerlagret.

        Mål är write-once via COALESCE. xG/hörnor skrivs aldrig i matchraden;
        även äldre anrop med sådana fält får en separat providerobservation.
        """
        source = self._result_source(r.get("source"))
        self.conn.execute(
            "INSERT INTO oddset_results(league, date, home, away, home_raw, away_raw, "
            "hg, ag, xg_h, xg_a, cor_h, cor_a, source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(league, date, home, away) DO UPDATE SET "
            # En komplett FD-rad är facitets kanon och måste vinna som ETT
            # paket. Att bara byta source/namn men behålla Sofa-mål gav falsk
            # proveniens och kunde återinföra straffläggningsresultat.
            "hg=CASE WHEN excluded.source='fd' AND excluded.hg IS NOT NULL "
            "AND excluded.ag IS NOT NULL THEN excluded.hg "
            "ELSE COALESCE(oddset_results.hg,excluded.hg) END, "
            "ag=CASE WHEN excluded.source='fd' AND excluded.hg IS NOT NULL "
            "AND excluded.ag IS NOT NULL THEN excluded.ag "
            "ELSE COALESCE(oddset_results.ag,excluded.ag) END, "
            "source=CASE WHEN excluded.source='fd' AND excluded.hg IS NOT NULL "
            "AND excluded.ag IS NOT NULL THEN 'fd' "
            "ELSE COALESCE(oddset_results.source,excluded.source) END, "
            "home_raw=CASE WHEN excluded.source='fd' AND excluded.hg IS NOT NULL "
            "AND excluded.ag IS NOT NULL THEN excluded.home_raw "
            "ELSE COALESCE(oddset_results.home_raw,excluded.home_raw) END, "
            "away_raw=CASE WHEN excluded.source='fd' AND excluded.hg IS NOT NULL "
            "AND excluded.ag IS NOT NULL THEN excluded.away_raw "
            "ELSE COALESCE(oddset_results.away_raw,excluded.away_raw) END",
            (r["league"], r["date"], r["home"], r["away"], r.get("home_raw"),
             r.get("away_raw"), r.get("hg"), r.get("ag"), None, None, None,
             None, source))
        if any(r.get(key) is not None for key in
               ("xg_h", "xg_a", "cor_h", "cor_a")):
            self.oddset_save_result_stats({
                "league": r["league"], "date": r["date"],
                "home": r["home"], "away": r["away"],
                "provider": self._inferred_stats_provider(r),
                "provider_event_id": r.get("provider_event_id"),
                "observed_at": r.get("stats_observed_at"),
                "match_start_at": r.get("match_start_at"),
                "final_home_score": r.get("hg"),
                "final_away_score": r.get("ag"),
                "xg_h": r.get("xg_h"), "xg_a": r.get("xg_a"),
                "cor_h": r.get("cor_h"), "cor_a": r.get("cor_a"),
            })
        self._commit()

    def oddset_results(self, league: str, since: Optional[str] = None) -> list[dict]:
        q, args = "SELECT * FROM oddset_results WHERE league=? AND hg IS NOT NULL", [league]
        if since:
            q += " AND date >= ?"
            args.append(since)
        q += " ORDER BY date"
        rows = [dict(r) for r in self.conn.execute(q, args).fetchall()]
        stats = self.oddset_result_stats(league, since)
        grouped: dict[tuple[str, str, str, str], list[dict]] = {}
        for stat in stats:
            grouped.setdefault((stat["league"], stat["date"], stat["home"],
                                stat["away"]), []).append(stat)
        priority = {provider: index for index, provider in
                    enumerate(self.RESULT_STATS_PRIORITY)}

        def provider_rank(stat: dict) -> tuple:
            return (priority.get(stat["provider"], len(priority)),
                    stat["provider"])

        for row in rows:
            candidates = grouped.get((row["league"], row["date"], row["home"],
                                      row["away"])) or []
            xg_rows = [stat for stat in candidates
                       if stat.get("xg_h") is not None and
                       stat.get("xg_a") is not None]
            corner_rows = [stat for stat in candidates
                           if stat.get("cor_h") is not None and
                           stat.get("cor_a") is not None]
            if xg_rows:
                selected = min(xg_rows, key=provider_rank)
                row["xg_h"], row["xg_a"] = selected["xg_h"], selected["xg_a"]
                row["xg_provider"] = selected["provider"]
                row["xg_provider_event_id"] = selected.get("provider_event_id")
                row["xg_observed_at"] = selected.get("xg_observed_at")
            else:
                row["xg_provider"] = None
            if corner_rows:
                selected = min(corner_rows, key=provider_rank)
                row["cor_h"], row["cor_a"] = selected["cor_h"], selected["cor_a"]
                row["corners_provider"] = selected["provider"]
                row["corners_provider_event_id"] = selected.get("provider_event_id")
                row["corners_observed_at"] = selected.get("corners_observed_at")
            else:
                row["corners_provider"] = None
            if xg_rows or corner_rows:
                # Äldre diagnostik läser detta fält; xG är dess primära mening.
                row["stats_provider"] = (row.get("xg_provider") or
                                         row.get("corners_provider"))
            elif any(row.get(key) is not None for key in
                     ("xg_h", "xg_a", "cor_h", "cor_a")):
                # Övergångsskydd innan den explicita migreringen körts.
                inferred = self._inferred_stats_provider(row)
                row["xg_provider"] = inferred if row.get("xg_h") is not None else None
                row["corners_provider"] = (
                    inferred if row.get("cor_h") is not None else None)
                row["stats_provider"] = inferred
            else:
                row["xg_provider"] = None
                row["corners_provider"] = None
                row["stats_provider"] = None
        return rows

    def meta_like(self, prefix: str) -> list[tuple[str, str]]:
        return [(r["key"], r["value"]) for r in self.conn.execute(
            "SELECT key, value FROM meta WHERE key LIKE ?", (prefix + "%",)).fetchall()]

    def oddset_log_flag(self, r: dict) -> None:
        """First/best per (match, marknad, tecken, lina, signalversion).

        First skrivs aldrig över. Lina och version ingår i identiteten så en
        edge på ny lina eller under ny algoritmregim inte blandas med den gamla.
        model_version = semantiskt signal-fingeravtryck (facitet delas på den);
        git_hash = exakt kodversion vid first (reproducerbarhet). Granskningen
        punkt 5: docs-commits får inte fragmentera facitet.

        anchor2_* är skuggmätning av det ANDRA ankaret vid first — aldrig
        omskrivet (samma regel som first_fair: vi mäter läget när flaggan
        föddes, inte det bästa läget i efterhand)."""
        line = r.get("line")
        line_key = (self.ODDSET_NO_LINE_KEY if line is None
                    else int(round(float(line) * 1000)))
        version = r.get("model_version") or "legacy"
        self.conn.execute(
            "INSERT INTO oddset_value_log(match_id, market, sign, line, line_key, league, "
            "description, match_start, first_at, first_odds, first_fair, first_edge, "
            "best_edge, best_at, book, tier, model_version, git_hash, "
            "anchor2_source, anchor2_fair, anchor2_edge, anchor2_note) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(match_id, market, sign, line_key, model_version) DO UPDATE SET "
            "best_edge=CASE WHEN excluded.best_edge > oddset_value_log.best_edge "
            "THEN excluded.best_edge ELSE oddset_value_log.best_edge END, "
            "best_at=CASE WHEN excluded.best_edge > oddset_value_log.best_edge "
            "THEN excluded.best_at ELSE oddset_value_log.best_at END",
            (r["match_id"], r["market"], r["sign"], line, line_key, r.get("league"),
             r.get("description"), r.get("match_start"), r["at"], r["odds"],
             r["fair"], r["edge"], r["edge"], r["at"], r.get("book"),
             r.get("tier", "sharp"), version, r.get("git_hash"),
             r.get("anchor2_source"), r.get("anchor2_fair"),
             r.get("anchor2_edge"), r.get("anchor2_note")))
        self._commit()

    def oddset_unresolved_closings(self, now_iso: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM oddset_value_log WHERE closing_fair IS NULL "
            "AND closing_note IS NULL AND match_start IS NOT NULL AND match_start < ?",
            (now_iso,)).fetchall()]

    def oddset_unsettled_outcomes(self, now_iso: str,
                                  max_age_days: int = 45) -> list[dict]:
        """1X2-flaggor utan utfall, för matcher som rimligen hunnit avgöras.
        Åldersgränsen hindrar evig omskanning av rader vars resultat aldrig
        dyker upp (ligor utan resultatkälla)."""
        floor = (dt.datetime.fromisoformat(now_iso.replace("Z", "+00:00"))
                 - dt.timedelta(days=max_age_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM oddset_value_log WHERE outcome IS NULL "
            "AND market='1x2' AND match_start IS NOT NULL "
            "AND match_start < ? AND match_start > ?",
            (now_iso, floor)).fetchall()]

    def oddset_set_outcome(self, flag: dict, outcome: int,
                           outcome_key: Optional[str]) -> None:
        self.conn.execute(
            "UPDATE oddset_value_log SET outcome=?, outcome_key=? "
            "WHERE match_id=? AND market=? AND sign=? AND line_key=? "
            "AND model_version=?",
            (outcome, outcome_key,
             flag["match_id"], flag["market"], flag["sign"], flag["line_key"],
             flag.get("model_version") or "legacy"))
        self._commit()

    def oddset_history_before(self, match_id: str, market: str,
                              before_iso: str,
                              sources: tuple[str, ...] = ("pinnacle", "derived")
                              ) -> list[dict]:
        """Prisserien för valda källor före en tidpunkt, i tidsordning.

        Default = Pinnacle (inkl. derived) — det ordinarie stängningsankaret.
        `sources` finns för skuggmätningen av ANDRA ankaret (Smarkets); byt
        ALDRIG default utan att läsa 🎯 ANKARE ≠ BOK i CLAUDE.md."""
        holes = ",".join("?" * len(sources))
        return [dict(r) for r in self.conn.execute(
            "SELECT sign, odds, line, fetched_at, last_seen_at, available "
            "FROM oddset_odds WHERE match_id=? "
            f"AND market=? AND source IN ({holes}) AND fetched_at < ? "
            "AND odds IS NOT NULL ORDER BY fetched_at, id",
            (match_id, market, *sources, before_iso)).fetchall()]

    def oddset_set_closing(self, flag: dict, fair: Optional[float],
                           odds: Optional[float], note: Optional[str],
                           closing_line: Optional[float] = None,
                           line_delta: Optional[float] = None,
                           line_move_score: Optional[float] = None,
                           anchor2_closing_fair: Optional[float] = None) -> None:
        self.conn.execute(
            "UPDATE oddset_value_log SET closing_fair=?, closing_odds=?, closing_note=?, "
            "closing_line=?, line_delta=?, line_move_score=?, "
            "anchor2_closing_fair=? WHERE match_id=? "
            "AND market=? AND sign=? AND line_key=? AND model_version=?",
            (fair, odds, note, closing_line, line_delta, line_move_score,
             anchor2_closing_fair,
             flag["match_id"], flag["market"], flag["sign"], flag["line_key"],
             flag.get("model_version") or "legacy"))
        self._commit()

    def oddset_clv_rows(self, limit: Optional[int] = None) -> list[dict]:
        """Flaggor i CLV-facitet. limit=None = HELA historiken.

        Default var tidigare 300, vilket gjorde clv_report till ett rullande
        fönster: n, snitt och grönt-kriteriet räknades bara på de 300 senaste
        flaggorna medan äldre utfall föll tyst ur facitet (survivorship).
        Sätt limit endast för visningslistor — aldrig för statistiken."""
        if limit is None:
            return [dict(r) for r in self.conn.execute(
                "SELECT * FROM oddset_value_log ORDER BY first_at DESC").fetchall()]
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM oddset_value_log ORDER BY first_at DESC LIMIT ?",
            (limit,)).fetchall()]

    # --- WP5 prediction ledger -------------------------------------------------

    def oddset_prediction_captured(self, match_id: str, horizon: str, tier: str,
                                   signal_version: str) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM oddset_prediction_capture WHERE match_id=? AND horizon=? "
            "AND tier=? AND signal_version=?",
            (match_id, horizon, tier, signal_version)).fetchone() is not None

    def oddset_capture_predictions(self, capture: dict, rows: list[dict]) -> int:
        """Spara en horisont atomärt och exakt en gång.

        Capture-raden skrivs även när rows är tom: källfrånvaro får inte
        senare maskeras som en skenbart exakt horisont. Returnerar antal nya
        prediktionsrader; 0 om horisonten redan var fångad.
        """
        with self.bulk():
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO oddset_prediction_capture(match_id, horizon, "
                "tier, signal_version, base_version, match_start, target_at, "
                "captured_at, offset_minutes, delay_minutes, row_count) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (capture["match_id"], capture["horizon"], capture["tier"],
                 capture["signal_version"], capture["base_version"],
                 capture["match_start"], capture["target_at"],
                 capture["captured_at"], capture["offset_minutes"],
                 capture["delay_minutes"], len(rows)))
            if cur.rowcount == 0:
                return 0
            for r in rows:
                self.conn.execute(
                    "INSERT INTO oddset_prediction_log(match_id, horizon, tier, market, "
                    "sign, line, line_key, league, description, match_start, target_at, "
                    "captured_at, offset_minutes, fair_prob, fair_source, fair_available, "
                    "fair_fresh, model_anchored, book, book_odds, book_available, "
                    "book_fresh, edge, eligible, is_flag, signal_version, base_version, "
                    "git_hash) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (capture["match_id"], capture["horizon"], capture["tier"],
                     r["market"], r["sign"], r.get("line"), r["line_key"],
                     capture.get("league"), capture.get("description"),
                     capture["match_start"], capture["target_at"],
                     capture["captured_at"], capture["offset_minutes"],
                     r["fair_prob"], r["fair_source"], int(r["fair_available"]),
                     int(r["fair_fresh"]), r.get("model_anchored"), r.get("book"),
                     r.get("book_odds"), int(r["book_available"]),
                     int(r["book_fresh"]), r.get("edge"), int(r["eligible"]),
                     int(r["is_flag"]), capture["signal_version"],
                     capture["base_version"], capture.get("git_hash")))
        return len(rows)

    def oddset_unresolved_predictions(self, now_iso: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM oddset_prediction_log WHERE closing_fair IS NULL "
            "AND closing_note IS NULL AND match_start < ?",
            (now_iso,)).fetchall()]

    def oddset_set_prediction_closing(
            self, row: dict, fair: Optional[float], odds: Optional[float],
            note: Optional[str], closing_line: Optional[float] = None,
            line_delta: Optional[float] = None,
            line_move_score: Optional[float] = None) -> None:
        self.conn.execute(
            "UPDATE oddset_prediction_log SET closing_fair=?, closing_odds=?, "
            "closing_note=?, closing_line=?, line_delta=?, line_move_score=? "
            "WHERE match_id=? AND horizon=? AND tier=? AND market=? AND sign=? "
            "AND signal_version=?",
            (fair, odds, note, closing_line, line_delta, line_move_score,
             row["match_id"], row["horizon"], row["tier"], row["market"],
             row["sign"], row["signal_version"]))
        self._commit()

    def oddset_prediction_rows(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT p.*, c.delay_minutes FROM oddset_prediction_log p "
            "JOIN oddset_prediction_capture c ON c.match_id=p.match_id "
            "AND c.horizon=p.horizon AND c.tier=p.tier "
            "AND c.signal_version=p.signal_version "
            "ORDER BY p.captured_at, p.match_id, p.tier, p.market, p.sign").fetchall()]

    def oddset_prediction_captures(self) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM oddset_prediction_capture ORDER BY captured_at, match_id, tier"
        ).fetchall()]

    def oddset_prediction_dashboard_summary(
            self, sharp_version: str, leagues: set[str],
            horizon_max_delay: dict[str, int]) -> dict:
        """Små aggregat för Idag utan att materialisera hela ledgern."""
        n_predictions = self.conn.execute(
            "SELECT COUNT(*) FROM oddset_prediction_log").fetchone()[0]
        n_captures = self.conn.execute(
            "SELECT COUNT(*) FROM oddset_prediction_capture").fetchone()[0]
        if not leagues:
            return {"n_predictions": n_predictions, "n_captures": n_captures,
                    "groups": []}
        placeholders = ",".join("?" for _ in leagues)
        ordered_leagues = sorted(leagues)
        rows = self.conn.execute(
            f"SELECT p.league, p.signal_version, "  # noqa: S608 — placeholders below
            "SUM(CASE WHEN c.delay_minutes <= CASE p.horizon "
            "WHEN 'm20' THEN ? WHEN 'h3' THEN ? WHEN 'h24' THEN ? ELSE -1 END "
            "AND p.eligible=1 AND p.is_flag=1 AND p.closing_fair IS NOT NULL "
            "AND p.book_odds IS NOT NULL AND p.book_fresh=1 THEN 1 ELSE 0 END) "
            "AS n_resolved FROM oddset_prediction_log p "
            "JOIN oddset_prediction_capture c ON c.match_id=p.match_id "
            "AND c.horizon=p.horizon AND c.tier=p.tier "
            "AND c.signal_version=p.signal_version "
            f"WHERE p.tier='sharp' AND p.market='1x2' "  # noqa: S608
            f"AND p.signal_version=? AND p.league IN ({placeholders}) "  # noqa: S608
            "GROUP BY p.league, p.signal_version ORDER BY p.league",
            (horizon_max_delay["m20"], horizon_max_delay["h3"],
             horizon_max_delay["h24"], sharp_version, *ordered_leagues),
        ).fetchall()
        return {
            "n_predictions": n_predictions, "n_captures": n_captures,
            "groups": [dict(row) for row in rows],
        }

    def oddset_prediction_market_rows(
            self, match_id: str, horizon: str, tier: str,
            signal_version: str, market: str) -> list[dict]:
        return [dict(row) for row in self.conn.execute(
            "SELECT * FROM oddset_prediction_log WHERE match_id=? AND horizon=? "
            "AND tier=? AND signal_version=? AND market=? ORDER BY sign",
            (match_id, horizon, tier, signal_version, market)).fetchall()]

    def oddset_prediction_capture(
            self, match_id: str, horizon: str, tier: str,
            signal_version: str) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM oddset_prediction_capture WHERE match_id=? "
            "AND horizon=? AND tier=? AND signal_version=?",
            (match_id, horizon, tier, signal_version)).fetchone()
        return dict(row) if row else None

    # --- Modell v2: frysta point-in-time-features -----------------------------

    def oddset_save_v2_features(self, capture: dict) -> bool:
        """Spara ett semantiskt versionerat feature-payload exakt en gång."""
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO oddset_v2_feature_capture(match_id, horizon, "
            "model_signal_version, feature_version, captured_at, match_start, "
            "capture_mode, payload_hash, payload_json, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (capture["match_id"], capture["horizon"],
             capture["model_signal_version"], capture["feature_version"],
             capture["captured_at"], capture["match_start"],
             capture["capture_mode"], capture["payload_hash"],
             capture["payload_json"], capture["created_at"]))
        self._commit()
        return bool(cur.rowcount)

    def oddset_v2_features(self, feature_version: Optional[str] = None) -> list[dict]:
        q, args = "SELECT * FROM oddset_v2_feature_capture", []
        if feature_version:
            q += " WHERE feature_version=?"
            args.append(feature_version)
        q += " ORDER BY captured_at, match_id, horizon, model_signal_version"
        return [dict(r) for r in self.conn.execute(q, args).fetchall()]

    # --- Modell v2.2: isolerad shadowkontroll ---------------------------------

    def oddset_save_v22_shadow(self, capture: dict) -> bool:
        columns = (
            "match_id", "horizon", "shadow_version", "feature_version",
            "sharp_signal_version", "model_signal_version", "league",
            "match_start", "target_at", "captured_at", "offset_minutes",
            "delay_minutes", "state", "eligible", "fallback_reason",
            "issues_json", "sharp_p1", "sharp_px", "sharp_p2", "v22_p1",
            "v22_px", "v22_p2", "feature_payload_hash", "created_at",
        )
        cur = self.conn.execute(
            f"INSERT OR IGNORE INTO oddset_v22_shadow_capture({','.join(columns)}) "
            f"VALUES({','.join('?' for _ in columns)})",
            tuple(capture[column] for column in columns))
        self._commit()
        return bool(cur.rowcount)

    def oddset_v22_shadows(
            self, shadow_version: Optional[str] = None) -> list[dict]:
        query, args = "SELECT * FROM oddset_v22_shadow_capture", []
        if shadow_version:
            query += " WHERE shadow_version=?"
            args.append(shadow_version)
        query += " ORDER BY captured_at,match_id,horizon"
        return [dict(row) for row in self.conn.execute(query, args).fetchall()]

    # --- WP9c: Sofascore lagmatcher i alla tävlingar ------------------------

    def oddset_save_sofa_team(self, team: dict, captured_at: str,
                              league: Optional[str] = None,
                              season_id: Optional[int] = None) -> None:
        """Upserta ett verifierat fotbollslag och, om angivet, ligascopet.

        En stub från eventlistan får aldrig radera redan hämtade arenafält.
        `detail_fetched_at` sätts därför bara av ett lyckat `/team/{id}`-svar.
        """
        if team.get("sport") != "football":
            raise ValueError(f"Sofascore-lag är inte fotboll: {team.get('sport')!r}")
        if team.get("team_id") is None or not team.get("team_key") or not team.get("name"):
            raise ValueError("Sofascore-lag saknar id eller namn")
        if (league is None) != (season_id is None):
            raise ValueError("league och season_id måste anges tillsammans")
        with self.bulk():
            self.conn.execute(
                "INSERT INTO oddset_sofa_team(team_id, team_key, name, country_code, "
                "sport, venue_id, venue_name, venue_city, venue_lat, venue_lon, "
                "first_seen_at, last_seen_at, detail_fetched_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(team_id) DO UPDATE SET "
                "team_key=excluded.team_key, name=excluded.name, "
                "country_code=COALESCE(excluded.country_code,oddset_sofa_team.country_code), "
                "sport=excluded.sport, "
                "venue_id=COALESCE(excluded.venue_id,oddset_sofa_team.venue_id), "
                "venue_name=COALESCE(excluded.venue_name,oddset_sofa_team.venue_name), "
                "venue_city=COALESCE(excluded.venue_city,oddset_sofa_team.venue_city), "
                "venue_lat=COALESCE(excluded.venue_lat,oddset_sofa_team.venue_lat), "
                "venue_lon=COALESCE(excluded.venue_lon,oddset_sofa_team.venue_lon), "
                "first_seen_at=MIN(oddset_sofa_team.first_seen_at,excluded.first_seen_at), "
                "last_seen_at=MAX(oddset_sofa_team.last_seen_at,excluded.last_seen_at), "
                "detail_fetched_at=COALESCE(excluded.detail_fetched_at,"
                "oddset_sofa_team.detail_fetched_at)",
                (team["team_id"], team["team_key"], team["name"],
                 team.get("country_code"), team["sport"], team.get("venue_id"),
                 team.get("venue_name"), team.get("venue_city"), team.get("venue_lat"),
                 team.get("venue_lon"), captured_at, captured_at,
                 team.get("detail_fetched_at")))
            if league is not None:
                self.conn.execute(
                    "INSERT INTO oddset_sofa_team_scope(team_id,league,season_id,"
                    "first_seen_at,last_seen_at) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(team_id,league,season_id) DO UPDATE SET "
                    "first_seen_at=MIN(oddset_sofa_team_scope.first_seen_at,"
                    "excluded.first_seen_at), last_seen_at=MAX("
                    "oddset_sofa_team_scope.last_seen_at,excluded.last_seen_at)",
                    (team["team_id"], league, int(season_id), captured_at, captured_at))

    def oddset_sofa_teams(self, league: Optional[str] = None) -> list[dict]:
        q = ("SELECT t.*,s.league,s.season_id,s.first_seen_at AS scope_first_seen_at,"
             "s.last_seen_at AS scope_last_seen_at FROM oddset_sofa_team t "
             "JOIN oddset_sofa_team_scope s ON s.team_id=t.team_id")
        args: list = []
        if league is not None:
            q += " WHERE s.league=?"
            args.append(league)
        q += " ORDER BY s.league,s.season_id DESC,t.team_key,t.team_id"
        return [dict(row) for row in self.conn.execute(q, args).fetchall()]

    def oddset_sofa_team(self, team_id: int) -> Optional[dict]:
        row = self.conn.execute(
            "SELECT * FROM oddset_sofa_team WHERE team_id=?", (team_id,)).fetchone()
        return dict(row) if row else None

    def oddset_sofa_team_latest_capture(self, team_id: int) -> Optional[str]:
        row = self.conn.execute(
            "SELECT MAX(captured_at) AS captured_at FROM oddset_sofa_team_event_capture "
            "WHERE team_id=?", (team_id,)).fetchone()
        return row["captured_at"] if row and row["captured_at"] else None

    def oddset_save_sofa_team_event_capture(
            self, capture: dict, events: list[dict]) -> int:
        """Spara ett lyckat teamsvar och dess event atomärt.

        Eventens `first_seen_at` är kunskapsgränsen för framtida PIT-features.
        Ett felaktigt event eller en capture som redan finns lämnar ingen
        halvskriven historik.
        """
        team_id = int(capture["team_id"])
        if not capture.get("policy_version"):
            raise ValueError("Sofascore-capture saknar policyversion")
        for event in events:
            # Sedan 2026-07-25 samlas även planerade/pågående matcher
            # (rotationsrisk). Valideringen krävde fortfarande `finished` och
            # hade fällt VARJE lagcapture med en kommande fixtur så fort
            # TTL:n gjorde lagen förfallna (~16:26 2026-07-26) — 0 scheduled-
            # event fanns sparade före fixen (granskningsfix F5c 2026-07-26).
            if (event.get("status") not in ("finished", "scheduled", "inprogress")
                    or event.get("event_id") is None
                    or not event.get("start_at")):
                raise ValueError("ogiltigt Sofascore-event")
            if team_id not in (event.get("home_team_id"), event.get("away_team_id")):
                raise ValueError("Sofascore-eventet tillhör inte capture-laget")
        starts = [event["start_at"] for event in events]
        with self.bulk():
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO oddset_sofa_team_event_capture(team_id,"
                "captured_at,policy_version,page_count,raw_event_count,event_count,"
                "oldest_start,newest_start,payload_hash) VALUES(?,?,?,?,?,?,?,?,?)",
                (team_id, capture["captured_at"], capture["policy_version"],
                 capture["page_count"],
                 capture["raw_event_count"], len(events), min(starts) if starts else None,
                 max(starts) if starts else None, capture["payload_hash"]))
            if cur.rowcount == 0:
                return 0
            for event in events:
                self.conn.execute(
                    "INSERT INTO oddset_sofa_team_event(event_id,start_at,status,"
                    "home_team_id,away_team_id,tournament_id,unique_tournament_id,"
                    "tournament_name,tournament_slug,country_code,home_score,away_score,"
                    "first_seen_at,last_seen_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
                    "ON CONFLICT(event_id) DO UPDATE SET start_at=excluded.start_at, "
                    "status=excluded.status,home_team_id=excluded.home_team_id,"
                    "away_team_id=excluded.away_team_id,tournament_id=excluded.tournament_id,"
                    "unique_tournament_id=excluded.unique_tournament_id,"
                    "tournament_name=excluded.tournament_name,"
                    "tournament_slug=excluded.tournament_slug,"
                    "country_code=excluded.country_code,home_score=excluded.home_score,"
                    "away_score=excluded.away_score,first_seen_at=MIN("
                    "oddset_sofa_team_event.first_seen_at,excluded.first_seen_at),"
                    "last_seen_at=MAX(oddset_sofa_team_event.last_seen_at,"
                    "excluded.last_seen_at)",
                    (event["event_id"], event["start_at"], event["status"],
                     event["home_team_id"], event["away_team_id"],
                     event.get("tournament_id"), event.get("unique_tournament_id"),
                     event.get("tournament_name"), event.get("tournament_slug"),
                     event.get("country_code"), event.get("home_score"),
                     event.get("away_score"), capture["captured_at"],
                     capture["captured_at"]))
                latest_start = self.conn.execute(
                    "SELECT start_at FROM oddset_sofa_team_event_start "
                    "WHERE event_id=? ORDER BY seen_at DESC LIMIT 1",
                    (event["event_id"],)).fetchone()
                if latest_start is None or latest_start[0] != event["start_at"]:
                    self.conn.execute(
                        "INSERT OR REPLACE INTO oddset_sofa_team_event_start("
                        "event_id,start_at,seen_at) VALUES(?,?,?)",
                        (event["event_id"], event["start_at"],
                         capture["captured_at"]))
        return len(events)

    def oddset_sofa_team_events_as_of(self, team_id: int, as_of: str,
                                      since: Optional[str] = None) -> list[dict]:
        """Avslutade matcher som både spelats och observerats före `as_of`."""
        q = ("SELECT * FROM oddset_sofa_team_event WHERE status='finished' "
             "AND (home_team_id=? OR away_team_id=?) AND start_at<? "
             "AND first_seen_at<=?")
        args: list = [team_id, team_id, as_of, as_of]
        if since is not None:
            q += " AND start_at>=?"
            args.append(since)
        q += " ORDER BY start_at,event_id"
        return [dict(row) for row in self.conn.execute(q, args).fetchall()]

    def oddset_sofa_team_fixtures_as_of(self, team_id: int,
                                        as_of: str) -> list[dict]:
        """PLANERADE matcher som var kända före `as_of` (rotationsrisk).

        PIT-regeln är densamma som för historiken: `first_seen_at <= as_of`
        avgör vad vi visste, inte vad som senare visade sig. Statusen läses inte
        — en fixtur vi såg som planerad räknas som planerad även om raden i dag
        är `finished`, annars smyger facit in i en förhandsfeature.
        Avsparkstiden läses ur förändringsserien `oddset_sofa_team_event_start`
        som den var känd VID `as_of` — huvudradens `start_at` skrivs över vid
        ombokning och får inte användas retroaktivt (granskningsfix F5a).
        """
        out = []
        for row in self.conn.execute(
                "SELECT * FROM oddset_sofa_team_event WHERE "
                "(home_team_id=? OR away_team_id=?) AND first_seen_at<=?",
                (team_id, team_id, as_of)):
            fixture = dict(row)
            known = self.conn.execute(
                "SELECT start_at FROM oddset_sofa_team_event_start "
                "WHERE event_id=? AND seen_at<=? ORDER BY seen_at DESC LIMIT 1",
                (fixture["event_id"], as_of)).fetchone()
            # Fallback till huvudraden gäller bara data från före migreringen
            # (scripts/migrera_team_event_start.py seedar serien).
            start = known[0] if known else fixture["start_at"]
            if start > as_of:
                out.append({**fixture, "start_at": start})
        out.sort(key=lambda fixture: (fixture["start_at"], fixture["event_id"]))
        return out

    def oddset_prediction_states(self) -> dict[tuple, dict]:
        rows = self.conn.execute("SELECT * FROM oddset_prediction_group_state").fetchall()
        return {(r["tier"], r["league"], r["market"], r["signal_version"]): dict(r)
                for r in rows}

    def oddset_set_prediction_state(self, key: tuple, status: str, at: str) -> None:
        tier, league, market, version = key
        candidate = at if status == "candidate" else None
        green = at if status == "green" else None
        self.conn.execute(
            "INSERT INTO oddset_prediction_group_state(tier, league, market, "
            "signal_version, status, candidate_at, green_at) VALUES(?,?,?,?,?,?,?) "
            "ON CONFLICT(tier,league,market,signal_version) DO UPDATE SET "
            "status=excluded.status, "
            "candidate_at=COALESCE(oddset_prediction_group_state.candidate_at, "
            "excluded.candidate_at), green_at=COALESCE(oddset_prediction_group_state.green_at, "
            "excluded.green_at)",
            (tier, league, market, version, status, candidate, green))
        self._commit()

    # --- WP8 frånvaro-snapshots ---------------------------------------------

    def oddset_save_absence_capture(self, capture: dict, players: list[dict]) -> int:
        """Spara ett lyckat lineup-svar atomärt, även när frånvarolistan är tom.

        Samma match/tid är idempotent. Separata spelarrader med stabilt provider-
        ID gör att frånvaroförändringar senare kan kopplas till oddsrörelser.
        """
        source_event_id = str(capture.get("source_event_id") or "")
        provider = str(capture.get("provider") or (
            "flashscore" if source_event_id.startswith("fs:") else "sofascore"))
        status = str(capture.get("status") or "observed")
        if status not in ("observed", "unavailable"):
            raise ValueError(f"ogiltig frånvarostatus: {status!r}")
        if status == "unavailable" and players:
            raise ValueError("unavailable-capture får inte innehålla spelare")
        home_n = sum(p.get("side") == "home" for p in players)
        away_n = sum(p.get("side") == "away" for p in players)
        with self.bulk():
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO oddset_absence_capture(match_id, captured_at, "
                "provider, status, source_event_id, match_start, confirmed, "
                "payload_hash, home_missing, away_missing, missing_count) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (capture["match_id"], capture["captured_at"],
                 provider, status, capture.get("source_event_id"),
                 capture.get("match_start"),
                 int(bool(capture.get("confirmed"))), capture["payload_hash"],
                 home_n, away_n, home_n + away_n))
            if cur.rowcount == 0:
                return 0
            for i, p in enumerate(players):
                side = p.get("side")
                if side not in ("home", "away"):
                    raise ValueError(f"ogiltig frånvarosida: {side!r}")
                raw_player_id = p.get("player_id")
                name = p.get("name") or f"okänd-{i + 1}"
                if raw_player_id is not None:
                    raw = str(raw_player_id)
                    player_id = (raw if ":" in raw else
                                 f"{'fs' if provider == 'flashscore' else 'sofa'}:{raw}")
                    player_key = player_id
                else:
                    player_id = None
                    player_key = f"{provider}:name:{name.casefold().strip()}"
                self.conn.execute(
                    "INSERT INTO oddset_absence_player(match_id, captured_at, provider, "
                    "side, player_key, player_id, name, position, reason_code, reason, "
                    "description, expected_end, appearances, rating) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (capture["match_id"], capture["captured_at"], provider, side, player_key,
                     player_id, name, p.get("position"), p.get("reason_code"),
                     p.get("reason"), p.get("description"), p.get("expected_end"),
                     p.get("apps"), p.get("rating")))
        return len(players)

    def oddset_absence_sources(self, match_ids: list[str],
                               since: str) -> dict[str, set[str]]:
        """Vilka källor som skrivit en frånvarocapture per match."""
        if not match_ids:
            return {}
        marks = ",".join("?" for _ in match_ids)
        out: dict[str, set[str]] = {}
        for row in self.conn.execute(
                f"SELECT match_id, provider FROM oddset_absence_capture "
                f"WHERE match_id IN ({marks}) AND captured_at>=?",
                [*match_ids, since]):
            out.setdefault(row["match_id"], set()).add(row["provider"])
        return out

    def oddset_latest_absences(self, match_ids: list[str]) -> dict[str, dict]:
        if not match_ids:
            return {}
        marks = ",".join("?" for _ in match_ids)
        candidates = self.conn.execute(
            "SELECT * FROM oddset_absence_capture "
            f"WHERE match_id IN ({marks}) AND status='observed' "
            "ORDER BY match_id, confirmed DESC, captured_at DESC, "
            "CASE provider WHEN 'sofascore' THEN 0 WHEN 'flashscore' THEN 1 ELSE 2 END",
            match_ids).fetchall()
        captures = []
        seen = set()
        for capture in candidates:
            if capture["match_id"] not in seen:
                captures.append(capture)
                seen.add(capture["match_id"])
        out: dict[str, dict] = {}
        for c in captures:
            rec = {"at": c["captured_at"], "confirmed": bool(c["confirmed"]),
                   "provider": c["provider"], "status": c["status"],
                   "source_event_id": c["source_event_id"], "home": [], "away": []}
            rows = self.conn.execute(
                "SELECT side, player_id, name, position, reason_code, reason, "
                "description, expected_end, appearances AS apps, rating "
                "FROM oddset_absence_player WHERE match_id=? AND captured_at=? "
                "AND provider=? "
                "ORDER BY side, name",
                (c["match_id"], c["captured_at"], c["provider"])).fetchall()
            for row in rows:
                player = {k: row[k] for k in row.keys() if k != "side" and row[k] is not None}
                rec[row["side"]].append(player)
            out[c["match_id"]] = rec
        return out

    def oddset_absence_history(self, match_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM oddset_absence_capture WHERE match_id=? "
            "ORDER BY captured_at", (match_id,)).fetchall()]

    # --- WP8 ClubElo: observerade snapshots + historiska PIT-intervall -------

    def oddset_save_elo_capture(self, capture: dict, ratings: list[dict]) -> int:
        """Spara en lyckad ranking atomärt. Tomma/ogiltiga svar sparas aldrig."""
        if not ratings:
            raise ValueError("ClubElo-capture saknar ratings")
        for rating in ratings:
            country = rating.get("country")
            if country is not None and country not in self.ODDSET_ELO_COUNTRIES:
                raise ValueError(f"ogiltigt ClubElo-land: {country!r}")
            if not rating.get("club_key") or rating.get("elo") is None:
                raise ValueError("ClubElo-rating saknar klubb eller Elo")
        with self.bulk():
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO oddset_elo_capture(captured_at, requested_date, "
                "source, payload_hash, row_count) VALUES(?,?,?,?,?)",
                (capture["captured_at"], capture["requested_date"],
                 capture["source"], capture["payload_hash"], len(ratings)))
            if cur.rowcount == 0:
                return 0
            for rating in ratings:
                self.conn.execute(
                    "INSERT INTO oddset_elo_rating(captured_at, club_key, club_raw, "
                    "country, level, elo, valid_from, valid_to) VALUES(?,?,?,?,?,?,?,?)",
                    (capture["captured_at"], rating["club_key"],
                     rating.get("club_raw") or rating["club_key"],
                     rating.get("country"), rating.get("level"), rating["elo"],
                     rating.get("valid_from"), rating.get("valid_to")))
        return len(ratings)

    def oddset_latest_elo(self) -> dict[str, int]:
        """Senaste observerade produktion/capture; backfill-ankare ignoreras."""
        capture = self.conn.execute(
            "SELECT captured_at FROM oddset_elo_capture "
            "WHERE source IN ('daily', 'legacy') "
            "ORDER BY julianday(captured_at) DESC, captured_at DESC LIMIT 1"
        ).fetchone()
        if not capture:
            return {}
        return {r["club_key"]: round(r["elo"]) for r in self.conn.execute(
            "SELECT club_key, elo FROM oddset_elo_rating WHERE captured_at=?",
            (capture["captured_at"],)).fetchall()}

    def oddset_save_elo_history(self, ratings: list[dict], fetched_at: str) -> int:
        """Upserta ClubElos giltighetsintervall; identisk omkörning ger noll."""
        changed = 0
        with self.bulk():
            for rating in ratings:
                if rating.get("country") not in self.ODDSET_ELO_COUNTRIES:
                    raise ValueError(f"ogiltigt ClubElo-land: {rating.get('country')!r}")
                cur = self.conn.execute(
                    "INSERT INTO oddset_elo_history(club_key, valid_from, valid_to, "
                    "club_raw, country, level, elo, first_fetched_at, last_fetched_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(club_key, valid_from) DO "
                    "UPDATE SET valid_to=excluded.valid_to, club_raw=excluded.club_raw, "
                    "country=excluded.country, level=excluded.level, elo=excluded.elo, "
                    "last_fetched_at=excluded.last_fetched_at WHERE "
                    "oddset_elo_history.valid_to != excluded.valid_to OR "
                    "oddset_elo_history.club_raw != excluded.club_raw OR "
                    "oddset_elo_history.country != excluded.country OR "
                    "COALESCE(oddset_elo_history.level,-1) != COALESCE(excluded.level,-1) OR "
                    "ABS(oddset_elo_history.elo-excluded.elo) > 0.000001",
                    (rating["club_key"], rating["valid_from"], rating["valid_to"],
                     rating["club_raw"], rating["country"], rating.get("level"),
                     rating["elo"], fetched_at, fetched_at))
                changed += cur.rowcount
        return changed

    def oddset_elo_as_of(self, day: str) -> dict[str, int]:
        """Rating vars providerintervall omfattar dagen (inklusive ändpunkter)."""
        rows = self.conn.execute(
            "SELECT club_key, elo, valid_from FROM oddset_elo_history "
            "WHERE valid_from<=? AND valid_to>=? ORDER BY club_key, valid_from DESC",
            (day, day)).fetchall()
        out: dict[str, int] = {}
        for row in rows:
            out.setdefault(row["club_key"], round(row["elo"]))
        return out

    def oddset_elo_details_as_of(self, day: str) -> dict[str, dict]:
        """PIT-Elo med providerintervallet kvar för feature-audit."""
        rows = self.conn.execute(
            "SELECT club_key, club_raw, country, level, elo, valid_from, valid_to, "
            "first_fetched_at, last_fetched_at FROM oddset_elo_history "
            "WHERE valid_from<=? AND valid_to>=? "
            "ORDER BY club_key, valid_from DESC", (day, day)).fetchall()
        out: dict[str, dict] = {}
        for row in rows:
            out.setdefault(row["club_key"], dict(row))
        return out
