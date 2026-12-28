'use strict';
// Deterministic node --test suite for
// candidate_next/m05/owner_1227f_renderer_tree_hidden_artifact_diagnostics.js
// (DEV_CANDIDATE_ONLY). Read-only inspection of small synthetic trees in a
// throwaway scratch under /tmp/opencode. No network, no user data, no writes
// inside the repository, no product qualification claim.

const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const { execFileSync } = require('node:child_process');

const {
  BLOCK,
  SCOPE,
  STALE_MARKER,
  diagnoseRendererTree,
  entryKind,
  regularTree,
} = require('./owner_1227f_renderer_tree_hidden_artifact_diagnostics.js');

const REPO_ROOT = path.resolve(__dirname, '..', '..');
const VERSIONED_GATE = path.join(REPO_ROOT, 'tools', 'm05_renderer_preflight.mjs');
const SCRATCH_ROOT = fs.existsSync('/tmp/opencode') ? '/tmp/opencode' : os.tmpdir();

// Reference renderer fixture: what a correct small renderer delivery contains.
const CLEAN_FILES = ['index.html', 'hermes-build.json', 'assets/app.css', 'assets/app.js'];
const CLEAN_DIRS = ['assets'];
const CLEAN_SPEC = {
  'index.html': '<!doctype html>',
  'hermes-build.json': '{"ok":true}',
  'assets/app.css': 'body{}',
  'assets/app.js': 'console.log(1)',
};

let scratchCount = 0;

function materialize(root, spec) {
  for (const [rel, value] of Object.entries(spec)) {
    const abs = path.join(root, ...rel.split('/'));
    if (value === null) {
      fs.mkdirSync(abs, { recursive: true });
    } else if (value && typeof value === 'object' && 'symlink' in value) {
      fs.mkdirSync(path.dirname(abs), { recursive: true });
      fs.symlinkSync(value.symlink, abs);
    } else if (value && typeof value === 'object' && value.fifo) {
      fs.mkdirSync(path.dirname(abs), { recursive: true });
      execFileSync('mkfifo', [abs]);
    } else {
      fs.mkdirSync(path.dirname(abs), { recursive: true });
      fs.writeFileSync(abs, String(value));
    }
  }
}

function scratch(t, spec = {}) {
  const base = fs.mkdtempSync(path.join(SCRATCH_ROOT, `m05-renderer-tree-${scratchCount++}-`));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const root = path.join(base, 'out');
  fs.mkdirSync(root, { recursive: true });
  materialize(root, spec);
  return root;
}

const diagnose = (root, extra = {}) =>
  diagnoseRendererTree({ root, expectedFiles: CLEAN_FILES, expectedDirs: CLEAN_DIRS, ...extra });

// ---------------------------------------------------------------- positives --

test('positive: clean renderer tree reports an empty diff', t => {
  const report = diagnose(scratch(t, CLEAN_SPEC));
  assert.equal(report.ok, true);
  assert.equal(report.regularTree, true);
  assert.equal(report.reason, null);
  assert.equal(report.staleMarkerPresent, false);
  for (const key of [
    'missingFiles', 'missingDirs', 'unexpectedFiles', 'unexpectedDirs',
    'unexpectedSpecial', 'hiddenArtifacts', 'typeMismatches',
  ]) {
    assert.deepEqual(report[key], [], key);
  }
});

test('positive: extra file is reported as an unexpected file only', t => {
  const spec = { ...CLEAN_SPEC, 'assets/leftover.map': '{}' };
  const report = diagnose(scratch(t, spec));
  assert.equal(report.ok, false);
  assert.deepEqual(report.unexpectedFiles, ['assets/leftover.map']);
  assert.deepEqual(report.unexpectedDirs, []);
  assert.deepEqual(report.unexpectedSpecial, []);
  assert.deepEqual(report.missingFiles, []);
  assert.deepEqual(report.missingDirs, []);
  assert.equal(report.regularTree, true, 'a plain extra file stays regular');
});

test('positive: extra directory is reported as a directory and its subtree pruned', t => {
  const spec = { ...CLEAN_SPEC, 'cache/tmp.js': 'x', 'cache/nested/inner.js': 'y' };
  const report = diagnose(scratch(t, spec));
  assert.equal(report.ok, false);
  assert.deepEqual(report.unexpectedDirs, ['cache']);
  assert.deepEqual(report.unexpectedFiles, [], 'subtree of an unexpected dir is pruned');
  assert.deepEqual(report.hiddenArtifacts, []);
});

