// Varifrån prognosen för slutomsättningen kommer, i klartext.
export function projectionBasisText(basis) {
  if (!basis) return 'median av tidigare omgångar'
  if (typeof basis === 'string') return basis
  const n = basis.n || 'de'
  if (basis.mode === 'weekday') {
    const days = ['mån', 'tis', 'ons', 'tors', 'fre', 'lör', 'sön']
    return `median av ${n} senaste omgångarna med samma spelstoppsveckodag (${days[basis.weekday] ?? '?'})`
  }
  if (basis.mode === 'dagtyp') {
    const typ = basis.daytype === 'helg' ? 'helgomgångarna (lör–sön)' : 'vardagsomgångarna (mån–fre)'
    return `median av ${n} senaste ${typ}`
  }
  return `median av senaste ${n} omgångarna oavsett veckodag`
}
