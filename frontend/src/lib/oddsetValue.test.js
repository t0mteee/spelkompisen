import assert from 'node:assert/strict'
import test from 'node:test'
import { anchorName, bestValue, isPlayableValue } from './oddsetValue.js'

const v = (over) => ({ edge: 0.05, q: 0.03, odds: 2.5, anchor: 'smarkets', ...over })

test('spelgrinden stoppar odds över 4,00 men släpper exakt 4,00', () => {
  assert.equal(isPlayableValue(v()), true)
  assert.equal(isPlayableValue(v({ odds: 4 })), true)
  assert.equal(isPlayableValue(v({ odds: 4.1, edge: 0.4 })), false)
  assert.equal(isPlayableValue(v({ edge: 0.019 })), false)
  assert.equal(isPlayableValue(null), false)
})

test('bästa värdet väljs på kvalitet bland de spelbara', () => {
  const m = { value: { '1x2': { 1: v({ q: 0.02 }), 2: v({ odds: 9, q: 0.09 }) }, ah: { H: v({ q: 0.04 }) } } }
  assert.deepEqual([bestValue(m).mk, bestValue(m).sg], ['ah', 'H'])
  assert.equal(bestValue({}), null)
})

test('ankaret får sitt eget namn, aldrig Pinnacle som gissning', () => {
  assert.equal(anchorName(v()), 'Smarkets')
  assert.equal(anchorName({}), 'marknaden')
})
