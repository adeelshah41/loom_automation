import { defineConfig } from 'vite'

export default defineConfig({
  server: {
    host: true, // Exposes the server to the local network
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/api/, '')
      }
    }
  }
})
