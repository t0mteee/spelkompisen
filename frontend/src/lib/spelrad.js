// Spelrådet (/api/pool/rad) och de tre siffrorna för ett kupongförslag.
// Ren logik utan React. Nivåerna sätts i backend/app/pool_rad.py.
import { kr } from './format.js'

export const RAD_TONE = { spela: 'go', litet: 'thin', noje: 'thin', avsta: 'skip', vanta: 'wait', saknas: 'wait' }

// Raden under rådet på Idag. En jackpot som lyfter omgången visas med vad
// snittspelaren väntas få, eftersom det är den som gör omgången ovanlig.
export function radHint(rad) {
  if (!rad) return null
  const jackpot = rad.jackpot_lift && rad.round_value != null
    ? `jackpot: omgången värd ${Math.round(rad.round_value)} kr per 100 kr, vanligt ${Math.round(rad.normal_value)}` : null
  if (rad.level === 'vanta') return jackpot || 'rådet kommer sista dygnet'
  if (!rad.prognos) return null
  const own = `väntat ${Math.round(rad.prognos.per_100)} kr per 100 kr`
  return jackpot ? `${own} · ${jackpot}` : own
}

export const pct1 = (p) => {
  const v = 100 * (p || 0)
  return `${(v >= 10 ? v.toFixed(0) : v.toFixed(1)).replace('.', ',')} %`
}

// Chansen som "ungefär 4 av 10 omgångar" eller "ungefär var 75:e omgång".
export function oneIn(p) {
  if (!(p > 0)) return null
  if (p >= 0.15) return `ungefär ${Math.round(p * 10)} av 10 omgångar`
  const n = 1 / p
  const shown = n < 20 ? Math.round(n) : n < 100 ? Math.round(n / 5) * 5 : Math.round(n / 10) * 10
  return `ungefär var ${shown.toLocaleString('sv-SE')}:e omgång`
}

const range = ([a, b]) => (a === b ? `${a}` : `${Math.min(a, b)}–${Math.max(a, b)}`)

// { chance, ten, win, past } i klartext, eller null utan prognos. `ten` finns bara
// på 13 matcher, där 10–12 rätt också betalar.
export function promiseNumbers(prognos, history, nMatches) {
  if (!prognos || prognos.p_full == null) return null
  const ten = prognos.at_least?.['10']
  const seen = history?.at_least
  const omg = (history?.rounds || []).reduce((s, n) => s + n, 0).toLocaleString('sv-SE')
  return {
    chance: { value: pct1(prognos.p_full), note: oneIn(prognos.p_full), label: `chans till ${nMatches} rätt` },
    ten: ten == null ? null : {
      value: pct1(ten),
      note: seen ? `i ${omg} gamla omgångar: ${seen['10']} av 100, minst 11 rätt ${seen['11']} av 100` : oneIn(ten),
      label: 'chans till minst 10 rätt',
    },
    win: {
      value: prognos.typical_win ? kr(prognos.typical_win) : '–',
      note: prognos.low_win && prognos.high_win
        ? `oftast ${kr(prognos.low_win)} till ${kr(prognos.high_win)}` : null,
      label: `typisk vinst vid ${nMatches} rätt`,
    },
    past: history?.utan_topp3 ? {
      // Utan de tre bästa omgångarna: enstaka storvinster avgör annars snittet.
      value: `${range(history.utan_topp3)} kr`,
      note: `per 100 kr på ${omg} gamla omgångar, utan de tre bästa (med dem ${range(history.per_100)})`,
      label: 'liknande system har gett',
    } : null,
    expected: prognos.per_100 != null
      ? `Modellen väntar sig ${Math.round(prognos.per_100)} kr tillbaka per 100 kr den här omgången.` : null,
  }
}
