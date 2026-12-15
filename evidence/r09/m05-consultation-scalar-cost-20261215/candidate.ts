import type { ConsultationSnapshot, ConsultationView } from './m05-consultation-core'

/** Read-only DEV presentation of an existing M04 projection. Never an admission,
 * a signature check, a fresh observation, or a business verdict. */
type Dict = Record<string, unknown>
const record = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v)
const integer = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0
const positive = (v: unknown): v is number => integer(v) && v > 0
const hex = (v: unknown, length: number): v is string => typeof v === 'string' && v.length === length && /^[a-f0-9]+$/.test(v)
// Match the integrated M04 find_many wire contract, not a second authority gate.
const MAX_SOURCE_BYTES = 1048576
const MAX_SEGMENTS = 65
const SEGMENT_BYTES = 16384
const MIN_NONFINAL_BYTES = SEGMENT_BYTES - 3
// Necessary bounds from the canonical UTF-8 producer, not authentication.
const minTailBytes = (count: number): number => count === 0 ? 0 : count === 1 ? 1
  : (count - 2) * MIN_NONFINAL_BYTES + SEGMENT_BYTES + 1
function possibleSegmentCount(size: number, count: number): boolean {
  return size >= minTailBytes(count) && size <= count * SEGMENT_BYTES
}
type ConstrainCut = (k: number, lower: number, upper: number, allowed?: number[]) => boolean
function possibleExcerptPages(size: number, count: number, lo: number, hi: number, chars: string[], pages: number[], constrain: ConstrainCut): boolean {
  const first = pages[0], last = pages[pages.length - 1]
  const minCut = (k: number) => k === count ? size : Math.max(k * MIN_NONFINAL_BYTES, size - (count - k) * SEGMENT_BYTES)
  const maxCut = (k: number) => k === count ? size : Math.min(k * SEGMENT_BYTES, size - minTailBytes(count - k))
  if (lo < minCut(first) || hi > maxCut(last + 1)) return false
  if (!constrain(first, minCut(first), Math.min(maxCut(first), lo))
      || !constrain(last + 1, Math.max(minCut(last + 1), hi), maxCut(last + 1))) return false
  if (pages.length === 1) return true
  const permitted: number[] = []
  const lower = minCut(last), upper = maxCut(last)
  const backoff = (last - 1) * MIN_NONFINAL_BYTES + SEGMENT_BYTES + 1
  let cut = lo
  for (let i = 0; i + 1 < chars.length; i++) {
    cut += utf8Width(chars[i])
    const nextWidth = utf8Width(chars[i + 1])
    // A non-final cut can back off only within the next Unicode scalar.
    if (cut > lo && cut < hi && cut >= lower && cut <= upper
        && cut >= backoff - nextWidth) permitted.push(cut)
  }
  return constrain(last, lower, upper, permitted)
}
// Mirror the producer's _document_path/SAFE_NAME grammar; not a grant check.
const validPath = (v: unknown): v is string => typeof v === 'string' && v.length > 0 && v.length <= 512
  && v.split('/').every(part => part.length > 0 && part.length <= 101
    && /^[A-Za-z0-9]/.test(part) && !/[^A-Za-z0-9_.-]/.test(part))
const scalarText = (v: string) => !/[\uD800-\uDFFF]/u.test(v)
const validQuery = (v: string) => v.length > 0 && v.length <= 256 && scalarText(v)
  && !/[\x00-\x1f\x7f]/.test(v) && Array.from(v).length <= 128
// Scalar text is checked first. Avoid requiring optional fingerprint APIs here.
const utf8Width = (c: string) => {
  const n = c.codePointAt(0)!
  return n <= 0x7f ? 1 : n <= 0x7ff ? 2 : n <= 0xffff ? 3 : 4
}
const utf8Bytes = (chars: string[]) => chars.reduce((total, c) => total + utf8Width(c), 0)
const utf8Prefix = (chars: string[], end: number) => {
  let total = 0
  for (let i = 0; i < end; i++) total += utf8Width(chars[i])
  return total
}
export type SearchSummary = { query: string; matchingLines: number; shown: number; omitted: number; truncated: number }
export type DocumentSummary = { kind: 'unknown' } | {
  kind: 'reported'; path: string; commit: string; sourceBlob: string; sourceSha256: string;
  sourceBytes: number; segmentCount: number; searches: SearchSummary[];
  controllerCoverage: 'COMPLETE_VERIFIED'; modelCoverage: 'EXCERPTS_ONLY'; modelReceipt: 'UNKNOWN'; ownerReading: 'UNKNOWN'; businessVerdict: 'UNKNOWN'
}

