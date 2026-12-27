/**
 * @file Build page elements directly, with no framework between.
 *
 * Key components:
 * - NodeOptions: what a new element is given.
 * - node_create: make an element with its class, text, attributes and children.
 * - readout_create: a label and its value as coloured text, never a filled shape.
 * - pill_create: a button, the only thing on the screen that is pressed.
 *
 * Typical usage:
 * ```ts
 * const row: HTMLDivElement = node_create('div', { className: 'row', children: [pill] });
 * ```
 *
 * Dependencies: the DOM.
 *
 * @module
 */

/**
 * What a new element is given.
 *
 * @example
 * ```ts
 * const options: NodeOptions = { className: 'note', text: 'Fill in name to build.' };
 * ```
 */
export interface NodeOptions {
    /** Space-separated class names. */
    readonly className?: string;
    /** Text content; children are appended after it. */
    readonly text?: string;
    /** Attributes by name. */
    readonly attributes?: Readonly<Record<string, string>>;
    /** Child nodes, in order. */
    readonly children?: readonly Node[];
}

/**
 * Make an element.
 *
 * @param tag - The element's tag name.
 * @param options - Its class, text, attributes and children.
 * @returns The element, not yet in the page.
 *
 * @example
 * ```ts
 * const note: HTMLParagraphElement = node_create('p', { className: 'note', text: 'nothing yet' });
 * ```
 */
export function node_create<Tag extends keyof HTMLElementTagNameMap>(
    tag: Tag,
    options: NodeOptions = {},
): HTMLElementTagNameMap[Tag] {
    const node: HTMLElementTagNameMap[Tag] = document.createElement(tag);
    if (options.className !== undefined) {
        node.className = options.className;
    }
    if (options.text !== undefined) {
        node.textContent = options.text;
    }
    for (const [name, value] of Object.entries(options.attributes ?? {})) {
        node.setAttribute(name, value);
    }
    node.append(...(options.children ?? []));
    return node;
}

/**
 * Make a readout: a label and its value as text.
 *
 * A status or a label is a readout, coloured text on the ground, so that only
 * what can be pressed is drawn as a filled shape.
 *
 * @param label - The frame's word for the value.
 * @param value - The value, in the session's own case.
 * @param tone - `plain`, `good`, `busy` or `bad`: the role its colour plays.
 * @returns The readout.
 *
 * @example
 * ```ts
 * const who: HTMLElement = readout_create('as', 'rudolphpienaar', 'plain');
 * ```
 */
export function readout_create(label: string, value: string, tone: string): HTMLElement {
    return node_create('span', {
        className: 'readout',
        attributes: { 'data-tone': tone },
        children: [
            node_create('span', { className: 'readout-label chrome', text: label }),
            node_create('span', { className: 'readout-value', text: value }),
        ],
    });
}

/**
 * Make a pill: a button with a few words on it.
 *
 * @param words - What pressing it does.
 * @param role - `act` for what changes the world, `plain` for everything else.
 * @param press - Called when it is pressed.
 * @returns The button.
 *
 * @example
 * ```ts
 * const build: HTMLButtonElement = pill_create('build', 'act', (): void => { start(); });
 * ```
 */
export function pill_create(words: string, role: string, press: () => void): HTMLButtonElement {
    const pill: HTMLButtonElement = node_create('button', {
        className: 'pill chrome',
        text: words,
        attributes: { type: 'button', 'data-role': role },
    });
    pill.addEventListener('click', press);
    return pill;
}
