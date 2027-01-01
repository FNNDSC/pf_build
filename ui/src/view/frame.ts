/**
 * @file The frame every view stands in: tower, head, band, strip, action row.
 *
 * The frame is built once and never rebuilt. Views fill its regions. No class
 * here names a skin: the elements carry roles (`tower`, `seat`, `band`,
 * `strip`), and a skin decides what a role looks like.
 *
 * Key components:
 * - Frame: the regions a view may fill.
 * - frame_create: build the frame.
 * - seats_draw: draw the gutter's seats, the current one marked.
 * - gutter_set: slide the gutter away, or bring it back.
 * - strip_draw: draw the steps across the top of the stage.
 *
 * Typical usage:
 * ```ts
 * const frame: Frame = frame_create();
 * document.body.append(frame.root);
 * seats_draw(frame, ['spec'], 'spec', (seat: Seat): void => { show(seat); });
 * ```
 *
 * Dependencies: the DOM; `dom.ts`, `screen.ts`.
 *
 * @module
 */

import type { StepState } from '../models.ts';
import type { Pulse, Seat } from '../screen.ts';
import { node_create } from './dom.ts';

/** How many flat segments the band is cut into. */
const BAND_SEGMENTS: number = 5;

/**
 * Whether the gutter is in view, or away with only its strip showing.
 *
 * The words are ARGUS's (`data-gutter='away'`), so the two screens can be
 * read side by side.
 *
 * @example
 * ```ts
 * const state: GutterState = 'away';
 * ```
 */
export type GutterState = 'open' | 'away';

/**
 * The regions of the frame a view may fill.
 *
 * @example
 * ```ts
 * const frame: Frame = frame_create();
 * frame.actions.replaceChildren(pill);
 * ```
 */
export interface Frame {
    /** The whole frame. */
    readonly root: HTMLElement;
    /** The gutter's seats. */
    readonly seats: HTMLElement;
    /** The rail left at the page's edge when the gutter is slid away; pressing it brings the gutter back. */
    readonly rail: HTMLButtonElement;
    /** The foot of the tower, for a word about the builder. */
    readonly foot: HTMLElement;
    /** Readouts in the head: who, where, with what. */
    readonly readouts: HTMLElement;
    /** Controls in the head that serve the screen, not the work. */
    readonly tools: HTMLElement;
    /** The strip of steps. */
    readonly strip: HTMLElement;
    /** The one row of actions, always in view. */
    readonly actions: HTMLElement;
    /** The scrolling body the views stand in. */
    readonly body: HTMLElement;
}

/**
 * One step as the strip draws it.
 *
 * @example
 * ```ts
 * const item: StripItem = {
 *     key: 'lint',
 *     title: 'Sync and lint',
 *     state: 'running',
 *     pulse: 'breathing',
 *     note: 'running · 0:12',
 *     clock: '0:12',
 *     landed: false,
 * };
 * ```
 */
export interface StripItem {
    /** Key the step is known by. */
    readonly key: string;
    /** Words drawn for it. */
    readonly title: string;
    /** How far it has come, or `planned` before any build exists. */
    readonly state: StepState | 'planned';
    /** Whether a running step is still being heard from; null for a step that is not running. */
    readonly pulse: Pulse | null;
    /** The words a running step wears, clock included, or null for a step that wears none. */
    readonly note: string | null;
    /** The clock alone, for a step too narrow for the words; null when `note` is. */
    readonly clock: string | null;
    /** True on the one drawing in which the step is first seen to have ended. */
    readonly landed: boolean;
}

/**
 * Build the tower: its head, and under it the seats, the fill and the foot.
 *
 * The body opens with a cap: a plain block, never a seat, that a skin with a
 * second band may use to carry the gutter's turn into it. A skin without one
 * does not draw it.
 *
 * The head is the tower's own child and the rest stand in a body, so that the
 * frame can lay the head beside the page's head and the body beside the
 * stage, each pair the same height however tall the page's head grows.
 *
 * @param seats - The element the seats are drawn into.
 * @param foot - The element at the tower's base.
 * @param rail - The rail that stands in for the tower while it is slid away.
 * @returns The tower.
 */
