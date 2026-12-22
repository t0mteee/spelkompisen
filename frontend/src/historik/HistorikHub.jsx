// Historik = 100 % pool: Mina kuponger (det du spelat), Måndagsrundan (veckans
// utvärdering), Facit & prognos (omgångsfakta) och Tester (bara för nördar).
// Rutten (lib/routes.js) säger vilken flik och detalj som är öppen.
import { MinaKuponger } from './MinaKuponger.jsx'
import { Tester } from './Tester.jsx'
import { HistorikV3 } from './HistorikV3.jsx'
import { MandagV3 } from './Mandag.jsx'
import { useNerd } from '../lib/nerd.js'

const TABS = [
  { id: 'kuponger', label: '🎟️ Mina kuponger' },
  { id: 'mandag', label: '🗓 Måndagsrundan' },
  { id: 'facit', label: '🗄 Facit & prognos' },
  { id: 'tester', label: '🧪 Tester', nerd: true },
]

export function HistorikHub({ route, navigate }) {
  const tab = route.tab || 'kuponger'
  const nerd = useNerd()
  return (
    <div className="v3hist">
      <nav className="v3subnav v3histtabs" aria-label="Historik">
        {TABS.filter((item) => !item.nerd || nerd || tab === item.id).map((item) => (
          <button key={item.id} className={tab === item.id ? 'on' : ''}
            onClick={() => navigate({ view: 'historik', tab: item.id })}>{item.label}</button>
        ))}
      </nav>
      {tab === 'kuponger' && (
        <MinaKuponger openCoupon={route.coupon ?? null}
          onOpenCoupon={(id) => navigate({ view: 'historik', tab: 'kuponger', coupon: id })}
          onCloseCoupon={() => navigate({ view: 'historik', tab: 'kuponger' }, { back: true })} />
      )}
      {tab === 'mandag' && <MandagV3 />}
      {tab === 'tester' && (
        <Tester test={route.test || null} open={route.open || null}
          onOpenTest={(id) => navigate({ view: 'historik', tab: 'tester', test: id })}
          onOpenCoupon={(test) => navigate({ view: 'historik', tab: 'tester', test: route.test,
            open: { product: test.product, draw_number: test.draw_number,
              horizon: test.horizon, config_key: test.config_key } })}
          onCloseCoupon={() => navigate({ view: 'historik', tab: 'tester', test: route.test }, { back: true })} />
      )}
      {tab === 'facit' && (
        <HistorikV3 key={route.product || 'alla'} initialProduct={route.product || null}
          onChooseProduct={(product) => navigate({ view: 'historik', tab: 'facit', product }, { replace: true })} />
      )}
    </div>
  )
}
