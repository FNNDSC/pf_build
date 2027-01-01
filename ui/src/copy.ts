/**
 * @file Every sentence the screen says to the person, in one place.
 *
 * The words are kept apart from the code that draws them so that they can be
 * read, and judged, as one page of prose. They are written for one reader,
 * named in `READER`. Each field carries two things: a hint, one line always
 * shown, and a fuller explanation that a pill opens in a pane. The fuller
 * one follows one shape: what to type, with an example; where it will show
 * up; whether it can be changed later. `docs/copy.adoc` has the rules and the test a change to
 * these words must pass.
 *
 * Key components:
 * - READER: who the words are for and what they do not yet know.
 * - FIELD_COPY, OWNER_HELP: the label and explanation of each typed field.
 * - TARGET_COPY, VISIBILITY_COPY: the same for each choice.
 * - PANEL_COPY: the sentences that stand on the panels.
 * - REQUIRED_FIELDS, REQUIRED_WORD: which boxes must be filled, and the word that marks them.
 * - FIELD_LIMITS, long_describe, count_format: how long a box's words may be, and how the page says so.
 * - NEED_COPY, lack_describe: what the page says while build cannot be pressed yet.
 * - deck_format: the whole of it as plain text, for a reader to review.
 *
 * Typical usage:
 * ```ts
 * label.textContent = FIELD_COPY.name.label;
 * hint.textContent = FIELD_COPY.name.hint;
 * ```
 *
 * Dependencies: none. This module must stay free of the DOM, so that the
 * deck can be printed from a terminal.
 *
 * @module
 */

import type { Spec, Target } from './models.ts';

/** The fields of a spec that are typed as text. */
export type TextField = 'name' | 'title' | 'package' | 'description' | 'owner' | 'email';

/** Everything on the form that has a fuller explanation to open. */
export type Topic = TextField | 'form' | 'where' | 'seen by';

/** The words on the pill that opens a fuller explanation, and on the one that closes it. */
export const MORE_WORDS: Readonly<Record<'open' | 'close', string>> = { open: 'more…', close: 'close' };

/**
 * The words for one field or choice.
 *
 * @example
 * ```ts
 * const words: FieldCopy = { label: 'name', hint: 'Type what your plugin is called.', more: 'The folder and the repository take this name.' };
 * ```
 */
export interface FieldCopy {
    /** The short word beside the control. */
    readonly label: string;
    /** The one line always shown under it: what to do here, at a glance. */
    readonly hint: string;
    /** The full explanation, opened by the pill beside the hint: what to type, where it shows, whether it can change. */
    readonly more: string;
}

/**
 * The reader every sentence here is written for.
 *
 * Write to this person, not to someone who has already built a plugin.
 */
export const READER: string =
    'A researcher who has an analysis they can run from a terminal, usually in Python, and has been told it could ' +
    'run in ChRIS. They have a GitHub account and have used git a little. They have never made a ChRIS plugin. ' +
    'They do not know what the template is, what a container image or a Python package is, or what any of these ' +
    'fields turn into. They are a little wary of pressing a button that makes something public.';

/** The line under the form's title, before any field. */
export const FORM_LEAD: string =
    'This form makes the starting project for a ChRIS plugin: a small example that already runs, with your names ' +
    'in it. Nothing is made until you press build.';

/** The full account of what the form is for, opened by the pill beside the lead. */
export const FORM_MORE: string =
    'ChRIS is a platform that runs analysis programs on medical scans, and a ChRIS plugin is one such ' +
    'program: an ordinary command-line program, with a few extra files that tell ChRIS how to run it. ' +
    'This form makes the starting project for a plugin. You get a folder holding a small example ' +
    'plugin that already runs, with the names you choose below filled in throughout, and you then ' +
    'replace the example with your own analysis. Nothing is made while you type. The right-hand side ' +
    'shows what would be made, and it is made only when you press build. Building does not contact ' +
    'ChRIS or add anything to it. When the build is done, the last view shows where the project is ' +
    'and the commands for trying it out. Every field is needed except title and package, which can be ' +
    'left empty.';

/** The label of the choice of where the project goes. */
export const TARGET_LABEL: string = 'where';

