import assert from 'node:assert/strict'
import test from 'node:test'
import { oneIn, pct1, promiseNumbers } from './spelrad.js'

const prognos = { p_full: 0.268, typical_win: 520, low_win: 200, high_win: 900, per_100: 94.4 }
const history = { rounds: [3569, 765], per_100: [83, 96], utan_topp3: [78, 87] }
const plain = (s) => s.replace(/\s/g, ' ')

test('chansen skrivs som procent och som hur ofta', () => {
  assert.equal(pct1(0.268), '27 %')
  assert.equal(pct1(0.0137), '1,4 %')
  assert.equal(oneIn(0.268), 'ungefär 3 av 10 omgångar')
  assert.equal(oneIn(0.1), 'ungefär var 10:e omgång')
  assert.equal(oneIn(0.0137), 'ungefär var 75:e omgång')
  assert.equal(oneIn(0), null)
})

test('de tre siffrorna: historiken visas utan de tre bästa omgångarna', () => {
  const n = promiseNumbers(prognos, history, 8)
  assert.equal(n.chance.label, 'chans till 8 rätt')
  assert.equal(plain(n.win.value), '520 kr')
  assert.equal(n.past.value, '78–87 kr')
  assert.match(plain(n.past.note), /4 334 gamla omgångar.*83–96/)
  assert.match(n.expected, /94 kr tillbaka per 100 kr/)
})

test('utan prognos eller historik visas inget påhittat', () => {
  assert.equal(promiseNumbers(null, history, 8), null)
  assert.equal(promiseNumbers(prognos, null, 8).past, null)
})
