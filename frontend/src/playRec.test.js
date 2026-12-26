import assert from 'node:assert/strict'
import test from 'node:test'

import { projectionBasisText } from './playRec.js'

test('prognosgrunden blir läsbar text och aldrig object Object', () => {
  assert.equal(projectionBasisText({ mode: 'weekday', n: 8, weekday: 5 }),
    'median av 8 senaste omgångarna med samma spelstoppsveckodag (lör)')
  assert.equal(projectionBasisText({ mode: 'all', n: 6 }),
    'median av senaste 6 omgångarna oavsett veckodag')
  assert.equal(projectionBasisText({ mode: 'dagtyp', n: 8, weekday: 3, daytype: 'vardag' }),
    'median av 8 senaste vardagsomgångarna (mån–fre)')
  assert.equal(projectionBasisText({ mode: 'dagtyp', n: 5, weekday: 6, daytype: 'helg' }),
    'median av 5 senaste helgomgångarna (lör–sön)')
  assert.equal(projectionBasisText({ mode: 'takt', scope: 'stopptid', n: 8, ratio: 4.87 }),
    'takten: omgångar med samma dagtyp och stopptid har slutat på 4,9 gånger omsättningen så här långt före stopp, median av 8')
  assert.equal(projectionBasisText(null), 'median av tidigare omgångar')
})
