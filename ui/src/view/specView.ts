/**
 * @file The spec view: the form, and beside it what building it would do.
 *
 * The form is the offer and the panel beside it is the consequence, worked
 * out as the person types. The question before a build onto GitHub stands on
 * that panel, over the consequences it asks about.
 *
 * Key components:
 * - SpecHandlers: what the view reports.
 * - form_create: the form for the present target.
 * - offer_create: what a build would do, or why it cannot be said yet.
 *
 * Typical usage:
 * ```ts
 * section.replaceChildren(form_create(state, handlers), offer_create(state, handlers));
 * ```
 *
 * Dependencies: the DOM; `dom.ts`, `screen.ts`, `models.ts`, `packageName.ts`.
 *
 * @module
 */

import {
    count_format,
    FIELD_COPY,
    FORM_LEAD,
    OWNER_HINT,
    PANEL_COPY,
    REQUIRED_FIELDS,
    REQUIRED_WORD,
    TARGET_COPY,
    TARGET_LABEL,
    topic_describe,
    VISIBILITY_COPY,
    VISIBILITY_LABEL,
    type TextField,
    type Topic,
    type TopicCopy,
} from "../copy.ts";
import {
    type Owner,
    type Plan,
    type PlanAction,
    type Spec,
    type Target,
    VISIBILITIES,
} from "../models.ts";
import { packageName_derive } from "../packageName.ts";
import {
    draft_checkIsWhole,
    field_measure,
    fields_listLacking,
    type Measure,
    type ScreenState,
} from "../screen.ts";
import { node_create, pill_create, readout_create } from "./dom.ts";

/**
 * What the spec view reports.
 *
 * @example
 * ```ts
 * const handlers: SpecHandlers = { field_change, target_choose, visibility_choose, answer_give, topic_open, simulation_start };
 * ```
 */
export interface SpecHandlers {
    /** A text field now holds this value. */
    field_change(field: TextField, value: string): void;
    /** The person chose where the app goes. */
    target_choose(target: Target): void;
    /** The person chose who may see the repository. */
    visibility_choose(visibility: Spec["visibility"]): void;
    /** The person answered the question before a build. */
    answer_give(yes: boolean): void;
    /** The person asked for the fuller explanation of something, or, with null, to close it. */
    topic_open(topic: Topic | null): void;
    /** The person asked to carry on with no builder behind the screen. */
    simulation_start(): void;
}

/** The typed fields, in form order. Their words are in `copy.ts`. */
const FIELDS: readonly TextField[] = [
    "name",
    "title",
    "package",
    "description",
    "owner",
    "email",
];

/** How many characters of a commit's hash are shown. */
const SHA_SHOWN: number = 7;

/**
 * Say what an empty optional field will fall back to.
 *
 * @param field - The field.
 * @param draft - What has been asked for so far.
 * @returns The fallback, shown as the field's placeholder; empty if it has none.
 */
function placeholder_derive(field: TextField, draft: Spec): string {
    if (field === "title") {
        return draft.name.trim();
    }
    return field === "package" ? packageName_derive(draft.name) : "";
}

/**
 * Make the control for the owner.
 *
 * Onto GitHub the owner is one of the accounts the identity can create under,
 * so the control offers exactly those. On this machine it is only a word that
 * goes into the app's metadata, so it is typed.
 *
 * @param state - The screen's state.
 * @param report - Called with the owner when it changes.
 * @returns A select or a text input, holding the draft's owner.
 */
function ownerControl_create(
    state: ScreenState,
    report: (value: string) => void,
): HTMLElement {
    const owners: readonly string[] = (
        state.station?.identity?.owners ?? []
    ).map((owner: Owner): string => owner.login);
    if (state.draft.target !== "github" || owners.length === 0) {
        return textControl_create("owner", state.draft.owner, "", report);
    }
    const select: HTMLSelectElement = node_create("select", {
        className: "field-control",
        attributes: { id: "field-owner", name: "owner" },
        children: owners.map((login: string): HTMLOptionElement =>
            node_create("option", {
                text: login,
                attributes: { value: login },
            }),
        ),
    });
    select.value = owners.includes(state.draft.owner)
        ? state.draft.owner
        : (owners[0] ?? "");
    select.addEventListener("change", (): void => {
        report(select.value);
    });
    return select;
}

/**
 * Make a text input for one field.
 *
 * @param field - The field.
 * @param value - What it holds now.
 * @param placeholder - What it falls back to when empty.
 * @param report - Called with the value on every keystroke.
 * @returns The input.
 */
