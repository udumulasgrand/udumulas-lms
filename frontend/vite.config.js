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
    // Broad-compatibility targets: transpile modern syntax (optional
    // chaining, nullish coalescing, logical assignment, class fields…) down
    // to what 2019-era tablet browsers understand. Without an explicit
    // target, Vite ships near-latest syntax that older iPad Safari /
    // Android WebView / Samsung Internet cannot parse — the whole bundle
    // fails with a SyntaxError and the app renders a blank page.
    target: ['es2019', 'chrome79', 'firefox72', 'safari13', 'edge79'],
    // Keep emitted CSS parseable by older Safari (e.g. don't rely on
    // unsupported color/function syntax during minification).
    cssTarget: ['chrome79', 'safari13'],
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
