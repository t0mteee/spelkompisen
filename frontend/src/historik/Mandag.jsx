// Historik → Måndagsrundan: vad testsystemen lovade, vad det blev och vad som
// bör ändras (backend/app/pool_mandag.py, docs/poolmodell-x5.md).
import { useEffect, useState } from 'react'
import { get } from '../lib/api.js'
import { kr } from '../lib/format.js'
import { fmtDay, PRODUCT_LABEL } from '../lib/labels.js'
import { inlineParts, parseMarkdown, shortSummary } from '../lib/markdown.js'
import { LoadingState, ErrorState, EmptyState } from '../components/ui.jsx'

const num = (v, d = 0) => (v == null ? '–' : v.toFixed(d).replace('.', ','))
const HORIZON = { m20: '20 min', h3: '3 h' }
const FINDING = { ok: ['✓', 'ok'], samlar: ['…', 'samlar'], justera: ['!', 'justera'] }

function Inline({ text }) {
  return inlineParts(text).map((part, i) => (part.bold ? <b key={i}>{part.text}</b>
    : part.code ? <code key={i}>{part.text}</code> : <span key={i}>{part.text}</span>))
}

function Analysis({ text }) {
  return (
    <div className="mandag-text">
      {parseMarkdown(text).map((block, i) => {
        if (block.type === 'h') return <h4 key={i}>{block.text}</h4>
        if (block.type === 'p') return <p key={i}><Inline text={block.text} /></p>
        const List = block.type
        return <List key={i}>{block.items.map((item, j) => <li key={j}><Inline text={item} /></li>)}</List>
      })}
    </div>
  )
}

function Table({ head, rows }) {
  return (
    <div className="v3histtablewrap"><table className="v3histtable">
      <thead><tr>{head.map((h) => <th key={h}>{h}</th>)}</tr></thead>
      <tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>)}</tbody>
    </table></div>
  )
}

export function MandagV3() {
  const [data, setData] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => {
    let alive = true
    get('/api/pool/mandag').then((v) => { if (alive) setData(v) }).catch((e) => { if (alive) setErr(String(e)) })
    return () => { alive = false }
  }, [])
  if (err) return <ErrorState message={err} />
  if (!data) return <LoadingState label="Hämtar måndagsrundan…" />
  if (!data.available) {
    return <EmptyState title="Ingen runda än" detail="Den första körs på måndag klockan 08:00." />
  }
  const coupons = data.played?.week?.coupons || []
  const systems = data.systems?.all || []
  return (
    <div className="mandag">
      <div className="v3card">
        <div className="v3cardhead"><h3>🗓 Måndagsrundan {fmtDay(data.generated_at)}</h3>
          <span className="v3hint">varje måndag 08:00</span></div>
        {data.analysis ? <Analysis text={data.analysis} />
          : <p className="v3hint">Analysen saknas för den här rundan. Mätningarna finns nedan.</p>}
      </div>
      <div className="v3card">
        <div className="v3cardhead"><h3>Kontroller</h3>
          <span className="v3hint">en justering flaggas bara när avvikelsen är större än slumpen</span></div>
        <ul className="mandag-findings">
          {[...(data.findings || [])].sort((a, b) => (b.status === 'justera') - (a.status === 'justera')).map((f) => (
            <li key={f.area} className={f.status}>
              <span className="mandag-mark" title={FINDING[f.status]?.[1]}>{FINDING[f.status]?.[0]}</span>
              <span><b>{f.area}</b> {f.text}{f.suggestion ? ` ${f.suggestion}` : ''}</span>
            </li>))}
        </ul>
      </div>
      {coupons.length > 0 && (
        <div className="v3card">
          <div className="v3cardhead"><h3>Dina kuponger i veckan</h3>
            <span className="v3hint">bredvid standardsystemet på samma omgång</span></div>
          <Table head={['Omgång', 'Insats', 'Tillbaka', 'Bäst', 'Standard per 100 kr']}
            rows={coupons.map((c) => [`${PRODUCT_LABEL[c.product] || c.product} ${c.draw_number}`, kr(c.cost),
              c.settled ? kr(c.payout) : 'öppen', c.best ?? '–', num(c.standard_per_100)])} />
        </div>
      )}
      <div className="v3card">
        <div className="v3cardhead"><h3>Testsystemen: löfte mot utfall</h3>
          <span className="v3hint">sedan 22 december 2026, inga riktiga insatser</span></div>
        {systems.length ? (
          <Table head={['Spel', 'System', 'Fryst', 'Omgångar', 'Lovat per 100', 'Tillbaka per 100', 'Full pott', 'Väntat']}
            rows={systems.map((g) => [g.game, g.label, HORIZON[g.horizon] || g.horizon, g.rounds,
              num(g.promised_per_100), num(g.per_100), g.full, num(g.full_expected, 1)])} />
        ) : <span className="v3hint">De nya systemen har inga avgjorda omgångar än.</span>}
      </div>
      {data.replay?.length > 0 && (
        <details className="v3extras">
          <summary>Omspel: samma omgångar med andra inställningar</summary>
          <p className="v3hint">De senaste 120 dagarna, byggda 20 minuter före stopp. ”Värt” är kupongens
            värde med de slutliga oddsen och strecken, och har mindre slump än utfallet.</p>
          <Table head={['Spel', 'Värdevikt', 'Omgångar', 'Lovat', 'Värt', 'Utfall', 'Full pott', 'Väntat']}
            rows={data.replay.map((r) => [r.game, `${num(r.value_weight * 100)} %${r.standard ? ' (standard)' : ''}`,
              r.rounds, num(r.promised), num(r.worth), num(r.actual), r.full, num(r.full_expected, 1)])} />
        </details>
      )}
    </div>
  )
}

// Kortet på Idag: domen i en mening och hur många justeringar som föreslås.
export function MandagCard({ data, onOpen }) {
  if (!data?.available) return null
  const adjust = (data.findings || []).filter((f) => f.status === 'justera')
  return (
    <div className="v3card">
      <div className="v3cardhead"><h3>🗓 Måndagsrundan</h3>
        <span className="v3hint">{fmtDay(data.generated_at)}</span>
        <button className="v3more" onClick={onOpen}>läs →</button></div>
      <span>{shortSummary(data.analysis) || (adjust.length
        ? adjust.map((f) => `${f.area}: ${f.text}`).join(' ')
        : 'Modellen höll vad den lovade. Inget att ändra.')}</span>
    </div>
  )
}
