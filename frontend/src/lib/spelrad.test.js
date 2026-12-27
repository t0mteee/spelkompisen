import assert from 'node:assert/strict'
import test from 'node:test'
import { RAD_TONE, oneIn, pct1, promiseNumbers, radHint } from './spelrad.js'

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

test('13 matcher visar chansen till minst 10 rätt och hur ofta det hänt', () => {
  const p13 = { ...prognos, p_full: 0.0054, at_least: { 12: 0.112, 11: 0.4, 10: 0.728 } }
  const seen = { rounds: [876], at_least: { 10: 71, 11: 43, 12: 12 } }
  const n = promiseNumbers(p13, seen, 13)
  assert.equal(n.ten.value, '73 %')
  assert.equal(n.ten.note, 'i 876 gamla omgångar: 71 av 100, minst 11 rätt 43 av 100')
  assert.equal(n.win.label, 'typisk vinst vid 13 rätt')
  assert.equal(n.past, null)
  assert.equal(promiseNumbers(p13, null, 13).ten.note, 'ungefär 7 av 10 omgångar')
  assert.equal(promiseNumbers(prognos, history, 8).ten, null)
})

test('utan prognos eller historik visas inget påhittat', () => {
  assert.equal(promiseNumbers(null, history, 8), null)
  assert.equal(promiseNumbers(prognos, null, 8).past, null)
})

test('en jackpot som lyfter omgången syns bredvid rådet', () => {
  const rad = { level: 'noje', prognos: { per_100: 68.4 }, jackpot_lift: true, round_value: 85.2, normal_value: 59.8 }
  assert.equal(radHint(rad), 'väntat 68 kr per 100 kr · jackpot: omgången värd 85 kr per 100 kr, vanligt 60')
  assert.equal(radHint({ ...rad, level: 'vanta' }), 'jackpot: omgången värd 85 kr per 100 kr, vanligt 60')
  assert.equal(radHint({ level: 'avsta', prognos: { per_100: 50 }, jackpot_lift: false }), 'väntat 50 kr per 100 kr')
  assert.equal(radHint({ level: 'vanta', prognos: { per_100: 50 } }), 'rådet kommer sista dygnet')
  assert.equal(radHint({ level: 'saknas' }), null)
  assert.equal(RAD_TONE.noje, 'thin')
})
