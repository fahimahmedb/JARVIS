'use strict';
// M03 candidate — workshop mutation lifecycle correlation (DEV_CANDIDATE_ONLY).
// Deterministic command/view adapter for the /workshop modal of deploy/conversation/app.js.
//
// Contract reused from the live code (no new API invented):
//   POST /workshop {action:'start', target, id: <32 hex>, auto} -> {trials:[trial]}
//   POST /workshop {action:'publish'|'undo'|'cancel', id: trialId}   -> {trials:[trial]}
//   GET  /workshop (change == null, refresh)                        -> {trials:[trial]}
//   trial = {id, target, auto, created, status, reason?, report?, events?}
//   authoritative status set = queued|building|testing|staging|ready|live|
//                              revoked|rolled_back|interrupted|cancelled|rejected
//
// Guarantees implemented here (the acceptance criteria):
//   G1  Generation ownership: every request is stamped with the modal generation that
//       issued it. A response or `finally` belonging to generation A can never paint
//       generation B's view, never touch B's error line and never re-enable B's controls.
//       Generation B stays eligible to read authoritative current data after A settles.
//   G2  Mutation receipts: each mutation carries an explicit receipt identity
//       (mutation id + request id + generation). At most one request per mutation id is
//       ever handed to the transport, so a double click submits exactly one id. Closing
//       and reopening the modal is not a cancellation and never repeats a mutation.
//       A response that is lost or unattributable is reported as UNKNOWN and never replayed.
//   G3  Refresh-latest: overlapping refreshes resolve in request order; only the newest
//       refresh of the live generation is displayed ("refresh-latest, no stale overwrite").
//   G4  Label fidelity: labels come from the authoritative trial.status only. Modal
//       closure, cancellation of the view or an unknown response never implies
//       cancelled/revoked/rolled_back.

const TARGETS = Object.freeze({ bilan: 'Bilan', suite: 'Prochaine action', preuves: 'Critères et preuves' });

// Display labels keyed by the *authoritative* server status (mirrors app.js labels).
const LABELS = Object.freeze({
  queued: 'En attente',
  building: 'Proposition de Qwen',
  testing: 'Évaluation',
  staging: 'Préproduction',
  ready: 'Prête à activer',
  live: 'En service',
  revoked: 'Révoquée',
  rolled_back: 'Version précédente restaurée',
  interrupted: 'Interrompue',
  cancelled: 'Annulée',
  rejected: 'Refusée',
});

const MUTATION_ACTIONS = Object.freeze(['start', 'publish', 'undo', 'cancel']);
const MUTATION_ID = /^[a-f0-9]{32}$/;

const OUTCOME = Object.freeze({
  APPLIED: 'applied',
  REJECTED: 'rejected',
  UNKNOWN: 'unknown',
  SUPERSEDED: 'superseded',
  STALE: 'stale_generation',
});

function defaultIds() {
  // Deterministic counter-based ids so tests observe exact identities.
  let n = 0;
  return () => (++n).toString(16).padStart(32, '0');
}

/**
 * @param {object} options
 * @param {(body: object|null) => Promise<{trials: Array}>} options.api
 *        Transport. body === null means refresh (GET /workshop). Never the network here.
 * @param {object} options.view  Rendered surface with the same element contract as app.js.
 * @param {() => string} [options.ids]  Mutation id source (32 lowercase hex chars).
 */
