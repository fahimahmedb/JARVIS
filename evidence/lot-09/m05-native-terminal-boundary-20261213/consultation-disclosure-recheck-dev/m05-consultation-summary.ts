import type { ConsultationSnapshot, ConsultationView } from './m05-consultation-core'

/** Read-only DEV presentation of an existing M04 projection. Never an admission,
 * a signature check, a fresh observation, or a business verdict. */
type Dict = Record<string, unknown>
const record = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v)
const integer = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0
const positive = (v: unknown): v is number => integer(v) && v > 0
const hex = (v: unknown, length: number): v is string => typeof v === 'string' && v.length === length && /^[a-f0-9]+$/.test(v)
export type SearchSummary = { query: string; matchingLines: number; shown: number; omitted: number; truncated: number }
export type DocumentSummary = { kind: 'unknown' } | {
  kind: 'reported'; path: string; commit: string; sourceBlob: string; sourceSha256: string;
  sourceBytes: number; segmentCount: number; searches: SearchSummary[];
  controllerCoverage: 'COMPLETE_VERIFIED'; modelCoverage: 'EXCERPTS_ONLY'; businessVerdict: 'UNKNOWN'
}

export function summarizeProjection(input: unknown): DocumentSummary {
  const unknown = (): DocumentSummary => ({ kind: 'unknown' })
  if (!record(input)) return unknown()
  const d = input
  if (typeof d.path !== 'string' || d.path.length === 0 || !hex(d.commit, 40) || !hex(d.source_blob, 40)
      || !hex(d.source_sha256, 64) || !integer(d.source_bytes) || !integer(d.segment_count)
      || d.controller_coverage !== 'COMPLETE_VERIFIED' || d.model_coverage !== 'EXCERPTS_ONLY'
      || d.search_semantics !== 'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE' || !Array.isArray(d.searches)) return unknown()
  const searches: SearchSummary[] = []
  const queries = new Set<string>()
  for (const q of d.searches) {
    if (!record(q) || typeof q.query !== 'string' || q.query.length === 0 || queries.has(q.query)
        || q.selection !== 'LAST_MATCHING_LINES_IN_FILE_ORDER'
        || !integer(q.matching_lines) || !integer(q.shown) || !integer(q.omitted)
        || q.shown > q.matching_lines || q.matching_lines - q.shown !== q.omitted
        || !Array.isArray(q.matches) || q.matches.length !== q.shown) return unknown()
    queries.add(q.query)
    let truncated = 0, lastLine = 0, lastEnd = 0
    for (const m of q.matches) {
      if (!record(m) || !positive(m.line) || m.line <= lastLine || !positive(m.column)
          || !positive(m.excerpt_start_column) || m.excerpt_start_column > m.column
          || typeof m.excerpt !== 'string' || typeof m.excerpt_truncated !== 'boolean'
          || !integer(m.start_byte) || !integer(m.end_byte) || m.start_byte < lastEnd
          || m.end_byte <= m.start_byte || m.end_byte > d.source_bytes
          || !Array.isArray(m.pages) || m.pages.length === 0) return unknown()
      let previous = -1
      for (const page of m.pages) {
        if (!integer(page) || page >= d.segment_count || page <= previous) return unknown()
        previous = page
      }
      lastLine = m.line; lastEnd = m.end_byte
      if (m.excerpt_truncated) truncated++
    }
    searches.push({ query: q.query, matchingLines: q.matching_lines, shown: q.shown, omitted: q.omitted, truncated })
  }
  return { kind: 'reported', path: d.path, commit: d.commit, sourceBlob: d.source_blob, sourceSha256: d.source_sha256,
    sourceBytes: d.source_bytes, segmentCount: d.segment_count, searches,
    controllerCoverage: 'COMPLETE_VERIFIED', modelCoverage: 'EXCERPTS_ONLY', businessVerdict: 'UNKNOWN' }
}

/** Only an in-memory disclosure preference. The reported pins are not proof
 * of freshness or authorization. No prior document is kept in a loading view. */
export type ConsultationPresentation = { view: ConsultationView; openKey: string | null }
function disclosureIdentity(snapshot: ConsultationSnapshot): string | null {
  const d = summarizeProjection(snapshot.document)
  if (d.kind !== 'reported') return null
  return JSON.stringify([snapshot.scope, snapshot.document_sha256, d.commit, d.sourceBlob, d.sourceSha256])
}
export function receiveConsultation(current: ConsultationPresentation, next: ConsultationView): ConsultationPresentation {
  const openKey = next.kind === 'loading' ? current.openKey
    : next.kind === 'ready' && disclosureIdentity(next.snapshot) === current.openKey ? current.openKey : null
  return { view: next, openKey }
}
export function isProofOpen(current: ConsultationPresentation): boolean {
  return current.view.kind === 'ready' && current.openKey !== null && current.openKey === disclosureIdentity(current.view.snapshot)
}
export function toggleProof(current: ConsultationPresentation, expected: ConsultationView): ConsultationPresentation {
  // An event handler from an older render cannot toggle a newer snapshot.
  if (current.view !== expected || current.view.kind !== 'ready') return current
  const key = disclosureIdentity(current.view.snapshot)
  if (key === null) return current
  return { view: current.view, openKey: current.openKey === key ? null : key }
}
