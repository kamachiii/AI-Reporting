// Konfigurasi tes komponen (Vitest + Testing Library + MSW). Terpisah dari vite.config.js agar pengaturan server
// pengembangan tidak ikut. Tes logika murni tetap `node --test` di tests/*.test.js (lihat package.json "test").
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    // Halaman dan API satu origin supaya XHR jsdom tidak memicu CORS/preflight.
    environmentOptions: { jsdom: { url: 'http://api.test/' } },
    include: ['tests/komponen/**/*.spec.{js,jsx}'],
    setupFiles: ['tests/komponen/setup.js'],
    env: { VITE_API_URL: 'http://api.test' },
    css: false,
    restoreMocks: true,
    // Mesin pengembang/CI bisa lambat saat beban tinggi; batas lebih longgar mencegah kegagalan acak tanpa menyembunyikan bug.
    testTimeout: 20000,
  },
});
