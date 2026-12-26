/**
 * @file The mechanical half of the rules for the screen's wording.
 *
 * A test cannot tell whether a sentence is clear; the cold reader in
 * `docs/copy.adoc` is for that. It can refuse the shapes that have been
 * unclear before: a fragment, a restated label, an explanation with no
 * example, a word the reader was never given.
 *
 * @module
 */

import assert from 'node:assert/strict';
import { test } from 'node:test';

import { deck_format, FIELD_COPY, FORM_LEAD, FORM_MORE, OWNER_HELP, OWNER_HINT, PANEL_COPY, TARGET_COPY, VISIBILITY_COPY } from './copy.ts';

/** Fewest words an explanation may have: enough to say what, where and whether it can change. */
const WORDS_MIN: number = 25;

/** Fewest sentences an explanation may have. */
const SENTENCES_MIN: number = 2;

/** Words the reader has not been given, which an explanation must not lean on. */
const JARGON: readonly string[] = [
    'bootstrap', 'template', 'image', 'metadata', 'pyproject', 'scaffold', 'derive', 'slug', 'repo ', 'CI',
    'packaged', 'publish', 'clone', 'commit', 'push',
];

/** Every explanation that stands under a field or a choice, by where it stands. */
const HELPS: Readonly<Record<string, string>> = {
    name: FIELD_COPY.name.more,
    title: FIELD_COPY.title.more,
    package: FIELD_COPY.package.more,
    description: FIELD_COPY.description.more,
    email: FIELD_COPY.email.more,
    'owner on github': OWNER_HELP.github,
    'owner on this machine': OWNER_HELP.local,
    'where: github': TARGET_COPY.github.more,
    'where: this machine': TARGET_COPY.local.more,
    'seen by: public': VISIBILITY_COPY.public.more,
    'seen by: private': VISIBILITY_COPY.private.more,
};

/** Every sentence on the screen that is prose, by where it stands. */
const PROSE: Readonly<Record<string, string>> = { ...HELPS, lead: FORM_MORE, ...PANEL_COPY };

/** Most words a hint may have: it is one line, and the pill holds the rest. */
const HINT_WORDS_MAX: number = 22;

/** Every hint, the one line always shown, by where it stands. */
const HINTS: Readonly<Record<string, string>> = {
    form: FORM_LEAD,
    name: FIELD_COPY.name.hint,
    title: FIELD_COPY.title.hint,
    package: FIELD_COPY.package.hint,
    description: FIELD_COPY.description.hint,
    email: FIELD_COPY.email.hint,
    'owner on github': OWNER_HINT.github,
    'owner on this machine': OWNER_HINT.local,
    'where: github': TARGET_COPY.github.hint,
    'where: this machine': TARGET_COPY.local.hint,
    'seen by: public': VISIBILITY_COPY.public.hint,
    'seen by: private': VISIBILITY_COPY.private.hint,
};

/**
 * Split prose into its sentences.
 *
 * @param prose - The prose.
 * @returns The sentences, without the space between them.
 */
function sentences_split(prose: string): string[] {
    return prose.split(/(?<=\.)\s+(?=[A-Z])/u);
}

void test('every explanation is whole sentences, long enough to explain', (): void => {
    for (const [place, prose] of Object.entries(PROSE)) {
        const sentences: string[] = sentences_split(prose);
        for (const sentence of sentences) {
            assert.match(sentence, /^[A-Z].*\.$/u, `${place}: not a whole sentence: "${sentence}"`);
        }
        if (place in HELPS) {
            assert.ok(sentences.length >= SENTENCES_MIN, `${place}: one sentence cannot say what, where and whether`);
            assert.ok(prose.split(/\s+/u).length >= WORDS_MIN, `${place}: too short to explain anything`);
        }
    }
});

void test('every hint is short, whole sentences, and free of jargon', (): void => {
    for (const [place, hint] of Object.entries(HINTS)) {
        for (const sentence of sentences_split(hint)) {
            assert.match(sentence, /^[A-Z].*\.$/u, `${place}: hint is not a whole sentence: "${sentence}"`);
        }
        const limit: number = place === 'form' ? HINT_WORDS_MAX + 10 : HINT_WORDS_MAX;
        assert.ok(hint.split(/\s+/u).length <= limit, `${place}: hint is too long; the rest belongs behind the pill`);
        for (const word of JARGON) {
            assert.ok(!hint.includes(word), `${place}: hint uses "${word.trim()}"`);
        }
    }
});

void test('every typed field opens by saying what to do, as a sentence with a verb', (): void => {
    for (const place of ['name', 'title', 'package', 'description', 'email', 'owner on github', 'owner on this machine']) {
        assert.match(HELPS[place] ?? '', /^(?:Type|Choose|This is) /u, `${place}: opens with a label, not a sentence`);
    }
});

void test('every typed field shows an example of what to type', (): void => {
    for (const place of ['name', 'title', 'package', 'description', 'email', 'owner on this machine']) {
        assert.match(HELPS[place] ?? '', /for example /u, `${place}: no example`);
    }
});

void test('every explanation says whether the answer can change later', (): void => {
    for (const [place, prose] of Object.entries(HELPS)) {
        assert.match(prose, /later|at any time|renam|stays/u, `${place}: silent on whether this can change`);
    }
});

void test('no explanation leans on a word the reader was never given', (): void => {
    for (const [place, prose] of Object.entries(PROSE)) {
        for (const word of JARGON) {
            assert.ok(!prose.includes(word), `${place}: uses "${word.trim()}"`);
        }
    }
});

void test('no explanation opens by restating its label', (): void => {
    for (const [field, words] of Object.entries(FIELD_COPY)) {
        const opening: string = words.hint.toLowerCase();
        const restated: boolean = [words.label, `the ${words.label}`, `a ${words.label}`, `an ${words.label}`].some(
            (start: string): boolean => opening.startsWith(`${start} `),
        );
        assert.ok(!restated, `${field}: opens with its own label`);
    }
});

void test('the deck carries every explanation, under the reader it is for', (): void => {
    const deck: string = deck_format();
    assert.ok(deck.startsWith('WRITTEN FOR'));
    for (const [place, prose] of Object.entries({ ...PROSE, ...Object.fromEntries(Object.entries(HINTS).map(([key, hint]: [string, string]): [string, string] => [`hint ${key}`, hint])) })) {
        assert.ok(deck.includes(prose), `${place}: missing from the deck`);
    }
});
