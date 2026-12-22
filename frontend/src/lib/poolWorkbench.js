// Ren logik för pool-arbetsytan (inspirerad av reducering.se):
// - per-rad kombinationsodds (1/p) och förväntad toppvinst-utdelning (samma
//   κ- och folkProb-modell som poolEv.js / backend builder.py)
// - grupperat histogram (Odds vs Utdelning)
// - live-filtrering på 1X2-antal, odds-spann och utdelnings-spann
// - värdefaktor per tecken (1.10+ / 0.95–1.09 / 0.85–0.94 / < 0.85) samt
//   topplistor för största favoriter, bäst och sämst streckvärde.

import { folkProb, kappaFor, tierPool } from './poolEv.js'

export const SIGNS = ['1', 'X', '2']

export const BUCKETS_13 = [
  { id: '0-5k', label: '0–5k', min: 0, max: 5_000 },
  { id: '5k-15k', label: '5k–15k', min: 5_000, max: 15_000 },
  { id: '15k-50k', label: '15k–50k', min: 15_000, max: 50_000 },
  { id: '50k-100k', label: '50k–100k', min: 50_000, max: 100_000 },
  { id: '100k-250k', label: '100k–250k', min: 100_000, max: 250_000 },
  { id: '250k-500k', label: '250k–500k', min: 250_000, max: 500_000 },
  { id: '500k-1m', label: '500k–1m', min: 500_000, max: 1_000_000 },
  { id: '1m+', label: '1m+', min: 1_000_000, max: Infinity },
]

export const BUCKETS_8 = [
  { id: '0-200', label: '0–200', min: 0, max: 200 },
  { id: '200-500', label: '200–500', min: 200, max: 500 },
  { id: '500-1k', label: '500–1k', min: 500, max: 1_000 },
  { id: '1k-2.5k', label: '1k–2,5k', min: 1_000, max: 2_500 },
  { id: '2.5k-5k', label: '2,5k–5k', min: 2_500, max: 5_000 },
  { id: '5k-15k', label: '5k–15k', min: 5_000, max: 15_000 },
  { id: '15k-50k', label: '15k–50k', min: 15_000, max: 50_000 },
  { id: '50k+', label: '50k+', min: 50_000, max: Infinity },
]

export const EMPTY_FILTERS = Object.freeze({
  min1: '',
  max1: '',
  minX: '',
  maxX: '',
  min2: '',
  max2: '',
  minOdds: '',
  maxOdds: '',
  minPayout: '',
  maxPayout: '',
})

export function bucketsFor(nMatches) {
  return nMatches <= 8 ? BUCKETS_8 : BUCKETS_13
}

export function outcomeProb(outcome, nMatches = 13) {
  if (!outcome) return 0
  if (outcome.prob_pool != null) return outcome.prob_pool   // poolmodell x5
  if (nMatches > 8 && outcome.sharp_prob != null && outcome.sharp_prob > 0) {
    return outcome.sharp_prob
  }
  return outcome.fair_prob || 0
}

export function signValueFactor(outcome, nMatches = 13) {
  if (!outcome) return null
  const p = outcomeProb(outcome, nMatches)
  const streck = outcome.streck_final ?? outcome.streck
  if (p <= 0 || streck == null || streck <= 0) return null
  return p / (streck / 100)
}

export function signEdgePp(outcome, nMatches = 13) {
  if (!outcome) return null
  const p = outcomeProb(outcome, nMatches)
  const streck = outcome.streck_final ?? outcome.streck
  if (p <= 0 || streck == null) return null
  return p * 100 - streck
}

export function valueBand(factor) {
  if (factor == null || !Number.isFinite(factor)) return null
  if (factor >= 1.10) return 'high'
  if (factor >= 0.95) return 'mid'
  if (factor >= 0.85) return 'low'
  return 'poor'
}

