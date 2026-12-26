/**
 * @file The models the screen draws from, as the pf_build service sends them.
 *
 * Every answer from the service is parsed here before anything draws it, so a
 * view never meets a shape it was not promised. The simulated client builds
 * the same models, which is what lets one screen run on either.
 *
 * Key components:
 * - Spec: what the person asked for.
 * - Station: what this machine can do, and as whom.
 * - Plan: what a build would do, before it does it.
 * - Build, Step, LogLine, Result: a run, its steps and what it left.
 * - stationSchema, planSchema, buildSchema, buildsSchema: the parsers.
 *
 * Typical usage:
 * ```ts
 * const plan: Plan = planSchema.parse(await response.json());
 * ```
 *
 * Dependencies: zod. Keys are lowerCamelCase, as the service's JSON is.
 *
 * @module
 */

import { z } from 'zod';

/** Where a build puts the new app: a repository on GitHub, or only this machine. */
export const TARGETS = ['github', 'local'] as const;

/** Who may see a repository made on GitHub. */
export const VISIBILITIES = ['public', 'private'] as const;

/** The parser for a target. */
const targetSchema = z.enum(TARGETS);

/** The parser for what the person asked for. */
export const specSchema = z.object({
    name: z.string(),
    package: z.string().nullable(),
    title: z.string().nullable(),
    description: z.string(),
    owner: z.string(),
    email: z.string(),
    target: targetSchema,
    visibility: z.enum(VISIBILITIES),
});

/** The parser for one tool the service looked for on this machine. */
const toolSchema = z.object({ name: z.string(), found: z.boolean(), version: z.string() });

/** The parser for an account or organization a repository can be made under. */
const ownerSchema = z.object({ login: z.string(), kind: z.enum(['user', 'organization']) });

/** The parser for the GitHub identity the service acts as. */
const identitySchema = z.object({
    login: z.string(),
    name: z.string().nullable(),
    owners: z.array(ownerSchema),
});

/** The parser for what this machine can do. */
export const stationSchema = z.object({
    version: z.string(),
    template: z.string(),
    workDir: z.string(),
    tools: z.array(toolSchema),
    credential: z.enum(['environment', 'gh', 'none']),
    identity: identitySchema.nullable(),
    targets: z.array(targetSchema),
    notes: z.array(z.string()),
});

/** The parser for one change bootstrap would make to the template's files. */
const planActionSchema = z.object({ verb: z.string(), detail: z.string() });

/** The parser for what a build would do. */
export const planSchema = z.object({
    valid: z.boolean(),
    problems: z.array(z.string()),
    name: z.string(),
    package: z.string(),
    title: z.string(),
    destination: z.string(),
    actions: z.array(planActionSchema),
    templateCommit: z.string(),
    consequences: z.array(z.string()),
});

/** The parser for one line a step logged. */
const logLineSchema = z.object({ kind: z.enum(['command', 'out', 'err', 'note']), text: z.string() });

/** The states a step passes through. */
export const STEP_STATES = ['pending', 'running', 'done', 'failed'] as const;

/** The parser for one step of a build. */
const stepSchema = z.object({
    key: z.string(),
    title: z.string(),
    state: z.enum(STEP_STATES),
    startedAt: z.string().nullable(),
    endedAt: z.string().nullable(),
    message: z.string(),
    log: z.array(logLineSchema),
});

/** The parser for what a finished build left. */
const resultSchema = z.object({
    repoUrl: z.string().nullable(),
    clonePath: z.string(),
    package: z.string(),
    commit: z.string(),
    templateCommit: z.string(),
    next: z.array(z.string()),
});

/** The parser for a build. */
export const buildSchema = z.object({
    id: z.string(),
    spec: specSchema,
    state: z.enum(['running', 'done', 'failed']),
    steps: z.array(stepSchema),
    startedAt: z.string(),
    endedAt: z.string().nullable(),
    message: z.string(),
    stands: z.array(z.string()),
    result: resultSchema.nullable(),
});

/** The parser for the list of builds. */
export const buildsSchema = z.array(buildSchema);

/** Where a build puts the new app. */
export type Target = z.output<typeof targetSchema>;
/** What the person asked for: the names, the words and where it goes. */
export type Spec = z.output<typeof specSchema>;
/** One tool the service looked for on this machine. */
export type Tool = z.output<typeof toolSchema>;
/** An account or organization a repository can be made under. */
export type Owner = z.output<typeof ownerSchema>;
/** The GitHub identity the service acts as. */
export type Identity = z.output<typeof identitySchema>;
/** What this machine can do, and as whom. */
export type Station = z.output<typeof stationSchema>;
/** One change bootstrap would make to the template's files. */
export type PlanAction = z.output<typeof planActionSchema>;
/** What a build would do, worked out without doing it. */
export type Plan = z.output<typeof planSchema>;
/** One line a step logged. */
export type LogLine = z.output<typeof logLineSchema>;
/** The state of one step. */
export type StepState = (typeof STEP_STATES)[number];
/** One step of a build, with its log. */
export type Step = z.output<typeof stepSchema>;
/** What a finished build left behind. */
export type Result = z.output<typeof resultSchema>;
/** A run of the steps, from start to whatever it left. */
export type Build = z.output<typeof buildSchema>;
