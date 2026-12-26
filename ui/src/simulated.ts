/**
 * @file A builder that answers from memory and touches nothing.
 *
 * The simulated client lets the screen be worked on, shown and judged with no
 * service, no GitHub and no credential. It keeps the service's rules closely
 * enough that every state of the screen can be reached: a plan with problems,
 * a destination that is taken, a build that runs, one that fails part way.
 * A build's progress is a function of the clock, so tests can move time.
 *
 * Key components:
 * - simulatedClient_create: a Client that builds nothing.
 * - SimulatedOptions: its clock, its pace and where a build should fail.
 *
 * Typical usage:
 * ```ts
 * const client: Client = simulatedClient_create({ clock_read: (): number => Date.now(), stepMillis: 1500, failAt: null, headStartMillis: 0 });
 * ```
 *
 * Dependencies: `client.ts`, `models.ts`, `packageName.ts`, `steps.ts`. A repository name
 * containing `taken` is treated as one that already exists.
 *
 * @module
 */

import { type Client, ClientError } from './client.ts';
import type { Build, LogLine, Plan, PlanAction, Result, Spec, Station, Step, StepState } from './models.ts';
import { packageName_checkIsUsable, packageName_derive } from './packageName.ts';
import { STEP_TITLES, type StepTitle } from './steps.ts';

/**
 * How a simulated builder keeps time and where it fails.
 *
 * @example
 * ```ts
 * const options: SimulatedOptions = { clock_read: (): number => Date.now(), stepMillis: 1500, failAt: 'lint', headStartMillis: 0 };
 * ```
 */
export interface SimulatedOptions {
    /** The clock, in milliseconds since the epoch. */
    readonly clock_read: () => number;
    /** How long every step takes, in milliseconds. */
    readonly stepMillis: number;
    /** Key of the step that fails, or null for a build that succeeds. */
    readonly failAt: string | null;
    /** How long ago a new build is said to have started, in milliseconds. */
    readonly headStartMillis: number;
}

/** The directory the simulated service says it works in. */
const WORK_DIR: string = '/home/you/pf_build';

/** The template commit the simulated service says it holds. */
const TEMPLATE_COMMIT: string = '34f84d6';

/** The commit a simulated build says it made. */
const BUILD_COMMIT: string = 'a1b2c3d';

/** An address with one `@` and a dot after it: bootstrap's own test. */
const EMAIL_PATTERN: RegExp = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** A build the simulator remembers: what was asked and when. */
interface Remembered {
    /** The build's identifier. */
    readonly id: string;
    /** What was asked for. */
    readonly spec: Spec;
    /** When it started, in milliseconds since the epoch. */
    readonly startedAt: number;
}

/**
 * Resolve the package a spec names or implies.
 *
 * @param spec - What was asked for.
 * @returns The package given, or the one derived from the name.
 */
function package_resolve(spec: Spec): string {
    const given: string = spec.package?.trim() ?? '';
    return given === '' ? packageName_derive(spec.name) : given;
}

/**
 * Say where a build of this spec would put the app.
 *
 * @param spec - What was asked for.
 * @returns The repository's address, or the directory on this machine.
 */
function destination_describe(spec: Spec): string {
    return spec.target === 'github'
        ? `https://github.com/${spec.owner}/${spec.name.trim()}`
        : `${WORK_DIR}/${spec.name.trim()}`;
}

/**
 * List what is wrong with one line of words bootstrap would be given.
 *
 * @param label - What the words are, as bootstrap names them.
 * @param words - The words themselves.
 * @returns One problem, or none.
 */
function words_check(label: string, words: string): string[] {
    const usable: boolean = words.trim() !== '' && !words.includes('"') && !words.includes('\n');
    return usable ? [] : [`${label} must be one line, not empty, without double quotes`];
}

/**
 * List everything that stops a spec from being built.
 *
 * @param spec - What was asked for.
 * @returns Problems in the service's words; empty when the spec can be built.
 */
function problems_find(spec: Spec): string[] {
    const name: string = spec.name.trim();
    const packageName: string = package_resolve(spec);
    const problems: string[] = [];
    if (!/^[A-Za-z0-9._-]+$/.test(name)) {
        problems.push('name must be letters, digits, dots, dashes or underscores');
    }
    if (!packageName_checkIsUsable(packageName)) {
        problems.push(`package name "${packageName}" is not a lowercase Python name`);
    }
    problems.push(...words_check('title', spec.title?.trim() === '' || spec.title === null ? name : spec.title));
    problems.push(...words_check('description', spec.description));
    if (!/^[A-Za-z0-9-]+$/.test(spec.owner.trim())) {
        problems.push('organization must be a GitHub owner name');
    }
    if (!EMAIL_PATTERN.test(spec.email.trim())) {
        problems.push('email does not look like an address');
    }
    if (name.includes('taken')) {
        problems.push(`${destination_describe(spec)} already exists`);
    }
    return problems;
}

/**
 * List the changes bootstrap would make to the template's files.
 *
 * @param packageName - The package the plugin will have.
 * @returns The actions, in bootstrap's order.
 */
