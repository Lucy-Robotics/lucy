/*
 * Copyright 2026-2027 Lucy Robotics Team
 * SPDX-License-Identifier: GPL-3.0-or-later
 */

import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import type { FullResult, Reporter, TestCase, TestResult } from '@playwright/test/reporter';
import {
    ATTACHMENT, fingerprint, loadBaseline, ratchet, scanKey, scanKeyOf, UPDATE_BASELINE, writeBaseline,
    type Issue, type ScanResult,
} from './results.ts';

/*
 * Gathers every check's result into a11y-report/: summary.md (the pull request
 * section and the job summary), index.html and results.json. It also closes the
 * ratchet: a baseline entry whose scan ran but no longer finds it is fixed, and
 * fails the run until it leaves the baseline.
 */

const OUTPUT_DIR = fileURLToPath(new URL('../../a11y-report/', import.meta.url));
/** GitHub refuses a pull request body over 65 536 characters, and the author's text shares it. */
const SUMMARY_LIMIT = 55_000;

interface Finding {
    entry: string;
    issue: Issue;
    target: string;
    scan: ScanResult;
}

interface Scan {
    result: ScanResult;
    title: string;
    outcome: string;
}

/** The manual part of a WCAG 2.2 AA audit: what no automated check here decides. */
const MANUAL_CHECKS = [
    ['1.1.1', 'Text alternatives say what images and icons mean, not just that they exist'],
    ['1.2.x', 'Video streams: captions or alternatives where they carry information'],
    ['1.3.1, 1.3.2', 'Headings, lists and tables match the visual structure; reading order makes sense'],
    ['1.3.3, 1.4.1', 'Instructions and states never rely on colour, shape or position alone'],
    ['1.4.3, 1.4.11', 'Contrast over the 3D view, images and gradients; focus and control borders'],
    ['1.4.13', 'Tooltips and popovers can be dismissed, hovered and stay until dismissed'],
    ['2.2.1, 2.2.2', 'Timeouts can be extended; moving or auto-updating content can be paused'],
    ['2.4.2, 2.4.6', 'Page titles, headings and labels describe their purpose'],
    ['2.5.1, 2.5.7', 'Drag and multi-point gestures (sliders, 3D view, sortable lists) have single-pointer alternatives'],
    ['2.5.3', 'Visible labels are part of the accessible names'],
    ['3.2.x', 'Focus or input never changes context unexpectedly; navigation stays consistent'],
    ['3.3.1 – 3.3.8', 'Form errors are identified, described and suggested; login needs no cognitive test'],
    ['4.1.3', 'Status messages (robot state, toasts) are announced by screen readers'],
] as const;

