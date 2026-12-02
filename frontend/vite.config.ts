/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// В режиме разработки запросы /api перенаправляются на API-сервер (по умолчанию localhost:8000).
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': { target: process.env.API_URL ?? 'http://localhost:8000', changeOrigin: true } } },
  test: { environment: 'node' },
});