function tower_create(seats: HTMLElement, foot: HTMLElement, rail: HTMLElement): HTMLElement {
    return node_create('aside', {
        className: 'tower',
        children: [
            node_create('div', {
                className: 'tower-head',
                children: [node_create('span', { className: 'tower-mark chrome', text: 'pf_build' })],
            }),
            node_create('div', {
                className: 'tower-body',
                children: [
                    node_create('div', { className: 'tower-cap', attributes: { 'aria-hidden': 'true' } }),
                    seats,
                    node_create('div', { className: 'tower-fill' }),
                    foot,
                ],
            }),
            rail,
        ],
    });
}

/**
 * Build a band: flat segments and an end.
 *
 * The head always closes on one. The stage opens on a second, which is frame
 * and nothing else: it cannot be pressed and says nothing, so it is hidden
 * from a screen reader, and only a skin with a double frame draws it.
 *
 * @param place - Which band this is.
 * @returns The band.
 */
function band_create(place: 'head' | 'stage'): HTMLElement {
    const segments: HTMLElement[] = Array.from(
        { length: BAND_SEGMENTS },
        (_unused: unknown, index: number): HTMLElement =>
            node_create('span', { className: 'band-segment', attributes: { style: `--place: ${String(index)}` } }),
    );
    return node_create('div', {
        className: place === 'head' ? 'band' : 'band stage-band',
        attributes: place === 'head' ? {} : { 'aria-hidden': 'true' },
        children: [...segments, node_create('span', { className: 'band-end' })],
    });
}

/**
 * Slide the gutter away, or bring it back.
 *
 * This is AEGIS's law chrome-dismisses-from-its-own-edge, as ARGUS keeps it.
 * The frame carries the state as `data-gutter`. Away, the gutter leaves a
 * strip on the page's left edge: something is off the screen, and the strip
 * is the control that restores it. The state is never kept: a reload shows
 * the gutter again.
 *
 * @param frame - The frame.
 * @param state - Where the gutter should be.
 *
 * @example
 * ```ts
 * gutter_set(frame, 'away');
 * ```
 */
export function gutter_set(frame: Pick<Frame, 'root' | 'rail'>, state: GutterState): void {
    frame.root.setAttribute('data-gutter', state);
    frame.rail.setAttribute('aria-expanded', String(state === 'open'));
}

/**
 * Fold the page's own controls out from its corner, or back behind it.
 *
 * The page's controls are not part of the work, so they are out of sight
 * until asked for: folded behind the corner at the stage's top left, which a
 * skin draws. A press brings them out as a row; the same press folds them away.
 *
 * @param root - The frame's root, which carries `data-tools`.
 * @param ear - The corner that is pressed.
 * @param out - True to bring the controls out.
 *
 * @example
 * ```ts
 * tools_set(root, ear, true);
 * ```
 */
function tools_set(root: HTMLElement, ear: HTMLButtonElement, out: boolean): void {
    root.setAttribute('data-tools', out ? 'out' : 'away');
    ear.setAttribute('aria-expanded', String(out));
}

/**
 * Build the frame.
 *
 * @returns The frame and its regions, not yet in the page.
 *
 * @example
 * ```ts
 * const frame: Frame = frame_create();
 * document.body.append(frame.root);
 * ```
 */
export function frame_create(): Frame {
    const seats: HTMLElement = node_create('nav', { className: 'tower-seats', attributes: { 'aria-label': 'views' } });
    const foot: HTMLElement = node_create('div', { className: 'tower-foot chrome' });
    const rail: HTMLButtonElement = node_create('button', {
        className: 'tower-rail',
        attributes: { type: 'button', 'aria-label': 'restore gutter', title: 'restore gutter' },
    });
    const readouts: HTMLElement = node_create('div', { className: 'head-readouts' });
    const tools: HTMLElement = node_create('div', { className: 'stage-tools' });
    const ear: HTMLButtonElement = node_create('button', {
        className: 'stage-ear',
        attributes: { type: 'button', 'aria-label': "this page's controls", title: "this page's controls" },
    });
    const strip: HTMLElement = node_create('ol', { className: 'strip', attributes: { 'aria-label': 'steps' } });
    const actions: HTMLElement = node_create('div', { className: 'actions' });
    const body: HTMLElement = node_create('div', { className: 'body' });
    const head: HTMLElement = node_create('header', {
        className: 'head',
        children: [
            node_create('div', {
                className: 'head-top',
                children: [node_create('h1', { className: 'head-title chrome', text: 'plugin factory' }), readouts],
            }),
            band_create('head'),
        ],
    });
    const stage: HTMLElement = node_create('main', { className: 'stage', children: [band_create('stage'), ear, node_create('div', { className: 'stage-fold', children: [tools] }), strip, actions, body],
    });
    const root: HTMLElement = node_create('div', {
        className: 'frame',
        children: [tower_create(seats, foot, rail), node_create('div', { className: 'column', children: [head, stage] })],
    });
    const frame: Frame = { root, seats, rail, foot, readouts, tools, strip, actions, body };
    gutter_set(frame, 'open');
    tools_set(root, ear, false);
    ear.addEventListener('click', (): void => {
        tools_set(root, ear, root.getAttribute('data-tools') !== 'out');
    });
    rail.addEventListener('click', (): void => {
        gutter_set(frame, 'open');
    });
    // Esc is the keyboard's way back, as the strip is the pointer's.
    document.addEventListener('keydown', (event: KeyboardEvent): void => {
        if (event.key === 'Escape' && root.getAttribute('data-gutter') === 'away') {
            gutter_set(frame, 'open');
        }
    });
    return frame;
}

