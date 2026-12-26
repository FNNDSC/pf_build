/**
 * @file The steps a build takes, per target, before any build has run.
 *
 * A build reports its own steps once it exists. Until then the strip shows
 * the steps that the chosen target will take, from this list, so the person
 * sees the whole loop before agreeing to it.
 *
 * Key components:
 * - StepTitle: a step's key and the few words it is known by.
 * - STEP_TITLES: the steps of each target, in order.
 *
 * Typical usage:
 * ```ts
 * const planned: readonly StepTitle[] = STEP_TITLES.local;
 * ```
 *
 * Dependencies: `models.ts` for the targets. Keys match the service's.
 *
 * @module
 */

import type { Target } from './models.ts';

/**
 * A step's key and the few words it is known by.
 *
 * @example
 * ```ts
 * const step: StepTitle = { key: 'lint', title: 'Sync and lint' };
 * ```
 */
export interface StepTitle {
    /** Key the service knows the step by. */
    readonly key: string;
    /** Words drawn on the strip. */
    readonly title: string;
}

/** The steps of each target, in order, in the service's own words. */
export const STEP_TITLES: Readonly<Record<Target, readonly StepTitle[]>> = {
    github: [
        { key: 'check', title: 'Check the names' },
        { key: 'create', title: 'Create the repository' },
        { key: 'clone', title: 'Clone the repository' },
        { key: 'bootstrap', title: 'Run bootstrap' },
        { key: 'lint', title: 'Install and lint' },
        { key: 'commit', title: 'Commit' },
        { key: 'push', title: 'Push' },
    ],
    local: [
        { key: 'check', title: 'Check the names' },
        { key: 'clone', title: 'Copy the template' },
        { key: 'bootstrap', title: 'Run bootstrap' },
        { key: 'lint', title: 'Install and lint' },
        { key: 'commit', title: 'Commit' },
    ],
};
