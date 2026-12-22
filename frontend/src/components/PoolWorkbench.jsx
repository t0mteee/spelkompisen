import { useMemo, useState } from 'react'
import { copyText, downloadText } from '../lib/clipboard.js'
import { egnaRaderFilename, egnaRaderText, egnaRaderUrl } from '../App.jsx'
import { changePoints } from './charts.jsx'
import { SystemPromise } from './SpelRad.jsx'
import { STRATEGY_NAME } from '../lib/builderOptions.js'
import {
  EMPTY_FILTERS,
  SIGNS,
  evaluateWorkbenchRows,
  filterWorkbenchRows,
  formatCompactNum,
  hasActiveFilters,
  matchInsights,
  materializeRows,
  outcomeMovement,
  outcomeProb,
  signValueFactor,
  summarizeWorkbench,
  valueBand,
} from '../lib/poolWorkbench.js'

function fmtMoveTs(iso) {
  if (!iso) return ''
  try {
    return new Date(iso).toLocaleString('sv-SE', {
      day: 'numeric', month: 'numeric', hour: '2-digit', minute: '2-digit',
    })
  } catch {
    return ''
  }
}

function MoveTipSeries({ title, pts }) {
  const changes = changePoints(pts)
  if (!changes.length) return null
  const first = changes[0].odds
  const last = changes[changes.length - 1].odds
  const delta = +(last - first).toFixed(2)
  const cls = delta < 0 ? 'down' : delta > 0 ? 'up' : ''
  const shown = changes.length > 6 ? [changes[0], ...changes.slice(-5)] : changes
  return (
    <div className="wb-tip-sec">
      <div className="wb-tip-sh">
        <b>{title}</b>
        <span className={`wb-tip-delta ${cls}`}>
          {fmtOdds(first)} → {fmtOdds(last)} ({delta > 0 ? `+${delta.toFixed(2).replace('.', ',')}` : delta.toFixed(2).replace('.', ',')})
        </span>
      </div>
      <div className="wb-tip-rows">
        {shown.map((p, idx) => (
          <div key={`${p.t}-${idx}`} className="wb-tip-row">
            <span>{fmtMoveTs(p.t)}</span>
            <b>{fmtOdds(p.odds)}</b>
          </div>
        ))}
      </div>
    </div>
  )
}

function MovePopover({ tip }) {
  if (!tip) return null
  const { match, sign, outcome, mv, factor, x, y } = tip
  return (
    <div className="wb-movetip" style={{ left: x, top: y }} role="tooltip">
      <div className="wb-tip-head">
        <span>#{match.event_number} {match.description}</span>
        <b>Tecken {sign}</b>
      </div>
      {mv.svs && <MoveTipSeries title="SvS-odds" pts={mv.svs.pts} />}
      {mv.pin && <MoveTipSeries title="Pinnacle" pts={mv.pin.pts} />}
      {!mv.svs && !mv.pin && mv.from != null && mv.to != null && (
        <div className="wb-tip-sec">
          <div className="wb-tip-sh">
            <b>{mv.source || 'Odds'}</b>
            <span className={`wb-tip-delta ${mv.dir || ''}`}>
              {fmtOdds(mv.from)} → {fmtOdds(mv.to)} ({mv.delta > 0 ? `+${mv.delta.toFixed(2).replace('.', ',')}` : mv.delta.toFixed(2).replace('.', ',')})
            </span>
          </div>
        </div>
      )}
      <div className="wb-tip-meta">
        <span>Streck: <b>{outcome?.streck != null ? `${outcome.streck}%` : '–'}</b></span>
        {mv.streckMove != null && mv.streckMove !== 0 && (
          <span className={mv.streckMove > 0 ? 'wb-tip-delta up' : 'wb-tip-delta down'}>
            Folket {mv.streckMove > 0 ? `+${mv.streckMove}` : mv.streckMove} pp
          </span>
        )}
        {factor != null && (
          <span>Värdefaktor: <b className={`val-${valueBand(factor)}`}>{factor.toFixed(2).replace('.', ',')}</b></span>
        )}
      </div>
      {mv.rlmGo && <div className="wb-tip-tag good">◆ Smart pengar (RLM): sharp köper medan folket lämnar</div>}
      {mv.rlmFade && <div className="wb-tip-tag bad">⚠ RLM-varning: folket köper medan sharp säljer</div>}
    </div>
  )
}

