import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // The charts library is its own file, loaded when a chart is first shown (see Chart.jsx).
  build: { chunkSizeWarningLimit: 1200 },
})
