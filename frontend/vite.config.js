import { defineConfig } from 'vite'

export default defineConfig({
  server: {
    host: '0.0.0.0',
    port: 5173,
    strictPort: true,
    // 開發時經由 Caddy（http://localhost:80）存取，HMR websocket 也走 80
    hmr: { clientPort: 80 },
  },
})