export function materializeRows(matches, picks, pickRows, cap = 20_000) {
  const n = matches?.length || 0
  if (!n) return { rows: [], total: 0, complete: false, tooBig: false, fromRows: false }
  if (pickRows && pickRows.length && pickRows.every((r) => r.length === n)) {
    return {
      rows: pickRows,
      total: pickRows.length,
      complete: true,
      tooBig: pickRows.length > cap,
      fromRows: true,
    }
  }
  const lists = matches.map((m) => {
    const sel = picks?.[m.event_number] || []
    return SIGNS.filter((s) => sel.includes(s))
  })
  if (lists.some((l) => l.length === 0)) {
    return { rows: [], total: 0, complete: false, tooBig: false, fromRows: false }
  }
  const total = lists.reduce((acc, l) => acc * l.length, 1)
  if (total > cap) {
    return { rows: [], total, complete: true, tooBig: true, fromRows: false }
  }
  const rows = []
  const rec = (idx, acc) => {
    if (idx === n) {
      rows.push(acc)
      return
    }
    for (const s of lists[idx]) rec(idx + 1, [...acc, s])
  }
  rec(0, [])
  return { rows, total, complete: true, tooBig: false, fromRows: false }
}

export function evaluateWorkbenchRows(matches, rows, payouts, jackpot = null) {
  const n = matches?.length || 0
  if (!n || !rows?.length) return []

  const rowPrice = payouts?.row_price || 1
  const ratio = payouts?.ratio || 0
  const turnover = payouts?.projected_turnover || payouts?.turnover || 0
  const field = turnover > 0 ? turnover / rowPrice : 0
  const jp = jackpot != null ? jackpot : (payouts?.jackpot || 0)
  const topTier = (payouts?.tiers || []).find((t) => t.correct === n)
  const topPool = topTier && turnover > 0
    ? tierPool(turnover * ratio * (topTier.share || 0), true, jp)
    : 0
  const kappaTop = kappaFor(payouts?.product, n)
  const hasPayoutModel = topPool > 0 && field > 0

  // Förberäkna p och q per match och tecken så 20 000 rader räknas på några ms.
  const probs = matches.map((m) => ({
    '1': Math.max(1e-6, outcomeProb(m.outcomes?.['1'], n)),
    'X': Math.max(1e-6, outcomeProb(m.outcomes?.['X'], n)),
    '2': Math.max(1e-6, outcomeProb(m.outcomes?.['2'], n)),
  }))
  const folks = matches.map((m) => ({
    '1': folkProb(m.outcomes?.['1']),
    'X': folkProb(m.outcomes?.['X']),
    '2': folkProb(m.outcomes?.['2']),
  }))

  return rows.map((row) => {
    let pAll = 1
    let qAll = 1
    let c1 = 0
    let cX = 0
    let c2 = 0
    for (let i = 0; i < n; i++) {
      const s = row[i]
      pAll *= probs[i][s] ?? 1e-6
      qAll *= folks[i][s] ?? 0.001
      if (s === '1') c1++
      else if (s === 'X') cX++
      else if (s === '2') c2++
    }
    const odds = pAll > 0 ? 1 / pAll : Infinity
    const payout = hasPayoutModel
      ? Math.min(topPool, topPool / (field * qAll * kappaTop + 1))
      : null
    return { row, pAll, qAll, odds, payout, c1, cX, c2 }
  })
}

function parseBound(raw) {
  if (raw === '' || raw == null) return null
  const num = Number(String(raw).replace(/\s+/g, '').replace(',', '.'))
  return Number.isFinite(num) ? num : null
}

export function hasActiveFilters(filters) {
  if (!filters) return false
  return Object.values(filters).some((v) => parseBound(v) != null)
}

export function filterWorkbenchRows(evaluated, filters) {
  if (!evaluated?.length) {
    return { keptItems: [], keptRows: [], removedCount: 0, reductionPct: 0 }
  }
  const min1 = parseBound(filters?.min1)
  const max1 = parseBound(filters?.max1)
  const minX = parseBound(filters?.minX)
  const maxX = parseBound(filters?.maxX)
  const min2 = parseBound(filters?.min2)
  const max2 = parseBound(filters?.max2)
  const minOdds = parseBound(filters?.minOdds)
  const maxOdds = parseBound(filters?.maxOdds)
  const minPayout = parseBound(filters?.minPayout)
  const maxPayout = parseBound(filters?.maxPayout)

  const keptItems = evaluated.filter((item) => {
    if (min1 != null && item.c1 < min1) return false
    if (max1 != null && item.c1 > max1) return false
    if (minX != null && item.cX < minX) return false
    if (maxX != null && item.cX > maxX) return false
    if (min2 != null && item.c2 < min2) return false
    if (max2 != null && item.c2 > max2) return false
    if (minOdds != null && item.odds < minOdds) return false
    if (maxOdds != null && item.odds > maxOdds) return false
    if (minPayout != null && item.payout != null && item.payout < minPayout) return false
    if (maxPayout != null && item.payout != null && item.payout > maxPayout) return false
    return true
  })

  const removedCount = evaluated.length - keptItems.length
  const reductionPct = evaluated.length > 0 ? (removedCount / evaluated.length) * 100 : 0
  return {
    keptItems,
    keptRows: keptItems.map((it) => it.row),
    removedCount,
    reductionPct,
  }
}

