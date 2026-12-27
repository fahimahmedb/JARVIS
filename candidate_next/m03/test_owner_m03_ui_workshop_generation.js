'use strict';
// Runnable candidate tests for owner_m03_ui_workshop_generation.js (node --test).
// Deterministic: no network, no timers, no user data. Deferred promises control order.

const test = require('node:test');
const assert = require('node:assert/strict');

const { createWorkshopController, LABELS, OUTCOME } = require('./owner_m03_ui_workshop_generation.js');

function deferred() {
  let resolve, reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = err => rej(err); });
  return { promise, resolve, reject };
}

function fakeView() {
  const view = {
    paints: [],
    errors: [],
    controls: [],
    renderTrials(trials) { view.paints.push(trials); },
    renderError(message) { view.errors.push(message); },
    setControlsDisabled(disabled) { view.controls.push(disabled); },
    lastTrials() { return view.paints[view.paints.length - 1]; },
    lastError() { return view.errors[view.errors.length - 1]; },
  };
  return view;
}

const TRIAL_A = Object.freeze({ id: 'a'.repeat(32), target: 'bilan', auto: false, created: 1, status: 'queued', events: ['queued'] });
const TRIAL_LIVE = Object.freeze({ id: 'b'.repeat(32), target: 'suite', auto: true, created: 2, status: 'live', events: ['queued', 'live'] });

function setup(apiBody) {
  const calls = [];
  const view = fakeView();
  const controller = createWorkshopController({
    ids: (() => { let n = 100; return () => (++n).toString(16).padStart(32, '0'); })(),
    view,
    api: async (body) => {
      calls.push(body);
      return apiBody(body, calls.length);
    },
  });
  return { controller, view, calls };
}

// ---------------------------------------------------------------- nominal path

test('nominal: start mutation is submitted once and paints authoritative labels', async () => {
  const { controller, view, calls } = setup(async () => ({ trials: [TRIAL_A] }));
  controller.openModal();
  const id = 'c'.repeat(32);
  const result = await controller.submitMutation({ action: 'start', target: 'bilan', id, auto: false });
  assert.equal(result.submitted, true);
  assert.equal(result.displayed, true);
  assert.equal(calls.length, 1);
  assert.deepEqual(calls[0], { action: 'start', target: 'bilan', id, auto: false });
  // explicit mutation receipt identity
  const receipt = controller.receiptOf(id);
  assert.equal(receipt.mutation_id, id);
  assert.match(receipt.request_id, /^[a-f0-9]{32}$/);
  assert.notEqual(receipt.request_id, id);
  assert.equal(receipt.generation, controller.currentGeneration());
  assert.equal(receipt.state, 'settled');
  assert.equal(receipt.outcome, OUTCOME.APPLIED);
  assert.equal(receipt.attempts, 1);
  // label fidelity: queued -> En attente, never inferred from anything else
  const painted = view.lastTrials();
  assert.equal(painted.length, 1);
  assert.equal(painted[0].label, LABELS.queued);
  assert.equal(painted[0].target_label, 'Bilan');
  assert.equal(view.lastError(), '');
});

test('nominal: mutation actions publish/undo/cancel carry trial ids and paint live state', async () => {
  const { controller, view, calls } = setup(async (body) => ({
    trials: [body.action === 'undo' ? { ...TRIAL_LIVE, status: 'rolled_back' } : TRIAL_LIVE],
  }));
  controller.openModal();
  await controller.submitMutation({ action: 'publish', id: TRIAL_LIVE.id });
  assert.equal(view.lastTrials()[0].label, LABELS.live);
  await controller.submitMutation({ action: 'undo', id: TRIAL_LIVE.id });
  assert.equal(view.lastTrials()[0].label, LABELS.rolled_back);
  assert.deepEqual(calls.map(c => c.action), ['publish', 'undo']);
  assert.equal(controller.listReceipts().length, 2);
});

