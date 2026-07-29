import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

export default defineConfig({
  plugins: [vue()],
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000', // Le Backend Python
        changeOrigin: true,
        secure: false,
        // J'ai supprimé la ligne "rewrite". 
        // Maintenant /api/v1/... ira directement vers /api/v1/... du backend.
      }
    }
  }
})