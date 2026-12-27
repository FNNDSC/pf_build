/**
 * @file The screen itself: state, the client behind it, and the drawing.
 *
 * One loop on one stage. The spec view renders what would be built and offers
 * the change with its consequence in view; BUILD commits it, behind a question
 * when it reaches GitHub; the progress and result views are the receipt, read
 * back from the build. Leaving and coming back finds the build where it is.
 *
 * Key components:
 * - AppOptions: what the screen is started with.
 * - App: the screen.
 *
 * Typical usage:
 * ```ts
 * const app: App = new App({ client, simulatedClient_make, simulated: false, skin, skinToggleable: true, mount: document.body });
 * await app.screen_start(null);
 * ```
 *
 * Dependencies: the DOM, `location`, `localStorage`; every module beside it.
 *
 * @module
 */

import { type Client, ClientError } from './client.ts';
import type { Topic } from './copy.ts';
import type { Build, Spec, Step, Target } from './models.ts';
import {
    build_sign,
    draft_checkIsWhole,
    elapsed_format,
    need_describe,
    type Pulse,
    pulse_read,
    runNote_format,
    type ScreenState,
    type Seat,
    seats_list,
    state_create,
    step_choose,
} from './screen.ts';
import { type Skin, skin_apply, skin_cycle, SKIN_KEY } from './skin/skin.ts';
import { STEP_TITLES, type StepTitle } from './steps.ts';
import { node_create, pill_create, readout_create } from './view/dom.ts';
import { type Frame, frame_create, seats_draw, strip_draw, type StripItem } from './view/frame.ts';
import { progress_create, result_create } from './view/runView.ts';
import { form_create, offer_create, placeholders_refresh, type SpecHandlers } from './view/specView.ts';

/** How long the screen waits after a keystroke before asking about the draft, in milliseconds. */
const PLAN_DELAY_MILLIS: number = 350;

/** How often a running build is read, in milliseconds. */
const POLL_MILLIS: number = 700;

/** What marks a build's identifier in the address, so a reload finds it. */
const BUILD_HASH: string = '#build=';

/**
 * The span, in milliseconds, after which every motion that shows a wait is
 * back where it began: the least span both a breath and a pass of the bar divide.
 */
const ALIVE_CYCLE_MILLIS: number = 12_600;

/** A spec that fills the form for a scene, so a look can be judged with content in it. */
const SCENE_SPEC: Spec = {
    name: 'pl-brain-volume',
    package: null,
    title: 'Brain volume',
    description: 'Measure brain volume from a segmentation',
    owner: 'FNNDSC',
    email: 'dev@example.org',
    target: 'github',
    visibility: 'public',
};

/**
 * What the screen is started with.
 *
 * @example
 * ```ts
 * const options: AppOptions = { client, simulatedClient_make, simulated: false, skin: 'pharos', skinToggleable: true, mount: document.body };
 * ```
 */
export interface AppOptions {
    /** The builder behind the screen. */
    readonly client: Client;
    /** Makes a builder that builds nothing, for when the real one is absent. */
    readonly simulatedClient_make: () => Client;
    /** True when `client` is already a simulated one. */
    readonly simulated: boolean;
    /** The skin worn at start. */
    readonly skin: Skin;
    /** True where the skin may be changed from the screen. */
    readonly skinToggleable: boolean;
    /** Where the frame is put. */
    readonly mount: HTMLElement;
}

/**
 * The screen.
 *
 * @example
 * ```ts
 * const app: App = new App(options);
 * await app.screen_start(null);
 * ```
 */
export class App {
    /** Everything the views draw from. */
    private readonly state: ScreenState;
    /** The frame the views stand in. */
    private readonly frame: Frame;
    /** What the screen was started with. */
    private readonly options: AppOptions;
    /** The builder behind the screen; replaced when the person asks to simulate. */
    private client: Client;
    /** The skin worn now. */
    private skin: Skin;
    /** The form, kept so typing never loses its place. */
    private form: HTMLElement;
    /** Where the offer beside the form is drawn. */
    private readonly offerHolder: HTMLElement;
    /** The section each seat shows. */
    private readonly sections: Readonly<Record<Seat, HTMLElement>>;
    /** Where the spec view reports. */
    private readonly handlers: SpecHandlers;
    /** The timer that delays a question about the draft. */
    private planTimer: number | null = null;
    /** Counts questions about the draft, so a late answer is dropped. */
    private planSerial: number = 0;
    /** The timer that reads a running build. */
    private pollTimer: number | null = null;
    /** When the build on stage last said anything new, in milliseconds since the epoch. */
    private heardAt: number = 0;
    /** The news of the build on stage as last read, to tell a new reading from a repeat. */
    private heardSign: string = '';
    /** Keys of the steps first seen ended in the reading being drawn. */
    private landed: ReadonlySet<string> = new Set<string>();