/** The words for each place the project can go. The help shown is that of the place chosen. */
export const TARGET_COPY: Readonly<Record<Target, FieldCopy>> = {
    github: {
        label: 'GitHub',
        hint: 'Creates a repository on GitHub as you, and puts a copy on this computer.',
        more:
            'The project is created as a new repository on GitHub, and a copy is put in a folder on this ' +
            'computer for you to work in. The repository is created by the GitHub user shown beside the word ' +
            '"as" at the top of this page, so check that it is you. Your password is never asked for, because ' +
            'the GitHub login this computer already has is used. Choose this when you are ready for the ' +
            'project to exist online. A repository made this way stays until you delete it yourself on ' +
            'GitHub.',
    },
    local: {
        label: 'this machine',
        hint: 'Makes a folder on this computer only. Nothing is sent to GitHub.',
        more:
            'The project is made as a folder on this computer, which is the one that pf_build, the program ' +
            'behind this page, is running on. The folder is created inside the one shown beside the word ' +
            '"into" at the top of this page. Nothing is sent to GitHub, so this is the choice for a first ' +
            'try: if you do not want the result, deleting that folder removes all of it. You can put the ' +
            'project on GitHub yourself later, and the last view lists the commands for doing so.',
    },
};

/** The label of the choice of who may see the repository. */
export const VISIBILITY_LABEL: string = 'seen by';

/** The words for each answer to who may see the repository. */
export const VISIBILITY_COPY: Readonly<Record<Spec['visibility'], FieldCopy>> = {
    public: {
        label: 'public',
        hint: 'Anyone on the internet can see the repository.',
        more:
            'Anyone on the internet can see the repository and its code. Most ChRIS plugins are public, so ' +
            'that other people can read and reuse them. Being public does not by itself add the plugin to ' +
            'ChRIS. You can make it private later in the repository settings on GitHub.',
    },
    private: {
        label: 'private',
        hint: 'Only you, and people you invite, can see the repository.',
        more:
            'Only you, and people you invite, can see the repository. Choose this while the work is ' +
            'unfinished, or while you have not yet agreed with your group to share it. You can make it public ' +
            'later in the repository settings on GitHub.',
    },
};

/** The words for each typed field. The owner's depend on where the project goes: see `OWNER_HINT` and `OWNER_HELP`. */
export const FIELD_COPY: Readonly<Record<TextField, FieldCopy>> = {
    name: {
        label: 'name',
        hint: 'Type what your plugin is called, for example "pl-brain-volume".',
        more:
            'Type the name of your plugin, for example "pl-brain-volume". The project folder and the GitHub ' +
            'repository are both given this name, and so is the plugin when ChRIS lists it. Use lower-case ' +
            'words joined by hyphens. Beginning with "pl-" is the custom for ChRIS plugins and is not ' +
            'required. For a first try any name will do. For a real plugin choose one you mean to keep, ' +
            'because renaming is awkward once other people use it.',
    },
    title: {
        label: 'title',
        hint: 'Type a few plain words for people to see in ChRIS, for example "Brain volume". You may leave it empty.',
        more:
            'Type a few plain words that say what the plugin is, for example "Brain volume". This is what ' +
            'people see in ChRIS when they are choosing a plugin to run. You may leave it empty, in which ' +
            'case the name above is used. It may be up to 80 characters long. You can change it later by ' +
            'editing the project.',
    },
    package: {
        label: 'package',
        hint: 'This is the command that runs your plugin. Leave it empty to use the grey suggestion.',
        more:
            'This is the short name of the command that runs your plugin, for example "brain_volume". ChRIS ' +
            'runs that command, and you will type it yourself when you test the plugin on your own computer. ' +
            'Inside the project, the folder that holds your Python code is given the same name. You can leave ' +
            'the box empty: the name above is then used, with any "pl-" at its start removed and its hyphens ' +
            'turned into underscores, and the grey text in the box shows the result. If you type your own, ' +
            'use lower-case letters, digits and underscores only. It does not need to match the name of a ' +
            'script you already have. Changing it later means renaming that folder, so it is easiest to ' +
            'settle it now.',
    },
    description: {
        label: 'description',
        hint: 'Say in one sentence what your plugin does, for example "Measure brain volume from a segmentation".',
        more:
            'Type one sentence that says what your plugin does, for example "Measure brain volume from a ' +
            'segmentation". People see it beside the title wherever the plugin is listed. It may be up to ' +
            '350 characters long, on one line, and may not hold a double quote or a backslash. You can ' +
            'reword it at any time.',
    },
    owner: {
        label: 'owner',
        hint: '',
        more: '',
    },
    email: {
        label: 'email',
        hint: 'Type an address where people who use the plugin can reach you. It will be public.',
        more:
            'Type an address where people who use the plugin can reach its authors, for example a lab or ' +
            'group address. It is written into the project, so once the project is shared, anyone who can see ' +
            'it can read the address. Use one you are content to make public. You can change it later by ' +
            'editing the project.',
    },
};