// ------------------------------------------- acceptance 1: generation ownership

test('acceptance 1: late generation A response cannot paint reopened modal B', async () => {
  const gateA = deferred();
  let first = true;
  const { controller, view } = setup(async () => {
    if (first) { first = false; return gateA.promise; }
    return { trials: [TRIAL_LIVE] };
  });
  controller.openModal();                       // generation A
  const genA = controller.currentGeneration();
  const idA = 'd'.repeat(32);
  const pending = controller.submitMutation({ action: 'start', target: 'bilan', id: idA, auto: false });
  controller.closeModal();
  controller.openModal();                       // generation B
  const genB = controller.currentGeneration();
  assert.ok(genB > genA);
  // B reads authoritative current data while A is still unsettled
  const refreshed = await controller.refresh();
  assert.equal(refreshed.displayed, true);
  assert.equal(view.lastTrials()[0].status, 'live');
  // A settles late
  gateA.resolve({ trials: [{ ...TRIAL_A, status: 'building' }] });
  const resultA = await pending;
  assert.equal(resultA.reason, 'STALE');
  assert.equal(resultA.displayed, false);
  assert.equal(resultA.receipt.outcome, OUTCOME.STALE);
  // B's view still shows B's authoritative data, not A's stale payload
  assert.equal(view.lastTrials()[0].status, 'live');
  assert.equal(view.lastTrials()[0].id, TRIAL_LIVE.id);
});

test('acceptance 1: late generation A error cannot write into B error line', async () => {
  const gateA = deferred();
  let first = true;
  const { controller, view } = setup(async () => {
    if (first) { first = false; return gateA.promise; }
    return { trials: [] };
  });
  controller.openModal();
  const pending = controller.submitMutation({ action: 'cancel', id: TRIAL_A.id });
  controller.closeModal();
  controller.openModal();
  await controller.refresh();
  assert.equal(view.lastError(), '');
  gateA.reject(new Error('panne réseau de A'));
  const resultA = await pending;
  assert.equal(resultA.receipt.outcome, OUTCOME.STALE);
  assert.equal(view.lastError(), '');            // nothing of A leaked into B
});

test('acceptance 1: late finally for A cannot re-enable controls owned by B', async () => {
  const gateA = deferred();
  const gateB = deferred();
  let step = 0;
  const { controller, view } = setup(async () => {
    step += 1;
    if (step === 1) return gateA.promise;
    if (step === 2) return gateB.promise;
    return { trials: [] };
  });
  controller.openModal();
  const pendingA = controller.submitMutation({ action: 'publish', id: TRIAL_LIVE.id });
  controller.closeModal();
  controller.openModal();
  const pendingB = controller.submitMutation({ action: 'cancel', id: TRIAL_A.id });
  assert.equal(controller.controlsDisabled(), true);   // owned by B
  gateA.resolve({ trials: [TRIAL_A] });                // A settles first
  await pendingA;
  // A's finally must not clear B's ownership
  assert.equal(controller.controlsDisabled(), true);
  gateB.resolve({ trials: [] });
  await pendingB;
  assert.equal(controller.controlsDisabled(), false);
  assert.equal(view.controls[view.controls.length - 1], false);
});

test('acceptance 1: new modal generation B remains eligible after A settles', async () => {
  const gateA = deferred();
  let first = true;
  const { controller, view } = setup(async () => {
    if (first) { first = false; return gateA.promise; }
    return { trials: [TRIAL_LIVE] };
  });
  controller.openModal();
  const pending = controller.submitMutation({ action: 'start', target: 'suite', id: 'f'.repeat(32), auto: true });
  controller.closeModal();
  controller.openModal();
  gateA.resolve({ trials: [TRIAL_A] });
  await pending;
  const after = await controller.refresh();
  assert.equal(after.displayed, true);
  assert.equal(view.lastTrials()[0].status, 'live');
});

