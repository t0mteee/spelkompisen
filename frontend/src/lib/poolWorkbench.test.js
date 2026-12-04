import assert from 'node:assert/strict'
import test from 'node:test'
import {
  EMPTY_FILTERS,
  evaluateWorkbenchRows,
  filterWorkbenchRows,
  matchInsights,
  materializeRows,
  outcomeMovement,
  signValueFactor,
  summarizeWorkbench,
  valueBand,
} from './poolWorkbench.js'

function makeMatches(n = 13) {
  return Array.from({ length: n }, (_, idx) => {
    const i = idx + 1
    const isFav = i <= 3
    const o1 = isFav
      ? { sign: '1', odds: 1.45, fair_prob: 0.65, streck: 75 }
      : { sign: '1', odds: 2.40, fair_prob: 0.40, streck: 38 }
    const oX = isFav
      ? { sign: 'X', odds: 4.50, fair_prob: 0.21, streck: 15 }
      : { sign: 'X', odds: 3.30, fair_prob: 0.29, streck: 26 }
    const o2 = isFav
      ? { sign: '2', odds: 7.00, fair_prob: 0.14, streck: 10 }
      : { sign: '2', odds: 3.10, fair_prob: 0.31, streck: 36 }
    return {
      event_number: i,
      description: `Lag H${i} - Lag B${i}`,
      outcomes: { '1': o1, 'X': oX, '2': o2 },
    }
  })
}

const PAYOUTS_13 = {
  product: 'stryktipset',
  available: true,
  row_price: 1,
  ratio: 0.65,
  turnover: 15_000_000,
  projected_turnover: 20_000_000,
  jackpot: 10_000_000,
  tiers: [{ correct: 13, share: 0.40 }],
}

test('materializeRows expanderar manuella val och respekterar radläge', () => {
  const matches = makeMatches(3)
  const picks = { 1: ['1', 'X'], 2: ['1'], 3: ['1', '2'] }
  const mat = materializeRows(matches, picks, null)
  assert.equal(mat.complete, true)
  assert.equal(mat.total, 4)
  assert.equal(mat.rows.length, 4)

  const explicit = [['1', '1', '1'], ['X', '1', '2']]
  const fromRows = materializeRows(matches, picks, explicit)
  assert.equal(fromRows.fromRows, true)
  assert.equal(fromRows.total, 2)
  assert.deepEqual(fromRows.rows, explicit)
})

test('evaluateWorkbenchRows, filterWorkbenchRows och summarizeWorkbench beräknar spann och 1X2-filter', () => {
  const matches = makeMatches(13)
  const rows = [
    Array(13).fill('1'), // mycket låga odds, 0 X
    ['1', '1', '1', 'X', 'X', 'X', '2', '2', '2', '1', 'X', '2', '1'], // 4 X, högre utdelning
    ['X', 'X', '2', 'X', 'X', '2', '2', '2', '2', 'X', 'X', '2', '2'], // 6 X, mycket höga odds
  ]
  const evaluated = evaluateWorkbenchRows(matches, rows, PAYOUTS_13)
  assert.equal(evaluated.length, 3)
  assert.ok(evaluated[0].odds < evaluated[1].odds)
  assert.ok(evaluated[1].odds < evaluated[2].odds)
  assert.ok(evaluated[0].payout < evaluated[2].payout)

  const filtered = filterWorkbenchRows(evaluated, { ...EMPTY_FILTERS, minX: '2', maxX: '5' })
  assert.equal(filtered.keptItems.length, 1)
  assert.equal(filtered.removedCount, 2)
  assert.equal(Math.round(filtered.reductionPct), 67)

  const summary = summarizeWorkbench(evaluated, matches, 1)
  assert.equal(summary.total, 3)
  assert.equal(summary.buckets.length, 8)
  const sumOddsPct = summary.buckets.reduce((a, b) => a + b.oddsPct, 0)
  assert.ok(Math.abs(sumOddsPct - 100) < 0.01)
  assert.equal(summary.rowShares.total, 3)
})

test('värdefaktor och matchInsights rankar favoriter samt bäst/sämst streckvärde', () => {
  const matches = makeMatches(13)
  const factorOverbacked = signValueFactor(matches[0].outcomes['1'], 13)
  assert.ok(factorOverbacked < 0.90)
  assert.equal(valueBand(factorOverbacked), 'low')
  assert.equal(valueBand(1.15), 'high')
  assert.equal(valueBand(1.00), 'mid')
  assert.equal(valueBand(0.80), 'poor')

  const ins = matchInsights(matches, 3)
  assert.equal(ins.biggestFavorites.length, 3)
  assert.equal(ins.biggestFavorites[0].odds, 1.45)
  assert.ok(ins.bestValue[0].edgePp > 0)
  assert.ok(ins.worstValue[0].edgePp < 0)
  assert.equal(ins.worstValue[0].event_number, 1)
})

test('outcomeMovement detekterar fallande och stigande odds med detaljer', () => {
  const down = outcomeMovement(
    { odds: 1.90, start_odds: 2.15, streck_move: -3, tags: ['rörelse_ner'] },
    { svs: [{ t: '2026-12-03T10:00:00Z', odds: 2.15 }, { t: '2026-12-04T10:00:00Z', odds: 1.90 }] },
  )
  assert.equal(down.dir, 'down')
  assert.equal(down.strong, true)
  assert.equal(down.arrow, '⇊')
  assert.equal(down.delta, -0.25)
  assert.equal(down.hasDetails, true)

  const up = outcomeMovement(
    { odds: 3.40, start_odds: 3.20, tags: [] },
    null,
  )
  assert.equal(up.dir, 'up')
  assert.equal(up.arrow, '⇈')

  const flat = outcomeMovement({ odds: 2.50, start_odds: 2.50, tags: [] }, null)
  assert.equal(flat.dir, null)
  assert.equal(flat.arrow, null)
})
