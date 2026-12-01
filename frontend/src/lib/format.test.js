import test from 'node:test'
import assert from 'node:assert/strict'
import { fmt, kr, pct, timeAgo, fmtClose, bookChangedTitle } from './format.js'

test('fmt visar två decimaler och streck för saknat', () => {
  assert.equal(fmt(2.5), '2.50')
  assert.equal(fmt(null), '–')
  assert.equal(fmt(undefined), '–')
})

test('kr och pct är stabila för typiska värden', () => {
  assert.equal(typeof kr(1234.5), 'string')
  assert.match(kr(1234.5), /^1.235 kr$/)
  assert.equal(kr(null), '–')
  assert.equal(pct(0.5), '50.0 %')
  assert.equal(pct(0.05), '5.00 %')
  assert.equal(pct(null), '–')
})

test('timeAgo ger relativ text utan att kasta', () => {
  const nyss = new Date(Date.now() - 30 * 1000).toISOString()
  assert.equal(typeof timeAgo(nyss), 'string')
  assert.equal(typeof timeAgo(null), 'string')
  assert.equal(typeof fmtClose('2026-09-05T13:59:00Z'), 'string')
  assert.equal(fmtClose('2026-09-05T13:59:00Z'), '09-05 15:59')       // sommartid
  assert.equal(fmtClose('2026-12-05T15:59:00+01:00'), '12-05 15:59')  // svensk offset oförändrad
  assert.equal(fmtClose('2026-12-05T14:59:00Z'), '12-05 15:59')       // vintertid
  assert.equal(fmtClose(null), '')
})

test('bookChangedTitle: bokens ändringstid per tecken, tomt utan underlag', () => {
  const t = bookChangedTitle('bet365', { 1: '2026-11-06T09:46:00Z', X: '2026-11-04T00:19:00Z' }, ['1', 'X', '2'])
  assert.match(t, /^\nbet365 ändrade priset senast: 1 .+ · X .+$/)
  assert.doesNotMatch(t, / 2 /)
  assert.equal(bookChangedTitle('bet365', undefined, ['1']), '')
  assert.equal(bookChangedTitle('bet365', {}, ['O', 'U']), '')
})