// --------------------------------- acceptance 2: single mutation id, no replay

test('acceptance 2: double click submits exactly one mutation id', async () => {
  const { controller, calls } = setup(async () => ({ trials: [TRIAL_A] }));
  controller.openModal();
  const id = '1'.repeat(32);
  const change = { action: 'start', target: 'bilan', id, auto: false };
  const first = await controller.submitMutation(change);
  const second = await controller.submitMutation(change);
  const third = await controller.submitMutation(change);
  assert.equal(first.submitted, true);
  assert.equal(second.submitted, false);
  assert.equal(second.reason, 'DUPLICATE');
  assert.equal(third.submitted, false);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].id, id);
  assert.equal(second.receipt.mutation_id, id);
  assert.equal(second.receipt.attempts, 1);
});

test('acceptance 2: close/reopen is neither cancellation nor repeat of the mutation', async () => {
  const gateA = deferred();
  let first = true;
  const { controller, calls } = setup(async () => {
    if (first) { first = false; return gateA.promise; }
    return { trials: [] };
  });
  controller.openModal();
  const id = '2'.repeat(32);
  const pending = controller.submitMutation({ action: 'start', target: 'bilan', id, auto: false });
  const closing = controller.closeModal();
  assert.deepEqual(closing.cancelledMutations, []);   // closure cancels nothing
  const reopened = controller.openModal();
  assert.equal(reopened.opened, true);
  gateA.resolve({ trials: [TRIAL_A] });
  await pending;
  assert.equal(calls.length, 1);                      // never repeated
  assert.equal(controller.receiptOf(id).attempts, 1);
  // resubmitting the same id after settle is still refused
  const again = await controller.submitMutation({ action: 'start', target: 'bilan', id, auto: false });
  assert.equal(again.submitted, false);
  assert.equal(again.reason, 'DUPLICATE');
  assert.equal(calls.length, 1);
});

test('acceptance 2: unknown response is reported unknown and never auto replayed', async () => {
  let calls = 0;
  const view = fakeView();
  const controller = createWorkshopController({
    view,
    api: async () => { calls += 1; throw new Error('socket hang up'); },
  });
  controller.openModal();
  const id = '3'.repeat(32);
  const result = await controller.submitMutation({ action: 'publish', id });
  assert.equal(result.submitted, true);
  assert.equal(result.receipt.outcome, OUTCOME.UNKNOWN);
  assert.equal(result.receipt.state, 'settled');
  assert.match(view.lastError(), /indéterminé/i);
  assert.match(view.lastError(), /Aucun renvoi automatique/);
  assert.equal(calls, 1);
  // no timer fires, no background retry: a second explicit submit is refused
  const again = await controller.submitMutation({ action: 'publish', id });
  assert.equal(again.reason, 'UNKNOWN_PENDING');
  assert.equal(calls, 1);
});

test('acceptance 2: replay is explicit owner action and issues a new identity', async () => {
  const view = fakeView();
  let served = 0;
  const controller = createWorkshopController({
    ids: (() => { let n = 500; return () => (++n).toString(16).padStart(32, '0'); })(),
    view,
    api: async () => { served += 1; return { trials: [TRIAL_A] }; },
  });
  controller.openModal();
  const id = '4'.repeat(32);
  await controller.submitMutation({ action: 'cancel', id: TRIAL_A.id });
  // negative guard: an unknown outcome is required before any retry
  assert.deepEqual(controller.replay('9'.repeat(32)), { ok: false, reason: 'UNKNOWN_MUTATION' });
  const failing = createWorkshopController({ view, api: async () => { throw new Error('perdu'); } });
  failing.openModal();
  const id2 = '5'.repeat(32);
  await failing.submitMutation({ action: 'cancel', id: id2 });
  assert.equal(failing.receiptOf(id2).outcome, OUTCOME.UNKNOWN);
  assert.equal(failing.replay(id2).ok, true);
  assert.equal(failing.receiptOf(id2), null);         // new identity required for the retry
  assert.equal(served, 1);                            // the healthy controller was untouched
});

