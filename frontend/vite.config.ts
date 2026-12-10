import { fileURLToPath } from 'node:url'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const apiPort = Number(process.env.LEGALCASE_API_PORT || 8000)
const proxy = { '/api': 'http://127.0.0.1:' + apiPort }

export default defineConfig({
  plugins: [react()],
  server: {
    host: '127.0.0.1',
    port: Number(process.env.LEGALCASE_FRONTEND_PORT || 5173),
    strictPort: true,
    proxy,
    fs: { allow: [fileURLToPath(new URL('.', import.meta.url))] },
  },
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy },
})