export function summarizeProjection(input: unknown): DocumentSummary {
  const unknown = (): DocumentSummary => ({ kind: 'unknown' })
  if (!record(input)) return unknown()
  const d = input
  if (!validPath(d.path) || !hex(d.commit, 40) || !hex(d.source_blob, 40)
      || !hex(d.source_sha256, 64) || !integer(d.source_bytes) || d.source_bytes > MAX_SOURCE_BYTES
      || !integer(d.segment_count) || d.segment_count > MAX_SEGMENTS || d.segment_count > d.source_bytes
      || (d.source_bytes === 0) !== (d.segment_count === 0)
      || !possibleSegmentCount(d.source_bytes, d.segment_count)
      || d.controller_coverage !== 'COMPLETE_VERIFIED' || d.model_coverage !== 'EXCERPTS_ONLY'
      || d.search_semantics !== 'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE' || !Array.isArray(d.searches)
      || d.searches.length < 1 || d.searches.length > 4) return unknown()
  // All excerpts of one projection must admit the same observed cut positions.
  // Intersect necessary constraints only; unobserved segmentation stays unknown.
  const cuts = new Map<number, {lower: number; upper: number; allowed?: number[]}>()
  const constrainCut: ConstrainCut = (k, lower, upper, allowed) => {
    const prior = cuts.get(k), previousAllowed = prior?.allowed
    lower = Math.max(lower, prior?.lower ?? lower)
    upper = Math.min(upper, prior?.upper ?? upper)
    if (lower > upper) return false
    const possible = (allowed ?? previousAllowed)?.filter(n => n >= lower && n <= upper
      && (!allowed || !previousAllowed || previousAllowed.includes(n)))
    if (possible !== undefined && possible.length === 0) return false
    cuts.set(k, {lower, upper, allowed: possible})
    return true
  }
  const searches: SearchSummary[] = []
  const queries = new Set<string>()
  const witnessSearches: {query: string; matchingLines: number; omitted: number; columns: Map<number, number>}[] = []
  const observed: {line: number; first: number; chars: string[]; lo: number; hi: number; endsLine: boolean}[] = []
  for (const q of d.searches) {
    if (!record(q) || typeof q.query !== 'string' || !validQuery(q.query) || queries.has(q.query)
        || q.selection !== 'LAST_MATCHING_LINES_IN_FILE_ORDER'
        || !integer(q.matching_lines) || !integer(q.shown) || !integer(q.omitted)
        || q.matching_lines > d.source_bytes + 1 || q.shown !== Math.min(3, q.matching_lines)
        || q.matching_lines - q.shown !== q.omitted
        || !Array.isArray(q.matches) || q.matches.length !== q.shown) return unknown()
    if (q.matching_lines > 0 && q.matching_lines * utf8Bytes(Array.from(q.query)) + q.matching_lines - 1 > d.source_bytes) return unknown()
    queries.add(q.query)
    const columns = new Map<number, number>()
    let truncated = 0, lastLine = 0, lastEnd = -1
    let lastComplete = false
    for (const m of q.matches) {
      if (!record(m) || !positive(m.line) || m.line <= lastLine || m.line > d.source_bytes + 1
          || !positive(m.column) || m.column > d.source_bytes + 1
          || !positive(m.excerpt_start_column) || m.excerpt_start_column > m.column
          || typeof m.excerpt !== 'string' || m.excerpt.length > 480 || !scalarText(m.excerpt) || typeof m.excerpt_truncated !== 'boolean'
          || !integer(m.start_byte) || !integer(m.end_byte) || m.start_byte <= lastEnd
          || m.end_byte <= m.start_byte || m.end_byte > d.source_bytes
          || !Array.isArray(m.pages) || m.pages.length === 0 || m.pages.length > 2) return unknown()
      // M04 columns count Python Unicode code points, not JS UTF-16 code units.
      const excerpt = Array.from(m.excerpt), start = m.column - m.excerpt_start_column
      if (excerpt.length < 1 || excerpt.length > 240
          || excerpt.slice(start, start + Array.from(q.query).length).join('') !== q.query
          || utf8Bytes(excerpt) !== m.end_byte - m.start_byte) return unknown()
      if (m.line <= q.omitted || m.excerpt_start_column !== Math.max(1, m.column - 60)
          || m.excerpt.includes("\n") || m.excerpt.indexOf(q.query) !== excerpt.slice(0, start).join('').length
          || (m.excerpt_start_column > 1 ? !m.excerpt_truncated : (excerpt.length !== 240 && m.excerpt_truncated))
          || m.start_byte < lastEnd + (m.line - lastLine) + m.excerpt_start_column - 1) return unknown()
      // Known LF origins bound the unseen prefix; never infer an unknown anchor.
      if (m.line === 1 && m.start_byte > 4 * (m.excerpt_start_column - 1)) return unknown()
      if (lastComplete && m.line === lastLine + 1
          && m.start_byte > lastEnd + 1 + 4 * (m.excerpt_start_column - 1)) return unknown()
      let previous = -1
      for (const page of m.pages) {
        // A continuous excerpt cannot skip a segment between two intersecting pages.
        if (!integer(page) || page >= d.segment_count || (previous >= 0 && page !== previous + 1)) return unknown()
        previous = page
      }
      if (!possibleExcerptPages(d.source_bytes, d.segment_count, m.start_byte, m.end_byte, excerpt, m.pages as number[], constrainCut)) return unknown()
      // A short window (even with a hidden prefix) or a complete window reaches LF/end.
      const endsLine = !m.excerpt_truncated || excerpt.length < 240
      // Overlapping coordinates in one response must agree across queries (M04 PR76).
      for (const other of observed) {
        const first = m.excerpt_start_column
        const lo = Math.max(first, other.first), hi = Math.min(first + excerpt.length, other.first + other.chars.length)
        if (m.line === other.line) {
          const end = first + excerpt.length, otherEnd = other.first + other.chars.length
          if ((endsLine && (otherEnd > end || other.hi > m.end_byte))
              || (other.endsLine && (end > otherEnd || m.end_byte > other.hi))) return unknown()
        }
        if (m.line === other.line && lo < hi) {
          for (let i = lo; i < hi; i++) {
            if (excerpt[i - first] !== other.chars[i - other.first]) return unknown()
          }
          if (m.start_byte + utf8Prefix(excerpt, lo - first) !== other.lo + utf8Prefix(other.chars, lo - other.first)) return unknown()
        } else if (m.line === other.line) {
          const earlier = first < other.first
          const gap = earlier ? other.first - (first + excerpt.length) : first - (other.first + other.chars.length)
          const byteGap = earlier ? other.lo - m.end_byte : m.start_byte - other.hi
          if (byteGap < gap || byteGap > 4 * gap) return unknown()
        } else {
          const earlier = m.line < other.line
          const byteGap = earlier ? other.lo - m.end_byte : m.start_byte - other.hi
          const laterFirst = earlier ? other.first : first
          const lineGap = Math.abs(m.line - other.line)
          if (byteGap < lineGap + laterFirst - 1) return unknown()
          if (lineGap === 1 && (earlier ? endsLine : other.endsLine)
              && byteGap > 1 + 4 * (laterFirst - 1)) return unknown()
        }
      }
      observed.push({line: m.line, first: m.excerpt_start_column, chars: excerpt, lo: m.start_byte, hi: m.end_byte, endsLine})
      columns.set(m.line, m.column)
      lastLine = m.line; lastEnd = m.end_byte
      lastComplete = !m.excerpt_truncated
      if (m.excerpt_truncated) truncated++
    }
    witnessSearches.push({query: q.query, matchingLines: q.matching_lines, omitted: q.omitted, columns})
    searches.push({ query: q.query, matchingLines: q.matching_lines, shown: q.shown, omitted: q.omitted, truncated })
  }
  // A line matching a containing literal also matches its included literal.
  // Count lines, not occurrences; use only the last-lines selection's known exclusions.
  for (const included of witnessSearches) for (const containing of witnessSearches) {
    if (included === containing || !containing.query.includes(included.query)) continue
    const difference = included.matchingLines - containing.matchingLines
    if (difference < 0) return unknown()
    const firstShown = containing.columns.keys().next().value ?? Infinity
    let knownOnly = 0
    for (const line of included.columns.keys()) {
      if (!containing.columns.has(line) && (containing.omitted === 0 || line >= firstShown)) knownOnly++
    }
    if (knownOnly > difference) return unknown()
  }
  // Pairwise coordinate/content checks above already established agreement.
  // Join only contiguous visible scalar windows on the same line; never bridge a gap.
  const visible: {line: number; first: number; chars: string[]}[] = []
  for (const window of [...observed].sort((a, b) => a.line - b.line || a.first - b.first)) {
    const last = visible[visible.length - 1]
    if (last && last.line === window.line && window.first <= last.first + last.chars.length) {
      last.chars.push(...window.chars.slice(last.first + last.chars.length - window.first))
    } else visible.push({line: window.line, first: window.first, chars: [...window.chars]})
  }
  // Every visible literal is a necessary witness, not authentication of invisible bytes.
  const visibleText = visible.map(window => ({line: window.line, first: window.first, text: window.chars.join('')}))
  for (const search of witnessSearches) {
    const firstShown = search.columns.keys().next().value ?? Infinity
    const missing = new Set<number>()
    for (const window of visibleText) {
      const text = window.text, index = text.indexOf(search.query)
      if (index < 0) continue
      const column = window.first + Array.from(text.slice(0, index)).length
      const reported = search.columns.get(window.line)
      if (reported !== undefined) {
        if (column < reported) return unknown()
      } else {
        if (window.line >= firstShown) return unknown()
        missing.add(window.line)
        if (missing.size > search.omitted) return unknown()
      }
    }
  }
  return { kind: 'reported', path: d.path, commit: d.commit, sourceBlob: d.source_blob, sourceSha256: d.source_sha256,
    sourceBytes: d.source_bytes, segmentCount: d.segment_count, searches,
    controllerCoverage: 'COMPLETE_VERIFIED', modelCoverage: 'EXCERPTS_ONLY', modelReceipt: 'UNKNOWN', ownerReading: 'UNKNOWN', businessVerdict: 'UNKNOWN' }
}

