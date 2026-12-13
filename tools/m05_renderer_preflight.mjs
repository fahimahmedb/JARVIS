// M05: read-only candidate gate for a pre-admitted, sealed renderer artifact.
// This neither establishes provenance nor launches, rebuilds or installs anything.
import { createHash } from 'node:crypto'
import { lstatSync, readFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

function regularTree(path) {
  const st = lstatSync(path)
  if (st.isFile()) return true
  if (!st.isDirectory()) return false
  return readdirSync(path).every(name => regularTree(join(path, name)))
}

export function verifyRenderer({ out, expectedReceiptSha256, outputIntact }) {
  // The expected receipt digest and the native checker must be supplied from
  // trusted evidence, not from the artifact being checked. The caller must
  // also ensure the artifact cannot change between preflight and use.
  if (typeof expectedReceiptSha256 !== 'string' ||
      !/^[a-f0-9]{64}$/.test(expectedReceiptSha256) ||
      typeof outputIntact !== 'function') return 'BLOCK_TRUST_INPUT'
  try {
    if (!lstatSync(out).isDirectory() || !regularTree(out)) return 'BLOCK_NONREGULAR_TREE'
    if (!lstatSync(join(out, 'index.html')).isFile()) return 'BLOCK_INDEX'
    if (readdirSync(out).includes('.hermes-stale')) return 'BLOCK_STALE'
    const path = join(out, 'hermes-build.json')
    if (!lstatSync(path).isFile()) return 'BLOCK_RECEIPT'
    const actual = createHash('sha256').update(readFileSync(path)).digest('hex')
    if (actual !== expectedReceiptSha256) return 'BLOCK_RECEIPT_IDENTITY'
    if (outputIntact(out, 'webapp') !== true) return 'BLOCK_OUTPUT_INTEGRITY'
    return 'PASS_SCOPE_RENDERER_RECEIPT_AND_NATIVE_OUTPUT'
  } catch {
    return 'BLOCK_RENDERER_UNREADABLE'
  }
}
