'use strict';

function readIncident(source) {
  'use strict';
  // This is a retrospective view over anonymised observations. Never an admission.
  function invalid(n) { throw new Error('TRACE_INVALIDE_L' + n); }
  if (typeof source !== 'string' || source.length > 32768) invalid(0);
  const rows = source.replace(/\r\n/g, '\n').split('\n');
  if (rows.at(-1) === '') rows.pop();
  if (rows.length < 2 || rows.length > 257) invalid(0);
  const header = /^M01\/1 (D[1-9]\d{0,2}) (P[1-9]\d{0,2}) (O[1-9]\d{0,2})$/.exec(rows[0]);
  if (!header) invalid(1);
  const [, device, profile, operation] = header;
  const shapes = {
    LABEL_DOWN: '', LABEL_READ: '', READY: 'DPS', DOWN: 'DPS', READ: 'DPS',
    READ_FAIL: 'DPS', FAILED: 'DPSO', RESULT: 'DPSORA', CONFIRM: 'DPSORA',
    REFUSED: 'O', STOP: 'O', UNCERTAIN: 'O'
  };
  const skipped = { otherPath: 0, profileConflict: 0, otherOperation: 0, staleSession: 0,
    unbound: 0, outOfSequence: 0, duplicate: 0, latched: 0 };
  const used = new Set();
  const barriers = new Set();
  let until = -Infinity, last = null, session = 0, closed = false, bound = false;
  let link = 'UNKNOWN', linkAt = null, lastReadAt = null;
  let receipt = null, consumer = 'UNKNOWN_REPRISE', lastConfirmationAt = null;
  let serviceAt = null, barrierAt = null, lastFailureAt = null;

  function reset(next, at) {
    link = next;
    linkAt = at;
    receipt = null;
    // Losing the channel does not erase the last failure of the original job.
    if (consumer !== 'FAILED') {
      consumer = 'UNKNOWN_REPRISE';
      serviceAt = null;
    }
  }
  function block(reason, at) {
    if (!barriers.has(reason)) barrierAt = at;
    barriers.add(reason);
  }

  for (let n = 1; n < rows.length; n++) {
    const row = rows[n];
    const [at, kind, ...args] = row.split(' ');
    if (!/^[\x20-\x7e]+$/.test(row) || !Object.hasOwn(shapes, kind)
        || shapes[kind].length !== args.length
        || !args.every((value, i) => value[0] === shapes[kind][i]
          && /^[A-Z][1-9]\d{0,2}$/.test(value))) invalid(n + 1);
    // A minute-only observation occupies that minute, not a fictional second.
    if (!/^\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d)?Z$/.test(at)) invalid(n + 1);
    const minute = at.length === 17;
    const instant = minute ? at.slice(0, -1) + ':00Z' : at;
    const start = Date.parse(instant);
    if (!Number.isFinite(start) || new Date(start).toISOString() !== instant.slice(0, -1) + '.000Z')
      invalid(n + 1);
    if (row === rows[n - 1]) { skipped.duplicate++; continue; }
    if (start < until) invalid(n + 1);
    last = at;
    until = start + (minute ? 60000 : 1000);

    if (shapes[kind] === 'O') {
      if (args[0] !== operation) { skipped.otherOperation++; continue; }
      block(kind, at);
      continue;
    }
    if (shapes[kind] === '') {
      skipped.unbound++;
      if (kind === 'LABEL_DOWN') {
        // A later ambiguous loss cannot prove an outage, nor preserve continuity.
        reset('UNKNOWN', at);
        closed = true;
      }
      continue;
    }
    const [d, p, s, o, r, actor] = args;
    // A receipt alias belongs to one result; a delayed or discarded result cannot
    // be recycled as a new one after a handover, even on the same display name.
    const reused = used.has(r);
    if (kind === 'RESULT' || kind === 'CONFIRM') used.add(r);
    if (kind === 'RESULT' && receipt?.r === r &&
        (d !== device || p !== profile || s !== 'S' + session || o !== operation || actor !== receipt.actor)) {
      block('RECEIPT_CONFLICT', at);
    }
    if (d !== device) { skipped.otherPath++; continue; }
    const generation = Number(s.slice(1));
    if (generation < session || (generation === session && closed)) {
      skipped.staleSession++;
      continue;
    }
    if (generation > session) {
      session = generation;
      closed = bound = false;
      reset('UNKNOWN', at);
    }
    if (p !== profile) {
      // The selected device changed identity: previous work cannot be carried across.
      reset('UNKNOWN', at);
      closed = true;
      skipped.profileConflict++;
      continue;
    }
    if (o && o !== operation) { skipped.otherOperation++; continue; }
    if (kind === 'DOWN') {
      reset('DOWN_OBSERVED', at);
      closed = true;
      continue;
    }
    if (kind === 'READ_FAIL') {
      reset('READ_FAILED', at);
      continue;
    }
    if (kind === 'READY') {
      // Repeating the signal cannot refresh a past read or prove a failed read is fixed.
      if (!bound || link === 'SIGNAL_ONLY') reset('SIGNAL_ONLY', at);
      else skipped.outOfSequence++;
      bound = true;
      continue;
    }
    if (kind === 'READ') {
      if (!bound) { skipped.outOfSequence++; continue; }
      link = 'READ_OBSERVED';
      linkAt = lastReadAt = at;
      continue;
    }
    if (barriers.size) { skipped.latched++; continue; }
    if (kind === 'FAILED') {
      receipt = null;
      consumer = 'FAILED';
      lastFailureAt = serviceAt = at;
      continue;
    }
    if (link !== 'READ_OBSERVED') { skipped.outOfSequence++; continue; }
    if (kind === 'RESULT') {
      if (reused) {
        if (receipt?.r === r && receipt.actor === actor) skipped.duplicate++;
        else block('RECEIPT_CONFLICT', at);
        continue;
      }
      receipt = { r, actor };
      consumer = 'WAIT_CONFIRMATION';
      serviceAt = at;
      continue;
    }
    if (kind === 'CONFIRM' && receipt?.r === r && receipt.actor !== actor) {
      if (consumer === 'CONSUMER_REPORTED') { skipped.duplicate++; continue; }
      consumer = 'CONSUMER_REPORTED';
      lastConfirmationAt = serviceAt = at;
    } else skipped.outOfSequence++;
  }
  const holds = ['STOP', 'REFUSED', 'UNCERTAIN', 'RECEIPT_CONFLICT'].filter(x => barriers.has(x));
  return {
    projection: 'M01/1', asOf: last, link, linkAt, lastReadAt,
    consumer: holds.length ? 'ON_HOLD' : consumer, consumerAt: holds.length ? null : serviceAt,
    lastConfirmationAt, lastFailureAt, holds, barrierAt, skipped,
    live: false, closure: 'NOT_EVALUATED'
  };
}

