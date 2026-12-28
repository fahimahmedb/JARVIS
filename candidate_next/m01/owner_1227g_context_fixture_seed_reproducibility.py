"""Reproducible context-fixture generation — OWNER 2026-12-27 G, M01, DEV candidate only.

Mission: stable generation over seed, rows, tool_instruction and tool_value
conforming to the versioned ``make_fixture``, plus the exact fingerprints of
two independent productions.

Contract reuse (REUSE first):
- Generation is *delegated* to the versioned ``make_fixture`` in
  ``tools/m01_context_fixture.py``: same inputs, same refusals, no parallel
  reimplementation that could drift from the pinned contract.
- Identity follows the SFD rule ("Identité SHA256 canonique ... libellé
  exclu"): canonical SHA-256 over the four inputs and the produced outputs
  (prompt digest, oracle digest); the label is deliberately not part of the
  identity, so relabelling an identical fixture keeps its identity.

No fixture is an inference measurement: this module exposes no counter, no
endpoint and no model. ``INFERENCE_MEASUREMENT`` stays ``None`` and
``as_token_count`` always refuses; the native formatted-prompt token count
remains the caller's separately admitted measurement.

Scope: DEV candidate only — no network, no I/O beyond reading the pinned
versioned source, no production effect, no product qualification.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from importlib import util as importlib_util
from pathlib import Path

SCOPE = 'synthetic_fixture_generation_only'
QUALIFIED = False
INFERENCE_MEASUREMENT = None

MODULE_PATH = Path(__file__).resolve()
REPO_ROOT = MODULE_PATH.parents[2]
VERSIONED_SOURCE = REPO_ROOT / 'tools' / 'm01_context_fixture.py'
# Manifest pin of the versioned source this candidate conforms to; the
# produced records carry the source digest actually read at runtime.
VERSIONED_SOURCE_SHA256 = '248e6363076b233ce63a106047434efb026b913ced12536adfe4e97436dc6a47'

MIN_RUNS = 2
MAX_RUNS = 3
CHILD_TIMEOUT_SECONDS = 60
USAGE = ('usage: owner_1227g_context_fixture_seed_reproducibility.py '
         '--emit SEED ROWS TOOL_INSTRUCTION TOOL_VALUE [--label LABEL]')

_module_cache = {}


def versioned():
    """Load the pinned versioned source once; fail closed when absent."""
    cached = _module_cache.get('module')
    if cached is not None:
        return cached
    if not VERSIONED_SOURCE.is_file():
        raise RuntimeError('versioned make_fixture source missing: %s' % VERSIONED_SOURCE)
    spec = importlib_util.spec_from_file_location(
        '_jarvis_versioned_m01_context_fixture', str(VERSIONED_SOURCE))
    if spec is None or spec.loader is None:
        raise RuntimeError('cannot load versioned make_fixture source')
    module = importlib_util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if not callable(getattr(module, 'make_fixture', None)):
        raise RuntimeError('versioned source does not expose make_fixture')
    _module_cache['module'] = module
    return module


def versioned_source_sha256():
    """Digest of the versioned source actually used for generation."""
    return hashlib.sha256(VERSIONED_SOURCE.read_bytes()).hexdigest()


def make_fixture(seed, rows, tool_instruction, tool_value):
    """Versioned contract reused unchanged: identical inputs, identical refusals."""
    return versioned().make_fixture(seed, rows, tool_instruction, tool_value)


def _canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(',', ':'), allow_nan=False).encode('utf-8')


def oracle_sha256(oracle):
    """Canonical SHA-256 of the produced oracle (expected answer)."""
    return hashlib.sha256(_canonical([list(pair) for pair in oracle])).hexdigest()


def fixture_identity(seed, rows, tool_instruction, tool_value, fixture):
    """Canonical SHA-256 identity of inputs plus produced outputs.

    ``fixture`` must be the one produced from exactly these four inputs.
    No label parameter exists here: relabelling cannot change the identity.
    """
    record = {
        'inputs': {'rows': rows,
                   'seed': seed,
                   'tool_instruction': tool_instruction,
                   'tool_value': tool_value},
        'kind': 'synthetic_context_fixture',
        'outputs': {'oracle_sha256': oracle_sha256(fixture.oracle),
                    'prompt_sha256': fixture.prompt_sha256},
    }
    return hashlib.sha256(_canonical(record)).hexdigest()


def produce(seed, rows, tool_instruction, tool_value, *, label=None):
    """One stable production with its exact fingerprints.

    The record documents its scope (synthetic generation only), carries
    ``inference_measurement: None`` and the digest of the versioned source,
    and is fully JSON-serialisable for the isolated ``--emit`` entry.
    """
    if label is not None and not isinstance(label, str):
        raise ValueError('label must be a string')
    fixture = make_fixture(seed, rows, tool_instruction, tool_value)
    return {
        'identity_sha256': fixture_identity(seed, rows, tool_instruction,
                                            tool_value, fixture),
        'inference_measurement': INFERENCE_MEASUREMENT,
        'kind': 'synthetic_context_fixture',
        'label': label,
        'oracle': [list(pair) for pair in fixture.oracle],
        'oracle_sha256': oracle_sha256(fixture.oracle),
        'producer_pid': os.getpid(),
        'prompt_sha256': fixture.prompt_sha256,
        'qualified': QUALIFIED,
        'rows': rows,
        'scope': SCOPE,
        'versioned_source_sha256': versioned_source_sha256(),
    }


def independent_productions(seed, rows, tool_instruction, tool_value, *,
                            label=None, runs=2):
    """Exact fingerprints of ``runs`` isolated child-process productions.

    Each run is a separate OS process executing the ``--emit`` entry; the
    summary reports the fingerprint triple of every run, whether they are
    all identical, and whether they match the local (in-process) production.
    No count, endpoint or model is involved.
    """
    if type(runs) is not int or not MIN_RUNS <= runs <= MAX_RUNS:
        raise ValueError('%d to %d independent productions required'
                         % (MIN_RUNS, MAX_RUNS))
    argv = [sys.executable, str(MODULE_PATH), '--emit', str(seed), str(rows),
            str(tool_instruction), str(tool_value)]
    if label is not None:
        argv += ['--label', str(label)]
    records, pids = [], []
    for _ in range(runs):
        child = subprocess.Popen(argv, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, text=True)
        try:
            stdout, stderr = child.communicate(timeout=CHILD_TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            child.kill()
            child.communicate()
            raise RuntimeError('independent production timed out')
        if child.returncode != 0:
            raise RuntimeError('independent production refused (exit %d): %s'
                               % (child.returncode, stderr.strip()[-500:]))
        try:
            records.append(json.loads(stdout))
        except ValueError as exc:
            raise RuntimeError('independent production emitted invalid JSON: %r'
                               % stdout[:200]) from exc
        pids.append(child.pid)
    keys = ('identity_sha256', 'oracle_sha256', 'prompt_sha256')
    fingerprints = [{k: record[k] for k in keys} for record in records]
    local = produce(seed, rows, tool_instruction, tool_value, label=label)
    local_fingerprint = {k: local[k] for k in keys}
    return {
        'child_pids': pids,
        'fingerprints': fingerprints,
        'identical': all(fp == fingerprints[0] for fp in fingerprints),
        'matches_local': all(fp == local_fingerprint for fp in fingerprints),
        'parent_pid': os.getpid(),
        'productions': runs,
        'qualified': False,
        'records': records,
        'scope': SCOPE,
    }


def as_token_count(*args, **kwargs):
    """Always refuse: a fixture is data, never an inference measurement."""
    raise ValueError('a synthetic fixture is never an inference measurement; '
                      'use the separately admitted native counter')


def main(argv=None):
    """Isolated ``--emit`` entry: print one production as canonical JSON."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if len(argv) < 5 or argv[0] != '--emit':
        print(USAGE, file=sys.stderr)
        return 2
    seed, rows_text, tool_instruction, tool_value = argv[1:5]
    rest, label = argv[5:], None
    if rest:
        if len(rest) != 2 or rest[0] != '--label':
            print(USAGE, file=sys.stderr)
            return 2
        label = rest[1]
    try:
        rows = int(rows_text)
    except ValueError:
        print('rows must be an integer', file=sys.stderr)
        return 2
    record = produce(seed, rows, tool_instruction, tool_value, label=label)
    print(json.dumps(record, sort_keys=True, ensure_ascii=False,
                     separators=(',', ':'), allow_nan=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
