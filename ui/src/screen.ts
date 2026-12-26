/**
 * @file What the screen holds, and the questions the views ask of it.
 *
 * Nothing here touches the page. The state is plain data and every function
 * is a calculation over it, so the rules of the screen (which seats exist,
 * whether BUILD may be offered and what is still needed if not, which step's
 * log to show) can be tested without a browser.
 *
 * Key components:
 * - ScreenState: everything the views draw from.
 * - state_create: the state at start.
 * - seats_list: the views that exist now.
 * - need_describe: what stands between the person and BUILD.
 * - step_choose: the step whose log is shown.
 * - elapsed_format: a duration as m:ss.
 *
 * Typical usage:
 * ```ts
 * const state: ScreenState = state_create('local');
 * const need: string | null = need_describe(state);
 * ```
 *
 * Dependencies: `models.ts`.
 *
 * @module
 */

import type { Topic } from './copy.ts';
import type { Build, Plan, Spec, Station, Step, Target } from './models.ts';

/** The views the gutter can seat. */
export const SEATS = ['spec', 'progress', 'result'] as const;

/** One view of the stage. */
export type Seat = (typeof SEATS)[number];

/** Milliseconds in a second. */
const MILLIS_PER_SECOND: number = 1000;

/** Seconds in a minute. */
const SECONDS_PER_MINUTE: number = 60;

/**
 * Everything the views draw from.
 *
 * @example
 * ```ts
 * const state: ScreenState = state_create('github');
 * ```
 */
export interface ScreenState {
    /** What this machine can do, once read. */
    station: Station | null;
    /** Why the machine could not be read, if it could not. */
    stationError: string | null;
    /** What the person has asked for so far. */
    draft: Spec;
    /** The answer to the latest question about the draft. */
    plan: Plan | null;
    /** True while a question about the draft is out. */
    planPending: boolean;
    /** Why the latest question failed, if it did. */
    planError: string | null;
    /** True while the question before a build onto GitHub stands. */
    asking: boolean;
    /** What the open pane of fuller explanation is about, or null when none is open. */
    explaining: Topic | null;
    /** The build on stage, if any. */
    build: Build | null;
    /** Why a build could not be started or read, if it could not. */
    buildError: string | null;
    /** The view on stage. */
    seat: Seat;
    /** Key of the step the person chose, or null to follow the build. */
    stepKey: string | null;
    /** True when nothing real is behind the screen. */
    simulated: boolean;
}

/**
 * Make the state the screen starts in.
 *
 * @param target - Where a build would put the app until the person says otherwise.
 * @returns A state with an empty draft and nothing read yet.
 *
 * @example
 * ```ts
 * const state: ScreenState = state_create('local');
 * ```
 */
export function state_create(target: Target): ScreenState {
    return {
        station: null,
        stationError: null,
        draft: {
            name: '',
            package: null,
            title: null,
            description: '',
            owner: '',
            email: '',
            target,
            visibility: 'public',
        },
        plan: null,
        planPending: false,
        planError: null,
        asking: false,
        explaining: null,
        build: null,
        buildError: null,
        seat: 'spec',
        stepKey: null,
        simulated: false,
    };
}

/**
 * List the views that exist now.
 *
 * A seat is drawn only when there is something on it: progress once a build
 * exists, the result once that build has ended.
 *
 * @param build - The build on stage, or null.
 * @returns The seats, in gutter order.
 *
 * @example
 * ```ts
 * seats_list(null); // ['spec']
 * ```
 */
export function seats_list(build: Build | null): Seat[] {
    if (build === null) {
        return ['spec'];
    }
    return build.state === 'running' ? ['spec', 'progress'] : ['spec', 'progress', 'result'];
}

/**
 * Say what the draft still lacks before a question about it is worth asking.
 *
 * @param draft - What the person has asked for so far.
 * @returns The missing thing in a few words, or null when nothing is missing.
 */