function createWorkshopController(options) {
  const api = options.api;
  const view = options.view;
  const newId = options.ids || defaultIds();
  if (typeof api !== 'function') throw new TypeError('api function required');
  if (!view || typeof view.renderTrials !== 'function') throw new TypeError('view.renderTrials required');

  let generation = 0;            // modal generation: bumped on open and on close
  let open = false;
  let refreshSeq = 0;            // refresh-latest cursor for the live generation
  let controlsBusy = 0;          // generation that owns the disabled controls, 0 = free
  const receipts = new Map();    // mutationId -> receipt record (explicit identities)
  let errorLine = '';

  const isOpen = () => open;
  const currentGeneration = () => generation;
  const controlsDisabled = () => controlsBusy !== 0;

  // Mutation receipts are keyed by (action, mutation id): a double click repeats the
  // same action on the same id and must submit once, while publish then undo on one
  // trial are two distinct intents with two distinct request identities.
  const key = (action, mutationId) => action + '|' + mutationId;

  function receiptOf(mutationId, action) {
    if (action !== undefined) return receipts.get(key(action, mutationId)) || null;
    const found = Array.from(receipts.values()).filter((r) => r.mutation_id === mutationId);
    return found.length === 1 ? found[0] : found.length ? found : null;
  }

  function listReceipts() {
    return Array.from(receipts.values()).map((r) => Object.freeze({ ...r }));
  }

  function render() {
    view.renderTrials(lastTrials.map((t) => decorate(t)));
    if (typeof view.renderError === 'function') view.renderError(errorLine);
    if (typeof view.setControlsDisabled === 'function') view.setControlsDisabled(controlsDisabled());
  }

  // ---- authoritative display path -------------------------------------------

  let lastTrials = [];

  function decorate(trial) {
    // G4: the label is derived from the authoritative status only.
    const status = typeof trial.status === 'string' ? trial.status : 'unknown';
    return Object.freeze({
      ...trial,
      status,
      label: Object.prototype.hasOwnProperty.call(LABELS, status) ? LABELS[status] : 'État inconnu',
      target_label: TARGETS[trial.target] || String(trial.target),
    });
  }

  function applyTrials(trials, generationAtRequest, requestSeq) {
    if (!Array.isArray(trials)) return false;
    // G1/G3: only the live generation, and only the newest refresh of it, may paint.
    if (generationAtRequest !== generation || !open) return false;
    if (requestSeq !== undefined && requestSeq !== refreshSeq) return false; // superseded refresh
    lastTrials = trials;
    render();
    return true;
  }

  // ---- modal lifecycle ------------------------------------------------------

  function openModal() {
    if (open) return { generation, opened: false };
    generation += 1; // G1: reopening starts a fresh generation B after A.
    open = true;
    refreshSeq = 0;
    errorLine = '';
    controlsBusy = 0;
    lastTrials = [];
    render();
    return { generation, opened: true };
  }

  function closeModal() {
    // G2: closing is a pure view event. It is NOT a cancellation and NOT a mutation.
    if (!open) return { generation, closed: false, cancelledMutations: [] };
    open = false;
    generation += 1; // poison every in-flight request of the closed generation
    refreshSeq = 0;
    controlsBusy = 0;
    errorLine = '';
    lastTrials = [];
    render();
    return { generation, closed: true, cancelledMutations: [] };
  }

  // ---- mutations ------------------------------------------------------------

  function beginMutation(change) {
    if (!open) return { ok: false, reason: 'CLOSED', receipt: null };
    if (!change || typeof change !== 'object') return { ok: false, reason: 'INVALID', receipt: null };
    const action = change.action;
    if (!MUTATION_ACTIONS.includes(action)) return { ok: false, reason: 'INVALID', receipt: null };
    if (action === 'start') {
      if (typeof change.id !== 'string' || !MUTATION_ID.test(change.id)) {
        return { ok: false, reason: 'INVALID', receipt: null };
      }
      if (typeof change.target !== 'string' || !Object.prototype.hasOwnProperty.call(TARGETS, change.target)) {
        return { ok: false, reason: 'INVALID', receipt: null };
      }
      if (typeof change.auto !== 'boolean') {
        return { ok: false, reason: 'INVALID', receipt: null };
      }
    } else if (typeof change.id !== 'string' || change.id.length === 0) {
      return { ok: false, reason: 'INVALID', receipt: null };
    }
    // G2: one (action, mutation id), one transport submission, ever.
    const k = key(action, change.id);
    if (receipts.has(k)) {
      const existing = receipts.get(k);
      return {
        ok: false,
        reason: existing.outcome === OUTCOME.UNKNOWN ? 'UNKNOWN_PENDING' : 'DUPLICATE',
        receipt: Object.freeze({ ...existing }),
      };
    }
    const receipt = {
      mutation_id: change.id,
      request_id: newId(),
      generation: generation,
      action: action,
      state: 'submitted',
      outcome: null,
      attempts: 0,
    };
    receipts.set(k, receipt);
    return { ok: true, receipt };
  }

  function settle(receipt, outcome, detail) {
    receipt.state = 'settled';
    receipt.outcome = outcome;
    if (detail !== undefined) receipt.detail = detail;
  }

  async function submitMutation(change) {
    // Double click protection and receipt identity live here: the caller may invoke
    // this as often as it likes, the transport sees the mutation at most once.
    const begun = beginMutation(change);
    if (!begun.ok) {
      return {
        submitted: false,
        reason: begun.reason,
        receipt: begun.receipt,
        displayed: false,
      };
    }
    const receipt = begun.receipt;
    const gen = receipt.generation;
    const body = { ...change };
    if (change.action === 'start' && body.id === undefined) body.id = receipt.mutation_id;
    receipt.attempts += 1;

    // Controls are owned by the generation that disabled them (G1).
    const tookControls = controlsBusy === 0;
    if (tookControls) {
      controlsBusy = gen;
      render();
    }

    let displayed = false;
    try {
      const data = await api(body);
      if (gen !== generation || !open) {
        // Late response of generation A: recorded on the receipt, never displayed.
        settle(receipt, OUTCOME.STALE, 'response after close/reopen');
        return { submitted: true, reason: 'STALE', receipt: Object.freeze({ ...receipt }), displayed };
      }
      if (receipt.outcome) {
        // A response already settled this id (defensive): keep the first, never replay.
        return { submitted: true, reason: 'ALREADY_SETTLED', receipt: Object.freeze({ ...receipt }), displayed };
      }
      settle(receipt, OUTCOME.APPLIED, 'accepted');
      displayed = applyTrials(data && data.trials, gen, undefined);
      errorLine = '';
      render();
      return { submitted: true, reason: null, receipt: Object.freeze({ ...receipt }), displayed };
    } catch (err) {
      if (gen !== generation || !open) {
        settle(receipt, OUTCOME.STALE, 'error after close/reopen');
        return { submitted: true, reason: 'STALE', receipt: Object.freeze({ ...receipt }), displayed };
      }
      if (receipt.outcome) {
        return { submitted: true, reason: 'ALREADY_SETTLED', receipt: Object.freeze({ ...receipt }), displayed };
      }
      // G2: an unknown response is UNKNOWN. No automatic replay, ever.
      const message = err && err.message ? err.message : 'Réponse indéterminée';
      const indeterminate = !err || typeof err.http !== 'number' || err.http >= 500 || err.http === 408;
      settle(receipt, indeterminate ? OUTCOME.UNKNOWN : OUTCOME.REJECTED, message);
      errorLine = indeterminate
        ? 'Résultat indéterminé pour la mutation ' + receipt.mutation_id.slice(0, 8) + '. Aucun renvoi automatique.'
        : message;
      render();
      return { submitted: true, reason: receipt.outcome, receipt: Object.freeze({ ...receipt }), displayed };
    } finally {
      // G1: a late `finally` for A must not re-enable controls owned by B.
      if (tookControls && controlsBusy === gen) {
        controlsBusy = 0;
        if (open) render();
      }
    }
  }

  function replay(mutationId, action) {
    // Explicit owner-driven retry only. The adapter itself never replays.
    const matches = Array.from(receipts.entries()).filter(
      ([, r]) => r.mutation_id === mutationId && (action === undefined || r.action === action)
    );
    if (matches.length === 0) return { ok: false, reason: 'UNKNOWN_MUTATION' };
    const [[k, receipt]] = matches;
    if (receipt.state !== 'settled') return { ok: false, reason: 'IN_FLIGHT' };
    if (receipt.outcome !== OUTCOME.UNKNOWN) return { ok: false, reason: 'NOT_UNKNOWN' };
    receipts.delete(k); // new identity for the explicit retry
    return { ok: true };
  }

  // ---- refresh --------------------------------------------------------------

  async function refresh() {
    if (!open) return { displayed: false, reason: 'CLOSED' };
    const gen = generation;
    const seq = ++refreshSeq; // G3: only the newest refresh paints
    try {
      const data = await api(null);
      const displayed = applyTrials(data && data.trials, gen, seq);
      return { displayed, reason: displayed ? null : 'SUPERSEDED' };
    } catch (err) {
      if (gen !== generation || !open || seq !== refreshSeq) {
        return { displayed: false, reason: 'SUPERSEDED' };
      }
      // A refresh failure is unknown view data: say so, never invent a trial state.
      errorLine = 'Données à jour indisponibles. Aucun état d’essai n’est modifié.';
      render();
      return { displayed: false, reason: 'UNKNOWN' };
    }
  }

  return {
    openModal,
    closeModal,
    submitMutation,
    refresh,
    replay,
    isOpen,
    currentGeneration,
    controlsDisabled,
    receiptOf,
    listReceipts,
    targets: TARGETS,
    labels: LABELS,
    outcomes: OUTCOME,
  };
}

module.exports = { createWorkshopController, TARGETS, LABELS, OUTCOME, MUTATION_ACTIONS };
