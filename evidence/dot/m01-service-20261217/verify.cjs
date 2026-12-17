'use strict';

function verify(api, page) {
  'use strict';
  const { readIncident, showReport, mount, examples } = api;
  const counts = { examples: 0, incident: 0, sequence: 0, bindings: 0, invalid: 0, interface: 0 };
  function check(group, name, pass) {
    if (!pass) throw new Error('FAIL: ' + group + ' / ' + name);
    counts[group]++;
  }
  const header = 'M01/1 D1 P1 O1';
  const rows = a => [header, ...a.map((e, i) => new Date(Date.UTC(2026, 11, 1, 0, 0, i))
    .toISOString().replace('.000Z', 'Z') + ' ' + e)].join('\n');
  const view = (...entries) => readIncident(rows(entries));
  const ok = 'READ_OBSERVED', no = 'UNKNOWN_REPRISE', yes = 'CONSUMER_REPORTED';
  const ready = 'READY D1 P1 S1', read = 'READ D1 P1 S1', down = 'DOWN D1 P1 S1';
  const result = 'RESULT D1 P1 S1 O1 R1 A1', confirm = 'CONFIRM D1 P1 S1 O1 R1 A2';
  const fail = 'FAILED D1 P1 S1 O1', bad = 'READ_FAIL D1 P1 S1';
  const chain = [ready, read, result, confirm];
  const projections = {};
  for (const [k, expected] of Object.entries({
    historique: ['UNKNOWN', no], incident: [ok, no], consumer: [ok, yes],
    returning: ['SIGNAL_ONLY', no], ambiguity: [ok, 'ON_HOLD'], mobile: ['UNKNOWN', no]
  })) {
    const v = projections[k] = readIncident(examples[k].trace);
    check('examples', k, v.link === expected[0] && v.consumer === expected[1]
      && v.live === false && v.closure === 'NOT_EVALUATED');
  }
  check('examples', 'R3 replay has no bound operation', projections.mobile.skipped.unbound === 4
    && projections.mobile.lastReadAt === null && projections.mobile.lastConfirmationAt === null
    && examples.mobile.title.includes('dates affichées sont fictives'));
  const red = [];
  for (const n of [2, 4, 5]) {
    const part = examples.incident.trace.split('\n').slice(0, n + 1);
    const naive = part.some(line => line.includes(' READY '));
    const v = readIncident(part.join('\n'));
    red.push({ step: n, naive, link: v.link, consumer: v.consumer });
    check('incident', 'indicator is not recovery ' + n, naive && v.consumer === no
      && v.link === ({ 2: 'UNKNOWN', 4: 'SIGNAL_ONLY', 5: ok })[n]);
  }
  function test(label, events, expected) {
    const v = view(...events);
    check('incident', label, Object.entries(expected).every(([k, x]) => JSON.stringify(v[k]) === JSON.stringify(x)));
  }
  const newReady = 'READY D1 P1 S2', newRead = 'READ D1 P1 S2';
  test('required ready after failed read', [bad, read, result, confirm], { link: 'READ_FAILED', consumer: no });
  test('same device changed profile', [ready, read, result, 'READY D1 P2 S1', confirm], { link: 'UNKNOWN', consumer: no });
  test('new session even for another operation', [ready, read, result, 'FAILED D1 P1 S2 O2', confirm], { link: 'UNKNOWN', consumer: no });
  test('failure survives reconnect', [ready, read, fail, newReady, newRead], { link: ok, consumer: 'FAILED' });
  test('no read before ready', [read, result, confirm], { link: 'UNKNOWN', consumer: no });
  test('valid isolated read', [ready, read], { link: ok, consumer: no });
  test('consumer required', [ready, read, result], { consumer: 'WAIT_CONFIRMATION' });
  test('signal cannot refresh read', [...chain, ready], { linkAt: '2026-12-01T00:00:01Z' });
  test('same actor', [ready, read, result, confirm.replace('A2', 'A1')], { consumer: 'WAIT_CONFIRMATION' });
  test('other connection', ['READY D2 P2 S1', read, result, confirm], { link: 'UNKNOWN', consumer: no });
  test('other operation', [ready, read, result, confirm.replace('O1', 'O2')], { consumer: 'WAIT_CONFIRMATION' });
  test('lost connection', [...chain, down], { link: 'DOWN_OBSERVED', consumer: no, lastConfirmationAt: '2026-12-01T00:00:03Z' });
  test('uncorrelated outage', [...chain, 'LABEL_DOWN'], { link: 'UNKNOWN', consumer: no });
  test('replay after loss', [ready, read, down, ...chain], { link: 'DOWN_OBSERVED', consumer: no });
  test('discard old receipt after newer result', [ready, read, result, result.replace('R1', 'R2'), confirm], { consumer: 'WAIT_CONFIRMATION' });
  test('later failed read', [...chain, bad], { link: 'READ_FAILED', consumer: no });
  test('second reading does not renew result', [...chain, read], { consumerAt: '2026-12-01T00:00:03Z' });
  test('wrong session', [ready, read, result, newReady, newRead, confirm], { consumer: no });
  test('discard earlier down', [newReady, newRead, down], { link: ok, consumer: no });
  test('task failed', [...chain, fail, confirm], { consumer: 'FAILED' });
  test('result id reused after failure', [ready, read, result, fail, result, confirm], { consumer: 'ON_HOLD', holds: ['RECEIPT_CONFLICT'] });
  test('receipt alias conflict after loss', [ready, read, result, down, newReady, newRead, result.replace('S1', 'S2')], { consumer: 'ON_HOLD' });
  test('correct new result after ordinary failure', [ready, read, result, fail, result.replace('R1', 'R2'), confirm.replace('R1', 'R2')], { consumer: yes });
  test('same receipt, new observation', [...chain, result, confirm], { consumerAt: '2026-12-01T00:00:03Z' });
  for (const hold of ['UNCERTAIN', 'STOP', 'REFUSED']) {
    test('sticky ' + hold, [hold + ' O1', ...chain, down, newReady, newRead], { holds: [hold], consumer: 'ON_HOLD', link: ok });
    test('after success ' + hold, [...chain, hold + ' O1'], { holds: [hold], consumer: 'ON_HOLD' });
    test('other scope ' + hold, [...chain, hold + ' O2'], { holds: [], consumer: yes });
  }
  test('multiple holds', ['UNCERTAIN O1', 'REFUSED O1', 'STOP O1', ...chain], { holds: ['STOP', 'REFUSED', 'UNCERTAIN'], consumer: 'ON_HOLD' });
  test('receipt assigned to other task', [ready, read, result, result.replace('O1', 'O2'), confirm], { consumer: 'ON_HOLD', holds: ['RECEIPT_CONFLICT'] });
  test('receipt assigned on other path', [ready, read, result, result.replace('D1', 'D2'), confirm], { consumer: 'ON_HOLD', holds: ['RECEIPT_CONFLICT'] });
  test('receipt reused in reverse order', [ready, read, result.replace('D1', 'D2'), result, confirm], { consumer: 'ON_HOLD', holds: ['RECEIPT_CONFLICT'] });
  test('different actor reporting same receipt', [...chain, result.replace('A1', 'A3')], { consumer: 'ON_HOLD', holds: ['RECEIPT_CONFLICT'] });
  test('incomplete read after profile drift', [ready, read, result, 'READY D1 P2 S1', newReady, confirm], { consumer: no, link: 'SIGNAL_ONLY' });
  const sequence = (arr, rest) => {
    if (arr.length) check('sequence', arr.join(' '),
      (view(...arr).consumer === yes) === (arr.join('|') === chain.join('|')));
    for (const e of rest) sequence([...arr, e], rest.filter(x => x !== e));
  };
  sequence([], chain);
  // One matrix over both result and confirmation: path, account, session, task, receipt and actor.
  let confirmed = 0;
  for (let mask = 0; mask < 1024; mask++) {
    const bit = i => 1 + ((mask >> i) & 1);
    const target = i => 'D' + bit(i) + ' P' + bit(i + 1) + ' S' + bit(i + 2) + ' O' + bit(i + 3);
    const v = view(ready, read, 'RESULT ' + target(0) + ' R1 A1',
      'CONFIRM ' + target(4) + ' R' + bit(8) + ' A' + bit(9));
    const match = v.consumer === yes;
    if (match) confirmed++;
    check('bindings', String(mask), match === (mask === 512));
  }
  const valid = rows(chain);
  check('incident', 'CRLF', readIncident(valid.replace(/\n/g, '\r\n') + '\r\n').consumer === yes);
  check('incident', 'repeat last row without extra outcome', readIncident(valid + '\n' + valid.split('\n').at(-1)).skipped.duplicate === 1);
  check('incident', 'row bound', readIncident(rows(Array(256).fill('LABEL_DOWN'))).skipped.unbound === 256);
  const malformed = [
    null, {}, '', 'x'.repeat(32769), header, rows(Array(257).fill('LABEL_DOWN')),
    valid + '\n\n', valid.replace('M01/1', 'M01/2'), valid.replace('D1', 'D01'),
    valid.replace('P1', 'P1000'), valid.replace('O1', 'O0'), valid.replace('S1', 'S-1'),
    valid.replace('R1', 'R0'), valid.replace('A2', 'contact'), valid.replace('D1', 'D 1'),
    valid.replace('READY', 'READY  '), valid.replace('READY', 'OTHER'), valid.replace('READY', 'OTHER_READY'),
    valid.replace('00:00:00Z', '00:00:00'), valid.replace('00:00:00Z', '24:00:00Z'),
    valid.replace('00:00:00Z', '00:00Z'), valid.replace('00:00:01Z', '00:00:00Z'),
    valid.replace('00:00:01Z', '00:00:04Z'), valid.replace('2026-12-01', '2026-02-29'),
    valid.replace('READY', 'READ\u0000Y'), valid.replace('READY', 'READY\r'),
    valid + ' private-example', rows(['READ D1 P1']), rows(['STOP O1 extra']), rows(['LABEL_DOWN S1'])
  ];
  for (let i = 0; i < malformed.length; i++) {
    let code = '';
    try { readIncident(malformed[i]); } catch (e) { code = e.message; }
    check('invalid', String(i), /^TRACE_INVALIDE_L\d+$/.test(code));
  }

  const body = '\'use strict\';\n' + [readIncident, showReport, mount,
    'const examples = ' + JSON.stringify(examples, null, 2) + ';\nmount(document, examples, readIncident, showReport);'].join('\n\n') + '\n';
  check('interface', 'one script', page.split('<script>').length === 2 && page.split('</script>').length === 2);
  check('interface', 'inline code = API tested', page.split('<script>\n')[1].split('</script>')[0] === body);
  check('interface', 'offline only', page.includes("connect-src 'none'") && page.includes("default-src 'none'")
    && !/(?:innerHTML|localStorage|sessionStorage|fetch\(|https?:|<form\b)/.test(page));
  const controls = {};
  for (const [, id] of page.matchAll(/ id="([a-zA-Z]+)"/g)) {
    if (Object.hasOwn(controls, id)) throw new Error('duplicate fixture id');
    controls[id] = {
      value: '', handlers: {}, addEventListener(type, cb) { this.handlers[type] = cb; },
      focus() { this.focused = true; }, select() { this.selected = this.value; }
    };
  }
  const emit = (key, event, value) => {
    controls[key].value = value;
    controls[key].handlers[event]({ target: controls[key] });
  };
  controls.mode.value = 'incident';
  mount({ getElementById: k => controls[k] }, examples, readIncident, showReport);
  check('interface', 'entrypoint', !controls.card.hidden && controls.work.textContent === 'Reprise non démontrée');
  for (const [key, sample] of Object.entries(examples)) {
    emit('mode', 'change', key);
    check('interface', 'selector ' + key, controls.source.readOnly && controls.source.value === sample.trace && !controls.card.hidden);
    const parts = sample.trace.split('\n');
    for (let i = parts.length - 1; i >= 1; i--) {
      emit('step', 'input', String(i));
      const expected = showReport(readIncident(parts.slice(0, i + 1).join('\n')));
      check('interface', key + ' step ' + i,
        Object.entries(expected).every(([id, s]) => controls[id].textContent === s)
        && controls.index.textContent === 'Étape ' + i + ' / ' + (parts.length - 1));
    }
  }
  check('interface', 'no silent truncation', !page.includes('maxlength='));
  emit('mode', 'change', 'ambiguity');
  emit('step', 'input', '1');
  check('interface', 'latch still visible when rewinding', controls.finalState.textContent.includes('effet incertain'));
  emit('mode', 'change', 'manual');
  check('interface', 'no leftover sample', controls.card.hidden && !controls.source.readOnly && controls.source.value === '');
  emit('source', 'input', valid);
  check('interface', 'manual trace', !controls.card.hidden && controls.work.textContent === 'Reprise signalée par le consommateur');
  emit('source', 'input', valid + ' private-example');
  check('interface', 'clear invalid input', controls.card.hidden && controls.timeline.hidden
    && controls.work.textContent === '' && !controls.problem.textContent.includes('private-example'));
  emit('source', 'input', rows([...chain, 'STOP O1']));
  emit('step', 'input', '4');
  check('interface', 'final stop visible before its event', controls.work.textContent === 'Reprise signalée par le consommateur'
    && controls.finalState.textContent.includes('arrêt déclaré'));
  emit('source', 'input', 'x'.repeat(32769));
  check('interface', 'clear long trace', controls.card.hidden && controls.finalState.textContent === '');

  const agree = rows(chain);
  emit('mode', 'change', 'incident');
  emit('share', 'click', '');
  check('interface', 'handoff reports exact final status', !controls.handoffBox.hidden
    && controls.handoff.value.includes('Accès : Lecture constatée')
    && controls.handoff.value.includes('Tâche : Reprise non démontrée')
    && controls.handoff.value.includes('pas un journal primaire.'));
  check('interface', 'local selection only', controls.handoff.focused && controls.handoff.selected === controls.handoff.value
    && !/(?:navigator\.clipboard|clipboard\.write|document\.execCommand)/.test(page));
  const packet = controls.handoff.value;
  emit('step', 'input', '2');
  check('interface', 'historical position does not change handoff', controls.handoff.value === packet
    && controls.link.textContent === 'Accès non établi'
    && controls.finalState.textContent.includes('Lecture constatée'));
  check('interface', 'handoff contains no raw trace aliases', !/\b(?:D[12]|P[12]|R[12]|A[12]|S[12]|O[12])\b/.test(packet)
    && !packet.includes('LABEL_DOWN'));
  emit('mode', 'change', 'manual');
  check('interface', 'switch clears last handoff', controls.handoffBox.hidden
    && controls.share.hidden && controls.handoff.value === '');
  emit('source', 'input', agree + '\n2026-12-01T00:00:09Z UNCERTAIN O1');
  emit('step', 'input', '4');
  emit('share', 'click', '');
  check('interface', 'rewind has visibly different final handoff result', controls.work.textContent === 'Reprise signalée par le consommateur'
    && controls.handoff.value.includes('Tâche : Conclusion suspendue')
    && controls.handoff.value.includes('effet incertain'));
  emit('source', 'input', agree + ' trailing garbage');
  check('interface', 'invalid edit clears pending handoff', controls.handoffBox.hidden
    && controls.share.hidden && controls.handoff.value === '');
  emit('source', 'input', agree);
  emit('share', 'click', '');
  check('interface', 'same original result independently observed', controls.handoff.value.includes('Reprise signalée par le consommateur')
    && controls.handoff.value.includes('ni présence actuelle, ni clôture vérifiée'));
  return { counts, confirmed, red, projections };
}

const api = require('./reader.cjs');
const { readFileSync } = require('node:fs');
const actual = verify(api, readFileSync(__dirname + '/relecture.html', 'utf8'));
const expected = JSON.parse(readFileSync(__dirname + '/results.json', 'utf8'));
if (JSON.stringify(actual) !== JSON.stringify(expected)) throw new Error('OUTPUT_DIVERGENCE');
console.log(JSON.stringify({ counts: actual.counts, confirmed: actual.confirmed }));
