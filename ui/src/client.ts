/**
 * @file The one door between the screen and whatever builds the app.
 *
 * The screen knows a `Client` and nothing behind it. The HTTP client here
 * speaks to the pf_build service; `simulated.ts` answers from memory. Both
 * return the models in `models.ts`, parsed.
 *
 * Key components:
 * - Client: what the screen can ask.
 * - ClientError: a refusal or failure, in words fit to show.
 * - httpClient_create: a Client over the service's `/api/v1`.
 *
 * Typical usage:
 * ```ts
 * const client: Client = httpClient_create('/api/v1');
 * const station: Station = await client.station_get();
 * ```
 *
 * Dependencies: the platform's `fetch`; zod through `models.ts`.
 *
 * @module
 */

import type { z } from 'zod';

import {
    type Build,
    buildSchema,
    buildsSchema,
    type Plan,
    planSchema,
    type Spec,
    type Station,
    stationSchema,
} from './models.ts';

/**
 * What the screen can ask of a builder.
 *
 * @example
 * ```ts
 * const plan: Plan = await client.plan_request(spec);
 * ```
 */
export interface Client {
    /** Read what this machine can do, and as whom. */
    station_get(): Promise<Station>;
    /** Ask what a build of this spec would do, changing nothing. */
    plan_request(spec: Spec): Promise<Plan>;
    /** Start a build and return it as it stands at the start. */
    build_start(spec: Spec): Promise<Build>;
    /** Read one build as it stands now. */
    build_get(id: string): Promise<Build>;
    /** Read every build the builder remembers, newest first. */
    builds_list(): Promise<Build[]>;
}

/**
 * A refusal or failure from the builder, worded for the person at the screen.
 *
 * @example
 * ```ts
 * throw new ClientError('The service did not answer.');
 * ```
 */
export class ClientError extends Error {
    /** The error's name, as the platform prints it. */
    override readonly name: string = 'ClientError';
}

/** What a request sends: nothing for a read, a spec for a write. */
interface RequestBody {
    /** HTTP method. */
    readonly method: 'GET' | 'POST';
    /** The spec to send, or null for a read. */
    readonly spec: Spec | null;
}

/**
 * Read the service's own words out of a failed response.
 *
 * @param response - A response whose status is not a success.
 * @returns The service's `detail` when it sent one as text, else the status line.
 */
async function failure_describe(response: Response): Promise<string> {
    const fallback: string = `The service answered ${String(response.status)} ${response.statusText}.`;
    try {
        const body: unknown = await response.json();
        if (typeof body === 'object' && body !== null && 'detail' in body && typeof body.detail === 'string') {
            return body.detail;
        }
    } catch {
        return fallback;
    }
    return fallback;
}

/**
 * Send one request and parse the answer into a model.
 *
 * @param url - Full path of the resource.
 * @param body - Method and what to send.
 * @param schema - Parser for the answer.
 * @returns The parsed model.
 * @throws {ClientError} If the service cannot be reached, refuses, or answers
 *   in a shape the screen was not promised.
 */
async function model_fetch<Schema extends z.ZodType>(
    url: string,
    body: RequestBody,
    schema: Schema,
): Promise<z.output<Schema>> {
    let response: Response;
    try {
        response = await fetch(url, {
            method: body.method,
            headers: body.spec === null ? {} : { 'Content-Type': 'application/json' },
            body: body.spec === null ? null : JSON.stringify(body.spec),
        });
    } catch {
        throw new ClientError('The pf_build service did not answer. Is it running on this machine?');
    }
    if (!response.ok) {
        throw new ClientError(await failure_describe(response));
    }
    const parsed = schema.safeParse(await response.json());
    if (!parsed.success) {
        throw new ClientError('The service answered in a shape this screen does not know.');
    }
    return parsed.data;
}

/**
 * Make a Client that speaks to the pf_build service.
 *
 * @param base - Path the API is served under, without a trailing slash.
 * @returns A Client whose every answer has been parsed.
 *
 * @example
 * ```ts
 * const client: Client = httpClient_create('/api/v1');
 * ```
 */
export function httpClient_create(base: string): Client {
    return {
        station_get: (): Promise<Station> =>
            model_fetch(`${base}/station`, { method: 'GET', spec: null }, stationSchema),
        plan_request: (spec: Spec): Promise<Plan> =>
            model_fetch(`${base}/plans`, { method: 'POST', spec }, planSchema),
        build_start: (spec: Spec): Promise<Build> =>
            model_fetch(`${base}/builds`, { method: 'POST', spec }, buildSchema),
        build_get: (id: string): Promise<Build> =>
            model_fetch(`${base}/builds/${encodeURIComponent(id)}`, { method: 'GET', spec: null }, buildSchema),
        builds_list: (): Promise<Build[]> =>
            model_fetch(`${base}/builds`, { method: 'GET', spec: null }, buildsSchema),
    };
}
