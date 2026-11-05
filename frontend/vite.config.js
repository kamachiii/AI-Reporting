import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    tailwindcss(),
    react()
  ],

  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
  },

  build: {
    rolldownOptions: {
      output: {
        codeSplitting: {
          groups: [
            // Recharts' shared geometry/state dependencies can be cached
            // independently instead of one oversized BarChart shared chunk.
            { name: 'chart-data', test: /node_modules[\\/](?:d3-[^\\/]+|victory-vendor|@reduxjs|react-redux|redux|reselect|immer)[\\/]/ },
          ],
        },
      },
    },
  }
})
