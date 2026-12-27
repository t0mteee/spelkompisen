// Byggarens synliga val (beslut koordinatorn-2026-10-18-stada-byggaren-2, val 0):
// Värderader (förval), Reducerat och Matematiskt. Sedan 2026-12-27 är förvalet på
// 13 matcher spridda rader, och det gamla Reducerat finns bara på Topptipset. Färgreducering, Egen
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

// Synliga typer, i ordning. Med `nMatches` bara de som finns för spelet; en typ
// utan `matches` finns överallt.
export function visibleSystemTypes(types, nMatches = null) {
  return types.filter((type) => !type.hidden
    && (nMatches == null || type.matches == null || type.matches === nMatches))
}

// Valet som gäller för omgången. Ett dolt eller okänt val, eller ett som inte
// finns för spelet, blir första synliga typen.
export function restoredSysType(savedId, types, nMatches = null) {
  const visible = visibleSystemTypes(types, nMatches)
  return visible.some((type) => type.id === savedId) ? savedId : visible[0]?.id
}
