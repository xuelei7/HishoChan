import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  // Django が POST の Origin と Host を照合できるようにブラウザ側の Host を保つ。
  server: { proxy: { '/api/': { target: 'http://backend:8000', changeOrigin: false } } },
  base: './',
  build: { assetsInlineLimit: 2_000_000 },
})
