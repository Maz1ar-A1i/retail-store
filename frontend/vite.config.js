import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  base: './',
  plugins: [react()],
  server: {
    headers: {
      // Force browser to never cache JS/CSS — always fetch fresh from Vite
      'Cache-Control': 'no-store, no-cache, must-revalidate',
      'Pragma': 'no-cache',
    },
    watch: {
      usePolling: true,   // Fixes HMR on Windows — detects file changes reliably
      interval: 100,      // Poll every 100ms
    },
  },
})