function bucketIndex(value, buckets) {
  if (value == null || !Number.isFinite(value)) return -1
  for (let i = 0; i < buckets.length; i++) {
    if (value >= buckets[i].min && value < buckets[i].max) return i
  }
  return buckets.length - 1
}

export function summarizeWorkbench(items, matches, rowPrice = 1) {
  const nMatches = matches?.length || 13
  const defs = bucketsFor(nMatches)
  const oddsCounts = Array(defs.length).fill(0)
  const payoutCounts = Array(defs.length).fill(0)

  const total = items?.length || 0
  if (!total) {
    return {
      total: 0,
      cost: 0,
      oddsMin: null,
      oddsMax: null,
      payoutMin: null,
      payoutMax: null,
      payoutMedian: null,
      pAllSum: 0,
      avg1: 0,
      avgX: 0,
      avg2: 0,
      buckets: defs.map((d) => ({ ...d, oddsCount: 0, oddsPct: 0, payoutCount: 0, payoutPct: 0 })),
      maxBucketPct: 0,
      rowShares: null,
    }
  }

  let oddsMin = Infinity
  let oddsMax = 0
  let payoutMin = Infinity
  let payoutMax = 0
  let pAllSum = 0
  let sum1 = 0
  let sumX = 0
  let sum2 = 0
  const payoutsArr = []
  const shareCounts = {}

  for (const item of items) {
    if (Number.isFinite(item.odds)) {
      if (item.odds < oddsMin) oddsMin = item.odds
      if (item.odds > oddsMax) oddsMax = item.odds
      const oi = bucketIndex(item.odds, defs)
      if (oi >= 0) oddsCounts[oi]++
    }
    if (item.payout != null && Number.isFinite(item.payout)) {
      if (item.payout < payoutMin) payoutMin = item.payout
      if (item.payout > payoutMax) payoutMax = item.payout
      payoutsArr.push(item.payout)
      const pi = bucketIndex(item.payout, defs)
      if (pi >= 0) payoutCounts[pi]++
    }
    pAllSum += item.pAll || 0
    sum1 += item.c1
    sumX += item.cX
    sum2 += item.c2
    if (matches?.length === item.row.length) {
      for (let i = 0; i < matches.length; i++) {
        const key = `${matches[i].event_number}:${item.row[i]}`
        shareCounts[key] = (shareCounts[key] || 0) + 1
      }
    }
  }

  payoutsArr.sort((a, b) => a - b)
  const payoutMedian = payoutsArr.length
    ? payoutsArr[Math.floor(payoutsArr.length / 2)]
    : null

  const buckets = defs.map((d, idx) => ({
    ...d,
    oddsCount: oddsCounts[idx],
    oddsPct: (oddsCounts[idx] / total) * 100,
    payoutCount: payoutCounts[idx],
    payoutPct: payoutsArr.length ? (payoutCounts[idx] / payoutsArr.length) * 100 : 0,
  }))
  const maxBucketPct = buckets.reduce(
    (m, b) => Math.max(m, b.oddsPct, b.payoutPct),
    0,
  )

  return {
    total,
    cost: total * rowPrice,
    oddsMin: Number.isFinite(oddsMin) ? oddsMin : null,
    oddsMax: oddsMax > 0 ? oddsMax : null,
    payoutMin: Number.isFinite(payoutMin) ? payoutMin : null,
    payoutMax: payoutMax > 0 ? payoutMax : null,
    payoutMedian,
    pAllSum,
    avg1: sum1 / total,
    avgX: sumX / total,
    avg2: sum2 / total,
    buckets,
    maxBucketPct,
    rowShares: matches?.length ? { counts: shareCounts, total } : null,
  }
}

function teamForSign(match, sign) {
  const parts = String(match.description || '').split(/\s[-–]\s/)
  if (sign === '1') return parts[0] || match.description
  if (sign === '2') return parts[1] || match.description
  return `${parts[0] || match.description} (X)`
}

