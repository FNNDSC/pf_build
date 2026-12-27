/**
 * @file Tests for the screen's rules and its simulated builder.
 *
 * @module
 */

import assert from 'node:assert/strict';
import { test } from 'node:test';

import type { Client } from './client.ts';
import type { Build, Plan, Spec, Step } from './models.ts';
import { buildSchema, planSchema, stationSchema } from './models.ts';
import { packageName_checkIsUsable, packageName_derive } from './packageName.ts';
import {
    build_sign,
    elapsed_format,
    field_measure,
    fields_listLong,
    need_describe,
    pulse_read,
    runNote_format,
    type ScreenState,
    seats_list,
    STALE_MILLIS,
    state_create,
    step_choose,
    waiting_describe,
} from './screen.ts';
import { simulatedClient_create } from './simulated.ts';
import { skin_choose, skin_cycle } from './skin/skin.ts';
import { STEP_TITLES, type StepTitle } from './steps.ts';

/** How long a simulated step takes in these tests, in milliseconds. */
const STEP_MILLIS: number = 1000;

/** A spec the template accepts. */
const SPEC: Spec = {
    name: 'pl-brain-volume',
    package: null,
    title: null,
    description: 'Measure brain volume from a segmentation',
    owner: 'FNNDSC',
    email: 'dev@example.org',
    target: 'github',
    visibility: 'public',
};

/** A clock the tests move by hand. */
interface Clock {
    /** The present, in milliseconds since the epoch. */
    millis: number;
}

/**
 * Make a simulated client over a clock the test moves.
 *
 * @param clock - The clock.
 * @param failAt - Key of the step to fail at, or null.
 * @returns The client.
 */
function client_make(clock: Clock, failAt: string | null): Client {
    return simulatedClient_create({
        clock_read: (): number => clock.millis,
        stepMillis: STEP_MILLIS,
        failAt,
        headStartMillis: 0,
    });
}

void test('a package name is derived as bootstrap derives it', (): void => {
    assert.equal(packageName_derive('pl-brain-volume'), 'brain_volume');
    assert.equal(packageName_derive('dbg-Brain.Volume'), 'brain_volume');
    assert.equal(packageName_derive('pl-pl-x'), 'pl_x');
    assert.equal(packageName_checkIsUsable('brain_volume'), true);
    assert.equal(packageName_checkIsUsable('2fast'), false);
    assert.equal(packageName_checkIsUsable(''), false);
});

void test('a duration reads as minutes and seconds', (): void => {
    assert.equal(elapsed_format('2026-12-26T10:00:00Z', '2026-12-26T10:01:05Z', 0), '1:05');
    assert.equal(elapsed_format('2026-12-26T10:00:00Z', null, Date.parse('2026-12-26T10:00:09Z')), '0:09');
    assert.equal(elapsed_format(null, null, 0), '');
});

void test('the production build wears the house skin whatever is asked', (): void => {
    assert.equal(skin_choose('lcars-sketch', 'lcars-sketch', false), 'pharos');
    assert.equal(skin_choose('lcars-sketch', null, true), 'lcars-sketch');
    assert.equal(skin_choose(null, 'lcars-sketch', true), 'lcars-sketch');
    assert.equal(skin_choose('nonsense', null, true), 'pharos');
    assert.equal(skin_cycle('pharos'), 'lcars-sketch');
    assert.equal(skin_cycle('lcars-sketch'), 'pharos');
});

void test('the simulated station and plan are shapes the screen knows', async (): Promise<void> => {
    const client: Client = client_make({ millis: 0 }, null);
    stationSchema.parse(await client.station_get());
    const plan: Plan = planSchema.parse(await client.plan_request(SPEC));
    assert.equal(plan.valid, true);
    assert.equal(plan.package, 'brain_volume');
    assert.equal(plan.title, 'pl-brain-volume');
    assert.equal(plan.destination, 'https://github.com/FNNDSC/pl-brain-volume');
});

void test('a plan names every problem and offers no build', async (): Promise<void> => {
    const client: Client = client_make({ millis: 0 }, null);
    const plan: Plan = await client.plan_request({ ...SPEC, package: 'class!', title: 'a "b"', email: 'nobody' });
    assert.equal(plan.valid, false);
    assert.equal(plan.problems.length, 3);
    await assert.rejects(client.build_start({ ...SPEC, name: 'pl-taken' }));
});

void test('a build walks its steps with the clock and ends with a result', async (): Promise<void> => {
    const clock: Clock = { millis: 1_000_000 };
    const client: Client = client_make(clock, null);
    const started: Build = buildSchema.parse(await client.build_start(SPEC));
    assert.equal(started.state, 'running');
    assert.deepEqual(
        started.steps.map((step: Step): string => step.key),
        STEP_TITLES.github.map((title: StepTitle): string => title.key),
    );
    clock.millis += STEP_MILLIS * 2.5;
    const midway: Build = await client.build_get(started.id);
    assert.equal(step_choose(midway, null)?.key, 'clone');
    assert.equal(step_choose(midway, null)?.title, 'Clone the repository');
    assert.deepEqual(seats_list(midway), ['spec', 'progress']);
    assert.equal(midway.stands.length, 1);
    clock.millis += STEP_MILLIS * 10;
    const ended: Build = await client.build_get(started.id);
    assert.equal(ended.state, 'done');
    assert.equal(ended.result?.repoUrl, 'https://github.com/FNNDSC/pl-brain-volume');
    assert.deepEqual(seats_list(ended), ['spec', 'progress', 'result']);
    assert.equal((await client.builds_list()).length, 1);
});