/** The existing fixture schema alone is eligible for the raw-detail view.
 * Unknown extensions can contain evaluator-only captures; never display them
 * as raw JSON. This is a presentation limit, not a server authorization gate. */
function exactFields(value: unknown, fields: readonly string[]): value is Dict {
  return record(value) && Object.keys(value).length === fields.length && fields.every(k => Object.hasOwn(value, k))
}
export function canDiscloseProjection(input: unknown): boolean {
  if (summarizeProjection(input).kind !== 'reported' || !exactFields(input,
    ['commit','path','source_blob','source_sha256','source_bytes','segment_count','controller_coverage','model_coverage','search_semantics','searches'])) return false
  return Array.isArray(input.searches) && input.searches.every(q => exactFields(q,
    ['query','matching_lines','shown','omitted','selection','matches']) && Array.isArray(q.matches) && q.matches.every(m => exactFields(m,
    ['line','column','excerpt_start_column','excerpt','excerpt_truncated','start_byte','end_byte','pages'])))
}

/** Only an in-memory disclosure preference. Local fingerprint compares decoded
 * content, not original file bytes, model receipt, freshness or authority. */
export type ConsultationPresentation = { view: ConsultationView; openKey: string | null }
const VIEW_ONLY = 'LOCAL_VIEW_ONLY'
function disclosureIdentity(view: ConsultationView): string | null {
  if (view.kind !== 'ready' || !canDiscloseProjection(view.snapshot.document)) return null
  const {snapshot, documentFingerprint} = view
  if (!hex(documentFingerprint, 64)) return VIEW_ONLY
  const d = summarizeProjection(snapshot.document)
  if (d.kind !== 'reported') return null
  return JSON.stringify([snapshot.scope, snapshot.document_sha256, d.commit, d.sourceBlob, d.sourceSha256, documentFingerprint])
}
export function receiveConsultation(current: ConsultationPresentation, next: ConsultationView): ConsultationPresentation {
  const openKey = current.openKey === VIEW_ONLY ? null : next.kind === 'loading' ? current.openKey
    : next.kind === 'ready' && disclosureIdentity(next) === current.openKey ? current.openKey : null
  return { view: next, openKey }
}
export function isProofOpen(current: ConsultationPresentation): boolean {
  return current.view.kind === 'ready' && current.openKey !== null && current.openKey === disclosureIdentity(current.view)
}
export function toggleProof(current: ConsultationPresentation, expected: ConsultationView): ConsultationPresentation {
  // An event handler from an older render cannot toggle a newer snapshot.
  if (current.view !== expected || current.view.kind !== 'ready') return current
  const key = disclosureIdentity(current.view)
  if (key === null) return current
  return { view: current.view, openKey: current.openKey === key ? null : key }
}
