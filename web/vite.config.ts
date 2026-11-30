import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const api = 'http://127.0.0.1:8077'

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 4178,
    strictPort: true,
    allowedHosts: true,
    proxy: {
      '/api': { target: api, changeOrigin: true },
      '/health': { target: api, changeOrigin: true },
    },
  },
  preview: {
    host: '0.0.0.0',
    port: 4178,
    strictPort: true,
    allowedHosts: true,
    proxy: {
      '/api': { target: api, changeOrigin: true },
      '/health': { target: api, changeOrigin: true },
    },
  },
})