test('positive: missing file and missing directory are never conflated', t => {
  // One expected file absent, its parent directory present: file only.
  const spec = { ...CLEAN_SPEC };
  delete spec['assets/app.js'];
  const report = diagnose(scratch(t, spec));
  assert.equal(report.ok, false);
  assert.deepEqual(report.missingFiles, ['assets/app.js']);
  assert.deepEqual(report.missingDirs, []);
  assert.deepEqual(report.unexpectedFiles, []);
  assert.deepEqual(report.unexpectedDirs, []);

  // Expected directory absent entirely: directory reported, and its expected
  // files reported separately as missing files.
  const root = scratch(t, { 'index.html': '<!doctype html>', 'hermes-build.json': '{}' });
  const noAssets = diagnose(root);
  assert.equal(noAssets.ok, false);
  assert.deepEqual(noAssets.missingDirs, ['assets']);
  assert.deepEqual(noAssets.missingFiles, ['assets/app.css', 'assets/app.js']);
  assert.deepEqual(noAssets.unexpectedFiles, []);
  assert.deepEqual(noAssets.unexpectedDirs, []);
});

test('positive: hidden artifact keeps its nature and is listed under hiddenArtifacts', t => {
  const spec = {
    ...CLEAN_SPEC,
    [STALE_MARKER]: 'stale',
    'assets/.app.js.swp': 'v3',
    'assets/extra.js': 'x',
  };
  const report = diagnose(scratch(t, spec));
  assert.equal(report.ok, false);
  assert.equal(report.staleMarkerPresent, true);
  // Nature preserved: both hidden entries are files, not dirs, and the plain
  // extra file is not reported as hidden.
  assert.deepEqual(report.unexpectedFiles.sort(), [STALE_MARKER, 'assets/.app.js.swp', 'assets/extra.js']);
  assert.deepEqual(report.hiddenArtifacts, [STALE_MARKER, 'assets/.app.js.swp']);
  assert.deepEqual(report.unexpectedDirs, []);
});

test('positive: hidden extra directory is a directory and still hidden', t => {
  const spec = { ...CLEAN_SPEC, '.cache/tmp.js': 'x' };
  const report = diagnose(scratch(t, spec));
  assert.equal(report.ok, false);
  assert.deepEqual(report.unexpectedDirs, ['.cache']);
  assert.deepEqual(report.hiddenArtifacts, ['.cache']);
  assert.deepEqual(report.unexpectedFiles, []);
});

test('positive: symlink entry is reported as a non-regular special entry', t => {
  const spec = { ...CLEAN_SPEC, 'assets/evil.js': { symlink: '../index.html' } };
  const report = diagnose(scratch(t, spec));
  assert.equal(report.ok, false);
  assert.deepEqual(report.unexpectedSpecial, [{ path: 'assets/evil.js', kind: 'symlink' }]);
  assert.equal(report.regularTree, false, 'matches versioned regularTree: symlink is not regular');
  assert.deepEqual(report.unexpectedFiles, []);
});

test('positive: fifo is reported as a special entry without hanging the scan', t => {
  const spec = { ...CLEAN_SPEC, 'assets/pipe': { fifo: true } };
  const started = Date.now();
  const report = diagnose(scratch(t, spec));
  assert.ok(Date.now() - started < 10000, 'fifo must not block the inventory');
  assert.equal(report.ok, false);
  assert.deepEqual(report.unexpectedSpecial, [{ path: 'assets/pipe', kind: 'fifo' }]);
  assert.equal(report.regularTree, false);
});

test('positive: wrong nature at an expected path is a type mismatch, not missing/unexpected', t => {
  // 'index.html' exists but as a directory: not missing, not an extra entry.
  const report = diagnose(scratch(t, { ...CLEAN_SPEC, 'index.html': null }));
  assert.equal(report.ok, false);
  assert.deepEqual(report.typeMismatches, [{ path: 'index.html', expected: 'file', actual: 'directory' }]);
  assert.deepEqual(report.missingFiles, []);
  assert.deepEqual(report.unexpectedDirs, []);
  assert.deepEqual(report.unexpectedFiles, []);
});

