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
import type { Seat } from '../screen.ts';
import { node_create } from './dom.ts';

/** How many flat segments the band is cut into. */
const BAND_SEGMENTS: number = 5;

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
 * const item: StripItem = { key: 'lint', title: 'Sync and lint', state: 'running' };
 * ```
 */
export interface StripItem {
    /** Key the step is known by. */
    readonly key: string;
    /** Words drawn for it. */
    readonly title: string;
    /** How far it has come, or `planned` before any build exists. */
    readonly state: StepState | 'planned';
}

/**
 * Build the tower: the lamp room, the seats, and the base.
 *
 * @param seats - The element the seats are drawn into.
 * @param foot - The element at the tower's base.
 * @returns The tower.
 */
function tower_create(seats: HTMLElement, foot: HTMLElement): HTMLElement {
    return node_create('aside', {
        className: 'tower',
        children: [
            node_create('div', {
                className: 'tower-head',
                children: [node_create('span', { className: 'tower-mark chrome', text: 'pf_build' })],
            }),
            seats,
            node_create('div', { className: 'tower-fill' }),
            foot,
        ],
    });
}

/**
 * Build the band that closes the head: flat segments and an end.
 *
 * @returns The band.
 */
function band_create(): HTMLElement {
    const segments: HTMLElement[] = Array.from(
        { length: BAND_SEGMENTS },
        (_unused: unknown, index: number): HTMLElement =>
            node_create('span', { className: 'band-segment', attributes: { style: `--place: ${String(index)}` } }),
    );
    return node_create('div', { className: 'band', children: [...segments, node_create('span', { className: 'band-end' })] });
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
    const readouts: HTMLElement = node_create('div', { className: 'head-readouts' });
    const tools: HTMLElement = node_create('div', { className: 'head-tools' });
    const strip: HTMLElement = node_create('ol', { className: 'strip', attributes: { 'aria-label': 'steps' } });
    const actions: HTMLElement = node_create('div', { className: 'actions' });
    const body: HTMLElement = node_create('div', { className: 'body' });
    const head: HTMLElement = node_create('header', {
        className: 'head',
        children: [
            node_create('div', {
                className: 'head-top',
                children: [node_create('h1', { className: 'head-title chrome', text: 'plugin factory' }), readouts, tools],
            }),
            band_create(),
        ],
    });
    const stage: HTMLElement = node_create('main', { className: 'stage', children: [strip, actions, body] });
    const root: HTMLElement = node_create('div', {
        className: 'frame',
        children: [tower_create(seats, foot), node_create('div', { className: 'column', children: [head, stage] })],
    });
    return { root, seats, foot, readouts, tools, strip, actions, body };
}

/**
 * Draw the gutter's seats.
 *
 * The seat of the view on stage is marked with `aria-current="page"` and
 * nothing else; how a current seat looks is the skin's business.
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
                attributes: { 'data-state': item.state, title: item.title, ...(pressable ? { type: 'button' } : {}) },
                children: [
                    node_create('span', { className: 'strip-count', text: String(index + 1) }),
                    node_create('span', { className: 'strip-title', text: item.title }),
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