export function matchInsights(matches, limit = 5) {
  const n = matches?.length || 13
  const favs = []
  const edges = []

  for (const m of matches || []) {
    for (const s of SIGNS) {
      const o = m.outcomes?.[s]
      if (!o) continue
      const odds = (n > 8 && o.sharp_odds != null) ? o.sharp_odds : o.odds
      if (odds != null && odds > 1) {
        favs.push({
          event_number: m.event_number,
          sign: s,
          team: teamForSign(m, s),
          odds,
          streck: o.streck,
        })
      }
      const edgePp = signEdgePp(o, n)
      const factor = signValueFactor(o, n)
      if (edgePp != null && factor != null) {
        edges.push({
          event_number: m.event_number,
          sign: s,
          team: teamForSign(m, s),
          edgePp,
          factor,
          streck: o.streck,
          probPct: outcomeProb(o, n) * 100,
        })
      }
    }
  }

  favs.sort((a, b) => a.odds - b.odds)
  const bestValue = [...edges].sort((a, b) => b.edgePp - a.edgePp).slice(0, limit)
  const worstValue = [...edges].sort((a, b) => a.edgePp - b.edgePp).slice(0, limit)

  return {
    biggestFavorites: favs.slice(0, limit),
    bestValue,
    worstValue,
  }
}

export function formatCompactNum(value) {
  if (value == null || !Number.isFinite(value)) return '–'
  if (value >= 1_000_000) return `${(value / 1_000_000).toFixed(2).replace('.', ',')} m`
  return Math.round(value).toLocaleString('sv-SE')
}

export function outcomeMovement(outcome, series) {
  const pickSeries = (pts) => {
    const valid = (pts || []).filter((p) => p && p.odds != null && Number.isFinite(p.odds))
    if (valid.length < 2) return null
    const first = valid[0].odds
    const last = valid[valid.length - 1].odds
    const delta = +(last - first).toFixed(2)
    const pct = first > 0 ? ((last - first) / first) * 100 : 0
    return { first, last, delta, pct, pts: valid }
  }
  const svs = pickSeries(series?.svs)
  const pin = pickSeries(series?.pinnacle)

  let from = null
  let to = null
  let source = null
  if (pin && Math.abs(pin.delta) >= 0.02) {
    from = pin.first; to = pin.last; source = 'Pinnacle'
  } else if (svs && Math.abs(svs.delta) >= 0.02) {
    from = svs.first; to = svs.last; source = 'SvS'
  } else if (outcome?.move_from != null && outcome?.move_to != null && outcome.move_from !== outcome.move_to) {
    from = outcome.move_from; to = outcome.move_to; source = 'Snapshot'
  } else if (outcome?.start_odds != null && outcome?.odds != null && Math.abs(outcome.odds - outcome.start_odds) >= 0.03) {
    from = outcome.start_odds; to = outcome.odds; source = 'Startodds'
  }

  const delta = from != null && to != null ? +(to - from).toFixed(2) : 0
  const pct = from && to != null ? ((to - from) / from) * 100 : 0
  const tags = outcome?.tags || []

  let dir = null
  if (delta <= -0.03 || pct <= -2.0 || tags.includes('rörelse_ner') || tags.includes('fallande_odds')) {
    dir = 'down'
  } else if (delta >= 0.03 || pct >= 2.0 || tags.includes('rörelse_upp')) {
    dir = 'up'
  }

  const strong = Boolean(
    Math.abs(pct) >= 5.0
    || tags.includes('rörelse_ner')
    || tags.includes('rörelse_upp')
    || tags.includes('rlm_go')
    || tags.includes('rlm_fade'),
  )
  const arrow = dir === 'down' ? (strong ? '⇊' : '↓') : dir === 'up' ? (strong ? '⇈' : '↑') : null
  const hasDetails = Boolean(
    svs || pin || from != null || outcome?.streck_move || outcome?.steam_pp
    || tags.includes('rlm_go') || tags.includes('rlm_fade'),
  )

  return {
    dir,
    strong,
    arrow,
    from,
    to,
    delta,
    pct,
    source,
    svs,
    pin,
    streckMove: outcome?.streck_move ?? null,
    steamPp: outcome?.steam_pp ?? null,
    rlmGo: tags.includes('rlm_go'),
    rlmFade: tags.includes('rlm_fade'),
    hasDetails,
  }
}
