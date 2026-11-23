import { defineConfig, loadEnv } from 'vite';

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '');
  const proxy = { '/api': { target: env.API_TARGET || 'http://127.0.0.1:8080', changeOrigin: true } };
  return { server: { proxy }, preview: { proxy } };
});
