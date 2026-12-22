import { test } from 'node:test';
import assert from 'node:assert/strict';
import { pacedSender } from '../pacedSender.ts';

test('a change leaves at once, a burst at most every 16 ms, and silence every 50 ms', (t) => {
    t.mock.timers.enable({ apis: ['setTimeout'] });
    let time = 0;
    const sent: number[] = [];
    const sender = pacedSender(() => sent.push(time), () => time);
    const wait = (ms: number) => { for (let i = 0; i < ms; i++) { time++; t.mock.timers.tick(1); } };
    wait(30);
    sender.changed();
    assert.deepEqual(sent, [0, 30]);
    for (let i = 0; i < 16; i++) { wait(1); sender.changed(); }
    assert.deepEqual(sent, [0, 30, 46]);
    wait(70);
    assert.deepEqual(sent, [0, 30, 46, 62, 112]);
    sender.stop();
    wait(100);
    assert.equal(sent.length, 5);
});
