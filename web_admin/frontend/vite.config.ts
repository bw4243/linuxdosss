import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { VitePWA } from 'vite-plugin-pwa';

export default defineConfig({
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: ['icons/icon-192.svg', 'icons/icon-512.svg'],
      manifest: false, // We use public/manifest.json directly
      workbox: {
        globPatterns: ['**/*.{js,css,html,svg,png,ico,woff2}'],
        navigateFallback: '/index.html',
        navigateFallbackDenylist: [
          /^\/api\//,
          /^\/auth\//,
          // Keep exact /admin and /watch available for SPA pages; deny API subpaths.
          /^\/admin\//,
          /^\/watch\//,
          /^\/health(?:\/|$)/,
          /^\/metrics(?:\/|$)/,
          /^\/me\//,
        ],
        runtimeCaching: [],
      },
    }),
  ],
  server: {
    port: 5173,
    proxy: {
      '/auth': {
        target: 'http://127.0.0.1:8100',
        changeOrigin: true,
      },
      '/watch': {
        target: 'http://127.0.0.1:8100',
        changeOrigin: true,
      },
      '/admin': {
        target: 'http://127.0.0.1:8100',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://127.0.0.1:8100',
        changeOrigin: true,
      },
      '/metrics': {
        target: 'http://127.0.0.1:8100',
        changeOrigin: true,
      },
      '/me': {
        target: 'http://127.0.0.1:8100',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
  },
});