function fmtOdds(v) {
  return v != null && Number.isFinite(v) ? v.toFixed(2).replace('.', ',') : '–'
}

function fmtShortKickoff(iso) {
  if (!iso) return ''
  try {
    const d = new Date(iso)
    return d.toLocaleString('sv-SE', {
      day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
    })
  } catch {
    return ''
  }
}

function OddsPayoutChart({ summary, filters, onFilterChange, payouts }) {
  const [hovered, setHovered] = useState(null)
  const buckets = summary.buckets || []
  const maxPct = Math.max(40, Math.ceil((summary.maxBucketPct || 0) / 10) * 10)
  const ticks = []
  const step = maxPct <= 40 ? 10 : maxPct <= 80 ? 20 : 25
  for (let v = 0; v <= maxPct; v += step) ticks.push(v)
  if (ticks[ticks.length - 1] < maxPct) ticks.push(maxPct)

  const W = 560
  const H = 192
  const padL = 36
  const padR = 12
  const padT = 14
  const padB = 28
  const plotW = W - padL - padR
  const plotH = H - padT - padB
  const groupW = buckets.length ? plotW / buckets.length : plotW
  const barW = Math.max(7, Math.min(13, groupW * 0.22))
  const gap = 3

  const yOf = (pct) => padT + plotH - (Math.min(pct, maxPct) / maxPct) * plotH
  const activeBucket = hovered != null ? buckets[hovered] : null

  return (
    <div className="wb-card wb-chart-card">
      <div className="wb-chart-head">
        <div className="wb-card-title">
          <h3>Odds och utdelning</h3>
          {summary.total > 0 && summary.payoutMedian != null && (
            <span className="wb-sub">
              Radernas medianutdelning <b>{formatCompactNum(summary.payoutMedian)} kr</b>
            </span>
          )}
        </div>
        <div className="wb-range-inputs">
          <div className="wb-range-group">
            <span className="wb-legend-dot odds">Odds</span>
            <div className="wb-minmax">
              <input
                type="text"
                inputMode="numeric"
                aria-label="Min odds"
                placeholder={summary.oddsMin ? formatCompactNum(summary.oddsMin) : 'Min'}
                value={filters.minOdds}
                onChange={(e) => onFilterChange('minOdds', e.target.value)}
              />
              <input
                type="text"
                inputMode="numeric"
                aria-label="Max odds"
                placeholder={summary.oddsMax ? formatCompactNum(summary.oddsMax) : 'Max'}
                value={filters.maxOdds}
                onChange={(e) => onFilterChange('maxOdds', e.target.value)}
              />
            </div>
          </div>
          <div className="wb-range-group">
            <span className="wb-legend-dot payout">Utdelning</span>
            <div className="wb-minmax">
              <input
                type="text"
                inputMode="numeric"
                aria-label="Min utdelning"
                placeholder={summary.payoutMin ? formatCompactNum(summary.payoutMin) : 'Min'}
                value={filters.minPayout}
                onChange={(e) => onFilterChange('minPayout', e.target.value)}
              />
              <input
                type="text"
                inputMode="numeric"
                aria-label="Max utdelning"
                placeholder={summary.payoutMax ? formatCompactNum(summary.payoutMax) : 'Max'}
                value={filters.maxPayout}
                onChange={(e) => onFilterChange('maxPayout', e.target.value)}
              />
            </div>
          </div>
        </div>
      </div>

      {summary.total === 0 ? (
        <div className="wb-chart-empty">
          Klicka <b>Föreslå rad</b> eller markera minst ett tecken per match i kupongen för att se odds- och utdelningsfördelningen.
        </div>
      ) : (
        <div className="wb-chart-wrap">
          <svg viewBox={`0 0 ${W} ${H}`} className="wb-svg" role="img" aria-label="Fördelning av rader efter odds och förväntad utdelning">
            {ticks.map((t) => {
              const y = yOf(t)
              return (
                <g key={t}>
                  <line x1={padL} x2={W - padR} y1={y} y2={y} className="wb-grid-line" />
                  <text x={padL - 6} y={y + 3} textAnchor="end" className="wb-axis-txt">{t}%</text>
                </g>
              )
            })}
            {buckets.map((b, i) => {
              const cx = padL + i * groupW + groupW / 2
              const oh = Math.max(b.oddsCount > 0 ? 3 : 0, (b.oddsPct / maxPct) * plotH)
              const ph = Math.max(b.payoutCount > 0 ? 3 : 0, (b.payoutPct / maxPct) * plotH)
              const ox = cx - barW - gap / 2
              const px = cx + gap / 2
              const oy = padT + plotH - oh
              const py = padT + plotH - ph
              return (
                <g
                  key={b.id}
                  className={hovered === i ? 'wb-bar-group hover' : 'wb-bar-group'}
                  onMouseEnter={() => setHovered(i)}
                  onMouseLeave={() => setHovered(null)}
                >
                  <rect
                    x={padL + i * groupW + 2}
                    y={padT}
                    width={Math.max(4, groupW - 4)}
                    height={plotH}
                    className="wb-bar-hit"
                  />
                  {oh > 0 && (
                    <rect x={ox} y={oy} width={barW} height={oh} rx="3" className="wb-bar odds">
                      <title>{`Odds ${b.label}: ${b.oddsCount} rader (${b.oddsPct.toFixed(1)} %)`}</title>
                    </rect>
                  )}
                  {ph > 0 && (
                    <rect x={px} y={py} width={barW} height={ph} rx="3" className="wb-bar payout">
                      <title>{`Utdelning ${b.label}: ${b.payoutCount} rader (${b.payoutPct.toFixed(1)} %)`}</title>
                    </rect>
                  )}
                  <text x={cx} y={H - 8} textAnchor="middle" className="wb-axis-txt">{b.label}</text>
                </g>
              )
            })}
          </svg>
          <div className="wb-chart-foot">
            <span>
              {activeBucket
                ? `${activeBucket.label}: Odds ${activeBucket.oddsCount} rader (${activeBucket.oddsPct.toFixed(0)} %) · Utdelning ${activeBucket.payoutCount} rader (${activeBucket.payoutPct.toFixed(0)} %)`
                : payouts?.projected_turnover
                  ? `Beräknad toppvinst mot prognos ${Math.round(payouts.projected_turnover).toLocaleString('sv-SE')} kr${payouts.jackpot ? ` (jackpot ${Math.round(payouts.jackpot).toLocaleString('sv-SE')} kr)` : ''}`
                  : payouts?.turnover
                    ? `Beräknad toppvinst mot omsättning ${Math.round(payouts.turnover).toLocaleString('sv-SE')} kr`
                    : 'Utdelningsmodell väntar på omsättning'}
            </span>
            {summary.total > 0 && (
              <span>
                Snitt per rad: <b>{summary.avg1.toFixed(1)}</b> ettor · <b>{summary.avgX.toFixed(1)}</b> X · <b>{summary.avg2.toFixed(1)}</b> tvåor
              </span>
            )}
          </div>
        </div>
      )}
    </div>
  )
}

