import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { lighthouseCpuQueue } from './scripts/experiments/lighthouseVite.ts'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), lighthouseCpuQueue()],
  build: { rollupOptions: { input: { main: 'index.html', models: 'models/index.html' } } },
  server: { host: "127.0.0.1", proxy: { "/api": {target: "http://127.0.0.1:8787", changeOrigin: false} } },
})