/** The line under the owner, for each place the project can go. */
export const OWNER_HINT: Readonly<Record<Target, string>> = {
    github: 'Choose the GitHub account the repository will be created in.',
    local: 'Type your GitHub user name. For now it is only written into the project.',
};

/** The full explanation of the owner, for each place the project can go. */
export const OWNER_HELP: Readonly<Record<Target, string>> = {
    github:
        'Choose the GitHub account that the new repository will be created in. The list holds your own ' +
        'account and any shared group accounts, which GitHub calls organizations, that you are a member ' +
        'of. If you are unsure, choose your own account, because a repository can be moved to an ' +
        'organization later.',
    local:
        'Type the GitHub account that the plugin will live under if you later put it on GitHub, for ' +
        'example your own GitHub user name. It is needed even though nothing is sent to GitHub now, ' +
        'because it is written into the project as part of the full name of the plugin, such as ' +
        '"your-name/pl-brain-volume". You can change it later by editing the project.',
};

/**
 * The sentences that stand on the panels.
 *
 * @example
 * ```ts
 * note.textContent = PANEL_COPY.offerEmpty;
 * ```
 */
export interface PanelCopy {
    /** On the right-hand panel before the form is filled in. */
    readonly offerEmpty: string;
    /** On the right-hand panel while the names are being checked. */
    readonly offerChecking: string;
    /** On the right-hand panel when no service answers. */
    readonly offerNoBuilder: string;
    /** Under the question asked before a build onto GitHub. */
    readonly questionNote: string;
    /** On the result of a build that stopped. */
    readonly resultStopped: string;
}

/** The boxes that must have something in them before a build can be offered, in the form's order. */
export const REQUIRED_FIELDS: readonly TextField[] = ['name', 'description', 'owner', 'email'];

/** The word that marks a box that must be filled in. */
export const REQUIRED_WORD: string = 'required';

/**
 * What the page says, where the build button will be, while it cannot be pressed yet.
 *
 * Each is a whole sentence that says what to do or what is happening, so that
 * it reads by itself beside an empty space where a button was expected.
 *
 * @example
 * ```ts
 * note.textContent = NEED_COPY.checking;
 * ```
 */
export interface NeedCopy {
    /** While the page is finding out what this computer can build. */
    readonly reading: string;
    /** When no service answers. */
    readonly noBuilder: string;
    /** When the place chosen cannot be built to from this computer. */
    readonly noTarget: string;
    /** While another build is still going. */
    readonly running: string;
    /** When the service did not answer a question about the names. */
    readonly noAnswer: string;
    /** While the names are being checked. */
    readonly checking: string;
}

/** What the page says while build cannot be pressed yet. */
export const NEED_COPY: NeedCopy = {
    reading: 'Finding out what this computer can build…',
    noBuilder: 'pf_build is not answering, so nothing can be built yet.',
    noTarget: 'This computer cannot build there. Choose the other place under "where".',
    running: 'A build is still running. Wait for it to finish.',
    noAnswer: 'The names could not be checked. The reason is on the panel "what this will do".',
    checking: 'Checking the names…',
};

/**
 * Say which required boxes are still empty, as an instruction.
 *
 * @param fields - The empty required boxes, in the form's order. Not empty.
 * @returns One sentence naming them by their labels.
 *
 * @example
 * ```ts
 * lack_describe(['name', 'email']); // 'Fill in name and email to build.'
 * ```
 */
export function lack_describe(fields: readonly TextField[]): string {
    const labels: string[] = fields.map((field: TextField): string => FIELD_COPY[field].label);
    const last: string = labels.at(-1) ?? '';
    const listed: string = labels.length > 1 ? `${labels.slice(0, -1).join(', ')} and ${last}` : last;
    return `Fill in ${listed} to build.`;
}

