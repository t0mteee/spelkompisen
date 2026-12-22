// Spelgrinden för Oddset, delad av 💰-korten, Rek-kolumnen och Idag.
// Över 4,00 har flaggorna inte gett något mot stängningspriset: ett litet fel i
// sannolikheten blåser upp värdet. De loggas och mäts som förut men visas inte
// som spel (2026-12-22).
export const MAX_VALUE_ODDS = 4
export const MIN_VALUE_EDGE = 0.02
export const MIN_VALUE_QUALITY = 0.0075

export const isPlayableValue = (v) => Boolean(v)
  && v.edge >= MIN_VALUE_EDGE && (v.q ?? 0) >= MIN_VALUE_QUALITY
  && !(v.odds > MAX_VALUE_ODDS)

// Bästa selektionen per match = högst kvalitet q = edge/(odds−1).
export function bestValue(m) {
  let best = null
  for (const [mk, per] of Object.entries(m?.value || {})) {
    for (const [sg, v] of Object.entries(per)) {
      if (!isPlayableValue(v)) continue
      if (!best || (v.q ?? 0) > (best.v.q ?? 0)) best = { mk, sg, v }
    }
  }
  return best
}

export const ANCHOR_NAME = { pinnacle: 'Pinnacle', smarkets: 'Smarkets', sbobet: 'SBOBET' }
export const anchorName = (v) => ANCHOR_NAME[v?.anchor] || 'marknaden'