// ------------------------------------------ acceptance 3: refresh-latest + labels

test('acceptance 3: only the newest refresh paints (out-of-order responses)', async () => {
  const gates = [deferred(), deferred()];
  let step = 0;
  const { controller, view } = setup(async () => {
    const gate = gates[step++];
    return gate.promise;
  });
  controller.openModal();
  const slow = controller.refresh();     // request 1, slow
  const fast = controller.refresh();     // request 2, newest
  gates[1].resolve({ trials: [TRIAL_LIVE] });
  assert.equal((await fast).displayed, true);
  gates[0].resolve({ trials: [TRIAL_A] });   // stale refresh resolves late
  const late = await slow;
  assert.equal(late.displayed, false);
  assert.equal(late.reason, 'SUPERSEDED');
  assert.equal(view.lastTrials()[0].status, 'live');  // not overwritten by the older read
});

test('acceptance 3: labels match authoritative states, closure infers nothing', async () => {
  const { controller, view } = setup(async () => ({
    trials: [
      { ...TRIAL_A, status: 'cancelled' },
      { ...TRIAL_LIVE, status: 'revoked' },
      { id: '6'.repeat(32), target: 'preuves', auto: false, created: 3, status: 'rolled_back' },
    ],
  }));
  controller.openModal();
  await controller.refresh();
  const painted = view.lastTrials();
  assert.deepEqual(painted.map(t => t.label), [LABELS.cancelled, LABELS.revoked, LABELS.rolled_back]);
  assert.deepEqual(painted.map(t => t.target_label), ['Bilan', 'Prochaine action', 'Critères et preuves']);
  controller.closeModal();
  // closing the modal must not produce any cancelled/revoked/rolled_back claim
  assert.equal(view.lastTrials().length, 0);
  assert.deepEqual(controller.listReceipts().map(r => r.outcome), []);
});

test('acceptance 3: an unknown response never maps to a terminal label', async () => {
  const view = fakeView();
  const controller = createWorkshopController({
    view,
    api: async () => { throw Object.assign(new Error('perdu'), { http: 504 }); },
  });
  controller.openModal();
  const id = '7'.repeat(32);
  const result = await controller.submitMutation({ action: 'undo', id });
  assert.equal(result.receipt.outcome, OUTCOME.UNKNOWN);
  // nothing painted at all: no label may be invented from the modal state
  assert.equal(view.lastTrials().length, 0);
  assert.doesNotMatch(view.lastError() || '', /Annulée|Révoquée|Version précédente restaurée/);
});

test('acceptance 3: unknown authoritative status renders as unknown, not as a guess', async () => {
  const { controller, view } = setup(async () => ({ trials: [{ ...TRIAL_A, status: 'weird_state' }] }));
  controller.openModal();
  await controller.refresh();
  assert.equal(view.lastTrials()[0].label, 'État inconnu');
  assert.equal(view.lastTrials()[0].status, 'weird_state');
});

// ------------------------------------------------------------- negative guards

test('negative: mutations while closed are refused without touching the transport', async () => {
  const { controller, calls } = setup(async () => ({ trials: [] }));
  const refused = await controller.submitMutation({ action: 'start', target: 'bilan', id: '8'.repeat(32), auto: false });
  assert.equal(refused.submitted, false);
  assert.equal(refused.reason, 'CLOSED');
  assert.equal(refused.receipt, null);
  controller.openModal();
  controller.closeModal();
  const afterClose = await controller.submitMutation({ action: 'cancel', id: TRIAL_A.id });
  assert.equal(afterClose.reason, 'CLOSED');
  assert.equal(calls.length, 0);
});