const escapeHtml = (text: string) => text.replace(/[&<>"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[char]!);
const code = (text: string) => `\`${text.replace(/`/g, "'")}\``;
const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`;

export default class A11yReporter implements Reporter {
    private scans = new Map<string, Scan>();
    private broken: string[] = [];

    onTestEnd(test: TestCase, result: TestResult) {
        // Every attempt counts: an issue seen before a passing retry is still an issue.
        for (const attachment of result.attachments) {
            if (attachment.name !== ATTACHMENT || !attachment.body) continue;
            const scan = JSON.parse(attachment.body.toString()) as ScanResult;
            const key = scanKey(scan.project, scan.state, scan.check);
            const known = this.scans.get(key);
            if (known) {
                known.result.issues.push(...scan.issues);
                known.result.toReview.push(...scan.toReview);
            } else {
                this.scans.set(key, { result: scan, title: test.title, outcome: test.outcome() });
            }
            if (known) known.outcome = test.outcome();
        }
        const attached = result.attachments.some((attachment) => attachment.name === ATTACHMENT);
        if (!attached && result.status !== 'skipped' && result.status !== 'passed') {
            this.broken.push(`${test.parent.project()?.name ?? ''} › ${test.title}: ${result.error?.message?.split('\n')[0] ?? result.status}`);
        }
    }

    async onEnd(result: FullResult): Promise<{ status?: FullResult['status'] } | undefined> {
        const baseline = loadBaseline();
        const findings = new Map<string, Finding>();
        const entries = { fresh: new Set<string>(), known: new Set<string>(), moved: new Set<string>(), fixed: new Set<string>() };
        for (const { result: scan } of this.scans.values()) {
            for (const issue of scan.issues) {
                for (const target of issue.targets) {
                    const entry = fingerprint(scan.project, scan.state, issue.rule, target);
                    findings.set(entry, { entry, issue, target, scan });
                }
            }
            const outcome = ratchet(scan, baseline);
            outcome.fresh.forEach((entry) => entries.fresh.add(entry));
            outcome.known.forEach((entry) => entries.known.add(entry));
            outcome.moved.forEach((entry) => entries.moved.add(entry));
            outcome.fixed.forEach((entry) => entries.fixed.add(entry));
        }
        const pick = (set: Set<string>) => [...set].map((entry) => findings.get(entry)!);
        const fresh = pick(entries.fresh);
        const known = [...pick(entries.known), ...pick(entries.moved)];
        const fixed = [...entries.fixed].sort();
        const seen = new Set(findings.keys());

        if (UPDATE_BASELINE) {
            const untouched = [...baseline].filter((entry) => !this.scans.has(scanKeyOf(entry)));
            writeBaseline([...untouched, ...seen]);
            console.log(`Accessibility baseline written: ${seen.size + untouched.length} known issues.`);
        }

        const markdown = this.summary(fresh, known, fixed, entries.moved.size, result.status);
        fs.mkdirSync(OUTPUT_DIR, { recursive: true });
        fs.writeFileSync(path.join(OUTPUT_DIR, 'summary.md'), markdown);
        fs.writeFileSync(path.join(OUTPUT_DIR, 'index.html'), this.html(markdown));
        fs.writeFileSync(path.join(OUTPUT_DIR, 'results.json'), `${JSON.stringify({
            new: fresh.map(({ entry }) => entry), known: [...entries.known], moved: [...entries.moved], fixed,
            scans: [...this.scans.values()].map(({ result: scan, outcome }) => ({ ...scan, outcome })),
            errors: this.broken,
        }, null, 2)}\n`);
        if (process.env.GITHUB_STEP_SUMMARY) fs.appendFileSync(process.env.GITHUB_STEP_SUMMARY, `${markdown}\n`);
        console.log(`Accessibility report: ${path.join(OUTPUT_DIR, 'index.html')}`);

        if (fixed.length && !UPDATE_BASELINE) {
            console.error(`${plural(fixed.length, 'known issue')} fixed: run \`corepack yarn@4.18.0 test:a11y:baseline\` to take them out of test/a11y/baseline.json.`);
            return { status: 'failed' };
        }
        return undefined;
    }

    private summary(fresh: Finding[], known: Finding[], fixed: string[], moved: number, status: FullResult['status']): string {
        const scans = [...this.scans.values()];
        const toReview = scans.flatMap(({ result: scan }) => scan.toReview.map((issue) => ({ issue, scan })));
        const reviewCount = toReview.reduce((sum, { issue }) => sum + issue.targets.length, 0);
        const passed = scans.reduce((sum, { result: scan }) => sum + scan.passed, 0);
        const failing = fresh.length > 0 || fixed.length > 0 || this.broken.length > 0 || status === 'failed';
        const icon = failing ? '❌' : known.length ? '⚠️' : '✅';
        const verdict = fresh.length ? plural(fresh.length, 'new issue')
            : this.broken.length || status === 'failed' ? 'checks did not run cleanly'
                : fixed.length ? 'baseline out of date'
                    : known.length ? 'no new issue, known debt remains' : 'no issue found';

        const lines: string[] = [
            `## ♿ Accessibility report ${icon} ${verdict}`,
            '',
            `WCAG 2.2 AA · axe-core with keyboard and reflow checks · ${plural(scans.length, 'scan')} over ${new Set(scans.map(({ result: scan }) => scan.state)).size} states, desktop and 320 px`,
            '',
            '| New (fails CI) | Known debt | Fixed | To review by hand | Checks passed |',
            '|---:|---:|---:|---:|---:|',
            `| ${fresh.length} | ${known.length} | ${fixed.length} | ${reviewCount} | ${passed} |`,
            '',
        ];

        if (this.broken.length) {
            lines.push('### ❌ Checks that could not run', '', ...this.broken.map((line) => `- ${line}`), '');
        }
        if (fresh.length) {
            lines.push('### ❌ New issues', '', 'Fix these. They are not in `test/a11y/baseline.json`, so they fail CI.', '');
            lines.push(...this.grouped(fresh, false));
        }
        if (fixed.length) {
            lines.push(
                '### 🎉 Fixed',
                '',
                'Run `corepack yarn@4.18.0 test:a11y:baseline` in `control_panel/` and commit `test/a11y/baseline.json`: the baseline only shrinks.',
                '',
                '<details><summary>Entries to remove</summary>',
                '',
                ...fixed.map((entry) => `- ${code(entry)}`),
                '',
                '</details>',
                '',
            );
        }
        if (moved) {
            lines.push(
                `${plural(moved, 'known issue')} moved to another element (the layout changed): refresh the baseline with \`corepack yarn@4.18.0 test:a11y:baseline\`.`,
                '',
            );
        }
        if (known.length) {
            lines.push(`<details><summary>Known debt: ${plural(known.length, 'issue')} in the baseline</summary>`, '', ...this.grouped(known, true), '</details>', '');
        }
        if (toReview.length) {
            lines.push(`<details><summary>To review by hand: ${reviewCount}</summary>`, '');
            const byRule = new Map<string, { issue: Issue; states: Set<string>; targets: Set<string> }>();
            for (const { issue, scan } of toReview) {
                const group = byRule.get(issue.rule) ?? { issue, states: new Set(), targets: new Set() };
                group.states.add(`${scan.state} (${scan.project})`);
                issue.targets.forEach((target) => group.targets.add(target));
                byRule.set(issue.rule, group);
            }
            for (const { issue, states, targets } of byRule.values()) {
                lines.push(`- **${issue.rule}** ${this.criteria(issue)}: ${issue.help} · [how to fix](${issue.helpUrl})`);
                lines.push(`  - ${plural(targets.size, 'element')} in ${[...states].slice(0, 6).join(', ')}${states.size > 6 ? ', …' : ''}`);
            }
            lines.push('', '</details>', '');
        }
        lines.push('<details><summary>Scans</summary>', '', '| State | Viewport | Check | New | Known | To review | Passed |', '|---|---|---|---:|---:|---:|---:|');
        const freshByScan = this.countBy(fresh);
        const knownByScan = this.countBy(known);
        for (const { result: scan, outcome } of [...scans].sort((a, b) => a.result.state.localeCompare(b.result.state) || a.result.project.localeCompare(b.result.project))) {
            const key = scanKey(scan.project, scan.state, scan.check);
            const mark = outcome === 'flaky' ? ' (flaky)' : '';
            const review = scan.toReview.reduce((sum, issue) => sum + issue.targets.length, 0);
            lines.push(`| ${scan.state}${mark} | ${scan.project} | ${scan.check} | ${freshByScan.get(key) ?? 0} | ${knownByScan.get(key) ?? 0} | ${review} | ${scan.passed} |`);
        }
        lines.push('', '</details>', '');
        lines.push(
            '<details><summary>Not checked automatically: review by hand before release</summary>',
            '',
            'Automated checks find about a third of WCAG failures. A WCAG 2.2 AA claim also needs:',
            '',
            ...MANUAL_CHECKS.map(([criteria, text]) => `- [ ] **${criteria}** ${text}`),
            '',
            '</details>',
        );

        let markdown = lines.join('\n');
        if (markdown.length > SUMMARY_LIMIT) {
            markdown = `${markdown.slice(0, SUMMARY_LIMIT)}\n\n…cut here: the full report is in the \`accessibility-report\` artifact.\n`;
        }
        return `${markdown}\n`;
    }

    /** Findings grouped by rule, each with its elements and where it shows. */
    private grouped(findings: Finding[], compact: boolean): string[] {
        const byRule = new Map<string, Finding[]>();
        for (const finding of findings) byRule.set(finding.issue.rule, [...(byRule.get(finding.issue.rule) ?? []), finding]);
        const lines: string[] = [];
        for (const [rule, group] of [...byRule].sort((a, b) => b[1].length - a[1].length)) {
            const { issue } = group[0];
            lines.push(`- **${rule}** ${this.criteria(issue)}${issue.impact ? ` · ${issue.impact}` : ''}: ${issue.help} · [how to fix](${issue.helpUrl})`);
            const byTarget = new Map<string, Set<string>>();
            for (const { target, scan } of group) byTarget.set(target, (byTarget.get(target) ?? new Set()).add(`${scan.state} (${scan.project})`));
            const shown = [...byTarget].slice(0, compact ? 5 : 20);
            for (const [target, where] of shown) {
                lines.push(`  - ${code(target)} in ${[...where].slice(0, 4).join(', ')}${where.size > 4 ? `, +${where.size - 4}` : ''}`);
            }
            if (byTarget.size > shown.length) lines.push(`  - …and ${byTarget.size - shown.length} more`);
        }
        lines.push('');
        return lines;
    }

    private criteria(issue: Issue): string {
        return issue.criteria.length ? `(SC ${issue.criteria.join(', ')})` : '';
    }

    private countBy(findings: Finding[]): Map<string, number> {
        const counts = new Map<string, number>();
        for (const { scan } of findings) {
            const key = scanKey(scan.project, scan.state, scan.check);
            counts.set(key, (counts.get(key) ?? 0) + 1);
        }
        return counts;
    }

    /** The same report as a standalone page, for the artifact. */
    private html(markdown: string): string {
        const inline = (text: string) => escapeHtml(text)
            .replace(/`([^`]+)`/g, '<code>$1</code>')
            .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
            .replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g, '<a href="$2">$1</a>');
        const body: string[] = [];
        let table: string[][] | null = null;
        const flushTable = () => {
            if (!table) return;
            const [head, , ...rows] = table;
            body.push(`<table><thead><tr>${head.map((cell) => `<th>${inline(cell)}</th>`).join('')}</tr></thead><tbody>${rows.map((row) => `<tr>${row.map((cell) => `<td>${inline(cell)}</td>`).join('')}</tr>`).join('')}</tbody></table>`);
            table = null;
        };
        for (const line of markdown.split('\n')) {
            if (line.startsWith('|')) {
                (table ??= []).push(line.slice(1, -1).split('|').map((cell) => cell.trim()));
                continue;
            }
            flushTable();
            if (line.startsWith('<details>') || line.startsWith('</details>')) body.push(line.replace(/<summary>(.*)<\/summary>/, (_, text) => `<summary>${escapeHtml(text)}</summary>`));
            else if (line.startsWith('### ')) body.push(`<h3>${inline(line.slice(4))}</h3>`);
            else if (line.startsWith('## ')) body.push(`<h1>${inline(line.slice(3))}</h1>`);
            else if (line.startsWith('  - ')) body.push(`<p class="sub">${inline(line.slice(4))}</p>`);
            else if (line.startsWith('- [ ] ')) body.push(`<p class="item"><input type="checkbox" aria-label="Reviewed"> ${inline(line.slice(6))}</p>`);
            else if (line.startsWith('- ')) body.push(`<p class="item">${inline(line.slice(2))}</p>`);
            else if (line.trim()) body.push(`<p>${inline(line)}</p>`);
        }
        flushTable();
        return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Control panel accessibility report</title>
<style>
:root { color-scheme: light dark; --bg: #ffffff; --fg: #1b1b1b; --muted: #555; --line: #d0d0d0; --link: #0b57d0; }
@media (prefers-color-scheme: dark) { :root { --bg: #151515; --fg: #ececec; --muted: #b5b5b5; --line: #3a3a3a; --link: #8ab4f8; } }
body { background: var(--bg); color: var(--fg); font: 16px/1.5 system-ui, sans-serif; max-width: 72rem; margin: 0 auto; padding: 1rem; }
a { color: var(--link); }
a:focus-visible, summary:focus-visible, input:focus-visible { outline: 3px solid var(--link); outline-offset: 2px; }
code { font-size: 0.875em; word-break: break-all; }
table { border-collapse: collapse; width: 100%; display: block; overflow-x: auto; }
th, td { border: 1px solid var(--line); padding: 0.25rem 0.5rem; text-align: left; }
summary { cursor: pointer; font-weight: 600; margin: 1rem 0 0.5rem; }
.item { margin: 0.5rem 0 0.125rem; }
.sub { margin: 0 0 0 1.5rem; color: var(--muted); }
</style>
</head>
<body>
<main>
${body.join('\n')}
</main>
</body>
</html>
`;
    }
}
