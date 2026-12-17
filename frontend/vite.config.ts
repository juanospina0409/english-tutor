/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  // In docker compose API_TARGET points at the backend container.
  const env = loadEnv(mode, '.', '')
  return {
    plugins: [react()],
    server: {
      host: '127.0.0.1',
      port: 5173,
      // The code lives on /mnt/c: inotify does not see Windows-side edits, so poll.
      watch: { usePolling: true, interval: 300 },
      // ws: true also forwards the /api/voice WebSocket.
      proxy: { '/api': { target: env.API_TARGET || 'http://127.0.0.1:8000', ws: true } },
    },
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
    },
  }
})
