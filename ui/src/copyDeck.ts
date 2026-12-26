/**
 * @file Print the screen's wording as one page of plain text.
 *
 * Run as `npm run copy`. The page is what a reviewer reads and what a cold
 * reader is given; see `docs/copy.adoc`.
 *
 * Key components:
 * - main: writes the deck to standard output.
 *
 * Typical usage:
 * ```sh
 * npm run --silent copy > /tmp/deck.txt
 * ```
 *
 * Dependencies: Node; `copy.ts`.
 *
 * @module
 */

import process from 'node:process';

import { deck_format } from './copy.ts';

/**
 * Write the deck to standard output.
 */
function main(): void {
    process.stdout.write(`${deck_format()}\n`);
}

main();
