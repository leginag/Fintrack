import { defineConfig } from 'vite';
import preact from '@preact/preset-vite';

// base './' + hash routing + relative fetch URLs keep the app working when
// served from any sub-path behind a reverse proxy.
export default defineConfig({
  base: './',
  plugins: [preact()],
  server: {
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
});
