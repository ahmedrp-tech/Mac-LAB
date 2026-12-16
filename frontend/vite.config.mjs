// Phase 3 Vite consumes this same-origin proxy configuration.
// Do not enable changeOrigin: the backend checks browser Origin against Host.
export default {
  server: {
    host: '127.0.0.1', port: 5173, strictPort: true,
    proxy: { '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false } },
  },
  build: { outDir: 'dist' },
};