function showReport(v) {
  'use strict';
  const transport = {
    UNKNOWN: 'Accès non établi',
    DOWN_OBSERVED: 'Connexion vue hors ligne',
    SIGNAL_ONLY: 'Connexion annoncée',
    READ_FAILED: 'Lecture en échec',
    READ_OBSERVED: 'Lecture constatée'
  };
  const consumer = {
    UNKNOWN_REPRISE: 'Reprise non démontrée',
    WAIT_CONFIRMATION: 'Résultat sans confirmation',
    CONSUMER_REPORTED: 'Reprise signalée par le consommateur',
    FAILED: 'Échec signalé',
    ON_HOLD: 'Conclusion suspendue'
  };
  const holds = {
    STOP: 'arrêt déclaré', REFUSED: 'refus déclaré',
    UNCERTAIN: 'effet incertain', RECEIPT_CONFLICT: 'référence réemployée'
  };
  const limits = {
    UNKNOWN: 'Le nom affiché ne suffit pas à reconnaître la connexion attendue.',
    DOWN_OBSERVED: 'La perte de connexion ne démontre pas un arrêt de la machine.',
    SIGNAL_ONLY: 'Le voyant seul ne confirme ni lecture ni résultat métier.',
    READ_FAILED: 'L’échec d’une lecture ne permet pas de déduire sa cause.',
    READ_OBSERVED: 'Cette observation porte sur une lecture, pas sur le résultat de la tâche.'
  };
  const notes = {
    UNKNOWN_REPRISE: 'Aucun résultat confirmé pour la tâche et la session considérées.',
    WAIT_CONFIRMATION: 'Il manque le retour distinct du consommateur sur ce même résultat.',
    CONSUMER_REPORTED: 'La trace contient deux déclarations liées. Leur authenticité et la clôture restent à vérifier.',
    FAILED: 'Une reconnexion n’efface pas l’échec de la tâche.',
    ON_HOLD: 'Une observation positive ne lève pas cette réserve : ' + v.holds.map(x => holds[x]).join(', ') + '.'
  };
  const excluded = {
    otherPath: 'autre connexion', profileConflict: 'profil différent',
    otherOperation: 'autre tâche', staleSession: 'ancienne session',
    unbound: 'simple libellé', outOfSequence: 'non rapproché',
    duplicate: 'doublon', latched: 'après réserve'
  };
  const counts = Object.entries(v.skipped).filter(([,n]) => n > 0)
    .map(([k,n]) => excluded[k] + ' : ' + n).join(' · ');
  function date(at) {
    return at ? at.slice(8,10) + '/' + at.slice(5,7) + '/' + at.slice(0,4)
      + ' à ' + at.slice(11,-1) + ' UTC' : 'aucune date établie';
  }
  const next = {
    UNKNOWN_REPRISE: 'Il manque le résultat de la tâche d’origine rattaché à cette session.',
    WAIT_CONFIRMATION: 'Il manque la confirmation du consommateur sur ce même reçu.',
    CONSUMER_REPORTED: 'Comparer les preuves primaires avant toute clôture.',
    FAILED: 'L’échec de la tâche reste à comprendre ; la lecture ne le résout pas.',
    ON_HOLD: 'La réserve reste ouverte ; ne pas déduire une reprise.'
  };
  return {
    next: next[v.consumer],
    asOf: 'Trace arrêtée au ' + date(v.asOf),
    link: transport[v.link], work: consumer[v.consumer],
    linkNote: limits[v.link], workNote: notes[v.consumer],
    linkAt: date(v.linkAt), workAt: date(v.barrierAt || v.consumerAt),
    detail: counts || 'Aucun signal écarté.',
    previous: [v.lastReadAt && v.lastReadAt !== v.linkAt && 'Lecture antérieure : ' + date(v.lastReadAt),
      v.lastConfirmationAt && v.lastConfirmationAt !== v.consumerAt && 'Confirmation antérieure : ' + date(v.lastConfirmationAt),
      v.lastFailureAt && v.lastFailureAt !== v.consumerAt && 'Échec antérieur : ' + date(v.lastFailureAt)
    ].filter(Boolean).join(' · ')
  };
}

