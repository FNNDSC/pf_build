/**
 * @file Derive a plugin's Python package name from its repository name.
 *
 * The template's `bootstrap.py` does this when `--package` is not given. The
 * screen repeats the rule only to show, as the name is typed, what the package
 * will be called; the service's plan is still what decides.
 *
 * Key components:
 * - packageName_derive: the package name for a repository name.
 * - packageName_checkIsUsable: whether a name can be a Python package.
 *
 * Typical usage:
 * ```ts
 * packageName_derive('pl-brain-volume'); // 'brain_volume'
 * ```
 *
 * Dependencies: none. The rule mirrors python-chrisapp-template's bootstrap.py.
 *
 * @module
 */

/** One leading prefix a ChRIS repository name carries that its package does not. */
const NAME_PREFIX: RegExp = /^(?:pl|dbg|ep)-/;

/** A lowercase Python identifier. */
const PACKAGE_PATTERN: RegExp = /^[a-z_][a-z0-9_]*$/;

/**
 * Derive the package name bootstrap would choose for a repository name.
 *
 * @param name - Repository name, such as `pl-brain-volume`.
 * @returns The name without one leading `pl-`, `dbg-` or `ep-`, in lower case,
 *   with every other character that is not a letter or digit turned into `_`.
 *
 * @example
 * ```ts
 * packageName_derive('pl-Brain.Volume'); // 'brain_volume'
 * ```
 */
export function packageName_derive(name: string): string {
    return name
        .trim()
        .replace(NAME_PREFIX, '')
        .toLowerCase()
        .replace(/[^a-z0-9]/g, '_');
}

/**
 * Say whether a name can be a Python package.
 *
 * @param name - Candidate package name.
 * @returns True for a lowercase identifier; false for anything else, the
 *   empty string included.
 *
 * @example
 * ```ts
 * packageName_checkIsUsable('brain_volume'); // true
 * packageName_checkIsUsable('2fast'); // false
 * ```
 */
export function packageName_checkIsUsable(name: string): boolean {
    return PACKAGE_PATTERN.test(name);
}
