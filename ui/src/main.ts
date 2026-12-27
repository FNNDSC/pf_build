/**
 * @file Start the screen: choose the builder and the skin, then draw.
 *
 * The address decides what stands behind the screen. With nothing said, the
 * pf_build service on this machine. `?client=simulated` puts a builder that
 * builds nothing there instead, and `?scene=` stages a state at once
 * (`spec`, `ask`, `running`, `done`, `failed`) so a look can be judged.
 * `?skin=` chooses the skin where the toggle is allowed.
 *
 * Key components:
 * - main: read the address, make the client, start the App.
 *
 * Typical usage:
 * ```html
 * <script type="module" src="/src/main.ts"></script>
 * ```
 *
 * Dependencies: the DOM; Vite's `import.meta.env.MODE`. A production build
 * carries PHAROS only: the other skin's stylesheet is not in it.
 *
 * @module
 */

import { App } from './app.ts';
import { type Client, httpClient_create } from './client.ts';
import { simulatedClient_create } from './simulated.ts';
import { SKIN_KEY, skin_choose } from './skin/skin.ts';
import './skin/base.css';
import './skin/pharos.css';

/** Where the service's API is served. */
const API_BASE: string = '/api/v1';

/** How long a simulated step takes, in milliseconds, unless the address says otherwise. */
const SIMULATED_STEP_MILLIS: number = 1800;

/** How far into a build each scene starts, in steps. */
const SCENE_HEAD_STARTS: Readonly<Record<string, number>> = { running: 3.4, done: 40, failed: 40 };

/** True where a skin other than the house look may be worn: every build but production. */
const SKIN_TOGGLEABLE: boolean = import.meta.env.MODE !== 'production';

/**
 * Make a builder that builds nothing, paced and staged as the address asks.
 *
 * @param params - The address's query.
 * @returns A simulated Client.
 */
function simulatedClient_make(params: URLSearchParams): Client {
    const scene: string = params.get('scene') ?? '';
    const stepMillis: number = Number(params.get('pace') ?? SIMULATED_STEP_MILLIS);
    return simulatedClient_create({
        clock_read: (): number => Date.now(),
        stepMillis,
        failAt: params.get('fail') ?? (scene === 'failed' ? 'lint' : null),
        headStartMillis: (SCENE_HEAD_STARTS[scene] ?? 0) * stepMillis,
    });
}

/**
 * Load the skin a production build does not carry, and its face.
 *
 * The face is preloaded so the first paint already has it: the imported look
 * set in a fallback face is not the look being compared.
 *
 * @returns When the stylesheet is in the page.
 */
async function skinsExtra_load(): Promise<void> {
    await import('./skin/lcars-sketch.css');
    const faces: readonly string[] = [
        (await import('./skin/fonts/antonio-latin-400-normal.woff2?url')).default,
        (await import('./skin/fonts/antonio-latin-700-normal.woff2?url')).default,
    ];
    for (const href of faces) {
        const link: HTMLLinkElement = document.createElement('link');
        link.rel = 'preload';
        link.as = 'font';
        link.type = 'font/woff2';
        link.crossOrigin = '';
        link.href = href;
        document.head.append(link);
    }
}

/**
 * Read the address, make the client, and start the screen.
 *
 * @returns When the first drawing is done.
 */
async function main(): Promise<void> {
    const params: URLSearchParams = new URLSearchParams(location.search);
    const simulated: boolean = params.get('client') === 'simulated';
    if (SKIN_TOGGLEABLE) {
        await skinsExtra_load();
    }
    const app: App = new App({
        client: simulated ? simulatedClient_make(params) : httpClient_create(API_BASE),
        simulatedClient_make: (): Client => simulatedClient_make(params),
        simulated,
        skin: skin_choose(params.get('skin'), localStorage.getItem(SKIN_KEY), SKIN_TOGGLEABLE),
        skinToggleable: SKIN_TOGGLEABLE,
        mount: document.body,
    });
    await app.screen_start(simulated ? params.get('scene') : null);
}

void main();