function mount(doc, examples, parse, report) {
  'use strict';
  const by = id => doc.getElementById(id);
  const fields = ['asOf', 'link', 'work', 'linkNote', 'workNote', 'linkAt', 'workAt', 'detail', 'previous', 'next'];
  const source = by('source'), mode = by('mode'), step = by('step');
  const handoff = by('handoff');
  let finalReport = '';
  function draw(event) {
    const raw = source.value;
    for (const id of fields) by(id).textContent = '';
    by('problem').textContent = '';
    by('card').hidden = by('timeline').hidden = true;
    by('index').textContent = '';
    by('stage').textContent = '';
    by('finalState').textContent = '';
    finalReport = '';
    by('share').hidden = true;
    by('handoffStatus').textContent = '';
    if (event?.target !== step) {
      handoff.value = '';
      by('handoffBox').hidden = true;
    }
    try {
      const current = parse(raw);
      const rows = raw.replace(/\r\n/g, '\n').replace(/\n$/, '').split('\n');
      const count = rows.length - 1;
      step.max = String(count);
      if (event?.target !== step) step.value = String(count);
      const selected = Number(step.value);
      const obs = selected === count ? current : parse(rows.slice(0, selected + 1).join('\n'));
      const val = report(obs);
      for (const id of fields) by(id).textContent = val[id];
      by('index').textContent = 'Étape ' + selected + ' / ' + count;
      by('stage').textContent = (selected === count ? 'Fin de la trace' : 'Extrait historique') + ' · ' + rows[selected].split(' ')[1];
      if (selected !== count) {
        const end = report(current);
        by('finalState').textContent = 'À la fin de la trace : ' + end.link + ' · ' + end.work
          + (current.holds.length ? '. ' + end.workNote : '');
      }
      const end = report(current);
      const lesson = 'Trace hors ligne ; ni présence actuelle, ni clôture vérifiée.';
      finalReport = [
        'JARVIS · Constat M01 — état final de la trace',
        by('origin').textContent,
        end.asOf,
        'Accès : ' + end.link + ' (' + end.linkAt + ').',
        'Tâche : ' + end.work + ' (' + end.workAt + ').',
        end.workNote,
        'Reste à établir : ' + end.next,
        end.detail,
        end.previous,
        lesson
      ].filter(Boolean).join('\n');
      by('share').hidden = false;
      if (!by('handoffBox').hidden) handoff.value = finalReport;
      by('card').hidden = false;
      by('timeline').hidden = count < 2;
    } catch (e) {
      finalReport = '';
      handoff.value = '';
      by('handoffBox').hidden = by('share').hidden = true;
      const line = /^TRACE_INVALIDE_L(\d+)$/.exec(e.message);
      const where = line && line[1] !== '0' ? ' à la ligne ' + line[1] : '';
      by('problem').textContent = 'Trace invalide' + where + '. Vérifie les codes, les dates et l’ordre des observations.';
    }
  }
  function select() {
    const sample = examples[mode.value];
    source.readOnly = !!sample;
    source.value = sample?.trace || '';
    by('origin').textContent = sample?.title || 'Saisie locale. Uniquement des alias, jamais de journal brut ou d’identifiant réel.';
    draw();
    if (!sample) {
      by('problem').textContent = 'En attente d’une trace anonymisée.';
      by('editor').open = true;
    }
  }
  by('share').addEventListener('click', () => {
    if (!finalReport) return;
    by('handoffBox').hidden = false;
    handoff.value = finalReport;
    handoff.focus();
    handoff.select();
    by('handoffStatus').textContent = 'Texte sélectionné. Copie-le avec ton raccourci habituel.';
  });
  mode.addEventListener('change', select);
  source.addEventListener('input', draw);
  step.addEventListener('input', draw);
  select();
}

