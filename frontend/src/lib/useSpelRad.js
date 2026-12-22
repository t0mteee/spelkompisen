// Hämtar spelrådet för en omgång och följer det var tredje minut.
import { useEffect, useState } from 'react'
import { get } from './api.js'

export function useSpelRad(product, draw) {
  const key = product && draw ? `${product}:${draw}` : null
  const [state, setState] = useState({ key: null, rad: null })
  useEffect(() => {
    if (!key) return undefined
    let alive = true
    const load = () => {
      if (document.hidden) return
      get(`/api/pool/rad?product=${product}&draw=${draw}`)
        .then((rad) => { if (alive) setState({ key, rad }) })
        .catch(() => { /* rådet är ett tillägg, omgången visas ändå */ })
    }
    load()
    const id = window.setInterval(load, 180000)
    return () => { alive = false; window.clearInterval(id) }
  }, [key, product, draw])
  return state.key === key ? state.rad : null
}
