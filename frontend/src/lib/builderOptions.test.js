import test from 'node:test'
import assert from 'node:assert/strict'
import { valueWeightFor, visibleSystemTypes, restoredSysType } from './builderOptions.js'

const TYPES = [
  { id: 'ev' }, { id: 'farg', hidden: true }, { id: 'math' }, { id: 'red' },
  { id: 'g', hidden: true }, { id: 'svs_r409', hidden: true },
]

test('bara synliga systemtyper erbjuds, i ordning med Värderader först', () => {
  assert.deepEqual(visibleSystemTypes(TYPES).map((type) => type.id), ['ev', 'math', 'red'])
})

test('ett sparat dolt eller okänt val börjar om på Värderader', () => {
  assert.equal(restoredSysType('farg', TYPES), 'ev')
  assert.equal(restoredSysType('svs_r409', TYPES), 'ev')
  assert.equal(restoredSysType(undefined, TYPES), 'ev')
  assert.equal(restoredSysType('red', TYPES), 'red')
  assert.equal(restoredSysType('math', TYPES), 'math')
})

test('strategin styr värdevikten, Standard när valet är okänt', () => {
  assert.equal(valueWeightFor('medel'), 75)
  assert.equal(valueWeightFor('säker'), 50)
  assert.equal(valueWeightFor('tuff'), 75)
})