function actions_list(packageName: string): PlanAction[] {
    const moved: string[] = ['__init__.py', '__main__.py', 'counting/words.py', 'models.py', 'resources.py'];
    return [
        { verb: 'remove', detail: 'README.md' },
        { verb: 'remove', detail: 'docs' },
        { verb: 'remove', detail: '.github/workflows/template.yml' },
        { verb: 'remove', detail: 'bootstrap.py' },
        { verb: 'rewrite', detail: '.github/workflows/ci.yml' },
        { verb: 'rewrite', detail: 'Dockerfile' },
        { verb: 'move', detail: 'README.plugin.md -> README.md' },
        ...moved.map((file: string): PlanAction => ({ verb: 'move', detail: `plname/${file} -> ${packageName}/${file}` })),
        { verb: 'move', detail: `plname/plname.py -> ${packageName}/${packageName}.py` },
        { verb: 'rewrite', detail: 'pyproject.toml' },
        { verb: 'rewrite', detail: 'uv.lock' },
        { verb: 'move', detail: `tests/test_plname.py -> tests/test_${packageName}.py` },
    ];
}

/**
 * Say in sentences what a build of this spec does to the world.
 *
 * @param spec - What was asked for.
 * @returns One sentence per thing made or changed.
 */
function consequences_list(spec: Spec): string[] {
    const name: string = spec.name.trim();
    if (spec.target === 'local') {
        return [`Makes the directory ${WORK_DIR}/${name} with one commit in it.`, 'Nothing is sent to GitHub.'];
    }
    return [
        `Creates the ${spec.visibility} repository ${spec.owner}/${name} on GitHub as you.`,
        `Clones it to ${WORK_DIR}/${name}.`,
        'Pushes one commit to its main branch.',
    ];
}

/**
 * Work out a plan as the service would.
 *
 * @param spec - What was asked for.
 * @returns The plan, valid or not.
 */
function plan_build(spec: Spec): Plan {
    const problems: string[] = problems_find(spec);
    const packageName: string = package_resolve(spec);
    const name: string = spec.name.trim();
    return {
        valid: problems.length === 0,
        problems,
        name,
        package: packageName,
        title: spec.title === null || spec.title.trim() === '' ? name : spec.title.trim(),
        destination: destination_describe(spec),
        actions: actions_list(packageName),
        templateCommit: TEMPLATE_COMMIT,
        consequences: consequences_list(spec),
    };
}

/**
 * Write the lines a simulated step logs.
 *
 * @param key - The step.
 * @param spec - What is being built.
 * @param state - How far the step has come.
 * @returns The command first, then its output once the step has ended.
 */
function log_write(key: string, spec: Spec, state: StepState): LogLine[] {
    if (state === 'pending') {
        return [];
    }
    const commands: Readonly<Record<string, string>> = {
        check: 'python3 bootstrap.py --dry-run',
        create: 'POST /repos/FNNDSC/python-chrisapp-template/generate',
        clone: `git clone ${destination_describe(spec)}`,
        bootstrap: `python3 bootstrap.py --name ${spec.name.trim()} --package ${package_resolve(spec)}`,
        lint: 'uv sync --locked --extra dev',
        commit: 'git commit -m "Bootstrap from python-chrisapp-template"',
        push: 'git push origin main',
    };
    const lines: LogLine[] = [{ kind: 'command', text: commands[key] ?? key }];
    if (state === 'done') {
        lines.push({ kind: 'note', text: 'simulated: nothing was run' });
    }
    if (state === 'failed') {
        lines.push({ kind: 'err', text: 'simulated failure: this step was asked to fail' });
    }
    return lines;
}

/**
 * Say how far one step has come at a moment.
 *
 * @param index - The step's place in the build, from zero.
 * @param elapsed - Milliseconds since the build started.
 * @param failIndex - Place of the step that fails, or -1.
 * @param stepMillis - How long a step takes.
 * @returns The step's state.
 */
function stepState_derive(index: number, elapsed: number, failIndex: number, stepMillis: number): StepState {
    if (failIndex >= 0 && index > failIndex) {
        return 'pending';
    }
    if (elapsed < index * stepMillis) {
        return 'pending';
    }
    if (elapsed < (index + 1) * stepMillis) {
        return 'running';
    }
    return index === failIndex ? 'failed' : 'done';
}

/**
 * Say what a build has left behind so far.
 *
 * @param spec - What is being built.
 * @param steps - The steps as they stand.
 * @returns One sentence per thing that now exists.
 */
function stands_list(spec: Spec, steps: readonly Step[]): string[] {
    const done: string[] = steps.filter((step: Step): boolean => step.state === 'done').map((step: Step): string => step.key);
    const name: string = spec.name.trim();
    const stands: string[] = [];
    if (done.includes('create')) {
        const holds: string = done.includes('push') ? 'holds the new app' : 'holds the unmodified template';
        stands.push(`Repository ${spec.owner}/${name} exists on GitHub and ${holds}.`);
    }
    if (done.includes('clone')) {
        stands.push(`A clone is at ${WORK_DIR}/${name}.`);
    }
    return stands;
}

