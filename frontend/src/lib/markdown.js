// Liten Markdown-läsare för måndagsanalysen: rubriker, listor och stycken.
// Ren text in, block ut. Ingen HTML tolkas.
export function parseMarkdown(text) {
  const blocks = []
  let list = null
  let para = []
  const flushPara = () => {
    if (para.length) blocks.push({ type: 'p', text: para.join(' ') })
    para = []
  }
  const flush = () => { flushPara(); list = null }
  for (const raw of String(text || '').split('\n')) {
    const line = raw.trim()
    if (!line || /^JUSTERINGAR:/.test(line)) { flushPara(); continue }
    const heading = /^(#{1,4})\s+(.*)$/.exec(line)
    const item = /^(?:([-*])|(\d+)[.)])\s+(.*)$/.exec(line)
    if (heading) {
      flush()
      blocks.push({ type: 'h', text: heading[2] })
    } else if (item) {
      flushPara()
      const type = item[1] ? 'ul' : 'ol'
      const nested = /^\s{2,}/.test(raw) && list
      if (nested) list.items[list.items.length - 1] += ` · ${item[3]}`
      else {
        if (!list || list.type !== type) { list = { type, items: [] }; blocks.push(list) }
        list.items.push(item[3])
      }
    } else if (list && /^\s{2,}/.test(raw)) {
      list.items[list.items.length - 1] += ` ${line}`
    } else {
      list = null
      para.push(line)
    }
  }
  flush()
  return blocks
}

// "a **b** `c`" → [{text}, {text, bold}, {text, code}]
export function inlineParts(text) {
  return String(text).split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean).map((part) => {
    if (part.startsWith('**')) return { text: part.slice(2, -2), bold: true }
    if (part.startsWith('`')) return { text: part.slice(1, -1), code: true }
    return { text: part }
  })
}

// Första stycket under "Kort sagt", för Idag-kortet.
export function shortSummary(text) {
  const blocks = parseMarkdown(text)
  const at = blocks.findIndex((b) => b.type === 'h' && /kort sagt/i.test(b.text))
  const first = blocks.slice(at + 1).find((b) => b.type === 'p')
  return first ? first.text.replace(/[*`]/g, '') : null
}