void test('a build that fails stops there and says what stands', async (): Promise<void> => {
    const clock: Clock = { millis: 0 };
    const client: Client = client_make(clock, 'lint');
    const started: Build = await client.build_start(SPEC);
    clock.millis += STEP_MILLIS * 20;
    const ended: Build = await client.build_get(started.id);
    assert.equal(ended.state, 'failed');
    assert.equal(ended.result, null);
    assert.equal(step_choose(ended, null)?.key, 'lint');
    assert.equal(step_choose(ended, 'clone')?.key, 'clone');
    assert.deepEqual(
        ended.steps.filter((step: Step): boolean => step.state === 'pending').map((step: Step): string => step.key),
        ['commit', 'push'],
    );
    assert.equal(ended.stands.length, 2);
    assert.match(ended.stands[0] ?? '', /unmodified template/);
});

void test('a local build has no step that touches GitHub', async (): Promise<void> => {
    const client: Client = client_make({ millis: 0 }, null);
    const build: Build = await client.build_start({ ...SPEC, target: 'local' });
    assert.deepEqual(
        build.steps.map((step: Step): string => step.key),
        ['check', 'clone', 'bootstrap', 'lint', 'commit'],
    );
});

void test('BUILD is offered only when nothing is still needed', async (): Promise<void> => {
    const client: Client = client_make({ millis: 0 }, null);
    const state: ScreenState = state_create('github');
    assert.equal(need_describe(state), 'Finding out what this computer can build…');
    state.station = await client.station_get();
    assert.equal(need_describe(state), 'Fill in name, description, owner and email to build.');
    state.draft = { ...SPEC, name: '' };
    assert.equal(need_describe(state), 'Fill in name to build.');
    state.draft = { ...SPEC };
    assert.equal(need_describe(state), 'Checking the names…');
    state.plan = await client.plan_request({ ...SPEC, email: 'nobody' });
    assert.equal(need_describe(state), 'Fix the problem listed under "to fix" to build.');
    state.plan = await client.plan_request(SPEC);
    assert.equal(need_describe(state), null);
    state.station = { ...state.station, targets: ['local'] };
    assert.equal(need_describe(state), 'This computer cannot build there. Choose the other place under "where".');
});

void test('a running step breathes while heard from, and goes quiet after three minutes', async (): Promise<void> => {
    const clock: Clock = { millis: 1_000_000 };
    const client: Client = client_make(clock, null);
    const started: Build = await client.build_start(SPEC);
    clock.millis += STEP_MILLIS * 0.5;
    const first: Build = await client.build_get(started.id);
    const again: Build = await client.build_get(started.id);
    assert.equal(build_sign(first), build_sign(again));
    clock.millis += STEP_MILLIS;
    assert.notEqual(build_sign(first), build_sign(await client.build_get(started.id)));

    const running: Step | null = step_choose(first, null);
    assert.ok(running !== null);
    const startedAt: number = Date.parse(running.startedAt ?? '');
    assert.equal(pulse_read(startedAt, startedAt + STALE_MILLIS - 1), 'breathing');
    assert.equal(pulse_read(startedAt, startedAt + STALE_MILLIS), 'stale');
    assert.equal(runNote_format(running, 'breathing', startedAt, startedAt + 12_000), 'running · 0:12');
    assert.equal(runNote_format(running, 'stale', startedAt, startedAt + 185_000), 'last heard · 3:05 ago');
    assert.equal(waiting_describe(running), running.log[0]?.text);
    assert.equal(waiting_describe({ ...running, log: [] }), 'This step has not said what it is doing yet.');
});

void test('a box over its limit is counted, named, and stands between the person and build', async (): Promise<void> => {
    const state: ScreenState = state_create('local');
    state.station = await client_make({ millis: 0 }, null).station_get();
    state.draft = { ...SPEC, target: 'local', description: 'd'.repeat(350), title: null };
    assert.deepEqual(fields_listLong(state.draft), []);
    assert.deepEqual(field_measure('description', state.draft), { field: 'description', length: 350, limit: 350 });
    assert.equal(field_measure('name', state.draft), null);
    assert.equal(need_describe(state), 'Checking the names…');

    state.draft = { ...state.draft, description: 'd'.repeat(351) };
    assert.equal(need_describe(state), 'Shorten description by 1 character to build. It may hold 350.');
    state.draft = { ...state.draft, description: 'short', title: 't'.repeat(92) };
    assert.equal(need_describe(state), 'Shorten title by 12 characters to build. It may hold 80.');
    // One code point is one character, as the template counts it.
    assert.equal(field_measure('title', { ...state.draft, title: '🧠🧠' })?.length, 2);
});