/**
 * Say what a finished build produced.
 *
 * @param spec - What was built.
 * @returns The result, with the lines to run next.
 */
function result_build(spec: Spec): Result {
    const name: string = spec.name.trim();
    const next: string[] = [`cd ${WORK_DIR}/${name}`, 'uv sync --extra dev', 'uv run pytest'];
    if (spec.target === 'local') {
        next.push(`git remote add origin git@github.com:${spec.owner}/${name}.git`, 'git push -u origin main');
    }
    return {
        repoUrl: spec.target === 'github' ? destination_describe(spec) : null,
        clonePath: `${WORK_DIR}/${name}`,
        package: package_resolve(spec),
        commit: BUILD_COMMIT,
        templateCommit: TEMPLATE_COMMIT,
        next,
    };
}

/**
 * Draw a remembered build as it stands at the options' present moment.
 *
 * @param remembered - What was asked, and when.
 * @param options - The clock, the pace and where to fail.
 * @returns The build, with every step's state worked out from the time passed.
 */
function build_derive(remembered: Remembered, options: SimulatedOptions): Build {
    const titles: readonly StepTitle[] = STEP_TITLES[remembered.spec.target];
    const elapsed: number = options.clock_read() - remembered.startedAt;
    const failIndex: number = titles.findIndex((title: StepTitle): boolean => title.key === options.failAt);
    const steps: Step[] = titles.map((title: StepTitle, index: number): Step => {
        const state: StepState = stepState_derive(index, elapsed, failIndex, options.stepMillis);
        const begun: number = remembered.startedAt + index * options.stepMillis;
        return {
            key: title.key,
            title: title.title,
            state,
            startedAt: state === 'pending' ? null : new Date(begun).toISOString(),
            endedAt: state === 'done' || state === 'failed' ? new Date(begun + options.stepMillis).toISOString() : null,
            message: state === 'failed' ? 'Simulated failure.' : '',
            log: log_write(title.key, remembered.spec, state),
        };
    });
    const failed: boolean = steps.some((step: Step): boolean => step.state === 'failed');
    const done: boolean = steps.every((step: Step): boolean => step.state === 'done');
    const endedAt: string | null = steps.findLast((step: Step): boolean => step.endedAt !== null)?.endedAt ?? null;
    return {
        id: remembered.id,
        spec: remembered.spec,
        state: failed ? 'failed' : done ? 'done' : 'running',
        steps,
        startedAt: new Date(remembered.startedAt).toISOString(),
        endedAt: failed || done ? endedAt : null,
        message: failed ? `Stopped at ${options.failAt ?? ''}.` : done ? 'Built.' : '',
        stands: stands_list(remembered.spec, steps),
        result: done ? result_build(remembered.spec) : null,
    };
}

/** What the simulated machine can do: everything, as a person called `you`. */
const STATION: Station = {
    version: 'simulated',
    template: 'FNNDSC/python-chrisapp-template',
    workDir: WORK_DIR,
    tools: [
        { name: 'git', found: true, version: '2.47' },
        { name: 'python3', found: true, version: '3.13' },
        { name: 'uv', found: true, version: '0.5' },
    ],
    credential: 'gh',
    identity: {
        login: 'you',
        name: 'You',
        owners: [
            { login: 'you', kind: 'user' },
            { login: 'FNNDSC', kind: 'organization' },
        ],
    },
    targets: ['github', 'local'],
    notes: [],
};

/**
 * Make a Client that builds nothing and answers as the service would.
 *
 * @param options - The clock, how long a step takes, and the step to fail at.
 * @returns A Client over an in-memory list of builds.
 *
 * @example
 * ```ts
 * const client: Client = simulatedClient_create({ clock_read: (): number => Date.now(), stepMillis: 1500, failAt: null, headStartMillis: 0 });
 * const build: Build = await client.build_start(spec);
 * ```
 */
export function simulatedClient_create(options: SimulatedOptions): Client {
    const remembered: Remembered[] = [];
    return {
        station_get: (): Promise<Station> => Promise.resolve(STATION),
        plan_request: (spec: Spec): Promise<Plan> => Promise.resolve(plan_build(spec)),
        build_start: (spec: Spec): Promise<Build> => {
            const plan: Plan = plan_build(spec);
            if (!plan.valid) {
                return Promise.reject(new ClientError(plan.problems.join('; ')));
            }
            const entry: Remembered = { id: `sim-${String(remembered.length + 1)}`, spec, startedAt: options.clock_read() - options.headStartMillis };
            remembered.unshift(entry);
            return Promise.resolve(build_derive(entry, options));
        },
        build_get: (id: string): Promise<Build> => {
            const entry: Remembered | undefined = remembered.find((candidate: Remembered): boolean => candidate.id === id);
            return entry === undefined
                ? Promise.reject(new ClientError(`No build ${id}.`))
                : Promise.resolve(build_derive(entry, options));
        },
        builds_list: (): Promise<Build[]> =>
            Promise.resolve(remembered.map((entry: Remembered): Build => build_derive(entry, options))),
    };
}