function draft_describeLack(draft: Spec): string | null {
    if (draft.name.trim() === '') {
        return 'a name';
    }
    if (draft.description.trim() === '') {
        return 'a description';
    }
    if (draft.owner.trim() === '') {
        return 'an owner';
    }
    if (draft.email.trim() === '') {
        return 'an email';
    }
    return null;
}

/**
 * Say whether the draft is whole enough to ask the builder about.
 *
 * @param draft - What the person has asked for so far.
 * @returns True when every required field has something in it.
 *
 * @example
 * ```ts
 * draft_checkIsWhole(state_create('local').draft); // false
 * ```
 */
export function draft_checkIsWhole(draft: Spec): boolean {
    return draft_describeLack(draft) === null;
}

/**
 * Say what stands between the person and BUILD.
 *
 * A button that cannot be pressed is not drawn; these words stand in its place.
 *
 * @param state - The screen's state.
 * @returns What is still needed, in a few words, or null when BUILD can be offered.
 *
 * @example
 * ```ts
 * need_describe(state_create('local')); // 'reading this machine'
 * ```
 */
export function need_describe(state: ScreenState): string | null {
    if (state.station === null) {
        return state.stationError === null ? 'reading this machine' : 'a builder to talk to';
    }
    if (!state.station.targets.includes(state.draft.target)) {
        return 'a target this machine can build';
    }
    if (state.build?.state === 'running') {
        return 'the running build to end';
    }
    const lack: string | null = draft_describeLack(state.draft);
    if (lack !== null) {
        return lack;
    }
    if (state.planError !== null) {
        return 'an answer from the builder';
    }
    if (state.planPending || state.plan === null) {
        return 'the names checked';
    }
    if (!state.plan.valid) {
        const count: number = state.plan.problems.length;
        return count === 1 ? '1 problem fixed' : `${String(count)} problems fixed`;
    }
    return null;
}

/**
 * Choose the step whose log is shown.
 *
 * The person's own choice wins. Otherwise the view follows the build: the
 * step that failed, else the one running, else the last one that ended.
 *
 * @param build - The build on stage.
 * @param stepKey - Key of the step the person chose, or null.
 * @returns The step to show, or null for a build with no steps.
 *
 * @example
 * ```ts
 * const step: Step | null = step_choose(build, null);
 * ```
 */
export function step_choose(build: Build, stepKey: string | null): Step | null {
    const chosen: Step | undefined = build.steps.find((step: Step): boolean => step.key === stepKey);
    if (chosen !== undefined) {
        return chosen;
    }
    const failed: Step | undefined = build.steps.find((step: Step): boolean => step.state === 'failed');
    const running: Step | undefined = build.steps.find((step: Step): boolean => step.state === 'running');
    const ended: Step | undefined = build.steps.findLast((step: Step): boolean => step.state === 'done');
    return failed ?? running ?? ended ?? build.steps[0] ?? null;
}

/**
 * Format the time between two moments as minutes and seconds.
 *
 * @param startedAt - ISO 8601 time the span began, or null if it has not.
 * @param endedAt - ISO 8601 time it ended, or null if it is still running.
 * @param now - The present, in milliseconds since the epoch.
 * @returns `m:ss`, or the empty string for a span that has not begun.
 *
 * @example
 * ```ts
 * elapsed_format('2026-12-26T10:00:00Z', '2026-12-26T10:01:05Z', 0); // '1:05'
 * ```
 */
export function elapsed_format(startedAt: string | null, endedAt: string | null, now: number): string {
    if (startedAt === null) {
        return '';
    }
    const end: number = endedAt === null ? now : Date.parse(endedAt);
    const seconds: number = Math.max(0, Math.floor((end - Date.parse(startedAt)) / MILLIS_PER_SECOND));
    const minutes: number = Math.floor(seconds / SECONDS_PER_MINUTE);
    return `${String(minutes)}:${String(seconds % SECONDS_PER_MINUTE).padStart(2, '0')}`;
}
