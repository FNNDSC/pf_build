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
 * - field_measure, fields_listLong: how full a box with a limit is, and which are over.
 * - elapsed_format: a duration as m:ss.
 * - pulse_read: whether a running step is still being heard from.
 * - build_sign: a build's news, as text that changes when it does.
 * - runNote_format: the words a running step wears on the strip.
 * - waiting_describe: what a running step waits on.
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

import {
    FIELD_LIMITS,
    lack_describe,
    long_describe,
    NEED_COPY,
    problems_describe,
    REQUIRED_FIELDS,
    RUN_WORDS,
    type TextField,
    type Topic,
} from './copy.ts';
import type { Build, LogLine, Plan, Spec, Station, Step, Target } from './models.ts';

/** The views the gutter can seat. */
export const SEATS = ['spec', 'progress', 'result'] as const;

/** One view of the stage. */
export type Seat = (typeof SEATS)[number];

/** Milliseconds in a second. */
const MILLIS_PER_SECOND: number = 1000;

/** Seconds in a minute. */
const SECONDS_PER_MINUTE: number = 60;

/** How long a running step may say nothing before it is drawn as gone quiet. */
export const STALE_MILLIS: number = 180_000;

/** How a step under way is drawn: heard from lately, or gone quiet. */
export type Pulse = 'breathing' | 'stale';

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
 * List the required boxes the draft has left empty.
 *
 * @param draft - What the person has asked for so far.
 * @returns The empty required fields, in the form's order. Empty when none is.
 *
 * @example
 * ```ts
 * fields_listLacking(state_create('local').draft); // ['name', 'description', 'owner', 'email']
 * ```
 */
export function fields_listLacking(draft: Spec): TextField[] {
    return REQUIRED_FIELDS.filter((field: TextField): boolean => (draft[field] ?? '').trim() === '');
}

/**
 * How full one box with a limit is.
 *
 * @example
 * ```ts
 * const measure: Measure = { field: 'description', length: 84, limit: 350 };
 * ```
 */
export interface Measure {
    /** The box. */
    readonly field: TextField;
    /** How many characters it holds, counted as the template counts them. */
    readonly length: number;
    /** The most it may hold. */
    readonly limit: number;
}

/**
 * Measure one box against its limit.
 *
 * Characters are counted as Python counts them, one per code point, since the
 * template that judges the limit is written in Python. A letter outside the
 * basic plane is then one character here and there, not two.
 *
 * @param field - The box.
 * @param draft - What the person has asked for so far.
 * @returns The measure, or null for a box with no limit.
 *
 * @example
 * ```ts
 * field_measure('description', draft); // { field: 'description', length: 84, limit: 350 }
 * field_measure('name', draft); // null
 * ```
 */
export function field_measure(field: TextField, draft: Spec): Measure | null {
    const limit: number | undefined = FIELD_LIMITS[field];
    if (limit === undefined) {
        return null;
    }
    return { field, length: Array.from(draft[field] ?? '').length, limit };
}

/**
 * List the boxes that hold more than they may.
 *
 * @param draft - What the person has asked for so far.
 * @returns A measure for each box over its limit, in the form's order. Empty when none is.
 *
 * @example
 * ```ts
 * fields_listLong(state_create('local').draft); // []
 * ```
 */
export function fields_listLong(draft: Spec): Measure[] {
    const fields: readonly TextField[] = ['title', 'description'];
    return fields
        .map((field: TextField): Measure | null => field_measure(field, draft))
        .filter((measure: Measure | null): measure is Measure => measure !== null && measure.length > measure.limit);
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
    return fields_listLacking(draft).length === 0;
}

/**
 * Say what stands between the person and BUILD.
 *
 * A button that cannot be pressed is not drawn; these words stand in its
 * place. They are whole sentences from `copy.ts`, since they are read with
 * nothing around them to say what they are about.
 *
 * @param state - The screen's state.
 * @returns One sentence saying what to do or what is happening, or null when BUILD can be offered.
 *
 * @example
 * ```ts
 * need_describe(state_create('local')); // 'Finding out what this computer can build…'
 * ```
 */
