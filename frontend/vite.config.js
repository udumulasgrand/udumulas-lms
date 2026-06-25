import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Build is tuned to keep peak memory low (important when building on a small
// EC2 instance) and to split the big vendor libs out of the main chunk so no
// single file balloons past ~500 kB.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 3000,
    proxy: {
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/uploads': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    // esbuild minifier is dramatically faster and lighter on RAM than terser.
    minify: 'esbuild',
    sourcemap: false,
    chunkSizeWarningLimit: 900,
    rollupOptions: {
      output: {
        // Split heavy, rarely-changing vendor libraries into their own chunks.
        // Lowers peak memory during the build and improves browser caching.
        manualChunks: {
          'vendor-react': ['react', 'react-dom', 'react-router-dom'],
          'vendor-charts': ['recharts'],
          'vendor-misc': [
            'axios',
            'date-fns',
            'lucide-react',
            'react-toastify',
            'react-hot-toast',
            'react-datepicker',
            'react-dropzone',
          ],
        },
      },
    },
  },
})