/**
 * Draw the gutter's seats.
 *
 * The seat of the view on stage is marked with `aria-current="page"` and
 * nothing else; how a current seat looks is the skin's business.
 *
 * A press on another seat goes to its view and nothing else, so a press
 * always shows its target. A press on the seat already current has nowhere
 * to go, and it is the one that sends the gutter away, giving its width to
 * the stage. Going to a view brings the gutter back.
 *
 * @param frame - The frame.
 * @param seats - The seats that exist now, in order.
 * @param current - The seat on stage.
 * @param choose - Called with a seat when it is pressed.
 *
 * @example
 * ```ts
 * seats_draw(frame, ['spec', 'progress'], 'progress', (seat: Seat): void => { show(seat); });
 * ```
 */
export function seats_draw(frame: Frame, seats: readonly Seat[], current: Seat, choose: (seat: Seat) => void): void {
    frame.seats.replaceChildren(
        ...seats.map((seat: Seat, index: number): HTMLElement => {
            const button: HTMLButtonElement = node_create('button', {
                className: 'seat chrome',
                text: seat,
                attributes: { type: 'button', style: `--place: ${String(index)}` },
            });
            if (seat === current) {
                button.setAttribute('aria-current', 'page');
            }
            button.addEventListener('click', (): void => {
                gutter_set(frame, seat === current ? 'away' : 'open');
                choose(seat);
            });
            return button;
        }),
    );
}

/**
 * Draw the steps across the top of the stage.
 *
 * A step that has a log is a button that shows it; a step that is only
 * planned is a readout, because nothing happens when it is pressed.
 *
 * @param frame - The frame.
 * @param items - The steps, in order.
 * @param shownKey - Key of the step whose log is on stage, or null.
 * @param choose - Called with a step's key when it is pressed, or null when
 *   no step can be pressed.
 *
 * @example
 * ```ts
 * strip_draw(frame, items, 'lint', (key: string): void => { show(key); });
 * ```
 */
export function strip_draw(
    frame: Frame,
    items: readonly StripItem[],
    shownKey: string | null,
    choose: ((key: string) => void) | null,
): void {
    frame.strip.replaceChildren(
        ...items.map((item: StripItem, index: number): HTMLElement => {
            const pressable: boolean = choose !== null && item.state !== 'planned' && item.state !== 'pending';
            const face: HTMLElement = node_create(pressable ? 'button' : 'span', {
                className: 'strip-step chrome',
                attributes: {
                    'data-state': item.state,
                    title: item.title,
                    ...(pressable ? { type: 'button' } : {}),
                    ...(item.pulse === null ? {} : { 'data-alive': item.pulse }),
                    ...(item.landed ? { 'data-landed': 'true' } : {}),
                },
                children: [
                    node_create('span', { className: 'strip-count', text: String(index + 1) }),
                    node_create('span', { className: 'strip-title', text: item.title }),
                    ...(item.note === null ? [] : [node_create('span', { className: 'strip-note', text: item.note })]),
                    ...(item.clock === null ? [] : [node_create('span', { className: 'strip-clock', text: item.clock })]),
                ],
            });
            if (item.key === shownKey) {
                face.setAttribute('aria-current', 'step');
            }
            if (pressable && choose !== null) {
                face.addEventListener('click', (): void => {
                    choose(item.key);
                });
            }
            return node_create('li', { className: 'strip-item', children: [face] });
        }),
    );
}
