/**
 * @file Vite configuration for the pf_build screen.
 *
 * The dev server proxies `/api` to the pf_build service on this machine, so the
 * page and the service share an origin and the service needs no CORS rule.
 *
 * Key components:
 * - default export: the Vite configuration.
 *
 * Typical usage:
 * ```sh
 * npm run dev            # http://127.0.0.1:5173, skin toggle shown
 * npm run build:staging  # built, skin toggle shown
 * npm run build          # production: PHAROS only
 * ```
 *
 * Dependencies: vite. `PF_BUILD_SERVICE` overrides the service address.
 *
 * @module
 */

import { defineConfig } from 'vite';

/** Address of the pf_build service the dev server forwards `/api` to. */
const SERVICE_ADDRESS: string = process.env['PF_BUILD_SERVICE'] ?? 'http://127.0.0.1:8000';

export default defineConfig({
    server: {
        host: '127.0.0.1',
        port: 5173,
        proxy: { '/api': { target: SERVICE_ADDRESS, changeOrigin: true } },
    },
    build: { outDir: 'dist', emptyOutDir: true },
});