/**
 * The most characters each box may hold, for the boxes that have a limit.
 *
 * The template's `bootstrap.py` sets these limits and is the judge of them: a
 * build is refused there whatever this page says. They are restated here so
 * that the page can count while the person types, before anything is asked.
 */
export const FIELD_LIMITS: Readonly<Partial<Record<TextField, number>>> = { title: 80, description: 350 };

/**
 * Say how much of a box's limit is used.
 *
 * @param length - How many characters the box holds.
 * @param limit - The most it may hold.
 * @returns The count, as it stands under the box.
 *
 * @example
 * ```ts
 * count_format(84, 350); // '84 of 350 characters'
 * ```
 */
export function count_format(length: number, limit: number): string {
    return `${String(length)} of ${String(limit)} characters`;
}

/**
 * Say that a box holds more than it may, as an instruction.
 *
 * @param field - The box.
 * @param length - How many characters it holds.
 * @param limit - The most it may hold.
 * @returns One sentence naming the box, the limit and how far over it is.
 *
 * @example
 * ```ts
 * long_describe('description', 362, 350); // 'Shorten description by 12 characters to build. It may hold 350.'
 * ```
 */
export function long_describe(field: TextField, length: number, limit: number): string {
    const over: number = length - limit;
    const unit: string = over === 1 ? 'character' : 'characters';
    return `Shorten ${FIELD_COPY[field].label} by ${String(over)} ${unit} to build. It may hold ${String(limit)}.`;
}

/**
 * Say that the names were checked and something is wrong with them.
 *
 * @param count - How many problems were found. At least one.
 * @returns One sentence that says where the problems are listed.
 *
 * @example
 * ```ts
 * problems_describe(1); // 'Fix the problem listed under "to fix" to build.'
 * ```
 */
export function problems_describe(count: number): string {
    return count === 1
        ? 'Fix the problem listed under "to fix" to build.'
        : `Fix the ${String(count)} problems listed under "to fix" to build.`;
}

/** The sentences that stand on the panels. */
export const PANEL_COPY: PanelCopy = {
    offerEmpty:
        'As you fill in the form, this side shows what would be made: the names, where the project would ' +
        'go, and a list of the files in the example plugin that will be renamed or rewritten to carry ' +
        'your names. Nothing is made until you press build. Building usually takes under a minute, and ' +
        'you can watch each step as it runs.',
    offerChecking:
        'The names are being checked. Each must follow the rules given under its box, and no project with ' +
        'this name may exist yet. That is checked on this computer and, if you are going to GitHub, in ' +
        'the account you chose.',
    offerNoBuilder:
        'This page could not reach pf_build, the program on this computer that does the building. That ' +
        'usually means it has not been started. Start it in a terminal, as its README describes, and then ' +
        'reload this page. Until then you can press the button below to see a demonstration: the screen ' +
        'goes through every step, and nothing at all is made.',
    questionNote:
        'Most of what a build makes is a folder on this computer, which you can delete. The repository on ' +
        'GitHub is different, because this screen cannot remove it. If the build stops part way, the ' +
        'repository stays on GitHub as it is. Only you can remove it, in the repository settings on ' +
        'GitHub.',
    resultStopped:
        'Nothing that was made has been deleted. To read what went wrong, press "progress" in the column ' +
        'on the left, and then press the step that is marked as stopped. Before building again under the ' +
        'same name, delete the folder listed below, and the repository on GitHub if one is listed.',
};

/**
 * A fuller explanation, as the pane that opens shows it.
 *
 * @example
 * ```ts
 * const about: TopicCopy = topic_describe('name', 'local', 'public');
 * ```
 */
export interface TopicCopy {
    /** What the explanation is about, in the form's own word for it. */
    readonly title: string;
    /** The explanation. */
    readonly more: string;
}

/**
 * Find the fuller explanation of one thing on the form.
 *
 * @param topic - What is asked about.
 * @param target - Where the project is going, which decides what is said of the owner and of "where".
 * @param visibility - Who may see the repository, which decides what is said of "seen by".
 * @returns Its title and its explanation.
 *
 * @example
 * ```ts
 * topic_describe('where', 'local', 'public').title; // 'where: this machine'
 * ```
 */