    /**
     * Build the frame and put it on the page, with nothing read yet.
     *
     * @param options - The builder, the skin and where to mount.
     */
    constructor(options: AppOptions) {
        this.options = options;
        this.client = options.client;
        this.skin = options.skin;
        this.state = state_create('github');
        this.state.simulated = options.simulated;
        this.frame = frame_create();
        this.handlers = this.handlers_make();
        this.form = node_create('div');
        this.offerHolder = node_create('div', { className: 'spec-offer-holder' });
        this.sections = {
            spec: node_create('section', { className: 'view view-spec', attributes: { 'data-seat': 'spec' } }),
            progress: node_create('section', { className: 'view', attributes: { 'data-seat': 'progress' } }),
            result: node_create('section', { className: 'view', attributes: { 'data-seat': 'result' } }),
        };
        this.frame.body.append(this.sections.spec, this.sections.progress, this.sections.result);
        options.mount.append(this.frame.root);
        skin_apply(document.documentElement, this.skin);
    }

    /**
     * Read the machine, find any build already running, and draw.
     *
     * @param scene - A state to stage at once (`spec`, `more`, `ask`, `running`, `done`,
     *   `failed`) so a look can be judged, or null to start empty.
     * @returns When the first drawing is done.
     *
     * @example
     * ```ts
     * await app.screen_start('running');
     * ```
     */
    async screen_start(scene: string | null): Promise<void> {
        this.form_rebuild();
        this.screen_draw();
        await this.station_read();
        if (scene !== null && this.state.station !== null) {
            await this.scene_stage(scene);
        }
    }

    /**
     * Read what this machine can do and adopt its defaults into the draft.
     *
     * @returns When the station, and any build to come back to, has been read.
     */
    private async station_read(): Promise<void> {
        try {
            this.state.station = await this.client.station_get();
            this.state.stationError = null;
            const targets: readonly Target[] = this.state.station.targets;
            if (!targets.includes(this.state.draft.target)) {
                this.state.draft.target = targets[0] ?? 'local';
            }
            this.state.draft.owner = this.state.station.identity?.login ?? '';
            await this.build_adopt();
        } catch (error: unknown) {
            this.state.stationError = error instanceof ClientError ? error.message : 'This machine could not be read.';
        }
        this.form_rebuild();
        this.screen_draw();
    }

    /**
     * Come back to a build: the one the address names, else one still running.
     *
     * @returns When the builds have been read.
     */
    private async build_adopt(): Promise<void> {
        const builds: Build[] = await this.client.builds_list();
        const named: string = location.hash.startsWith(BUILD_HASH) ? location.hash.slice(BUILD_HASH.length) : '';
        const found: Build | undefined =
            builds.find((build: Build): boolean => build.id === named) ??
            builds.find((build: Build): boolean => build.state === 'running');
        if (found !== undefined) {
            this.build_show(found);
        }
    }

    /**
     * Fill the form and bring the screen to a named state, for judging a look.
     *
     * @param scene - `spec`, `ask`, `running`, `done` or `failed`.
     * @returns When the scene stands.
     */
    private async scene_stage(scene: string): Promise<void> {
        const offered: readonly Target[] = this.state.station?.targets ?? [];
        this.state.draft = { ...SCENE_SPEC, target: offered.includes('github') ? 'github' : 'local' };
        this.form_rebuild();
        await this.plan_ask();
        if (scene === 'ask') {
            this.state.asking = true;
        }
        if (scene === 'more') {
            this.state.explaining = 'name';
            this.form_rebuild();
        }
        if (scene === 'running' || scene === 'done' || scene === 'failed') {
            await this.build_begin();
        }
        this.screen_draw();
    }

    /**
     * Rebuild the form from the draft.
     *
     * Done only when the controls themselves change (the machine was read, the
     * target moved), never on a keystroke.
     */
    private form_rebuild(): void {
        this.form = form_create(this.state, this.handlers);
        this.sections.spec.replaceChildren(this.form, this.offerHolder);
        this.offer_draw();
    }

    /**
     * Draw the offer beside the form.
     */
    private offer_draw(): void {
        this.offerHolder.replaceChildren(offer_create(this.state, this.handlers));
    }

