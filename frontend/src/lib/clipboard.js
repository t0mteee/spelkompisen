// Kopiera och ladda ner text på ett sätt som fungerar på telefonen över LAN (http).
//
// `navigator.clipboard` finns bara i säkra sammanhang (https/localhost). Förr anropades
// den utan await och "✓ Kopierad" visades även när ingenting kopierades. Nu: Clipboard
// API om det finns, annars en dold textruta + execCommand('copy'); svaret säger om det
// verkligen lyckades så att knappen aldrig ljuger.

export async function copyText(text, { doc = globalThis.document, nav = globalThis.navigator } = {}) {
  const value = String(text ?? '')
  try {
    if (nav?.clipboard?.writeText) {
      await nav.clipboard.writeText(value)
      return true
    }
  } catch { /* faller tillbaka nedan */ }
  if (!doc?.body || typeof doc.execCommand !== 'function') return false
  const area = doc.createElement('textarea')
  area.value = value
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.top = '-1000px'
  area.style.opacity = '0'
  doc.body.appendChild(area)
  try {
    area.select()
    area.setSelectionRange?.(0, value.length)
    return !!doc.execCommand('copy')
  } catch {
    return false
  } finally {
    area.remove()
  }
}

// iOS Safari avbryter nedladdningen om länken inte ligger i DOM:en eller om objekt-URL:en
// återkallas direkt efter klicket. Länken läggs därför till, klickas och tas bort, och
// URL:en släpps först efter en sekund.
export function downloadText(filename, text, { doc = globalThis.document, urlApi = globalThis.URL, type = 'text/plain;charset=utf-8' } = {}) {
  const url = urlApi.createObjectURL(new Blob([text], { type }))
  const a = doc.createElement('a')
  a.href = url
  a.download = filename
  a.rel = 'noopener'
  doc.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => urlApi.revokeObjectURL(url), 1000)
}