test('negative: invalid action, invalid mutation id and malformed body are refused', async () => {
  const { controller, calls } = setup(async () => ({ trials: [] }));
  controller.openModal();
  for (const change of [
    { action: 'drop', id: 'a'.repeat(32) },
    { action: 'start', target: 'bilan', id: 'XYZ', auto: false },
    { action: 'start', target: 'inconnu', id: 'a'.repeat(32), auto: false },
    { action: 'publish' },
    null,
    'start',
  ]) {
    const refused = await controller.submitMutation(change);
    assert.equal(refused.submitted, false, JSON.stringify(change));
    assert.equal(refused.reason, 'INVALID');
    assert.equal(refused.receipt, null);
  }
  assert.equal(calls.length, 0);
  assert.equal(controller.listReceipts().length, 0);
});

test('negative: a rejected mutation keeps the server message and is not unknown', async () => {
  const { controller, view } = setup(async () => {
    throw Object.assign(new Error('Une évaluation est déjà en cours'), { http: 409 });
  });
  controller.openModal();
  const result = await controller.submitMutation({ action: 'start', target: 'bilan', id: '0'.repeat(32), auto: false });
  assert.equal(result.receipt.outcome, OUTCOME.REJECTED);
  assert.equal(view.lastError(), 'Une évaluation est déjà en cours');
  assert.equal(controller.replay('0'.repeat(32)).ok, false);   // rejected is not replayable
  assert.equal(controller.replay('0'.repeat(32)).reason, 'NOT_UNKNOWN');
});

test('negative: refresh while closed and refresh after close do not paint', async () => {
  const { controller, calls, view } = setup(async () => ({ trials: [TRIAL_A] }));
  const before = await controller.refresh();
  assert.equal(before.displayed, false);
  assert.equal(before.reason, 'CLOSED');
  controller.openModal();
  const gate = deferred();
  const view2 = view;
  const c2 = createWorkshopController({ view: view2, api: () => gate.promise });
  c2.openModal();
  const pending = c2.refresh();
  c2.closeModal();
  gate.resolve({ trials: [TRIAL_A] });
  const late = await pending;
  assert.equal(late.displayed, false);
  assert.equal(calls.length, 0);
});

test('negative: refresh failure reports unknown data and changes no trial state', async () => {
  const view = fakeView();
  const controller = createWorkshopController({
    view,
    api: async () => { throw new Error('panne'); },
  });
  controller.openModal();
  const result = await controller.refresh();
  assert.equal(result.displayed, false);
  assert.equal(result.reason, 'UNKNOWN');
  assert.match(view.lastError(), /indisponibles/);
  assert.equal(view.lastTrials().length, 0);
});

test('negative: a payload without trials is not displayed as authoritative data', async () => {
  const { controller, view } = setup(async () => ({ unexpected: true }));
  controller.openModal();
  const result = await controller.submitMutation({ action: 'cancel', id: TRIAL_A.id });
  assert.equal(result.displayed, false);
  assert.equal(view.lastTrials().length, 0);
  const refresh = await controller.refresh();
  assert.equal(refresh.displayed, false);
});

test('negative: mutation receipt identities are unique per mutation', async () => {
  const { controller } = setup(async () => ({ trials: [] }));
  controller.openModal();
  await controller.submitMutation({ action: 'publish', id: TRIAL_LIVE.id });
  await controller.submitMutation({ action: 'undo', id: TRIAL_LIVE.id });
  const receipts = controller.listReceipts();
  assert.equal(receipts.length, 2);
  assert.notEqual(receipts[0].request_id, receipts[1].request_id);
  // the exact mutation id is the server-side trial id (live contract), preserved verbatim
  assert.equal(receipts[0].mutation_id, TRIAL_LIVE.id);
  assert.equal(receipts[1].mutation_id, TRIAL_LIVE.id);
  assert.deepEqual(receipts.map(r => r.action), ['publish', 'undo']);
  assert.ok(Object.isFrozen(receipts[0]));   // receipts are immutable evidence records
});
