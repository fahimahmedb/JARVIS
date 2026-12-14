/** Dedicated DEV view of the existing /api/status read-only seam.
 * No normal app boot, storage, cache, RPC, model, route selection or retry queue. */
type Dict = Record<string, unknown>
export type ConsultationSnapshot = {
  scope: string[]
  status: {
    source: 'PINNED_CLOSED_DEV'
    scope: string[]
    source_sha256: string
    captured_at: number
    observed_at: number
    freshness: 'UNKNOWN'
    fleet_sentinel: string
    profile_sentinel: string
    raw_tasks: [string, string, number, string | null, number | null][]
    execution: 'UNKNOWN'
    stop_barrier: 'UNKNOWN'
    quiescence: 'UNKNOWN'
    verified_completion: 'UNKNOWN'
  }
  document: Dict
  document_sha256: string
  environment: 'SYNTHETIC_DEV_ONLY'
  execution: 'UNKNOWN'
  verified_completion: 'UNKNOWN'
}
export type ConsultationView =
  | { kind: 'loading' | 'unavailable' | 'signed-out' }
  | { kind: 'ready'; snapshot: ConsultationSnapshot; documentFingerprint: string | null }

function record(x: unknown): x is Dict {
  return typeof x === 'object' && x !== null && !Array.isArray(x)
}
const digest = (x: unknown): x is string => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x)
const timestamp = (x: unknown): x is number => typeof x === 'number' && Number.isSafeInteger(x) && x > 0 && x <= 8640000000000
const scope = (x: unknown): x is string[] => Array.isArray(x) && x.length === 3 && x.every(y => typeof y === 'string' && y.length > 0)
const sentinel = (x: unknown) => x === 'PRESENT_OBSERVED' || x === 'ABSENT_OBSERVED'
export function parseConsultation(x: unknown): ConsultationSnapshot | null {
  if (!record(x) || !record(x.status) || !record(x.document)) return null
  const s = x.status
  const d = x.document
  if (x.environment !== 'SYNTHETIC_DEV_ONLY' || x.execution !== 'UNKNOWN' || x.verified_completion !== 'UNKNOWN'
      || s.source !== 'PINNED_CLOSED_DEV' || !scope(x.scope) || !scope(s.scope)
      || x.scope.some((v, i) => v !== (s.scope as string[])[i])
      || !digest(s.source_sha256) || !digest(x.document_sha256)
      || !timestamp(s.captured_at) || !timestamp(s.observed_at) || s.observed_at < s.captured_at
      || !sentinel(s.fleet_sentinel) || !sentinel(s.profile_sentinel)
      || ['freshness','execution','stop_barrier','quiescence','verified_completion'].some(k => s[k] !== 'UNKNOWN')
      || !Array.isArray(s.raw_tasks) || s.raw_tasks.length > 100
      || !s.raw_tasks.every(r => Array.isArray(r) && r.length === 5 && typeof r[0] === 'string'
         && typeof r[1] === 'string' && Number.isSafeInteger(r[2])
         && (r[3] === null || typeof r[3] === 'string') && (r[4] === null || Number.isSafeInteger(r[4])))
      || d.controller_coverage !== 'COMPLETE_VERIFIED' || d.model_coverage !== 'EXCERPTS_ONLY'
      || !digest(d.source_sha256) || typeof d.path !== 'string' || typeof d.source_blob !== 'string'
      || typeof d.commit !== 'string' || !Array.isArray(d.searches)) return null
  return x as unknown as ConsultationSnapshot
}

/** Local comparison of decoded content only, not a source or transport pin.
 * If unavailable, too large or slow, disable automatic reopening, not consultation.
 * The optional wait cap is a DEV presentation choice, not a recipe threshold. */