test('positive: regularTree mirrors the versioned gate outcome on the same trees', async t => {
  const gate = await import(`file://${VERSIONED_GATE}`);
  assert.equal(typeof gate.verifyRenderer, 'function', 'versioned interface must stay readable');

  const digest = 'f'.repeat(64); // trusted-style 64-hex input, never a real receipt
  const intact = () => true;

  const clean = scratch(t, CLEAN_SPEC);
  const cleanReport = diagnose(clean);
  assert.equal(cleanReport.ok, true);
  assert.equal(cleanReport.regularTree, true);
  // Clean + regular: the versioned gate passes the regularity/index/stale
  // checks and reaches the receipt-identity comparison.
  assert.equal(gate.verifyRenderer({ out: clean, expectedReceiptSha256: digest, outputIntact: intact }),
    'BLOCK_RECEIPT_IDENTITY');

  const symlinked = scratch(t, { ...CLEAN_SPEC, 'leak.js': { symlink: 'index.html' } });
  const symlinkReport = diagnose(symlinked);
  assert.equal(symlinkReport.regularTree, false);
  assert.equal(gate.verifyRenderer({ out: symlinked, expectedReceiptSha256: digest, outputIntact: intact }),
    'BLOCK_NONREGULAR_TREE');

  const stale = scratch(t, { ...CLEAN_SPEC, [STALE_MARKER]: 'stale' });
  const staleReport = diagnose(stale);
  assert.equal(staleReport.staleMarkerPresent, true);
  assert.equal(gate.verifyRenderer({ out: stale, expectedReceiptSha256: digest, outputIntact: intact }),
    'BLOCK_STALE');

  // Missing 'index.html': the versioned gate lstat-throws and collapses the
  // cause into BLOCK_RENDERER_UNREADABLE, while the candidate reports the
  // precise missing entry (this is the readable-diagnostic gap being filled).
  const noIndex = scratch(t, { 'hermes-build.json': '{}' });
  const noIndexReport = diagnoseRendererTree({ root: noIndex, expectedFiles: ['index.html'] });
  assert.deepEqual(noIndexReport.missingFiles, ['index.html']);
  assert.equal(gate.verifyRenderer({ out: noIndex, expectedReceiptSha256: digest, outputIntact: intact }),
    'BLOCK_RENDERER_UNREADABLE');

  // 'index.html' present but not a file: the gate's BLOCK_INDEX is reachable,
  // and the candidate names the same nature (file expected, directory found).
  const wrongNature = scratch(t, { ...CLEAN_SPEC, 'index.html': null });
  const wrongReport = diagnose(wrongNature);
  assert.deepEqual(wrongReport.typeMismatches,
    [{ path: 'index.html', expected: 'file', actual: 'directory' }]);
  assert.equal(gate.verifyRenderer({ out: wrongNature, expectedReceiptSha256: digest, outputIntact: intact }),
    'BLOCK_INDEX');
});

test('positive: regularTree and entryKind behave like the versioned source', t => {
  const root = scratch(t, { 'a.txt': 'x', 'sub/b.txt': 'y' });
  assert.equal(regularTree(path.join(root, 'a.txt')), true, 'a file is regular');
  assert.equal(regularTree(root), true);

  const withLink = scratch(t, { 'a.txt': 'x', 'l': { symlink: 'a.txt' } });
  assert.equal(regularTree(withLink), false);

  // Parity: the versioned regularTree throws on an unreadable path instead of
  // returning false (verifyRenderer catches it and answers
  // BLOCK_RENDERER_UNREADABLE).
  assert.throws(() => regularTree(path.join(root, 'missing')), /ENOENT/);

  assert.equal(entryKind(fs.lstatSync(path.join(root, 'a.txt'))), 'file');
  assert.equal(entryKind(fs.lstatSync(path.join(root, 'sub'))), 'directory');
  assert.equal(entryKind(fs.lstatSync(path.join(withLink, 'l'))), 'symlink');
});

test('positive: two runs on the same tree give an identical report (deterministic)', t => {
  const root = scratch(t, { ...CLEAN_SPEC, [STALE_MARKER]: 'x', 'extra.bin': 'y' });
  materialize(root, { 'deep/nested/leaf.txt': 'z', 'deep/nested/.swp': 'q' });
  const first = diagnose(root);
  const second = diagnose(root);
  assert.deepEqual(first, second);
});

