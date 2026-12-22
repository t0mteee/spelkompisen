// "För nördar": tester, labb, simuleringar och signalfacit göms tills man slår
// på dem i sidfoten. Per webbläsare. Direktlänkar fungerar ändå.
import { useSyncExternalStore } from 'react'

const KEY = 'spk_nerd'
const listeners = new Set()
let memory = false

export function readNerd() {
  try { return localStorage.getItem(KEY) === '1' } catch { return memory }
}

export function setNerd(on) {
  memory = on
  try { localStorage.setItem(KEY, on ? '1' : '0') } catch { /* gäller sidvisningen */ }
  listeners.forEach((fn) => fn())
}

const subscribe = (fn) => {
  listeners.add(fn)
  window.addEventListener('storage', fn)
  return () => { listeners.delete(fn); window.removeEventListener('storage', fn) }
}
export const useNerd = () => useSyncExternalStore(subscribe, readNerd)
