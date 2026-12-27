/**
 * @file The progress and result views: a build as it runs, and what it left.
 *
 * Progress shows one step at a time, the one the strip points at, with its
 * log as it grows. The result is the receipt: what now exists, read back from
 * the build, and the lines to run next. A failure says what stands and that
 * nothing was deleted.
 *
 * Key components:
 * - progress_create: the step on stage, its state, its log.
 * - result_create: the receipt of a build that ended.
 *
 * Typical usage:
 * ```ts
 * section.replaceChildren(progress_create(build, step, Date.now(), heardAt));
 * ```
 *
 * Dependencies: the DOM; `dom.ts`, `screen.ts`, `models.ts`.
 *
 * @module
 */

import { PANEL_COPY, RUN_WORDS } from '../copy.ts';
import type { Build, LogLine, Result, Step } from '../models.ts';
import { elapsed_format, type Pulse, pulse_read, runNote_format, waiting_describe } from '../screen.ts';
import { node_create, readout_create } from './dom.ts';

/** How many characters of a commit's hash are shown. */
const SHA_SHOWN: number = 7;

/** The role each step state's colour plays. */
const STATE_TONES: Readonly<Record<Step['state'], string>> = {
    pending: 'plain',
    running: 'busy',
    done: 'good',
    failed: 'bad',
};

/**
 * Make a titled list of sentences.
 *
 * @param title - The frame's words over the list.
 * @param lines - The sentences.
 * @param tone - The role the list's colour plays.
 * @returns The title and the list, or nothing when there are no lines.
 */
function sentences_create(title: string, lines: readonly string[], tone: string): HTMLElement[] {
    if (lines.length === 0) {
        return [];
    }
    return [
        node_create('h3', { className: 'panel-subtitle chrome', text: title }),
        node_create('ul', {
            className: 'sentences',
            attributes: { 'data-tone': tone },
            children: lines.map((line: string): HTMLElement => node_create('li', { text: line })),
        }),
    ];
}

/**
 * Make the log of one step.
 *
 * @param step - The step.
 * @returns The log, one line per element, in the session's own words and case.
 */
function log_create(step: Step): HTMLElement {
    const lines: HTMLElement[] = step.log.map(
        (line: LogLine): HTMLElement =>
            node_create('div', { className: 'log-line', text: line.text, attributes: { 'data-kind': line.kind } }),
    );
    if (lines.length === 0) {
        lines.push(node_create('div', { className: 'log-line', text: 'Nothing logged yet.', attributes: { 'data-kind': 'note' } }));
    }
    return node_create('div', { className: 'log', attributes: { role: 'log', 'aria-live': 'polite' }, children: lines });
}

/**
 * Make the readout of a step's state: its word, or, while it runs, its clock.
 *
 * @param step - The step.
 * @param now - The present, in milliseconds since the epoch.
 * @param heardAt - When the build last said anything new, in the same measure.
 * @returns The readout.
 */
function stepReadout_create(step: Step, now: number, heardAt: number): HTMLElement {
    if (step.state !== 'running') {
        return readout_create('step', step.state, STATE_TONES[step.state]);
    }
    const pulse: Pulse = pulse_read(heardAt, now);
    return readout_create('step', runNote_format(step, pulse, heardAt, now), pulse === 'stale' ? 'stale' : 'busy');
}

/**
 * Make the progress view for one step of a build.
 *
 * @param build - The build on stage.
 * @param step - The step whose log is shown, or null for a build with none.
 * @param now - The present, in milliseconds since the epoch, for running clocks.
 * @param heardAt - When the build last said anything new, in the same measure.
 * @returns The panel.
 *
 * @example
 * ```ts
 * section.replaceChildren(progress_create(build, step_choose(build, null), Date.now(), heardAt));
 * ```
 */
export function progress_create(build: Build, step: Step | null, now: number, heardAt: number): HTMLElement {
    const children: HTMLElement[] = [
        node_create('h2', { className: 'panel-title chrome', text: step === null ? 'progress' : step.title }),
    ];
    if (step !== null) {
        children.push(
            node_create('div', {
                className: 'readouts',
                children: [
                    stepReadout_create(step, now, heardAt),
                    readout_create('took', elapsed_format(step.startedAt, step.endedAt, now) || 'not started', 'plain'),
                    readout_create('build', `${build.state} · ${elapsed_format(build.startedAt, build.endedAt, now)}`, 'plain'),
                ],
            }),
        );
        if (step.state === 'running') {
            const pulse: Pulse = pulse_read(heardAt, now);
            children.push(
                node_create('div', {
                    className: 'running-bar',
                    attributes: { role: 'progressbar', 'aria-label': step.title, 'data-alive': pulse },
                }),
                ...sentences_create(RUN_WORDS.waitingOn, [waiting_describe(step)], 'plain'),
            );
        } else {
            children.push(...sentences_create('it said', step.message === '' ? [] : [step.message], STATE_TONES[step.state]));
        }
        children.push(log_create(step));
    }
    children.push(...sentences_create('what stands now', build.stands, 'plain'));
    return node_create('div', { className: 'panel run-progress', children });
}

/**
 * Make the readouts and next lines of a build that succeeded.
 *
 * @param result - What the build left.
 * @returns The blocks, in reading order.
 */
function receipt_draw(result: Result): HTMLElement[] {
    const where: HTMLElement[] = [];
    if (result.repoUrl !== null) {
        where.push(
            node_create('a', {
                className: 'receipt-link',
                text: result.repoUrl,
                attributes: { href: result.repoUrl, target: '_blank', rel: 'noopener noreferrer' },
            }),
        );
    }
    return [
        ...where,
        node_create('div', {
            className: 'readouts',
            children: [
                readout_create('on this machine', result.clonePath, 'plain'),
                readout_create('package', result.package, 'plain'),
                readout_create('commit', result.commit.slice(0, SHA_SHOWN), 'plain'),
                readout_create('template at', result.templateCommit.slice(0, SHA_SHOWN), 'plain'),
            ],
        }),
        node_create('h3', { className: 'panel-subtitle chrome', text: 'next' }),
        node_create('pre', { className: 'next-lines', text: result.next.join('\n') }),
    ];
}

/**
 * Make the result view of a build that ended.
 *
 * @param build - The build on stage, done or failed.
 * @returns The receipt.
 *
 * @example
 * ```ts
 * section.replaceChildren(result_create(build));
 * ```
 */
export function result_create(build: Build): HTMLElement {
    const failedStep: Step | undefined = build.steps.find((step: Step): boolean => step.state === 'failed');
    const children: HTMLElement[] = [];
    if (build.result !== null) {
        children.push(
            node_create('h2', { className: 'panel-title chrome', text: `${build.spec.name} is built` }),
            ...receipt_draw(build.result),
        );
    } else {
        children.push(
            node_create('h2', {
                className: 'panel-title chrome',
                attributes: { 'data-tone': 'bad' },
                text: failedStep === undefined ? 'the build stopped' : `stopped at: ${failedStep.title}`,
            }),
            ...sentences_create('why', [failedStep?.message ?? '', build.message].filter((line: string): boolean => line !== ''), 'bad'),
            node_create('p', { className: 'note', text: PANEL_COPY.resultStopped }),
        );
    }
    children.push(...sentences_create('what stands now', build.stands, 'plain'));
    return node_create('div', { className: 'panel run-result', attributes: { 'data-state': build.state }, children });
}
