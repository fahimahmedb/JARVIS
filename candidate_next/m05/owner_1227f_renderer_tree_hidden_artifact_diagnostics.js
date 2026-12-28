'use strict';
// M05 candidate — readable inventory diagnostics for hidden artifacts in a
// renderer delivery tree (DEV_CANDIDATE_ONLY).
//
// Versioned contract read from tools/m05_renderer_preflight.mjs:
//
//   function regularTree(path) {
//     const st = lstatSync(path)
//     if (st.isFile()) return true
//     if (!st.isDirectory()) return false
//     return readdirSync(path).every(name => regularTree(join(path, name)))
//   }
//
// The gate uses regularTree to reject any non-regular tree with a single
// coarse code (BLOCK_NONREGULAR_TREE). This module reuses those exact
// semantics and adds the readable part the gate does not provide: an inventory
// diff against a declared expectation that preserves the NATURE of every
// unexpected entry instead of flattening it:
//
//   - unexpectedFiles   extra regular file (e.g. a leftover or hidden artifact)
//   - unexpectedDirs    extra directory (its subtree is pruned, reported once)
//   - unexpectedSpecial extra non-regular entry: symlink/fifo/socket/device/
//                        other, with its concrete kind
//   - missingFiles / missingDirs  absent expected entries, file vs dir distinct
//   - typeMismatches    expected entry exists but with the wrong nature
//   - hiddenArtifacts   dot-named unexpected entries (incl. STALE_MARKER
//                       '.hermes-stale'), nature still kept in the lists above
//
// The result is a diagnostic only. It is neither an installation receipt nor
// a product qualification: no receipt identity, install or PASS/qualification
// field is produced. The inspection is strictly read-only (lstat/readdir,
// symlinks never followed) and performs no network, no writes, no execution.

const { lstatSync, readdirSync } = require('node:fs');
const { join } = require('node:path');

/** Scope of this candidate: never a receipt, never a qualification. */
const SCOPE = 'DEV_CANDIDATE_ONLY_NOT_AN_INSTALLATION_RECEIPT_NOT_QUALIFICATION';

/** Same marker the versioned gate looks for at the tree root. */
const STALE_MARKER = '.hermes-stale';

const BLOCK = Object.freeze({
  ROOT_UNREADABLE: 'BLOCK_ROOT_UNREADABLE',
  ROOT_NOT_A_DIRECTORY: 'BLOCK_ROOT_NOT_A_DIRECTORY',
  TREE_UNREADABLE: 'BLOCK_TREE_UNREADABLE',
  TRUST_INPUT: 'BLOCK_TRUST_INPUT',
});

/**
 * Exact copy of regularTree from tools/m05_renderer_preflight.mjs (read-only,
 * lstat-based, symlinks and other specials are NOT regular entries).
 * Throws when the path cannot be lstat'ed, as the versioned function does.
 */
function regularTree(path) {
  const st = lstatSync(path);
  if (st.isFile()) return true;
  if (!st.isDirectory()) return false;
  return readdirSync(path).every(name => regularTree(join(path, name)));
}

/** Nature of a single entry, read from lstat without following it. */
function entryKind(st) {
  if (st.isFile()) return 'file';
  if (st.isDirectory()) return 'directory';
  if (st.isSymbolicLink()) return 'symlink';
  if (st.isFIFO()) return 'fifo';
  if (st.isSocket()) return 'socket';
  if (st.isBlockDevice()) return 'block_device';
  if (st.isCharacterDevice()) return 'character_device';
  return 'other';
}

const isHidden = name => name.startsWith('.');

function normalizeExpectationPath(value) {
  if (typeof value !== 'string' || value.length === 0) return null;
  if (value.startsWith('/') || value.includes('\\')) return null;
  const segments = value.split('/');
  if (segments.some(s => s === '' || s === '.' || s === '..')) return null;
  return segments.join('/');
}

function addExpectations(map, values, kind) {
  if (values == null) return;
  if (!Array.isArray(values)) throw new Error('trust input');
  for (const value of values) {
    const rel = normalizeExpectationPath(value);
    if (rel === null) throw new Error('trust input');
    const previous = map.get(rel);
    if (previous && previous !== kind) throw new Error('trust input');
    map.set(rel, kind);
  }
}

function emptyReport(root) {
  return {
    scope: SCOPE,
    root: root,
    ok: false,
    regularTree: false,
    staleMarkerPresent: false,
    missingFiles: [],
    missingDirs: [],
    unexpectedFiles: [],
    unexpectedDirs: [],
    unexpectedSpecial: [],
    hiddenArtifacts: [],
    typeMismatches: [],
    reason: null,
  };
}