export function PoolWorkbench({
  product,
  draw,
  matches,
  movement,
  payouts,
  picks,
  pickRows,
  sys,
  strategy,
  strategies,
  onStrategyChange,
  budget,
  budgetStops,
  budgetIdx,
  onBudgetChange,
  sysType,
  systemTypes,
  onSysTypeChange,
  building,
  onBuild,
  onToggleSign,
  onClear,
  onApplyRows,
  buildConfig,
  selectedMatch,
  onSelectMatch,
}) {
  const [displayMode, setDisplayMode] = useState('odds') // 'odds' | 'procent'
  const [showValue, setShowValue] = useState(true)
  const [filters, setFilters] = useState(EMPTY_FILTERS)
  const [copied, setCopied] = useState(false)
  const [downloaded, setDownloaded] = useState(false)
  const [played, setPlayed] = useState(null)
  const [dockErr, setDockErr] = useState(null)
  const [moveTip, setMoveTip] = useState(null)

  const nMatches = matches?.length || 0
  const rowPrice = payouts?.row_price || sys?.row_price || 1
  const jackpot = sys?.jackpot ?? payouts?.jackpot ?? 0

  // Vilka rader som arbetsytan just nu visar:
  // 1) Nyss genererat förslag (sys.rows / sys.picks) — direkt feedback på "Föreslå rad"
  // 2) Annars användarens aktiva/sparade kupongrader (pickRows)
  // 3) Annars manuellt iklickade tecken (picks)
  const sourceState = useMemo(() => {
    if (sys && (sys.rows?.length || sys.picks?.length)) {
      const sysPicks = {}
      ;(sys.picks || []).forEach((p) => { sysPicks[p.event_number] = p.signs })
      return {
        label: 'Förslag',
        mat: materializeRows(matches, sysPicks, sys.rows?.length ? sys.rows : null, 20_000),
      }
    }
    if (pickRows?.length && pickRows.every((r) => r.length === nMatches)) {
      return {
        label: 'Din kupong',
        mat: materializeRows(matches, picks, pickRows, 20_000),
      }
    }
    return {
      label: 'Manuell',
      mat: materializeRows(matches, picks, null, 20_000),
    }
  }, [matches, nMatches, pickRows, picks, sys])

  const evaluated = useMemo(() => {
    if (!sourceState.mat.rows.length) return []
    return evaluateWorkbenchRows(matches, sourceState.mat.rows, payouts, jackpot)
  }, [matches, sourceState.mat.rows, payouts, jackpot])

  const filtered = useMemo(
    () => filterWorkbenchRows(evaluated, filters),
    [evaluated, filters],
  )

  const summary = useMemo(
    () => summarizeWorkbench(filtered.keptItems, matches, rowPrice),
    [filtered.keptItems, matches, rowPrice],
  )

  const insights = useMemo(() => matchInsights(matches, 5), [matches])
  const filtersOn = hasActiveFilters(filters)

  const setFilter = (key, val) => {
    setFilters((prev) => ({ ...prev, [key]: val }))
  }
  const resetFilters = () => setFilters(EMPTY_FILTERS)

  // Vilka tecken som är markerade på kupongen just nu (antingen från aktiva rader eller manuella picks)
  const activeRowShares = summary.rowShares

  const handleCopy = async () => {
    const txt = filtered.keptRows.length > 0 && (sourceState.mat.fromRows || filtersOn)
      ? filtered.keptRows.map((r) => r.join('')).join('\n')
      : matches.map((m) => {
          const signs = activeRowShares
            ? SIGNS.filter((s) => (activeRowShares.counts[`${m.event_number}:${s}`] || 0) > 0)
            : SIGNS.filter((s) => (picks[m.event_number] || []).includes(s))
          return `${m.event_number}. ${m.description}: ${signs.join('') || '–'}`
        }).join('\n')
    const ok = await copyText(txt)
    setCopied(ok)
    if (ok) setTimeout(() => setCopied(false), 2000)
  }

  const egnaUrl = egnaRaderUrl(product)
  const egnaFilename = egnaRaderFilename(product, draw)
  const playedKey = `${product}:${draw}:${filtered.keptRows.length}:${filtersOn ? JSON.stringify(filters) : 'base'}`
  const playedStatus = played?.key === playedKey ? played.status : false

  const handleDownloadFile = () => {
    setDockErr(null)
    if (!filtered.keptRows.length) return false
    if (filtered.keptRows.length > 50_000) {
      setDockErr(`Systemet har för många rader (${filtered.keptRows.length}) för filexport.`)
      return false
    }
    if (onApplyRows) {
      const label = filtersOn
        ? `Filtrerat (${filtered.keptRows.length} rader)`
        : sourceState.label === 'Förslag' ? 'Förslag' : 'Kupong'
      onApplyRows(filtered.keptRows, label)
    }
    downloadText(egnaFilename, egnaRaderText(product, draw, filtered.keptRows))
    setDownloaded(true)
    setTimeout(() => setDownloaded(false), 2600)
    return true
  }

  const handleMarkPlayed = async () => {
    setDockErr(null)
    const rows = filtered.keptRows
    if (!rows.length) return
    if (rows.length > 50_000) {
      setDockErr(`Systemet är för stort (${rows.length} rader) för att bokföra.`)
      return
    }
    if (onApplyRows) {
      const label = filtersOn
        ? `Filtrerat (${rows.length} rader)`
        : sourceState.label === 'Förslag' ? 'Förslag' : 'Kupong'
      onApplyRows(rows, label)
    }
    setPlayed({ key: playedKey, status: 'sparar' })
    try {
      const res = await fetch('/api/pool/played', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          product,
          draw_number: draw,
          rows: rows.map((r) => r.join('')),
          row_price: rowPrice,
          events_order: matches.map((m) => m.event_number),
          build_kind: buildConfig?.source || (sys ? 'byggare' : 'egen_kupong'),
          strategy: buildConfig?.strategy ?? (sys ? strategy : null),
          budget: buildConfig?.budget ?? (sys ? budget : null),
          value_weight: buildConfig?.value_weight ?? null,
          label: `${product} ${draw}${filtersOn ? ` · filtrerat (${rows.length} r)` : sys?.system_type ? ` · ${sys.system_type}` : ''}`,
        }),
      })
      setPlayed({ key: playedKey, status: res.ok })
      if (!res.ok) setDockErr('Kunde inte bokföra kupongen — kontrollera backend.')
    } catch {
      setPlayed({ key: playedKey, status: false })
      setDockErr('Kunde inte nå backend.')
    }
  }

  const rawCount = sourceState.mat.total
  const keptCount = sourceState.mat.tooBig ? rawCount : filtered.keptItems.length
  const rawCost = rawCount * rowPrice
  const keptCost = keptCount * rowPrice

  return (
    <div className="wb-shell">
      <div className="wb-grid">
        {/* VÄNSTER: AUTOPILOT + KOMPAKT KUPONG */}
        <div className="wb-left">
          <div className="wb-autopilot">
            <div className="wb-autopilot-top">
              <div className="wb-autopilot-title">
                <span className="wb-bot-badge">x5</span>
                <span>Bygg automatiskt förslag</span>
              </div>
              <button
                type="button"
                className="wb-btn-mint"
                onClick={() => { resetFilters(); onBuild() }}
                disabled={building}
              >
                {building ? 'Bygger…' : 'Föreslå rad'}
              </button>
            </div>
            <div className="wb-autopilot-controls">
              <div className="wb-seg" role="group" aria-label="Strategi">
                {strategies.map((s) => (
                  <button
                    key={s}
                    type="button"
                    className={strategy === s ? 'on' : ''}
                    onClick={() => onStrategyChange(s)}
                  >
                    {STRATEGY_NAME[s] || s}
                  </button>
                ))}
              </div>
              <label className="wb-budget-ctl">
                <span>Budget <b>{budget} kr</b></span>
                <input
                  type="range"
                  min="0"
                  max={budgetStops.length - 1}
                  step="1"
                  value={budgetIdx}
                  onChange={(e) => onBudgetChange(budgetStops[Number(e.target.value)])}
                />
              </label>
              <select
                className="wb-select"
                aria-label="Systemtyp"
                value={sysType}
                onChange={(e) => onSysTypeChange(e.target.value)}
              >
                {systemTypes.map((t) => (
                  <option key={t.id} value={t.id}>{t.label}</option>
                ))}
              </select>
            </div>
            {sys && !filtersOn && <SystemPromise sys={sys} nMatches={nMatches} />}
          </div>

          <div className="wb-coupon-head">
            <div className="wb-seg compact" role="group" aria-label="Visning av odds eller procent">
              <button
                type="button"
                className={displayMode === 'procent' ? 'on' : ''}
                onClick={() => setDisplayMode('procent')}
              >
                Procent
              </button>
              <button
                type="button"
                className={displayMode === 'odds' ? 'on' : ''}
                onClick={() => setDisplayMode('odds')}
              >
                Odds
              </button>
            </div>
            <div className="wb-col-signs" aria-hidden="true">
              <span>1</span><span>X</span><span>2</span>
            </div>
          </div>

          <div className="wb-match-list">
            {matches.map((m) => {
              const manualSel = picks[m.event_number] || []
              const isSelectedRow = selectedMatch === m.event_number
              return (
                <div
                  key={m.event_number}
                  className={`wb-match-row${isSelectedRow ? ' expanded' : ''}`}
                >
                  <div className="wb-match-info">
                    <div className="wb-match-top">
                      <button
                        type="button"
                        className="wb-match-name"
                        title="Klicka för att markera matchen i detaljtabellen nedan"
                        onClick={() => onSelectMatch?.(isSelectedRow ? null : m.event_number)}
                      >
                        <span className="wb-num">{m.event_number}</span>
                        <b>{m.description}</b>
                      </button>
                      <span className="wb-kickoff">{fmtShortKickoff(m.match_start)}</span>
                    </div>
                    <div className="wb-metrics">
                      <span className="wb-mlabel">{displayMode === 'odds' ? 'Odds' : 'Chans'}</span>
                      {SIGNS.map((s) => {
                        const o = m.outcomes?.[s]
                        const factor = signValueFactor(o, nMatches)
                        const band = showValue ? valueBand(factor) : null
                        const p = outcomeProb(o, nMatches)
                        const valTxt = displayMode === 'odds'
                          ? fmtOdds(nMatches > 8 && o?.sharp_odds != null ? o.sharp_odds : o?.odds)
                          : (p > 0 ? `${Math.round(p * 100)}%` : '–')
                        const series = movement?.events?.[m.event_number]?.[s]
                        const mv = outcomeMovement(o, series)
                        const openTip = (e) => {
                          if (!mv.hasDetails && factor == null) return
                          const rect = e.currentTarget.getBoundingClientRect()
                          const x = Math.max(10, Math.min(rect.left, window.innerWidth - 270))
                          const y = rect.bottom + 6 > window.innerHeight - 170
                            ? Math.max(10, rect.top - 165)
                            : rect.bottom + 6
                          setMoveTip({ match: m, sign: s, outcome: o, mv, factor, x, y })
                        }
                        return (
                          <span
                            key={s}
                            className={`wb-mcell${band ? ` val-${band}` : ''}${mv.hasDetails ? ' has-move' : ''}`}
                            tabIndex={mv.hasDetails ? 0 : undefined}
                            onMouseEnter={openTip}
                            onMouseLeave={() => setMoveTip(null)}
                            onFocus={openTip}
                            onBlur={() => setMoveTip(null)}
                          >
                            <em>{s}</em>
                            <b>{valTxt}</b>
                            {mv.arrow && (
                              <span
                                className={`wb-marrow ${mv.dir}${mv.strong ? ' strong' : ''}`}
                                aria-label={mv.dir === 'down' ? 'Fallande odds (stärks)' : 'Stigande odds (försvagas)'}
                              >
                                {mv.arrow}
                              </span>
                            )}
                          </span>
                        )
                      })}
                      <span className="wb-mlabel">Streck</span>
                      {SIGNS.map((s) => {
                        const o = m.outcomes?.[s]
                        return (
                          <span key={`st-${s}`} className="wb-mcell streck">
                            <em>&nbsp;</em>
                            <span>{o?.streck != null ? `${o.streck}%` : '–'}</span>
                          </span>
                        )
                      })}
                    </div>
                  </div>

                  <div className="wb-sign-btns">
                    {SIGNS.map((s) => {
                      const count = activeRowShares?.counts?.[`${m.event_number}:${s}`] || 0
                      const share = activeRowShares?.total ? count / activeRowShares.total : null
                      const isManualOn = manualSel.includes(s)
                      const isActive = share != null ? count > 0 : isManualOn
                      const factor = signValueFactor(m.outcomes?.[s], nMatches)
                      const band = showValue ? valueBand(factor) : null
                      const showPct = share != null && count > 0
                      return (
                        <button
                          key={s}
                          type="button"
                          aria-pressed={isActive}
                          className={`wb-sbtn${isActive ? ' active' : ''}${band ? ` ring-${band}` : ''}`}
                          style={isActive && share != null
                            ? { '--fill': (0.42 + 0.58 * share).toFixed(2) }
                            : undefined}
                          title={share != null
                            ? `${s}: ${count} av ${activeRowShares.total} rader (${Math.round(share * 100)} %) — klicka för manuellt val`
                            : `Klicka för att välja/ta bort ${s}`}
                          onClick={() => onToggleSign(m.event_number, s)}
                        >
                          {showPct ? (
                            <>
                              <span className="wb-sbtn-sign">{s}</span>
                              <span>{Math.round(share * 100)}%</span>
                            </>
                          ) : s}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        {/* HÖGER: REDUCERINGAR + ODDS & UTDELNING + ANALYS & INFO */}
        <div className="wb-right">
          {/* REDUCERINGAR (1X2 + SNABBFILTER) */}
          <div className="wb-card wb-filter-card">
            <div className="wb-card-head">
              <h3>Reduceringar</h3>
              <div className="wb-quick-pills">
                {nMatches > 8 && (
                  <>
                    <button
                      type="button"
                      className={filters.minX === '2' && filters.maxX === '5' ? 'wb-pill on' : 'wb-pill'}
                      onClick={() => setFilters((f) => (
                        f.minX === '2' && f.maxX === '5'
                          ? { ...f, minX: '', maxX: '' }
                          : { ...f, minX: '2', maxX: '5' }
                      ))}
                    >
                      2–5 kryss
                    </button>
                    <button
                      type="button"
                      className={filters.minPayout === '50000' ? 'wb-pill on' : 'wb-pill'}
                      onClick={() => setFilter('minPayout', filters.minPayout === '50000' ? '' : '50000')}
                    >
                      Utdelning ≥ 50k
                    </button>
                  </>
                )}
                {filtersOn && (
                  <button type="button" className="wb-pill reset" onClick={resetFilters}>
                    Nollställ filter
                  </button>
                )}
              </div>
            </div>

            <div className="wb-1x2-grid">
              {[
                { sign: '1', minKey: 'min1', maxKey: 'max1', avg: summary.avg1 },
                { sign: 'X', minKey: 'minX', maxKey: 'maxX', avg: summary.avgX },
                { sign: '2', minKey: 'min2', maxKey: 'max2', avg: summary.avg2 },
              ].map(({ sign, minKey, maxKey, avg }) => (
                <div key={sign} className="wb-1x2-row">
                  <span className="wb-1x2-sign">{sign}</span>
                  <select
                    aria-label={`Min antal ${sign}`}
                    value={filters[minKey]}
                    onChange={(e) => setFilter(minKey, e.target.value)}
                  >
                    <option value="">Min</option>
                    {Array.from({ length: nMatches + 1 }, (_, i) => (
                      <option key={i} value={String(i)}>Min {i}</option>
                    ))}
                  </select>
                  <select
                    aria-label={`Max antal ${sign}`}
                    value={filters[maxKey]}
                    onChange={(e) => setFilter(maxKey, e.target.value)}
                  >
                    <option value="">Max</option>
                    {Array.from({ length: nMatches + 1 }, (_, i) => (
                      <option key={i} value={String(i)}>Max {i}</option>
                    ))}
                  </select>
                  <span className="wb-1x2-avg" title={`Snitt antal ${sign} per rad i urvalet`}>
                    {summary.total > 0 ? `Ø ${avg.toFixed(1)}` : '–'}
                  </span>
                </div>
              ))}
            </div>
            {sourceState.mat.tooBig && (
              <p className="wb-hint-warn">
                Systemet har {rawCount.toLocaleString('sv-SE')} rader (&gt; 20 000) — live-filter och histogram kräver högst 20 000 rader.
              </p>
            )}
          </div>

          {/* ODDS OCH UTDELNING HISTOGRAM */}
          <OddsPayoutChart
            summary={summary}
            filters={filters}
            onFilterChange={setFilter}
            payouts={payouts}
          />

          {/* ANALYS & INFO */}
          <div className="wb-card wb-insights-card">
            <div className="wb-insights-top">
              <label className="wb-switch">
                <input
                  type="checkbox"
                  checked={showValue}
                  onChange={(e) => setShowValue(e.target.checked)}
                />
                <span className="wb-slider" />
                <span>Visa värde på kupongen</span>
              </label>
              <div className="wb-val-legend">
                <span className="vl high">1.10+</span>
                <span className="vl mid">0.95–1.09</span>
                <span className="vl low">0.85–0.94</span>
                <span className="vl poor">&lt; 0.85</span>
              </div>
            </div>

            <div className="wb-insights-cols">
              <div>
                <h4>Största oddsfavoriterna</h4>
                <ul>
                  {insights.biggestFavorites.map((it) => (
                    <li key={`f-${it.event_number}-${it.sign}`}>
                      <span className="wb-it-name">
                        <em>#{it.event_number}</em> {it.team}
                      </span>
                      <b className="wb-it-val high">{fmtOdds(it.odds)}</b>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h4>Bäst streckvärde</h4>
                <ul>
                  {insights.bestValue.map((it) => (
                    <li key={`b-${it.event_number}-${it.sign}`}>
                      <span className="wb-it-name">
                        <em>#{it.event_number}</em> {it.team}
                      </span>
                      <b className="wb-it-val high">
                        {it.edgePp >= 0 ? `+${Math.round(it.edgePp)}%` : `${Math.round(it.edgePp)}%`}
                      </b>
                    </li>
                  ))}
                </ul>
              </div>
              <div>
                <h4>Sämst streckvärde</h4>
                <ul>
                  {insights.worstValue.map((it) => (
                    <li key={`w-${it.event_number}-${it.sign}`}>
                      <span className="wb-it-name">
                        <em>#{it.event_number}</em> {it.team}
                      </span>
                      <b className="wb-it-val poor">
                        {it.edgePp >= 0 ? `+${Math.round(it.edgePp)}%` : `${Math.round(it.edgePp)}%`}
                      </b>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* FAST BOTTENRAD */}
      <div className="wb-dock" role="region" aria-label="Systemsammanfattning">
        <div className="wb-dock-stats">
          <div className="wb-dock-block">
            <span className="wb-dock-lbl">Grundsystem</span>
            <b>{rawCount.toLocaleString('sv-SE')} rader</b>
            <small>{Math.round(rawCost).toLocaleString('sv-SE')} kr</small>
          </div>
          <div className="wb-dock-arrow">
            <span className={filtered.removedCount > 0 ? 'wb-red-pct active' : 'wb-red-pct'}>
              {filtered.removedCount > 0 ? `−${Math.round(filtered.reductionPct)}%` : '0%'}
            </span>
            <small>−{filtered.removedCount.toLocaleString('sv-SE')} rader</small>
          </div>
          <div className="wb-dock-block accent">
            <span className="wb-dock-lbl">{filtersOn ? 'Filtrerat' : 'Aktivt'}</span>
            <b>{keptCount.toLocaleString('sv-SE')} rader</b>
            <small>{Math.round(keptCost).toLocaleString('sv-SE')} kr</small>
          </div>
          {summary.total > 0 && (
            <div className="wb-dock-block meta">
              <span className="wb-dock-lbl">Chans {nMatches} rätt</span>
              <b>{(summary.pAllSum * 100).toFixed(2).replace('.', ',')} %</b>
              <small>
                {summary.payoutMedian != null ? `med. ${formatCompactNum(summary.payoutMedian)} kr` : '–'}
              </small>
            </div>
          )}
        </div>
        <div className="wb-dock-actions">
          <button type="button" className="wb-dock-btn" onClick={handleCopy} disabled={keptCount === 0}>
            {copied ? '✓ Kopierad' : 'Kopiera'}
          </button>
          <button type="button" className="wb-dock-btn" onClick={() => { resetFilters(); setDockErr(null); onClear() }}>
            Nollställ
          </button>
          <button
            type="button"
            className={playedStatus === true ? 'wb-dock-btn played' : 'wb-dock-btn'}
            disabled={keptCount === 0 || sourceState.mat.tooBig || playedStatus === 'sparar'}
            onClick={handleMarkPlayed}
            title="Bokför att du lämnat in kupongen hos Svenska Spel (ger livestatus och facit under Mina kuponger)"
          >
            {playedStatus === true ? '✓ Bokförd' : playedStatus === 'sparar' ? 'Sparar…' : '🎟️ Spelad'}
          </button>
          <button
            type="button"
            className="wb-dock-cta"
            disabled={keptCount === 0 || sourceState.mat.tooBig || !egnaUrl}
            onClick={handleDownloadFile}
            title={`Ladda ner ${keptCount} rader som .txt i Svenska Spels Egna rader-format (${egnaFilename})`}
          >
            {downloaded ? '✓ Fil nedladdad' : '⬇ Ladda ner fil'}
          </button>
          {egnaUrl && (
            <a
              className="wb-dock-link"
              href={egnaUrl}
              target="_blank"
              rel="noreferrer"
              onClick={() => { if (keptCount > 0 && !sourceState.mat.tooBig) handleDownloadFile() }}
              title="Laddar ner Egna rader-filen och öppnar Svenska Spels uppladdning i ny flik"
            >
              Svenska Spel ↗
            </a>
          )}
        </div>
        {dockErr && <p className="wb-dock-err" role="alert">{dockErr}</p>}
      </div>
      <MovePopover tip={moveTip} />
    </div>
  )
}