function textControl_create(
    field: TextField,
    value: string,
    placeholder: string,
    report: (value: string) => void,
): HTMLInputElement {
    const input: HTMLInputElement = node_create("input", {
        className: "field-control",
        attributes: {
            id: `field-${field}`,
            name: field,
            type: field === "email" ? "email" : "text",
            autocomplete: "off",
            spellcheck: "false",
            placeholder,
        },
    });
    input.value = value;
    input.addEventListener("input", (): void => {
        report(input.value);
    });
    return input;
}

/**
 * Make a control with what explains it: the corner on it, and the hint under it.
 *
 * The hint is always shown and is one line. The fuller explanation is long,
 * so it is not laid under every field; it is folded behind a corner that sits
 * on the control itself, at its lower left, which a skin draws. A press opens
 * the explanation directly under the control, and the same press folds it
 * away. An explanation stands on what it explains: opened anywhere else, it
 * can land off the screen, and the reader has pressed a control and seen
 * nothing happen.
 *
 * With no control, the hint is itself the thing explained, and carries the corner.
 *
 * @param topic - What is explained.
 * @param hint - The hint, from `copy.ts`.
 * @param control - The control, or null when the hint stands alone.
 * @param under - What stands directly under the control, such as a count.
 * @param state - The screen's state, which knows what is being explained.
 * @param handlers - Where a press of the corner is reported.
 * @returns The control, its corner, the explanation when open, and the hint.
 */
function guide_create(
    topic: Topic,
    hint: string,
    control: HTMLElement | null,
    under: readonly HTMLElement[],
    state: ScreenState,
    handlers: SpecHandlers,
): HTMLElement {
    const out: boolean = state.explaining === topic;
    const ear: HTMLButtonElement = node_create("button", {
        className: "about-ear",
        attributes: {
            type: "button",
            "aria-expanded": String(out),
            "aria-label": `about ${topic}`,
            title: `about ${topic}`,
        },
    });
    ear.addEventListener("click", (): void => {
        handlers.topic_open(topic);
    });
    const help: HTMLElement = node_create("p", {
        className: "field-help",
        text: hint,
    });
    const about: HTMLElement[] = out ? about_create(state) : [];
    return node_create("div", {
        className: "field-guide",
        children:
            control === null
                ? [
                      node_create("div", {
                          className: "field-on",
                          children: [help, ear],
                      }),
                      ...about,
                  ]
                : [
                      node_create("div", {
                          className: "field-on",
                          children: [control, ear],
                      }),
                      ...under,
                      ...about,
                      help,
                  ],
    });
}

/**
 * Make one row of the form: label, control, and the hint under it.
 *
 * A box that must be filled says so under its label, in a word and not in a
 * mark the reader has to decode. The row carries `data-need`: `lacking`
 * while a required box is empty, `met` once it is filled, so a skin can make
 * the empty ones stand out and let the filled ones rest.
 *
 * @param field - The field.
 * @param guide - The control with what explains it, from `guide_create`.
 * @param control - The control.
 * @param lacking - The required boxes still empty.
 * @returns The row.
 */
function row_create(
    field: TextField,
    guide: HTMLElement,
    control: HTMLElement,
    lacking: readonly TextField[],
): HTMLElement {
    const required: boolean = REQUIRED_FIELDS.includes(field);
    if (required) {
        control.setAttribute("aria-required", "true");
    }
    return node_create("div", {
        className: "field",
        attributes: required
            ? { "data-need": lacking.includes(field) ? "lacking" : "met" }
            : {},
        children: [
            node_create("label", {
                className: "field-label chrome",
                attributes: { for: `field-${field}` },
                children: [
                    node_create("span", { text: FIELD_COPY[field].label }),
                    ...(required
                        ? [
                              node_create("span", {
                                  className: "field-required",
                                  text: REQUIRED_WORD,
                              }),
                          ]
                        : []),
                ],
            }),
            node_create("div", {
                className: "field-main",
                children: [guide],
            }),
        ],
    });
}

/**
 * Make the count that stands under a box with a limit.
 *
 * It says how many characters are used of how many allowed, and carries
 * `data-over` once the box holds too many, so a skin can make that plain.
 *
 * @param measure - How full the box is.
 * @returns The count.
 */
