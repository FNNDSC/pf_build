/**
 * @file Which skin the screen wears, and how one is chosen.
 *
 * A skin is one declaration, `data-theme` on the root element, and a
 * stylesheet that answers to it. No view names a skin. PHAROS is the house
 * look and the only one a production build carries; where the toggle is
 * allowed (development and staging) the imported look can be put beside it.
 *
 * Key components:
 * - SKINS, Skin: the skins there are.
 * - skin_choose: the skin to wear, from the address, the memory and the build.
 * - skin_cycle: the skin the toggle turns to next.
 * - skin_apply: put a skin on the page.
 *
 * Typical usage:
 * ```ts
 * const skin: Skin = skin_choose(params.get('skin'), localStorage.getItem(SKIN_KEY), true);
 * skin_apply(document.documentElement, skin);
 * ```
 *
 * Dependencies: none for choosing; the DOM for applying.
 *
 * @module
 */

/** The skins there are; the first is the house look. */
export const SKINS = ['pharos', 'lcars-sketch'] as const;

/** One skin. */
export type Skin = (typeof SKINS)[number];

/** Where the browser remembers the skin last chosen. */
export const SKIN_KEY: string = 'pf_build.skin';

/**
 * Read a word as a skin.
 *
 * @param word - A candidate name, or null.
 * @returns The skin of that name, or null if there is none.
 */
function skin_parse(word: string | null): Skin | null {
    return SKINS.find((skin: Skin): boolean => skin === word) ?? null;
}

/**
 * Choose the skin to wear.
 *
 * @param requested - The skin asked for in the address, or null.
 * @param remembered - The skin the browser remembers, or null.
 * @param toggleable - True where a skin other than the house look is allowed.
 * @returns The requested skin, else the remembered one, else the house look;
 *   always the house look where the toggle is not allowed.
 *
 * @example
 * ```ts
 * skin_choose('lcars-sketch', null, false); // 'pharos'
 * ```
 */
export function skin_choose(requested: string | null, remembered: string | null, toggleable: boolean): Skin {
    if (!toggleable) {
        return SKINS[0];
    }
    return skin_parse(requested) ?? skin_parse(remembered) ?? SKINS[0];
}

/**
 * Name the skin the toggle turns to next.
 *
 * @param skin - The skin worn now.
 * @returns The next skin in `SKINS`, wrapping at the end.
 *
 * @example
 * ```ts
 * skin_cycle('pharos'); // 'lcars-sketch'
 * ```
 */
export function skin_cycle(skin: Skin): Skin {
    return SKINS[(SKINS.indexOf(skin) + 1) % SKINS.length] ?? SKINS[0];
}

/**
 * Put a skin on the page.
 *
 * @param root - The document's root element.
 * @param skin - The skin to wear.
 *
 * @example
 * ```ts
 * skin_apply(document.documentElement, 'pharos');
 * ```
 */
export function skin_apply(root: HTMLElement, skin: Skin): void {
    root.dataset['theme'] = skin;
}