    /**
     * Make the handlers the spec view reports to.
     *
     * @returns The handlers, bound to this screen.
     */
    private handlers_make(): SpecHandlers {
        return {
            field_change: (field: keyof Spec, value: string): void => {
                this.draft_change(field, value);
            },
            target_choose: (target: Target): void => {
                this.state.draft.target = target;
                this.form_rebuild();
                this.plan_schedule();
            },
            visibility_choose: (visibility: Spec['visibility']): void => {
                this.state.draft.visibility = visibility;
                this.form_rebuild();
                this.plan_schedule();
            },
            answer_give: (yes: boolean): void => {
                this.answer_take(yes);
            },
            topic_open: (topic: Topic | null): void => {
                this.state.explaining = this.state.explaining === topic ? null : topic;
                this.form_rebuild();
            },
            simulation_start: (): void => {
                void this.simulation_begin();
            },
        };
    }

    /**
     * Take a keystroke into the draft and ask about it shortly.
     *
     * @param field - The field that changed.
     * @param value - What it holds now.
     */
    private draft_change(field: keyof Spec, value: string): void {
        const optional: boolean = field === 'title' || field === 'package';
        this.state.draft = { ...this.state.draft, [field]: optional && value.trim() === '' ? null : value };
        placeholders_refresh(this.form, this.state.draft);
        this.plan_schedule();
    }

    /**
     * Ask about the draft once typing has paused.
     */
    private plan_schedule(): void {
        this.state.asking = false;
        this.state.planPending = draft_checkIsWhole(this.state.draft);
        if (!this.state.planPending) {
            this.state.plan = null;
        }
        if (this.planTimer !== null) {
            window.clearTimeout(this.planTimer);
        }
        this.planTimer = window.setTimeout((): void => {
            void this.plan_ask();
        }, PLAN_DELAY_MILLIS);
        this.screen_draw();
    }

    /**
     * Ask the builder what a build of the draft would do.
     *
     * @returns When the answer, or the failure, has been drawn.
     */
    private async plan_ask(): Promise<void> {
        if (!draft_checkIsWhole(this.state.draft) || this.state.station === null) {
            return;
        }
        this.planSerial += 1;
        const serial: number = this.planSerial;
        this.state.planPending = true;
        try {
            const plan = await this.client.plan_request(this.state.draft);
            if (serial !== this.planSerial) {
                return;
            }
            this.state.plan = plan;
            this.state.planError = null;
        } catch (error: unknown) {
            if (serial !== this.planSerial) {
                return;
            }
            this.state.plan = null;
            this.state.planError = error instanceof ClientError ? error.message : 'The builder did not answer.';
        }
        this.state.planPending = false;
        this.screen_draw();
    }

    /**
     * Take the press on BUILD.
     *
     * A build onto GitHub makes something that stays, so it is asked about
     * first, with its consequences. A build on this machine only writes a
     * directory, and goes at one press.
     */
    private build_press(): void {
        if (this.state.draft.target === 'github') {
            this.state.asking = true;
            this.screen_draw();
            return;
        }
        void this.build_begin();
    }

    /**
     * Take the answer to the question before a build.
     *
     * @param yes - True to build.
     */
    private answer_take(yes: boolean): void {
        this.state.asking = false;
        if (yes) {
            void this.build_begin();
            return;
        }
        this.screen_draw();
    }

    /**
     * Start a build of the draft and follow it.
     *
     * @returns When the build has been started, or refused.
     */
    private async build_begin(): Promise<void> {
        this.state.asking = false;
        this.state.buildError = null;
        try {
            this.build_show(await this.client.build_start(this.state.draft));
        } catch (error: unknown) {
            this.state.buildError = error instanceof ClientError ? error.message : 'The build could not be started.';
        }
        this.screen_draw();
    }

    /**
     * Put a build on stage and, while it runs, keep reading it.
     *
     * @param build - The build.
     */
    private build_show(build: Build): void {
        this.state.build = build;
        this.state.stepKey = null;
        this.heardAt = Date.now();
        this.heardSign = build_sign(build);
        this.state.seat = build.state === 'running' ? 'progress' : 'result';
        history.replaceState(null, '', `${location.pathname}${location.search}${BUILD_HASH}${build.id}`);
        if (build.state === 'running' && this.pollTimer === null) {
            this.pollTimer = window.setInterval((): void => {
                void this.build_poll();
            }, POLL_MILLIS);
        }
    }

