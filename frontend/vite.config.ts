import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// The build lands in ../web, which the Python server serves (DAPDOCK_WEB overrides it).
// `npm run dev` serves the UI on :5173 and forwards /api to the server on :8080.
export default defineConfig({
  plugins: [react()],
  build: { outDir: '../web', emptyOutDir: true },
  server: { proxy: { '/api': process.env.DAPDOCK_API || 'http://localhost:8080' } },
});
