import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const proxy = {
  '/api': { target: process.env.API_PROXY_TARGET || 'http://127.0.0.1:8002', changeOrigin: true },
  '/health': {
    target: process.env.API_PROXY_TARGET || 'http://127.0.0.1:8002',
    changeOrigin: true,
  },
}

export default defineConfig({
  plugins: [vue()],
  server: { proxy },
  preview: { proxy },
})