    /**
     * Read the build on stage once, and stop reading when it has ended.
     *
     * @returns When the build has been read and drawn.
     */
    private async build_poll(): Promise<void> {
        if (this.state.build === null) {
            return;
        }
        try {
            const build: Build = await this.client.build_get(this.state.build.id);
            const ended: boolean = build.state !== 'running';
            this.news_take(this.state.build, build);
            this.state.build = build;
            this.state.buildError = null;
            if (ended && this.pollTimer !== null) {
                window.clearInterval(this.pollTimer);
                this.pollTimer = null;
                this.state.seat = this.state.seat === 'progress' ? 'result' : this.state.seat;
            }
        } catch (error: unknown) {
            this.state.buildError = error instanceof ClientError ? error.message : 'The build could not be read.';
        }
        this.screen_draw();
        this.landed = new Set<string>();
    }

    /**
     * Note what a new reading of the build says that the last one did not.
     *
     * A reading that differs is news, and the time of it is kept, so that a
     * build gone quiet can be told from one still talking. The steps that
     * ended between the two readings are kept for the one drawing that follows.
     *
     * @param before - The build as it was last read.
     * @param after - The build as just read.
     */
    private news_take(before: Build, after: Build): void {
        const sign: string = build_sign(after);
        if (sign !== this.heardSign) {
            this.heardSign = sign;
            this.heardAt = Date.now();
        }
        const wasRunning: Set<string> = new Set<string>(
            before.steps.filter((step: Step): boolean => step.state !== 'done' && step.state !== 'failed').map((step: Step): string => step.key),
        );
        this.landed = new Set<string>(
            after.steps
                .filter((step: Step): boolean => (step.state === 'done' || step.state === 'failed') && wasRunning.has(step.key))
                .map((step: Step): string => step.key),
        );
    }

    /**
     * Clear the stage for another app, keeping who and where.
     */
    private draft_renew(): void {
        this.state.build = null;
        this.state.plan = null;
        this.state.seat = 'spec';
        this.state.draft = { ...this.state.draft, name: '', title: null, package: null, description: '' };
        history.replaceState(null, '', `${location.pathname}${location.search}`);
        this.form_rebuild();
        this.screen_draw();
    }

    /**
     * Carry on with a builder that builds nothing.
     *
     * @returns When the simulated machine has been read.
     */
    private async simulation_begin(): Promise<void> {
        this.client = this.options.simulatedClient_make();
        this.state.simulated = true;
        await this.station_read();
    }

    /**
     * Turn to the next skin and remember it.
     */
    private skin_turn(): void {
        this.skin = skin_cycle(this.skin);
        localStorage.setItem(SKIN_KEY, this.skin);
        skin_apply(document.documentElement, this.skin);
        this.screen_draw();
    }

    /**
     * Draw the head: who the builder acts as, from what, into where.
     */
    private head_draw(): void {
        const station = this.state.station;
        const readouts: HTMLElement[] = [];
        if (station !== null) {
            readouts.push(
                station.identity === null
                    ? readout_create('github', 'no credential', 'plain')
                    : readout_create('as', station.identity.login, 'good'),
                readout_create('from', station.template, 'plain'),
                readout_create('into', station.workDir, 'plain'),
            );
        }
        if (this.state.simulated) {
            readouts.push(readout_create('mode', 'simulated: nothing is built', 'busy'));
        }
        this.frame.readouts.replaceChildren(...readouts);
        this.frame.foot.textContent = station === null ? '' : station.version;
        const tools: HTMLElement[] = [];
        if (this.options.skinToggleable) {
            const next: Skin = skin_cycle(this.skin);
            const pill: HTMLButtonElement = pill_create(next, 'plain', (): void => {
                this.skin_turn();
            });
            pill.setAttribute('aria-label', `wear the ${next} skin`);
            tools.push(readout_create('skin', this.skin, 'plain'), pill);
        }
        this.frame.tools.replaceChildren(...tools);
    }

    /**
     * List the steps the strip shows: the build's own, or those planned.
     *
     * @returns The steps, in order.
     */
    private strip_list(): StripItem[] {
        if (this.state.build !== null && this.state.seat !== 'spec') {
            const now: number = Date.now();
            const pulse: Pulse = pulse_read(this.heardAt, now);
            return this.state.build.steps.map((step: Step): StripItem => {
                const running: boolean = step.state === 'running';
                return {
                    key: step.key,
                    title: step.title,
                    state: step.state,
                    pulse: running ? pulse : null,
                    note: running ? runNote_format(step, pulse, this.heardAt, now) : null,
                    clock: running ? elapsed_format(step.startedAt, null, now) : null,
                    landed: this.landed.has(step.key),
                };
            });
        }
        return STEP_TITLES[this.state.draft.target].map(
            (title: StepTitle): StripItem => ({ key: title.key, title: title.title, state: 'planned', pulse: null, note: null, clock: null, landed: false }),
        );
    }

