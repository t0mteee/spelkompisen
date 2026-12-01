import { test } from 'node:test'
import assert from 'node:assert/strict'
import { copyText } from './clipboard.js'

function fakeDoc(result) {
  const added = []
  return {
    added,
    body: { appendChild: (el) => added.push(el) },
    createElement: () => ({ style: {}, setAttribute() {}, select() {}, setSelectionRange() {}, remove() { this.removed = true } }),
    execCommand: (cmd) => { assert.equal(cmd, 'copy'); return result },
  }
}

test('Clipboard API används när den finns', async () => {
  let got = null
  const ok = await copyText('1X2', { nav: { clipboard: { writeText: async (t) => { got = t } } }, doc: fakeDoc(false) })
  assert.equal(ok, true)
  assert.equal(got, '1X2')
})

test('utan Clipboard API (http på LAN): textruta + execCommand, och ärligt svar', async () => {
  const doc = fakeDoc(true)
  assert.equal(await copyText('rader', { nav: {}, doc }), true)
  assert.equal(doc.added[0].value, 'rader')
  assert.equal(doc.added[0].removed, true)
  assert.equal(await copyText('rader', { nav: {}, doc: fakeDoc(false) }), false)
})

test('nekad Clipboard API faller tillbaka', async () => {
  const nav = { clipboard: { writeText: async () => { throw new Error('nekad') } } }
  assert.equal(await copyText('x', { nav, doc: fakeDoc(true) }), true)
  assert.equal(await copyText('x', { nav, doc: {} }), false)
})