export function topic_describe(topic: Topic, target: Target, visibility: Spec['visibility']): TopicCopy {
    if (topic === 'form') {
        return { title: 'this form', more: FORM_MORE };
    }
    if (topic === 'where') {
        return { title: `${TARGET_LABEL}: ${TARGET_COPY[target].label}`, more: TARGET_COPY[target].more };
    }
    if (topic === 'seen by') {
        return { title: `${VISIBILITY_LABEL}: ${VISIBILITY_COPY[visibility].label}`, more: VISIBILITY_COPY[visibility].more };
    }
    return { title: FIELD_COPY[topic].label, more: topic === 'owner' ? OWNER_HELP[target] : FIELD_COPY[topic].more };
}

/**
 * Lay the whole of the screen's wording out as plain text, in reading order.
 *
 * Under each thing stands the line always shown, then, after the pill's
 * words, the explanation the pill opens. This is the page a reviewer reads,
 * and the page given to a cold reader.
 *
 * @returns The deck, with the reader it is written for at its head.
 *
 * @example
 * ```ts
 * process.stdout.write(deck_format());
 * ```
 */
export function deck_format(): string {
    const fields: readonly TextField[] = ['name', 'title', 'package', 'description', 'owner', 'email'];
    const lines: string[] = ['WRITTEN FOR', READER, ''];
    const entry_add = (heading: string, hint: string, more: string): void => {
        lines.push(heading, `  shown: ${hint}`, `  [${MORE_WORDS.open}] opens: ${more}`, '');
    };
    entry_add('THE FORM: "what to build"', FORM_LEAD, FORM_MORE);
    for (const target of ['github', 'local'] as const) {
        entry_add(`${TARGET_LABEL}: [${TARGET_COPY[target].label}]`, TARGET_COPY[target].hint, TARGET_COPY[target].more);
    }
    for (const visibility of ['public', 'private'] as const) {
        const words: FieldCopy = VISIBILITY_COPY[visibility];
        entry_add(`${VISIBILITY_LABEL}: [${words.label}]  (asked only when going to github)`, words.hint, words.more);
    }
    for (const field of fields) {
        if (field === 'owner') {
            entry_add('owner  (when going to github: a list to choose from)', OWNER_HINT.github, OWNER_HELP.github);
            entry_add('owner  (when staying on this machine: a box to type in)', OWNER_HINT.local, OWNER_HELP.local);
        } else {
            entry_add(FIELD_COPY[field].label, FIELD_COPY[field].hint, FIELD_COPY[field].more);
        }
    }
    lines.push('THE OTHER PANEL: "what this will do"');
    lines.push('Before the form is filled in:', PANEL_COPY.offerEmpty, '');
    lines.push('While the names are checked:', PANEL_COPY.offerChecking, '');
    lines.push('When no service answers:', PANEL_COPY.offerNoBuilder, '');
    lines.push('Under the question "build this?", asked before going to github:', PANEL_COPY.questionNote, '');
    lines.push('When a build stopped part way:', PANEL_COPY.resultStopped, '');
    lines.push('WHERE THE BUILD BUTTON WILL BE, while it cannot be pressed yet');
    lines.push(`Beside the label of each box that must be filled: ${REQUIRED_WORD}`);
    lines.push('With required boxes empty:', lack_describe(REQUIRED_FIELDS), lack_describe(['name']));
    lines.push('With something wrong with the names:', problems_describe(1), problems_describe(2));
    const waits: readonly string[] = [
        NEED_COPY.reading,
        NEED_COPY.noBuilder,
        NEED_COPY.noTarget,
        NEED_COPY.running,
        NEED_COPY.noAnswer,
        NEED_COPY.checking,
    ];
    lines.push(...waits, '');
    return lines.join('\n');
}

/**
 * The words a step under way wears.
 *
 * @example
 * ```ts
 * const note: string = `${RUN_WORDS.running} · 0:12`;
 * ```
 */
export interface RunWords {
    /** Before the clock of a step that is being heard from. */
    readonly running: string;
    /** Before the age of the last news, on a step gone quiet. */
    readonly lastHeard: string;
    /** After that age. */
    readonly ago: string;
    /** Over the line that says what a running step waits on. */
    readonly waitingOn: string;
    /** What a running step waits on when it has logged no command yet. */
    readonly waitingQuiet: string;
}

/** The words a step under way wears. */
export const RUN_WORDS: RunWords = {
    running: 'running',
    lastHeard: 'last heard',
    ago: 'ago',
    waitingOn: 'waiting on',
    waitingQuiet: 'This step has not said what it is doing yet.',
};