function byPath(a, b) {
  const left = typeof a === 'string' ? a : a.path;
  const right = typeof b === 'string' ? b : b.path;
  return left < right ? -1 : left > right ? 1 : 0;
}

const pathExists = abs => {
  try {
    lstatSync(abs);
    return true;
  } catch {
    return false;
  }
};

/**
 * Inventory diff of a small synthetic renderer tree against the declared
 * expectation, using the versioned regularTree semantics.
 *
 * @param {object} input
 * @param {string} input.root          directory to inspect (read-only)
 * @param {string[]} [input.expectedFiles]  relative paths expected to be files
 * @param {string[]} [input.expectedDirs]   relative paths expected to be dirs
 * @returns {object} diagnostic report — never an installation receipt and
 *                   never a product qualification.
 */
function diagnoseRendererTree({ root, expectedFiles = [], expectedDirs = [] } = {}) {
  const report = emptyReport(typeof root === 'string' ? root : String(root));
  if (typeof root !== 'string' || root.length === 0) {
    report.reason = BLOCK.TRUST_INPUT;
    return report;
  }
  const expectations = new Map();
  try {
    addExpectations(expectations, expectedFiles, 'file');
    addExpectations(expectations, expectedDirs, 'directory');
  } catch {
    report.reason = BLOCK.TRUST_INPUT;
    return report;
  }

  let rootStat;
  try {
    rootStat = lstatSync(root);
  } catch {
    report.reason = BLOCK.ROOT_UNREADABLE;
    return report;
  }
  if (!rootStat.isDirectory()) {
    report.reason = BLOCK.ROOT_NOT_A_DIRECTORY;
    return report;
  }
  try {
    report.regularTree = regularTree(root);
  } catch {
    report.reason = BLOCK.TREE_UNREADABLE;
    return report;
  }

  const checked = new Set();
  const visit = relDir => {
    const abs = relDir ? join(root, ...relDir.split('/')) : root;
    let names;
    try {
      names = readdirSync(abs).sort();
    } catch {
      if (report.reason === null) report.reason = BLOCK.TREE_UNREADABLE;
      return;
    }
    for (const name of names) {
      const rel = relDir ? `${relDir}/${name}` : name;
      let st;
      try {
        st = lstatSync(join(abs, name));
      } catch {
        if (report.reason === null) report.reason = BLOCK.TREE_UNREADABLE;
        continue;
      }
      const kind = entryKind(st);
      checked.add(rel);
      const expected = expectations.get(rel);
      if (expected) {
        if (kind !== expected) {
          report.typeMismatches.push({ path: rel, expected, actual: kind });
          continue;
        }
        if (expected === 'directory') visit(rel);
        continue;
      }
      if (isHidden(name)) report.hiddenArtifacts.push(rel);
      if (kind === 'directory') {
        report.unexpectedDirs.push(rel); // subtree pruned: reported once
      } else if (kind === 'file') {
        report.unexpectedFiles.push(rel);
      } else {
        report.unexpectedSpecial.push({ path: rel, kind });
      }
    }
  };
  visit('');

  // Expectations never reached by the walk (missing ancestor, pruned
  // ancestor or absent entry) are resolved directly, keeping the file/dir
  // distinction instead of guessing.
  for (const [rel, kind] of expectations) {
    if (checked.has(rel)) continue;
    const abs = join(root, ...rel.split('/'));
    if (!pathExists(abs)) {
      if (kind === 'file') report.missingFiles.push(rel);
      else report.missingDirs.push(rel);
      continue;
    }
    let actual;
    try {
      actual = entryKind(lstatSync(abs));
    } catch {
      if (report.reason === null) report.reason = BLOCK.TREE_UNREADABLE;
      continue;
    }
    if (actual !== kind) report.typeMismatches.push({ path: rel, expected: kind, actual });
  }

  report.missingFiles.sort(byPath);
  report.missingDirs.sort(byPath);
  report.unexpectedFiles.sort(byPath);
  report.unexpectedDirs.sort(byPath);
  report.unexpectedSpecial.sort(byPath);
  report.hiddenArtifacts.sort(byPath);
  report.typeMismatches.sort(byPath);
  report.staleMarkerPresent = report.hiddenArtifacts.some(
    rel => rel === STALE_MARKER || rel.endsWith(`/${STALE_MARKER}`),
  );
  report.ok =
    report.reason === null &&
    report.regularTree &&
    report.missingFiles.length === 0 &&
    report.missingDirs.length === 0 &&
    report.unexpectedFiles.length === 0 &&
    report.unexpectedDirs.length === 0 &&
    report.unexpectedSpecial.length === 0 &&
    report.typeMismatches.length === 0;
  return report;
}

module.exports = {
  BLOCK,
  SCOPE,
  STALE_MARKER,
  diagnoseRendererTree,
  entryKind,
  regularTree,
};