    /**
     * Draw the one row of actions for the view on stage.
     *
     * A button stands only while it can be pressed; until then the row says
     * what is still needed.
     */
    private actions_draw(): void {
        const row: HTMLElement[] = [];
        const build: Build | null = this.state.build;
        if (this.state.buildError !== null) {
            row.push(node_create('span', { className: 'note', attributes: { 'data-tone': 'bad' }, text: this.state.buildError }));
        }
        if (this.state.seat === 'spec') {
            const need: string | null = need_describe(this.state);
            if (this.state.asking) {
                row.push(node_create('span', { className: 'note', text: 'the question below wants an answer' }));
            } else if (need === null) {
                row.push(
                    pill_create('build', 'act', (): void => {
                        this.build_press();
                    }),
                );
            } else {
                row.push(node_create('span', { className: 'note', attributes: { role: 'status' }, text: need }));
            }
        } else if (build !== null && build.state === 'running') {
            const running: Step | undefined = build.steps.find((step: Step): boolean => step.state === 'running');
            const now: number = Date.now();
            const clock: string = elapsed_format(build.startedAt, null, now);
            const tone: string = pulse_read(this.heardAt, now) === 'stale' ? 'stale' : 'busy';
            row.push(readout_create('running', `${running?.title ?? 'between steps'} · ${clock}`, tone));
        } else if (build !== null) {
            row.push(
                pill_create('new', 'plain', (): void => {
                    this.draft_renew();
                }),
            );
        }
        this.frame.actions.replaceChildren(...row);
    }

    /**
    /**
     * Tell the skin how far the build has come, as two numbers it may draw,
     * and where in its cycle a motion that shows a wait now stands.
     *
     * The strip and the panel are drawn afresh on every reading of a build,
     * and a motion that began again each time would never finish a breath.
     * The phase lets each new drawing take the motion up where the last left it.
     *
     * A skin that rules a scale needs to know its divisions and how many are
     * passed. They are set as custom properties so that drawing them stays
     * the stylesheet's business.
     *
     * @param build - The build on stage, if any.
     */
    private progress_mark(build: Build | null): void {
        const steps: readonly Step[] = build?.steps ?? [];
        const total: number = build === null ? STEP_TITLES[this.state.draft.target].length : steps.length;
        const reached: number = steps.filter((step: Step): boolean => step.state === 'done').length;
        document.documentElement.style.setProperty('--alive-phase', `-${String(Date.now() % ALIVE_CYCLE_MILLIS)}ms`);
        document.documentElement.style.setProperty('--steps', String(total));
        document.documentElement.style.setProperty('--reached', String(reached));
    }

    /**
     * Draw everything but the form's own controls.
     */
    private screen_draw(): void {
        const build: Build | null = this.state.build;
        const seats: Seat[] = seats_list(build);
        if (!seats.includes(this.state.seat)) {
            this.state.seat = 'spec';
        }
        const shown: Step | null = build === null ? null : step_choose(build, this.state.stepKey);
        document.documentElement.dataset['busy'] = String(build?.state === 'running' || this.state.planPending);
        this.progress_mark(build);
        this.head_draw();
        seats_draw(this.frame, seats, this.state.seat, (seat: Seat): void => {
            this.state.seat = seat;
            this.screen_draw();
        });
        strip_draw(
            this.frame,
            this.strip_list(),
            this.state.seat === 'progress' ? (shown?.key ?? null) : null,
            build === null || this.state.seat === 'spec'
                ? null
                : (key: string): void => {
                      this.state.stepKey = key;
                      this.state.seat = 'progress';
                      this.screen_draw();
                  },
        );
        this.actions_draw();
        for (const [seat, section] of Object.entries(this.sections)) {
            section.hidden = seat !== this.state.seat;
        }
        this.offer_draw();
        if (build !== null) {
            this.sections.progress.replaceChildren(progress_create(build, shown, Date.now(), this.heardAt));
            const log: Element | null = this.sections.progress.querySelector('.log');
            log?.scrollTo(0, log.scrollHeight);
            this.sections.result.replaceChildren(...(build.state === 'running' ? [] : [result_create(build)]));
        }
    }
}