const DEV_FINGERPRINT_WAIT_MS = 250
async function fingerprintDocument(document: Dict, signal: AbortSignal): Promise<string | null> {
  let timer: ReturnType<typeof setTimeout> | null = null
  let abort: (() => void) | null = null
  try {
    const serialized = JSON.stringify(document)
    if (serialized.length > 1048576) return null
    const bytes = new TextEncoder().encode(serialized)
    if (bytes.length > 1048576 || !globalThis.crypto?.subtle || signal.aborted) return null
    const deadline = performance.now() + DEV_FINGERPRINT_WAIT_MS
    const stop = new Promise<null>(resolve => {
      abort = () => resolve(null)
      signal.addEventListener('abort', abort, {once:true})
      timer = setTimeout(abort, DEV_FINGERPRINT_WAIT_MS)
    })
    const result = await Promise.race([globalThis.crypto.subtle.digest('SHA-256', bytes), stop])
    if (result === null || signal.aborted || performance.now() >= deadline) return null
    const hash = new Uint8Array(result)
    if (hash.length !== 32) return null
    return Array.from(hash, b => b.toString(16).padStart(2, '0')).join('')
  } catch { return null }
  finally {
    if (timer !== null) clearTimeout(timer)
    if (abort !== null) signal.removeEventListener('abort', abort)
  }
}

/** DEV read cadence, reusing the existing 8 s request bound. Not a source
 * freshness, revocation latency or production qualification threshold. */
const DEV_RECHECK_MS = 8000

/** No old result survives refresh, failure, suspend, disposal or a late response. */
export function createConsultationReader(fetcher: typeof fetch, publish: (view: ConsultationView) => void) {
  let epoch = 0
  let active: AbortController | null = null
  let timer: ReturnType<typeof setTimeout> | null = null
  let recheck: ReturnType<typeof setTimeout> | null = null
  let disposed = false
  function invalidate() {
    epoch++
    if (timer !== null) clearTimeout(timer)
    timer = null
    if (recheck !== null) clearTimeout(recheck)
    recheck = null
    active?.abort()
    active = null
  }
  function suspend() {
    invalidate()
    if (!disposed) publish({kind:'unavailable'})
  }
  async function refresh(reason: 'explicit' | 'resume' = 'explicit') {
    // Positive lifecycle events can arrive in a burst. Share the existing
    // read and its original deadline; explicit refresh may still supersede.
    if (disposed || (reason === 'resume' && active !== null)) return
    invalidate()
    const own = epoch
    const controller = new AbortController()
    active = controller
    const deadline = performance.now() + 8000
    function stillCurrent() {
      if (own !== epoch || disposed) return false
      if (performance.now() >= deadline) { suspend(); return false }
      return true
    }
    publish({kind:'loading'})
    timer = setTimeout(() => { if (own === epoch) suspend() }, 8000)
    try {
      const r = await fetcher('/api/status', {
        method:'GET', credentials:'same-origin', cache:'no-store', redirect:'error', signal:controller.signal
      })
      if (!stillCurrent()) return
      if (r.status !== 200) {
        // Headers suffice for a rejected read. Release its unread body before
        // finally drops the active controller; do not keep a background transfer.
        controller.abort()
        publish({kind:r.status === 401 ? 'signed-out' : 'unavailable'})
        return
      }
      const result = parseConsultation(await r.json())
      if (!stillCurrent()) return
      const documentFingerprint = result ? await fingerprintDocument(result.document, controller.signal) : null
      if (!stillCurrent()) return
      publish(result ? {kind:'ready',snapshot:result,documentFingerprint} : {kind:'unavailable'})
      // A server can close or revoke while Safari remains online and visible.
      // Re-read through the same gate, clear the old view before the request,
      // and stop on failure. No automatic retry of a failed read or mutation.
      if (result && own === epoch && !disposed) {
        recheck = setTimeout(() => {
          if (own === epoch && !disposed) void refresh()
        }, DEV_RECHECK_MS)
      }
    } catch {
      if (own === epoch && !disposed) publish({kind:'unavailable'})
    } finally {
      if (own === epoch) {
        if (timer !== null) clearTimeout(timer)
        timer = null
        active = null
      }
    }
  }
  return {refresh, suspend, dispose() { disposed = true; invalidate() }}
}
