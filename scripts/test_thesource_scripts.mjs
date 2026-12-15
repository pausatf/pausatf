// Run with node --test scripts/test_thesource_scripts.mjs.
import assert from 'node:assert/strict';
import test from 'node:test';

const theme = new URL('../ansible/roles/wordpress/files/TheSource/', import.meta.url);

test('jQuery Easing 1.3 curves retain their direction, offset and scale', async () => {
    const originalSwing = x => x;
    const easing = { swing: originalSwing };
    globalThis.jQuery = { easing };
    await import(new URL('includes/page_templates/js/jquery.easing-1.3.pack.js', theme));
    assert.equal(easing.jswing, originalSwing);
    assert.equal(easing.def, 'easeOutQuad');

    // Reference progress at 30% of the duration, sampled from the shipped plugin.
    const samples = {
        Quad: [0.09, 0.51, 0.18],
        Cubic: [0.027, 0.657, 0.108],
        Quart: [0.0081, 0.7599, 0.0648],
        Quint: [0.00243, 0.83193, 0.03888],
        Sine: [0.108993475812, 0.453990499740, 0.206107373854],
        Expo: [0.0078125, 0.875, 0.03125],
        Circ: [0.046060798583, 0.714142842854, 0.1],
        Elastic: [-0.00390625, 0.875, 0.023938888847],
        Back: [-0.08019954, 0.90713226, -0.078833484],
        Bounce: [0.069375, 0.680625, 0.045],
    };
    for (const [name, expected] of Object.entries(samples)) {
        for (const [index, direction] of ['In', 'Out', 'InOut'].entries()) {
            easing.def = 'ease' + direction + name;
            for (const [time, value] of [[0, 8], [30, 8 - 5 * expected[index]], [100, 3]]) {
                const actual = easing.swing(time / 100, time, 8, -5, 100);
                assert.ok(Math.abs(actual - value) < 1e-9, easing.def + ' at ' + time);
            }
        }
    }
});

test('frame resolution handles a top page, nested frames and inaccessible parents', async () => {
    const top = {};
    top.document = {};
    top.top = top;
    top.parent = top;
    const child = { top, parent: top };
    const nested = { top, parent: child };
    const isolated = { top: { get document() { throw new Error('Cross-origin frame'); } } };
    const cases = [
        [top, top, false],
        [child, top, false],
        [isolated, isolated, false],
        [child, child, true],
        [nested, child, true],
    ];
    for (const [index, [frame, expected, cypress]] of cases.entries()) {
        top.__Cypress__ = cypress;
        frame.self = frame;
        globalThis.window = frame;
        const helpers = await import(new URL('core/admin/js/frame-helpers.js?case=' + index, theme));
        assert.equal(helpers.top_window, expected);
        assert.equal(helpers.is_iframe, expected !== frame);
    }
});

test('rollback uses a fallback message without losing the retry decision', async () => {
    let request;
    let modal;
    const element = {
        ready() {},
        append() { return this; },
        html(value) {
            if (value === undefined) return modal;
            modal = value;
            return this;
        },
    };
    const jquery = () => element;
    jquery.ajax = options => { request = options; };
    globalThis.jQuery = jquery;
    globalThis.document = {};
    globalThis.etCore = { modalContent() {} };
    globalThis.window = { etCore };
    globalThis.etCoreVersionRollbackI18n = { unknownError: 'Unknown error' };
    await import(new URL('core/admin/js/version-rollback.js', theme));

    const rollback = etCore.versionRollback;
    let removed;
    rollback.removeActions = () => { removed = true; };
    rollback.disableActions = () => {};
    const timer = globalThis.setTimeout;
    try {
        globalThis.setTimeout = callback => callback();
        for (const [data, message, permanent] of [
            [undefined, 'Unknown error', false],
            [{ error: 'Retry' }, 'Retry', false],
            [{ error: '', errorIsUnrecoverable: true }, 'Unknown error', true],
            [{ error: 'Unavailable', errorIsUnrecoverable: true }, 'Unavailable', true],
        ]) {
            removed = false;
            modal = undefined;
            rollback.rollback('/local');
            request.error({ responseJSON: { data } });
            assert.equal(modal, message);
            assert.equal(removed, permanent);
        }
    } finally {
        globalThis.setTimeout = timer;
    }
});
