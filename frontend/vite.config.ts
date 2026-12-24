import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';

import pkg from './package.json' with { type: 'json' };

// En desarrollo, /api va al backend (uvicorn local o docker-compose.dev.yml en el puerto 8000).
export default defineConfig({
  plugins: [react()],
  define: {
    __APP_VERSION__: JSON.stringify(pkg.version),
  },
  server: {
    port: 5173,
    // La ayuda de la aplicación vive en `docs/help` (fuente única con el sitio de documentación, E4).
    fs: { allow: ['.', '../docs/help'] },
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: false },
    },
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    // Mermaid (vista previa de Markdown) trae chunks de hasta ~1,5 MB (`elk`, layout opcional); son lazy: solo se
    // descargan si el Markdown tiene un diagrama que los usa. Por encima de este límite, revisar qué ha crecido.
    chunkSizeWarningLimit: 1600,
    rolldownOptions: {
      output: {
        // Librerías que se cargan siempre al inicio, en chunks propios: el código de la app cambia en cada versión y
        // estos no, así que el navegador los reutiliza de la caché. Solo se agrupa lo que ya carga la entrada: un
        // grupo genérico de node_modules arrastraría a la carga inicial lo que hoy es lazy (marked, diff, highlight.js).
        codeSplitting: {
          groups: [
            {
              name: 'vendor-react',
              test: /node_modules[\\/](react|react-dom|react-router|scheduler)[\\/]/,
              priority: 20,
            },
            {
              name: 'vendor-app',
              test: /node_modules[\\/](i18next|react-i18next|@tanstack|openapi-fetch)[\\/]/,
              priority: 10,
            },
          ],
        },
      },
    },
  },
  test: {
    environment: 'jsdom',
    setupFiles: ['./src/test/setup.ts'],
    include: ['src/**/*.test.{ts,tsx}'],
    // Con todos los núcleos ocupados, los formularios de lanzar rozan los 5 s por defecto (aislados, 1 s).
    testTimeout: 15_000,
    css: false,
    coverage: {
      provider: 'v8',
      // Suelo de cobertura (deuda B4, 3.2.2): 1-2 puntos bajo lo medido el 2026-12-17; se sube, nunca se baja.
      thresholds: { statements: 90, branches: 81, functions: 88, lines: 91 },
    },
  },
});
