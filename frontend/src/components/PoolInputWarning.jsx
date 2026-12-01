import { useRef, useState } from 'react'
import { poolInputTitle, poolReviewText, sourceLabel, xSkyddText } from '../lib/poolInputHealth.js'

export function PoolInputWarning({ health, scope = 'Aktuell analys', compact = false }) {
  const [copyState, setCopyState] = useState('')
  const reportRef = useRef(null)
  const title = poolInputTitle(health)
  if (!title) return null
  const review = poolReviewText(health, scope)
  // Info (t.ex. Pinnacle avstängd, bygget kör på SvS + Kambi): en rad, ingen larmruta.
  if (health.level === 'info') {
    return <p className="pool-input-chip" role="status" title={health.basis || undefined}>
      <span aria-hidden="true">ℹ</span> {title}
    </p>
  }
  async function copy() {
    try {
      await navigator.clipboard.writeText(review)
      setCopyState('copied')
    } catch {
      // LAN på http saknar ofta Clipboard API, särskilt på telefon.
      // Behåll ett manuellt kopierbart underlag, inga falska ”kopierat”.
      setCopyState('manual')
      reportRef.current?.focus({ preventScroll: true })
      reportRef.current?.select()
    }
  }
  return <aside className={`pool-input-warning ${health.level}`} role="status" aria-label={`Oddsvarning · ${scope}`}>
    <strong>{health.level === 'info' ? 'ℹ' : '⚠'} {compact ? 'Underlag vid systembygget: ' : ''}{title}</strong>
    {!compact && <p>{health.level === 'info'
      ? 'Pinnacle spärrar Sverige sedan 5/11. Smarkets (Sm) eller SBOBET (SBO) visas i Pinnacles ställe som referens; kupongen byggs som förut på SvS-odds och referensen används inte i bygget. ' + xSkyddText(health)
      : health.missing_all > 0
      ? 'Kontrollera underlaget innan du använder förslaget. Utan kompletta odds kan bygget använda folkets streck eller reservvärden.'
      : health.missing_sharp > 0
        ? 'SvS-odds finns som grund, men Pinnacles oberoende referens saknas för delar av kupongen.'
        : health.missing_svs > 0
          ? 'Pinnacle finns som reserv för 1X2. SvS-priserna är ofullständiga.'
          : 'Teckenvalet saknar Ö/U-stöd i delar av kupongen. Övriga regler används fortfarande.'}</p>}
    <details>
      <summary>Visa matcher och granskningsunderlag</summary>
      <ul>{health.issues.map(m => <li key={m.event_number}>
        <b>{m.event_number}. {m.description}</b>
        <span>Saknar: {m.missing.join(' · ')}</span>
        {m.reference?.length > 0 && <span>Referens: {m.reference.map((s) => ({ smarkets: 'Smarkets', sbobet: 'SBOBET' })[s] || s).join(' · ')} (bara visning)</span>}
        {m.reason && <span>Orsak: {m.reason}</span>}
        <span>Sannolikhetsbas: {sourceLabel(m.prob_source)}</span>
        {m.reserve_total && <span>{m.reserve_total.available
          ? `${m.reserve_total.label}: Ö/U ${m.reserve_total.line} · Över ${m.reserve_total.over_odds} / Under ${m.reserve_total.under_odds}. Observerat ${new Date(m.reserve_total.observed_at).toLocaleString('sv-SE')}. ${m.reserve_total.used_by_builder ? 'Styr X-skyddet (Pinnacle saknas).' : 'Visas som underlag; för gammal för X-skyddet.'}`
          : `Ö/U-reserv: ${m.reserve_total.status === 'source_error' ? 'källan kunde inte läsas' : 'inget färskt verifierat pris'}.`}</span>}
      </li>)}</ul>
      <p>Visar underlaget för {scope.toLowerCase()}. Ett cachat skarpt pris används bara om det
        är högst 90 min gammalt och länken inte tappats efter priset — annars står orsaken vid
        matchen. SvS-oddsen är ingen färskhetsgaranti. Tidigt i veckan kan luckor vara normalt.</p>
      <button type="button" onClick={copy}>Kopiera underlaget</button>
      <span role="status">{copyState === 'copied' ? ' Kopierat.'
        : copyState === 'manual' ? ' Automatisk kopiering saknas här. Markera och kopiera texten nedan.' : ''}</span>
      <textarea ref={reportRef} readOnly value={review} rows={5}
        aria-label={`Granskningsunderlag · ${scope}`} />
    </details>
  </aside>
}
