// Spelrådet per omgång (backend/app/pool_rad.py): spela, spela litet, för nöjes
// skull, hoppa över eller vänta. Gäller omgången med din vanliga insats, inte kupongen.
import { RAD_TONE, promiseNumbers } from '../lib/spelrad.js'

export function SpelRadChip({ rad }) {
  if (!rad) return null
  return <span className={`playrec ${RAD_TONE[rad.level] || 'wait'}`}>{rad.label}</span>
}

export function SpelRadCard({ rad }) {
  if (!rad) return null
  return (
    <div className={`spelrad ${RAD_TONE[rad.level] || 'wait'}`} role="status">
      <b>{rad.label}</b>
      <span>{rad.text}
        {rad.level === 'avsta' || rad.level === 'saknas' ? ''
          : rad.build_now ? ' Bygg nu: strecken är så nära slutläget de kommer.'
            : ' Bygg helst den sista timmen före stopp.'}</span>
    </div>
  )
}

// Siffrorna för ett förslag: chanserna, vinsten och vad liknande system gett.
export function SystemPromise({ sys, nMatches }) {
  const n = promiseNumbers(sys?.prognos, sys?.history, nMatches)
  if (!n) return null
  return (
    <div className="promise">
      <div className="promise-grid">
        {[n.ten, n.chance, n.win, n.past].filter(Boolean).map((item) => (
          <div key={item.label}>
            <span>{item.label}</span><b>{item.value}</b>
            {item.note && <small>{item.note}</small>}
          </div>
        ))}
      </div>
      {n.expected && <p>{n.expected}</p>}
    </div>
  )
}
