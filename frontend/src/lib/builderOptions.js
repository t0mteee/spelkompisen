// Byggarens synliga val (beslut koordinatorn-2026-10-18-stada-byggaren-2, val 0):
// Värderader (förval), Reducerat och Matematiskt. Färgreducering, Egen
// reducering och Svenska Spels R-system bär `hidden` i App.jsx; radprofilerna
// Träffsäkrare/Radform v1/Täckningstest v1 och Två kompletterande kuponger
// erbjuds inte längre. Backend bygger dem fortfarande, och historiska kuponger
// behåller sina etiketter.
// Sedan poolmodell x5 (2026-12-22) är strategin värdevikten: Standard är 75 %
// (prövad bäst) och Säkrare 50 % (går in oftare, betalar mindre). Större vinst
// 80 % (2026-12-26) går in mer sällan men betalar mer när den gör det. Den finns
// bara på 13 matcher, där Standard väljer rader som är mer streckade än sin chans.
export const VALUE_WEIGHT = { medel: 75, säker: 50, tuff: 80 }
export const valueWeightFor = (strategy) => VALUE_WEIGHT[strategy] ?? VALUE_WEIGHT.medel
export const STRATEGY_NAME = { medel: 'Standard', säker: 'Säkrare', tuff: 'Större vinst' }

export const strategiesFor = (nMatches) =>
  (nMatches === 13 ? ['medel', 'säker', 'tuff'] : ['medel', 'säker'])

// Valet som gäller för omgången. Ett val som inte erbjuds där blir Standard.
export const strategyFor = (chosen, nMatches) =>
  (strategiesFor(nMatches).includes(chosen) ? chosen : 'medel')

export function visibleSystemTypes(types) {
  return types.filter((type) => !type.hidden)
}

// Ett sparat dolt val (eller ett okänt id) börjar om på första synliga typen.
export function restoredSysType(savedId, types) {
  const visible = visibleSystemTypes(types)
  return visible.some((type) => type.id === savedId) ? savedId : visible[0]?.id
}