function count_create(measure: Measure): HTMLElement {
    return node_create("div", {
        className: "field-count",
        text: count_format(measure.length, measure.limit),
        attributes: {
            id: `count-${measure.field}`,
            "data-over": String(measure.length > measure.limit),
            "aria-live": "polite",
        },
    });
}

/**
 * Make a row of choices where exactly one is chosen.
 *
 * @param label - The frame's word for the choice.
 * @param options - The choices, as value and words.
 * @param chosen - The value chosen now.
 * @param guideWrap - Given the choices, returns them with what explains the one chosen.
 * @param choose - Called with a value when it is pressed.
 * @returns The row.
 */
function choice_create(
    label: string,
    options: readonly (readonly [string, string])[],
    chosen: string,
    guideWrap: (control: HTMLElement) => HTMLElement,
    choose: (value: string) => void,
): HTMLElement {
    const pills: HTMLElement[] = options.map(
        ([value, words]: readonly [string, string]): HTMLElement => {
            const pill: HTMLButtonElement = pill_create(
                words,
                "choice",
                (): void => {
                    choose(value);
                },
            );
            pill.setAttribute("aria-pressed", String(value === chosen));
            return pill;
        },
    );
    return node_create("div", {
        className: "field",
        children: [
            node_create("span", {
                className: "field-label chrome",
                text: label,
            }),
            node_create("div", {
                className: "field-main",
                children: [
                    guideWrap(
                        node_create("div", {
                            className: "field-choice",
                            children: pills,
                        }),
                    ),
                ],
            }),
        ],
    });
}

/**
 * Make the row that says where the app goes.
 *
 * Only targets this machine can build are offered. With one target there is
 * no choice to make, so it is a readout and the reasons stand under it.
 *
 * @param state - The screen's state.
 * @param handlers - Where a choice is reported.
 * @returns The row.
 */
function targetRow_create(
    state: ScreenState,
    handlers: SpecHandlers,
): HTMLElement {
    const targets: readonly Target[] = state.station?.targets ?? [];
    if (targets.length > 1) {
        return choice_create(
            TARGET_LABEL,
            targets.map((target: Target): readonly [string, string] => [
                target,
                TARGET_COPY[target].label,
            ]),
            state.draft.target,
            (control: HTMLElement): HTMLElement =>
                guide_create(
                    "where",
                    TARGET_COPY[state.draft.target].hint,
                    control,
                    [],
                    state,
                    handlers,
                ),
            (value: string): void => {
                handlers.target_choose(value === "github" ? "github" : "local");
            },
        );
    }
    const only: Target | undefined = targets[0];
    return node_create("div", {
        className: "field",
        children: [
            node_create("span", {
                className: "field-label chrome",
                text: TARGET_LABEL,
            }),
            node_create("div", {
                className: "field-main",
                children: [
                    only === undefined
                        ? readout_create("", "nowhere yet", "plain")
                        : guide_create(
                              "where",
                              TARGET_COPY[only].hint,
                              readout_create(
                                  "",
                                  `${TARGET_COPY[only].label} only`,
                                  "plain",
                              ),
                              [],
                              state,
                              handlers,
                          ),
                    ...(state.station?.notes ?? []).map(
                        (note: string): HTMLElement =>
                            node_create("p", {
                                className: "field-help",
                                text: note,
                            }),
                    ),
                ],
            }),
        ],
    });
}

/**
 * Make the form for the present target.
 *
 * @param state - The screen's state.
 * @param handlers - Where every change is reported.
 * @returns The form. Its controls hold the draft's values.
 *
 * @example
 * ```ts
 * section.append(form_create(state, handlers));
 * ```
 */
