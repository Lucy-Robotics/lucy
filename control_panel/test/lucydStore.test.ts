import { test } from 'node:test';
import assert from 'node:assert/strict';
import { applyEvent, applyModules, applyStatus, findUnit, initialUnitsView, isUnknownUnitEvent, type UnitsView } from '../src/Services/lucyd/store.ts';
import type { ModuleInfo } from '../src/Services/lucyd/types.ts';

const modules: ModuleInfo[] = [
    {
        id: 'demo',
        module_type: 'core',
        path: 'demo',
        units: [
            { name: 'demo.svc', module: 'demo', kind: 'service', state: 'inactive', template: false },
            { name: 'demo.timer', module: 'demo', kind: 'timer', state: 'inactive', template: false },
        ],
    },
    {
        id: 'panel',
        module_type: 'core',
        path: 'control_panel',
        units: [{ name: 'panel.dev', module: 'panel', kind: 'service', state: 'active', template: false }],
    },
];

test('applyModules stores the list and clears the reload flag', () => {
    const view: UnitsView = { ...initialUnitsView, reloaded: true };
    const next = applyModules(view, modules);
    assert.equal(next.modules, modules);
    assert.equal(next.reloaded, false);
});

test('a state event updates only the matching unit', () => {
    const view = applyModules(initialUnitsView, modules);
    const next = applyEvent(view, { event: 'state', unit: 'demo.svc', state: 'activating', job: 'start' });
    assert.equal(findUnit(next, 'demo.svc')?.state, 'activating');
    assert.equal(findUnit(next, 'demo.svc')?.job, 'start');
    assert.equal(findUnit(next, 'demo.timer')?.state, 'inactive');
    assert.equal(findUnit(next, 'panel.dev')?.state, 'active');
    // The previous view is untouched.
    assert.equal(findUnit(view, 'demo.svc')?.state, 'inactive');
});

test('reloaded sets the flag and shutting_down sets its own', () => {
    const view = applyModules(initialUnitsView, modules);
    const reloaded = applyEvent(view, { event: 'reloaded' });
    assert.equal(reloaded.reloaded, true);
    const down = applyEvent(reloaded, { event: 'shutting_down' });
    assert.equal(down.shuttingDown, true);
    assert.equal(down.phase, 'shutting_down');
    // A fresh list after a reload clears the flag again.
    assert.equal(applyModules(down, modules).reloaded, false);
});

test('applyStatus only changes the status', () => {
    const view = applyModules(initialUnitsView, modules);
    const next = applyStatus(view, 'unreachable');
    assert.equal(next.status, 'unreachable');
    assert.equal(next.modules, modules);
});

test('findUnit returns undefined for unknown units', () => {
    const view = applyModules(initialUnitsView, modules);
    assert.equal(findUnit(view, 'nope'), undefined);
});

test('a state event for an unknown unit is flagged so the caller refetches the list', () => {
    const view = applyModules(initialUnitsView, modules);
    const fresh = { event: 'state', unit: 'core.rosbridge@arm', state: 'activating', job: 'start' } as const;
    assert.equal(isUnknownUnitEvent(view, fresh), true);
    // applyEvent alone cannot show it: the list is unchanged until the refetch.
    assert.equal(findUnit(applyEvent(view, fresh), 'core.rosbridge@arm'), undefined);
    assert.equal(isUnknownUnitEvent(view, { event: 'state', unit: 'demo.svc', state: 'active' }), false);
    assert.equal(isUnknownUnitEvent(view, { event: 'reloaded' }), false);
});
