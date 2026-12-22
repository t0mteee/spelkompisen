import assert from 'node:assert/strict'
import test from 'node:test'
import { inlineParts, parseMarkdown, shortSummary } from './markdown.js'

const TEXT = `## Kort sagt
Veckan gick **som väntat**.
Inget ändras.

## Justeringar
1. Pröva k 0,75.
   Så görs det: \`x5-b256-k75\`
2. Vänta.

- en punkt
JUSTERINGAR: 2`

test('rubriker, stycken och listor blir block och slutraden försvinner', () => {
  const blocks = parseMarkdown(TEXT)
  assert.deepEqual(blocks.map((b) => b.type), ['h', 'p', 'h', 'ol', 'ul'])
  assert.equal(blocks[3].items.length, 2)
  assert.match(blocks[3].items[0], /k 0,75\. Så görs det/)
  assert.ok(!JSON.stringify(blocks).includes('JUSTERINGAR'))
})

test('fetstil och kod delas upp, HTML förblir text', () => {
  assert.deepEqual(inlineParts('a **b** `c` <i>'), [
    { text: 'a ' }, { text: 'b', bold: true }, { text: ' ' }, { text: 'c', code: true }, { text: ' <i>' }])
})

test('Idag-kortet får första stycket under Kort sagt', () => {
  assert.equal(shortSummary(TEXT), 'Veckan gick som väntat. Inget ändras.')
  assert.equal(shortSummary(''), null)
})
