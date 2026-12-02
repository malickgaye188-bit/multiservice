// Configuration Vite : React + Tailwind CSS.
// En développement, les appels /api sont redirigés vers Django (port 8000) :
// le navigateur croit parler au même site, ce qui simplifie cookies et CSRF.
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
})
