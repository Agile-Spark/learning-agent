import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { configDefaults, defineConfig } from 'vitest/config';
import { devtools } from '@tanstack/devtools-vite';

const root = path.dirname(fileURLToPath(import.meta.url));
const isVitest = process.env.VITEST === 'true';

/**
 * Vite entry for Vitest and any Vite-powered tooling.
 * `devtools()` must be the first plugin so source injection, console piping,
 * and production stripping apply before other transforms.
 *
 * Uses `.mts` so Vite loads this config as ESM (required by
 * `@tanstack/devtools-vite`).
 */
export default defineConfig({
  plugins: [
    devtools({
      removeDevtoolsOnBuild: true,
      injectSource: {
        enabled: true,
        ignore: {
          files: ['node_modules', /.*\.(test|spec)\.(js|ts|jsx|tsx)$/],
        },
      },
      consolePiping: {
        enabled: !isVitest,
        levels: ['log', 'warn', 'error', 'info', 'debug'],
      },
      eventBusConfig: {
        // Avoid binding the server bus during Vitest runs.
        enabled: !isVitest,
      },
      enhancedLogs: {
        enabled: !isVitest,
      },
    }),
  ],
  resolve: {
    alias: {
      '@': path.join(root, 'src'),
    },
  },
  test: {
    environment: 'node',
    // EventClient root export is a no-op unless NODE_ENV === 'development'.
    env: {
      NODE_ENV: 'development',
    },
    include: ['**/*.{test,spec}.{ts,tsx}'],
    exclude: [...configDefaults.exclude, 'e2e/**'],
  },
});
