import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Proxar /api -> FastAPI på localhost:8002 så frontend kan köra på 5175.
// xfwd: X-Forwarded-For bär klientens adress till backend, så att svar i
// spel-ai-kompisens inkorg kan skiljas från anrop från servern själv.
// host:true + allowedHosts:true => nåbar från andra enheter (Tailscale/LAN).
// Portar: svs = 8000/5173, vm = 8001/5174, spelkompisen = 8002/5175.
//
// Skrivande endpoints (nattpasset 2026-11-30, WP-B) kräver X-Spelkompisen-Token.
// Proxyn lägger på den SERVER-SIDE ur backend/.env; webbläsaren ser den aldrig.
// .env nekas i agentens sandlådor, så agentens app (5176) kan inte skriva.
function adminToken() {
  try {
    const dir = path.dirname(fileURLToPath(import.meta.url))
    const env = fs.readFileSync(path.join(dir, '..', 'backend', '.env'), 'utf8')
    const line = env.split('\n').find((l) => l.startsWith('SPELKOMPISEN_ADMIN_TOKEN='))
    return line ? line.slice('SPELKOMPISEN_ADMIN_TOKEN='.length).trim() : ''
  } catch {
    return ''
  }
}

const token = adminToken()
const apiProxy = {
  '/api': {
    target: 'http://127.0.0.1:8002',
    xfwd: true,
    headers: token ? { 'X-Spelkompisen-Token': token } : {},
  },
}

export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    allowedHosts: true,
    port: 5175,
    proxy: apiProxy,
  },
  // `vite preview` servar den BYGGDA bunten. Skillnaden är inte kosmetisk:
  // i dev dubbelkör React StrictMode varje effekt, så Oddset-vyn hämtar
  // matcher, powerrank, notiser och radar TVÅ gånger vid varje mount (mätt
  // 2026-08-10). Proxyn måste anges separat — `server.proxy` gäller inte här.
  preview: {
    host: true,
    allowedHosts: true,
    port: 5175,
    strictPort: true,
    proxy: apiProxy,
  },
})