export function form_create(
    state: ScreenState,
    handlers: SpecHandlers,
): HTMLElement {
    const lacking: TextField[] = fields_listLacking(state.draft);
    const rows: HTMLElement[] = FIELDS.map((field: TextField): HTMLElement => {
        const value_report = (value: string): void => {
            handlers.field_change(field, value);
        };
        if (field === "owner") {
            const ownerControl: HTMLElement = ownerControl_create(
                state,
                value_report,
            );
            const ownerGuide: HTMLElement = guide_create(
                field,
                OWNER_HINT[state.draft.target],
                ownerControl,
                [],
                state,
                handlers,
            );
            return row_create(field, ownerGuide, ownerControl, lacking);
        }
        const held: string = state.draft[field] ?? "";
        const control: HTMLElement = textControl_create(
            field,
            held,
            placeholder_derive(field, state.draft),
            value_report,
        );
        const measure: Measure | null = field_measure(field, state.draft);
        const under: HTMLElement[] =
            measure === null ? [] : [count_create(measure)];
        return row_create(
            field,
            guide_create(
                field,
                FIELD_COPY[field].hint,
                control,
                under,
                state,
                handlers,
            ),
            control,
            lacking,
        );
    });
    const choices: HTMLElement[] = [targetRow_create(state, handlers)];
    if (state.draft.target === "github") {
        choices.push(
            choice_create(
                VISIBILITY_LABEL,
                VISIBILITIES.map(
                    (
                        visibility: Spec["visibility"],
                    ): readonly [string, string] => [
                        visibility,
                        VISIBILITY_COPY[visibility].label,
                    ],
                ),
                state.draft.visibility,
                (control: HTMLElement): HTMLElement =>
                    guide_create(
                        "seen by",
                        VISIBILITY_COPY[state.draft.visibility].hint,
                        control,
                        [],
                        state,
                        handlers,
                    ),
                (value: string): void => {
                    handlers.visibility_choose(
                        value === "private" ? "private" : "public",
                    );
                },
            ),
        );
    }
    return node_create("form", {
        className: "panel spec-form",
        attributes: { autocomplete: "off" },
        children: [
            node_create("h2", {
                className: "panel-title chrome",
                text: "what to build",
            }),
            node_create("div", {
                className: "panel-lead",
                children: [
                    guide_create("form", FORM_LEAD, null, [], state, handlers),
                ],
            }),
            ...choices,
            ...rows,
        ],
    });
}

/**
 * Refresh what follows the typing, without rebuilding the form: the
 * placeholders that follow the name, and the count under each box with a limit.
 *
 * @param form - The form made by `form_create`.
 * @param draft - What has been asked for so far.
 *
 * @example
 * ```ts
 * placeholders_refresh(form, state.draft);
 * ```
 */
export function placeholders_refresh(form: HTMLElement, draft: Spec): void {
    for (const field of ["title", "package"] as const) {
        form.querySelector<HTMLInputElement>(`#field-${field}`)?.setAttribute(
            "placeholder",
            placeholder_derive(field, draft),
        );
    }
    for (const field of ["title", "description"] as const) {
        const measure: Measure | null = field_measure(field, draft);
        const count: HTMLElement | null = form.querySelector<HTMLElement>(
            `#count-${field}`,
        );
        if (measure !== null && count !== null) {
            count.textContent = count_format(measure.length, measure.limit);
            count.dataset["over"] = String(measure.length > measure.limit);
        }
    }
}

/**
 * Make a titled list of sentences.
 *
 * @param title - The frame's words over the list.
 * @param lines - The sentences.
 * @param tone - The role the list's colour plays.
 * @returns The block, or an empty fragment's worth when there are no lines.
 */
function sentences_create(
    title: string,
    lines: readonly string[],
    tone: string,
): HTMLElement[] {
    if (lines.length === 0) {
        return [];
    }
    return [
        node_create("h3", { className: "panel-subtitle chrome", text: title }),
        node_create("ul", {
            className: "sentences",
            attributes: { "data-tone": tone },
            children: lines.map((line: string): HTMLElement =>
                node_create("li", { text: line }),
            ),
        }),
    ];
}

/**
 * Make the pane that holds the fuller explanation of one thing on the form.
 *
 * `guide_create` places it, directly under the control whose corner opened it. It has no
 * control of its own: the corner that opened it folds it away.
 *
 * @param state - The screen's state, which says what is being explained.
 * @returns The pane, or nothing when no explanation is open.
 */
function about_create(state: ScreenState): HTMLElement[] {
    if (state.explaining === null) {
        return [];
    }
    const about: TopicCopy = topic_describe(
        state.explaining,
        state.draft.target,
        state.draft.visibility,
    );
    return [
        node_create("div", {
            className: "about",
            attributes: { role: "note", "aria-label": `about ${about.title}` },
            children: [
                node_create("h3", {
                    className: "about-title chrome",
                    text: `about ${about.title}`,
                }),
                node_create("p", { className: "about-text", text: about.more }),
            ],
        }),
    ];
}

/**
 * Make the question that stands before a build onto GitHub.
 *
 * @param plan - The plan being agreed to.
 * @param handlers - Where the answer is reported.
 * @returns The question, with its consequences and its two answers.
 */