export function need_describe(state: ScreenState): string | null {
    if (state.station === null) {
        return state.stationError === null ? NEED_COPY.reading : NEED_COPY.noBuilder;
    }
    if (!state.station.targets.includes(state.draft.target)) {
        return NEED_COPY.noTarget;
    }
    if (state.build?.state === 'running') {
        return NEED_COPY.running;
    }
    const lacking: TextField[] = fields_listLacking(state.draft);
    if (lacking.length > 0) {
        return lack_describe(lacking);
    }
    const long: Measure | undefined = fields_listLong(state.draft)[0];
    if (long !== undefined) {
        return long_describe(long.field, long.length, long.limit);
    }
    if (state.planError !== null) {
        return NEED_COPY.noAnswer;
    }
    if (state.planPending || state.plan === null) {
        return NEED_COPY.checking;
    }
    if (!state.plan.valid) {
        return problems_describe(state.plan.problems.length);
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

/**
 * Say whether a running step is still being heard from.
 *
 * @param heardAt - When the build last said anything new, in milliseconds since the epoch.
 * @param now - The present, in the same measure.
 * @returns `breathing` while the news is fresh, `stale` once it is not.
 *
 * @example
 * ```ts
 * pulse_read(0, 60_000); // 'breathing'
 * pulse_read(0, 180_000); // 'stale'
 * ```
 */
export function pulse_read(heardAt: number, now: number): Pulse {
    return now - heardAt >= STALE_MILLIS ? 'stale' : 'breathing';
}

/**
 * Reduce a build to text that changes whenever the build says something new.
 *
 * A step that starts, ends or logs a line changes it; the passing of time
 * alone does not. Two readings with the same text mean nothing was heard
 * between them.
 *
 * @param build - The build as just read.
 * @returns The text.
 *
 * @example
 * ```ts
 * const heard: boolean = build_sign(before) !== build_sign(after);
 * ```
 */
export function build_sign(build: Build): string {
    const steps: string[] = build.steps.map((step: Step): string => `${step.key}:${step.state}:${String(step.log.length)}`);
    return `${build.state}|${steps.join('|')}`;
}

/**
 * Word what a running step wears on the strip: its clock, or how long ago it was last heard.
 *
 * @param step - The running step.
 * @param pulse - Whether it is still being heard from.
 * @param heardAt - When the build last said anything new, in milliseconds since the epoch.
 * @param now - The present, in the same measure.
 * @returns The words.
 *
 * @example
 * ```ts
 * runNote_format(step, 'breathing', heardAt, Date.now()); // 'running · 0:12'
 * runNote_format(step, 'stale', heardAt, Date.now()); // 'last heard · 3:05 ago'
 * ```
 */
export function runNote_format(step: Step, pulse: Pulse, heardAt: number, now: number): string {
    if (pulse === 'stale') {
        const age: string = elapsed_format(new Date(heardAt).toISOString(), null, now);
        return `${RUN_WORDS.lastHeard} · ${age} ${RUN_WORDS.ago}`;
    }
    return `${RUN_WORDS.running} · ${elapsed_format(step.startedAt, null, now)}`;
}

/**
 * Say what a running step waits on: the last command it logged.
 *
 * @param step - The running step.
 * @returns The command in the step's own words, or a sentence saying none was logged yet.
 *
 * @example
 * ```ts
 * waiting_describe(step); // 'uv sync'
 * ```
 */
export function waiting_describe(step: Step): string {
    const commands: string[] = step.log
        .filter((line: LogLine): boolean => line.kind === 'command')
        .map((line: LogLine): string => line.text);
    return commands.at(-1) ?? RUN_WORDS.waitingQuiet;
}
