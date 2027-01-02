/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import fs from 'node:fs';
import { fileURLToPath } from 'node:url';
import { expect, type TestInfo } from '@playwright/test';

/*
 * What every check (axe, keyboard, reflow) reports, and the baseline ratchet:
 * an issue already listed in baseline.json is known debt, anything else fails.
 */

export type Check = 'axe' | 'keyboard' | 'reflow';

export interface Issue {
    /** axe rule id, or `kbd-*`, `reflow-*` for the checks axe has no rule for. */
    rule: string;
    impact: string | null;
    help: string;
    helpUrl: string;
    /** WCAG success criteria, e.g. "1.4.3". */
    criteria: string[];
    /** One stable selector per failing element. */
    targets: string[];
}

export interface ScanResult {
    check: Check;
    state: string;
    project: string;
    url: string;
    issues: Issue[];
    /** Results a person has to judge: heuristics and what axe could not decide. */
    toReview: Issue[];
    /** Rules or checks that passed. */
    passed: number;
}

export const ATTACHMENT = 'a11y-result';
export const BASELINE_PATH = fileURLToPath(new URL('./baseline.json', import.meta.url));
export const UPDATE_BASELINE = process.env.A11Y_UPDATE_BASELINE === '1';

/** The checks by rule prefix: tells which check a baseline entry belongs to. */
export function checkOf(rule: string): Check {
    if (rule.startsWith('kbd-')) return 'keyboard';
    if (rule.startsWith('reflow-')) return 'reflow';
    return 'axe';
}

/**
 * A selector that survives rebuilds: drops the ids antd and React generate
 * (`#rc_select_3`, `_r_2e_`, `:r5:`) and the CSS-in-JS hash classes.
 */
export function stableTarget(selector: string): string {
    return selector
        .replace(/rc[_-][a-z]+[_-]\d+/g, 'rc-*')
        .replace(/_r_[0-9a-z]+_|\\?:r[0-9a-z]+\\?:|«r[0-9a-z]+»/g, '*')
        .replace(/\.css-(?:dev-only-do-not-override-)?[\w-]+/g, '')
        .replace(/\.(?:css-var|ant-\w+-css-var)-[\w-]+/g, '')
        .replace(/\d{6,}/g, '*')
        .replace(/\s+/g, ' ')
        .trim();
}

export function fingerprint(project: string, state: string, rule: string, target: string): string {
    return `${project} | ${state} | ${rule} | ${target}`;
}

/** project | state | check: one scan, to tell a fixed issue from one that was not scanned. */
export function scanKey(project: string, state: string, check: Check): string {
    return `${project} | ${state} | ${check}`;
}

/** The baseline entry's scan: the fingerprint minus its target. */
export function scanKeyOf(entry: string): string {
    const [project, state, rule] = entry.split(' | ');
    return scanKey(project, state, checkOf(rule));
}

export function loadBaseline(): Set<string> {
    if (!fs.existsSync(BASELINE_PATH)) return new Set();
    const { known } = JSON.parse(fs.readFileSync(BASELINE_PATH, 'utf8')) as { known: string[] };
    return new Set(known);
}

export function writeBaseline(known: Iterable<string>) {
    const sorted = [...new Set(known)].sort();
    const header = 'Known accessibility issues of the control panel. Fix them, never add to them by hand: see docs/accessibility_testing.md.';
    fs.writeFileSync(BASELINE_PATH, `${JSON.stringify({ $comment: header, known: sorted }, null, 2)}\n`);
}

/** One scan held against the baseline. */
export interface Ratchet {
    /** Issues beyond what the baseline allows: they fail. */
    fresh: string[];
    /** Baseline entries seen again. */
    known: string[];
    /** Unknown entries matched by as many vanished ones of the same rule: the element moved, the debt did not grow. */
    moved: string[];
    /** Baseline entries no longer seen and not taken over by a moved one: the issue is gone. */
    fixed: string[];
}

/**
 * Compares a scan with the baseline, rule by rule. A selector can change with the
 * layout, so an unknown entry only counts as new when its rule now has more
 * issues in this scan than the baseline lists.
 */
export function ratchet(result: ScanResult, baseline: Set<string>): Ratchet {
    const outcome: Ratchet = { fresh: [], known: [], moved: [], fixed: [] };
    const seenByRule = new Map<string, Set<string>>();
    for (const issue of result.issues) {
        const entries = seenByRule.get(issue.rule) ?? new Set<string>();
        issue.targets.forEach((target) => entries.add(fingerprint(result.project, result.state, issue.rule, target)));
        seenByRule.set(issue.rule, entries);
    }
    const scan = scanKey(result.project, result.state, result.check);
    const listedByRule = new Map<string, string[]>();
    for (const entry of baseline) {
        if (scanKeyOf(entry) !== scan) continue;
        const rule = entry.split(' | ')[2];
        listedByRule.set(rule, [...(listedByRule.get(rule) ?? []), entry]);
    }
    for (const rule of new Set([...seenByRule.keys(), ...listedByRule.keys()])) {
        const seen = [...(seenByRule.get(rule) ?? [])];
        const listed = listedByRule.get(rule) ?? [];
        const unknown = seen.filter((entry) => !baseline.has(entry));
        const gone = listed.filter((entry) => !seen.includes(entry));
        outcome.known.push(...seen.filter((entry) => baseline.has(entry)));
        if (unknown.length > gone.length) outcome.fresh.push(...unknown);
        else outcome.moved.push(...unknown);
        outcome.fixed.push(...gone.slice(unknown.length));
    }
    return outcome;
}

/** Attaches the result for the reporter, then fails the test on issues the baseline does not allow. */
export function report(testInfo: TestInfo, result: ScanResult) {
    void testInfo.attach(ATTACHMENT, { body: JSON.stringify(result), contentType: 'application/json' });
    if (UPDATE_BASELINE) return;
    const { fresh } = ratchet(result, loadBaseline());
    expect(fresh, `New accessibility issues (not in test/a11y/baseline.json):\n${fresh.join('\n')}`).toEqual([]);
}

/** WCAG criteria from axe tags: `wcag143` becomes "1.4.3". */
export function criteriaOf(tags: string[]): string[] {
    return tags.flatMap((tag) => {
        const match = /^wcag(\d)(\d)(\d+)$/.exec(tag);
        return match ? [`${match[1]}.${match[2]}.${match[3]}`] : [];
    });
}

/** Understanding page of a WCAG 2.2 criterion, by number. */
export const UNDERSTANDING: Record<string, string> = {
    '1.4.4': 'https://www.w3.org/WAI/WCAG22/Understanding/resize-text.html',
    '1.4.10': 'https://www.w3.org/WAI/WCAG22/Understanding/reflow.html',
    '1.4.12': 'https://www.w3.org/WAI/WCAG22/Understanding/text-spacing.html',
    '2.1.1': 'https://www.w3.org/WAI/WCAG22/Understanding/keyboard.html',
    '2.1.2': 'https://www.w3.org/WAI/WCAG22/Understanding/no-keyboard-trap.html',
    '2.4.3': 'https://www.w3.org/WAI/WCAG22/Understanding/focus-order.html',
    '2.4.7': 'https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html',
    '2.4.11': 'https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html',
};

/** An issue of one of our own checks, grouped by rule. */
export function ownIssue(rule: string, criterion: string, help: string, targets: string[]): Issue {
    return { rule, impact: 'serious', help, helpUrl: UNDERSTANDING[criterion], criteria: [criterion], targets: [...new Set(targets.map(stableTarget))] };
}