const examples = {
  "incident": {
    "title": "Reconstitution anonymisée du 17/12. Scénario de test inspiré de l’incident, pas un journal primaire.",
    "trace": "M01/1 D1 P1 O1\n2026-12-17T10:27Z LABEL_DOWN\n2026-12-17T10:39:37Z READY D2 P2 S1\n2026-12-17T10:40:40Z DOWN D2 P2 S1\n2026-12-17T10:44:15Z READY D1 P1 S1\n2026-12-17T10:52:22Z READ D1 P1 S1"
  },
  "historique": {
    "title": "Deux reçus historiques du 16 et du 17/12. Les libellés, seuls, n’établissent pas l’identité de la session.",
    "trace": "M01/1 D1 P1 O1\n2026-12-16T16:01:37Z LABEL_READ\n2026-12-17T10:27Z LABEL_DOWN"
  },
  "consumer": {
    "title": "Exemple fictif : tâche et résultat identiques, confirmation par un acteur distinct.",
    "trace": "M01/1 D1 P1 O1\n2026-12-01T08:03Z DOWN D1 P1 S1\n2026-12-01T08:05Z READY D1 P1 S2\n2026-12-01T08:07Z READ D1 P1 S2\n2026-12-01T08:11Z RESULT D1 P1 S2 O1 R1 A1\n2026-12-01T08:13Z CONFIRM D1 P1 S2 O1 R1 A2"
  },
  "returning": {
    "title": "Exemple fictif : une réponse de l’ancienne session arrive après la reconnexion.",
    "trace": "M01/1 D1 P1 O1\n2026-12-01T08:01Z READY D1 P1 S1\n2026-12-01T08:02Z READ D1 P1 S1\n2026-12-01T08:03Z RESULT D1 P1 S1 O1 R1 A1\n2026-12-01T08:04Z DOWN D1 P1 S1\n2026-12-01T08:05Z READY D1 P1 S2\n2026-12-01T08:06Z CONFIRM D1 P1 S1 O1 R1 A2"
  },
  "ambiguity": {
    "title": "Exemple fictif : l’effet de la tâche est resté incertain malgré le retour de la lecture.",
    "trace": "M01/1 D1 P1 O1\n2026-12-01T08:01Z READY D1 P1 S1\n2026-12-01T08:02Z READ D1 P1 S1\n2026-12-01T08:03Z UNCERTAIN O1\n2026-12-01T08:04Z DOWN D1 P1 S1\n2026-12-01T08:05Z READY D1 P1 S2\n2026-12-01T08:06Z READ D1 P1 S2"
  },
  "mobile": {
    "title": "Rejeu du reçu DEV R3 de M05. Seul l’ordre est repris ; les dates affichées sont fictives. Un état affiché ne prouve pas l’accès Oracle.",
    "trace": "M01/1 D1 P1 O1\n2000-01-01T00:01Z LABEL_READ\n2000-01-01T00:03Z LABEL_READ\n2000-01-01T00:05Z LABEL_READ\n2000-01-01T00:07Z LABEL_DOWN"
  }
};

module.exports = { readIncident, showReport, mount, examples };