function question_create(plan: Plan, handlers: SpecHandlers): HTMLElement {
    return node_create("div", {
        className: "question",
        attributes: { role: "alertdialog", "aria-label": "build this?" },
        children: [
            node_create("h3", {
                className: "question-title chrome",
                text: "build this?",
            }),
            node_create("ul", {
                className: "sentences",
                children: plan.consequences.map((line: string): HTMLElement =>
                    node_create("li", { text: line }),
                ),
            }),
            node_create("p", {
                className: "question-note",
                text: PANEL_COPY.questionNote,
            }),
            node_create("div", {
                className: "question-answers",
                children: [
                    pill_create("yes, build", "act", (): void => {
                        handlers.answer_give(true);
                    }),
                    pill_create("no", "plain", (): void => {
                        handlers.answer_give(false);
                    }),
                ],
            }),
        ],
    });
}

/**
 * Draw a plan: what the app will be, what building it does, what changes.
 *
 * @param plan - The plan.
 * @param asking - True while the question before a build stands.
 * @param handlers - Where the answer is reported.
 * @returns The plan's blocks, in reading order.
 */
function plan_draw(
    plan: Plan,
    asking: boolean,
    handlers: SpecHandlers,
): HTMLElement[] {
    const named: readonly (readonly [string, string])[] = [
        ["name", plan.name],
        ["package", plan.package],
        ["title", plan.title],
        ["goes to", plan.destination],
        ["template at", plan.templateCommit.slice(0, SHA_SHOWN)],
    ];
    const names: HTMLElement = node_create("div", {
        className: "readouts",
        children: named
            .filter(
                ([, value]: readonly [string, string]): boolean => value !== "",
            )
            .map(([label, value]: readonly [string, string]): HTMLElement =>
                readout_create(label, value, "plain"),
            ),
    });
    const changes: HTMLElement = node_create("ul", {
        className: "changes",
        children: plan.actions.map((action: PlanAction): HTMLElement =>
            node_create("li", {
                children: [
                    node_create("span", {
                        className: "changes-verb chrome",
                        text: action.verb,
                    }),
                    node_create("span", {
                        className: "changes-detail",
                        text: action.detail,
                    }),
                ],
            }),
        ),
    });
    return [
        ...(asking && plan.valid ? [question_create(plan, handlers)] : []),
        ...sentences_create("to fix", plan.problems, "bad"),
        names,
        ...(plan.valid
            ? sentences_create("building it", plan.consequences, "plain")
            : []),
        ...(plan.actions.length === 0
            ? []
            : [
                  node_create("h3", {
                      className: "panel-subtitle chrome",
                      text: "changes to the template's files",
                  }),
                  changes,
              ]),
    ];
}

/**
 * Make the panel that says what a build would do, or why that cannot be said.
 *
 * @param state - The screen's state.
 * @param handlers - Where an answer or a request to simulate is reported.
 * @returns The panel.
 *
 * @example
 * ```ts
 * section.append(offer_create(state, handlers));
 * ```
 */
export function offer_create(
    state: ScreenState,
    handlers: SpecHandlers,
): HTMLElement {
    const children: HTMLElement[] = [
        node_create("h2", {
            className: "panel-title chrome",
            text: "what this will do",
        }),
    ];
    if (state.stationError !== null) {
        children.push(
            ...sentences_create("no builder", [state.stationError], "bad"),
            node_create("p", {
                className: "note",
                text: PANEL_COPY.offerNoBuilder,
            }),
            pill_create("simulate", "plain", (): void => {
                handlers.simulation_start();
            }),
        );
    } else if (!draft_checkIsWhole(state.draft)) {
        children.push(
            node_create("p", {
                className: "note",
                text: PANEL_COPY.offerEmpty,
            }),
        );
    } else if (state.planError !== null) {
        children.push(
            ...sentences_create("no answer", [state.planError], "bad"),
        );
    } else if (state.plan === null) {
        children.push(
            node_create("p", {
                className: "note",
                attributes: { "data-busy": "true" },
                text: PANEL_COPY.offerChecking,
            }),
            node_create("div", {
                className: "running-bar",
                attributes: { role: "progressbar", "aria-label": "checking" },
            }),
        );
    } else {
        children.push(...plan_draw(state.plan, state.asking, handlers));
    }
    return node_create("div", {
        className: "panel spec-offer",
        attributes: {
            "data-stale": String(state.planPending && state.plan !== null),
        },
        children,
    });
}