// ---------------------------------------------------------------- negatives --

test('negative: missing root is BLOCK_ROOT_UNREADABLE, never a pass', t => {
  const base = fs.mkdtempSync(path.join(SCRATCH_ROOT, 'm05-renderer-tree-missing-'));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const report = diagnose(path.join(base, 'does-not-exist'));
  assert.equal(report.ok, false);
  assert.equal(report.reason, BLOCK.ROOT_UNREADABLE);
  assert.deepEqual(report.unexpectedFiles, []);
});

test('negative: root that is a file is BLOCK_ROOT_NOT_A_DIRECTORY', t => {
  const base = fs.mkdtempSync(path.join(SCRATCH_ROOT, 'm05-renderer-tree-file-'));
  t.after(() => fs.rmSync(base, { recursive: true, force: true }));
  const file = path.join(base, 'out');
  fs.writeFileSync(file, 'not a tree');
  const report = diagnose(file);
  assert.equal(report.ok, false);
  assert.equal(report.reason, BLOCK.ROOT_NOT_A_DIRECTORY);
  assert.equal(report.regularTree, false);
});

test('negative: no root or a traversal expectation is BLOCK_TRUST_INPUT', () => {
  assert.equal(diagnoseRendererTree().reason, BLOCK.TRUST_INPUT);
  assert.equal(diagnoseRendererTree({ root: '' }).reason, BLOCK.TRUST_INPUT);
  const traversal = diagnoseRendererTree({
    root: '/tmp',
    expectedFiles: ['../outside.txt'],
  });
  assert.equal(traversal.reason, BLOCK.TRUST_INPUT);
  const absolute = diagnoseRendererTree({ root: '/tmp', expectedFiles: ['/etc/passwd'] });
  assert.equal(absolute.reason, BLOCK.TRUST_INPUT);
  const contradictory = diagnoseRendererTree({
    root: '/tmp',
    expectedFiles: ['assets/app.js'],
    expectedDirs: ['assets/app.js'],
  });
  assert.equal(contradictory.reason, BLOCK.TRUST_INPUT);
});

test('negative: a dirty tree never reports ok and never emits receipt-like fields', t => {
  const report = diagnose(scratch(t, { ...CLEAN_SPEC, [STALE_MARKER]: 'x' }));
  assert.equal(report.ok, false);
  for (const forbidden of [
    'receipt', 'receiptSha256', 'installed', 'installation', 'qualified',
    'qualification', 'pass', 'verified', 'status',
  ]) {
    assert.equal(Object.prototype.hasOwnProperty.call(report, forbidden), false, forbidden);
  }
  assert.equal(report.scope, SCOPE);
  assert.equal(report.scope, 'DEV_CANDIDATE_ONLY_NOT_AN_INSTALLATION_RECEIPT_NOT_QUALIFICATION');
});

test('negative: a clean inventory with a non-regular tree is still not ok', t => {
  // Every path is accounted for, but a symlink breaks regularTree: no PASS.
  const spec = { ...CLEAN_SPEC, 'assets/link': { symlink: 'app.js' } };
  const root = scratch(t, spec);
  const report = diagnose(root);
  assert.equal(report.regularTree, false);
  assert.equal(report.ok, false);
  assert.deepEqual(report.unexpectedSpecial, [{ path: 'assets/link', kind: 'symlink' }]);
});

test('negative: a file where a directory is expected must not be counted as extra file', t => {
  const root = scratch(t, { 'index.html': '<!doctype html>', 'hermes-build.json': '{}' });
  fs.writeFileSync(path.join(root, 'assets'), 'flattened'); // dir expected, file present
  const report = diagnose(root);
  assert.equal(report.ok, false);
  assert.deepEqual(report.typeMismatches, [{ path: 'assets', expected: 'directory', actual: 'file' }]);
  assert.deepEqual(report.unexpectedFiles, []);
  assert.deepEqual(report.unexpectedDirs, []);
  assert.deepEqual(report.missingDirs, []);
  assert.ok(report.missingFiles.length > 0, 'children under the wrong-nature entry are reported missing');
});
