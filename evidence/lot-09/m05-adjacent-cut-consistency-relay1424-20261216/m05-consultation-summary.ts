import type { ConsultationSnapshot, ConsultationView } from './m05-consultation-core'

/** Read-only DEV presentation of an existing M04 projection. Never an admission,
 * a signature check, a fresh observation, or a business verdict. */
type Dict = Record<string, unknown>
const record = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v)
const integer = (v: unknown): v is number => typeof v === 'number' && Number.isSafeInteger(v) && v >= 0
const positive = (v: unknown): v is number => integer(v) && v > 0
const hex = (v: unknown, length: number): v is string => typeof v === 'string' && v.length === length && /^[a-f0-9]+$/.test(v)
// Keep the mobile reader aligned with the M04 tool contract: one to four
// distinct literal queries and three last matching lines per query.
const M04_MAX_SOURCE_BYTES = 1024 * 1024
const M04_MAX_SEGMENTS = 65
const M04_DOCUMENT_SEGMENT_BYTES = 16384
const M04_MIN_SEGMENT_BYTES = M04_DOCUMENT_SEGMENT_BYTES - 3
const M04_MIN_SEARCHES = 1
const M04_MAX_SEARCHES = 4
const M04_MAX_QUERY_CODEPOINTS = 128
const M04_MAX_MATCHES_PER_SEARCH = 3
const M04_MAX_EXCERPT_CODEPOINTS = 240
const M04_MAX_PAGES_PER_MATCH = 2
function validQuery(value: unknown): value is string {
  if (typeof value !== 'string') return false
  const chars = Array.from(value)
  return chars.length >= 1 && chars.length <= M04_MAX_QUERY_CODEPOINTS && chars.every(ch => {
    const cp = ch.codePointAt(0)!
    return cp >= 32 && cp !== 127 && !(cp >= 0xd800 && cp <= 0xdfff)
  })
}
function safeNameSegment(segment: string): boolean {
  if (segment.length < 1 || segment.length > 101) return false
  const isAlnum = (code: number): boolean =>
    (code >= 48 && code <= 57) || (code >= 65 && code <= 90) || (code >= 97 && code <= 122)
  if (!isAlnum(segment.charCodeAt(0))) return false
  for (let i = 1; i < segment.length; i++) {
    const code = segment.charCodeAt(i)
    if (!isAlnum(code) && code !== 95 && code !== 46 && code !== 45) return false
  }
  return true
}
function validDocumentPath(value: unknown): value is string {
  if (typeof value !== 'string' || value.length < 1 || value.length > 512) return false
  return value.split('/').every(safeNameSegment)
}

function validSegmentGeometry(sourceBytes: unknown, segmentCount: unknown): boolean {
  if (!integer(sourceBytes) || !integer(segmentCount)) return false
  if (segmentCount === 0) return sourceBytes === 0
  return (segmentCount - 1) * M04_MIN_SEGMENT_BYTES + 1 <= sourceBytes
    && sourceBytes <= segmentCount * M04_DOCUMENT_SEGMENT_BYTES
    && (segmentCount <= 1 || sourceBytes >= (segmentCount - 2) * M04_MIN_SEGMENT_BYTES + M04_DOCUMENT_SEGMENT_BYTES + 1)
}
function utf8ByteLength(value: string): number {
  let bytes = 0
  for (const ch of value) {
    const cp = ch.codePointAt(0)!
    if (cp >= 0xd800 && cp <= 0xdfff) return -1
    bytes += cp <= 0x7f ? 1 : cp <= 0x7ff ? 2 : cp <= 0xffff ? 3 : 4
  }
  return bytes
}
function validByteSpan(start: unknown, end: unknown, excerpt: unknown): boolean {
  return integer(start) && integer(end) && typeof excerpt === 'string'
    && end > start && end - start === utf8ByteLength(excerpt)
}
function validPageByteInterval(start: unknown, end: unknown, pages: unknown): boolean {
  if (!integer(start) || !integer(end) || !Array.isArray(pages) || pages.length === 0) return false
  const first = pages[0], last = pages[pages.length - 1]
  return integer(first) && integer(last)
    && start >= first * M04_MIN_SEGMENT_BYTES
    && start < (first + 1) * M04_DOCUMENT_SEGMENT_BYTES
    && end - 1 >= last * M04_MIN_SEGMENT_BYTES
    && end - 1 < (last + 1) * M04_DOCUMENT_SEGMENT_BYTES
}
function firstLiteralOffset(text: string, query: string): number {
  const hay = Array.from(text), needle = Array.from(query)
  for (let i = 0; i <= hay.length - needle.length; i++) {
    let match = true
    for (let j = 0; j < needle.length; j++) if (hay[i + j] !== needle[j]) { match = false; break }
    if (match) return i
  }
  return -1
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
  if (!validDocumentPath(d.path) || !hex(d.commit, 40) || !hex(d.source_blob, 40)
      || !hex(d.source_sha256, 64) || !integer(d.source_bytes) || d.source_bytes > M04_MAX_SOURCE_BYTES
      || !integer(d.segment_count) || d.segment_count > M04_MAX_SEGMENTS
      || ((d.source_bytes === 0) !== (d.segment_count === 0)) || d.segment_count > d.source_bytes
      || !validSegmentGeometry(d.source_bytes, d.segment_count)
      || d.controller_coverage !== 'COMPLETE_VERIFIED' || d.model_coverage !== 'EXCERPTS_ONLY'
      || d.search_semantics !== 'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE' || !Array.isArray(d.searches)
      || d.searches.length < M04_MIN_SEARCHES || d.searches.length > M04_MAX_SEARCHES) return unknown()
  const searches: SearchSummary[] = []
  const queries = new Set<string>()
  const observed: Array<{ line: number; first: number; excerpt: string; startByte: number; endByte: number; truncated: boolean; query: string; column: number }> = []
  const cuts = new Map<number, {lo:number;hi:number;allowed:Set<number>|null}>()
  const sourceBytes = d.source_bytes as number
  const segmentCount = d.segment_count as number
  const minTail = (n:number):number => n === 0 ? 0 : n === 1 ? 1 : (n - 2) * M04_MIN_SEGMENT_BYTES + M04_DOCUMENT_SEGMENT_BYTES + 1
  const minCut = (k:number):number => k === segmentCount ? sourceBytes : Math.max(k * M04_MIN_SEGMENT_BYTES, sourceBytes - (segmentCount - k) * M04_DOCUMENT_SEGMENT_BYTES)
  const maxCut = (k:number):number => k === segmentCount ? sourceBytes : Math.min(k * M04_DOCUMENT_SEGMENT_BYTES, sourceBytes - minTail(segmentCount - k))
  const constrainCut = (k:number, lower:number, upper:number, allowed?:Set<number>):boolean => {
    const prior = cuts.get(k) ?? {lo:minCut(k),hi:maxCut(k),allowed:null}
    const lo = Math.max(prior.lo,lower), hi = Math.min(prior.hi,upper)
    if (lo > hi) return false
    let next = prior.allowed
    if (allowed !== undefined) next = next === null ? new Set(allowed) : new Set([...next].filter(value=>allowed.has(value)))
    if (next !== null) {
      next = new Set([...next].filter(value=>lo<=value && value<=hi))
      if (!next.size) return false
    }
    cuts.set(k,{lo,hi,allowed:next})
    return true
  }
  for (const q of d.searches) {
    if (!record(q) || !validQuery(q.query) || queries.has(q.query)
        || q.selection !== 'LAST_MATCHING_LINES_IN_FILE_ORDER'
        || !integer(q.matching_lines) || q.matching_lines > d.source_bytes + 1
        || (q.matching_lines > 0 && q.matching_lines * utf8ByteLength(q.query) + q.matching_lines - 1 > d.source_bytes)
        || !integer(q.shown) || !integer(q.omitted)
        || q.shown !== Math.min(M04_MAX_MATCHES_PER_SEARCH, q.matching_lines)
        || q.matching_lines - q.shown !== q.omitted
        || !Array.isArray(q.matches) || q.matches.length !== q.shown
        || q.matches.length > M04_MAX_MATCHES_PER_SEARCH) return unknown()
    queries.add(q.query)
    let truncated = 0, lastLine = 0, lastEnd = -1, lastComplete = false
    for (const m of q.matches) {
      if (!record(m)) return unknown()
      const excerptLength = typeof m.excerpt === 'string' ? Array.from(m.excerpt).length : 0
      if (!positive(m.line) || m.line <= lastLine || m.line <= q.omitted || m.line > d.source_bytes + 1
          || !positive(m.column) || m.column > d.source_bytes + 1
          || !positive(m.excerpt_start_column) || m.excerpt_start_column > m.column
          || m.excerpt_start_column !== Math.max(1, m.column - 60)
          || typeof m.excerpt !== 'string' || excerptLength < 1 || excerptLength > M04_MAX_EXCERPT_CODEPOINTS
          || m.excerpt.includes('\n') || firstLiteralOffset(m.excerpt, q.query) !== m.column - m.excerpt_start_column
          || typeof m.excerpt_truncated !== 'boolean'
          || (m.excerpt_start_column > 1 ? !m.excerpt_truncated : (excerptLength < M04_MAX_EXCERPT_CODEPOINTS && m.excerpt_truncated))
          || !integer(m.start_byte) || !integer(m.end_byte) || m.start_byte < lastEnd
          || m.start_byte < lastEnd + (m.line - lastLine) + m.excerpt_start_column - 1
          || (m.line === 1 && m.start_byte > 4 * (m.excerpt_start_column - 1))
          || (lastComplete && m.line === lastLine + 1 && m.start_byte > lastEnd + 1 + 4 * (m.excerpt_start_column - 1))
          || m.end_byte <= m.start_byte || m.end_byte > d.source_bytes
          || !validByteSpan(m.start_byte, m.end_byte, m.excerpt)
          || !Array.isArray(m.pages) || m.pages.length === 0 || m.pages.length > M04_MAX_PAGES_PER_MATCH
          || !validPageByteInterval(m.start_byte, m.end_byte, m.pages)) return unknown()
      let previous = -1
      for (const page of m.pages) {
        if (!integer(page) || page >= d.segment_count || page <= previous
            || (previous !== -1 && page !== previous + 1)) return unknown()
        previous = page
      }
      const firstPage = m.pages[0] as number, lastPage = m.pages[m.pages.length - 1] as number
      if (!constrainCut(firstPage,minCut(firstPage),m.start_byte as number)
          || !constrainCut(lastPage+1,m.end_byte as number,maxCut(lastPage+1))) return unknown()
      const currentChars = Array.from(m.excerpt)
      if (m.pages.length === 2) {
        let cut = m.start_byte as number
        const possible = new Set<number>()
        for (let i=0;i<currentChars.length-1;i++) {
          cut += utf8ByteLength(currentChars[i])
          const rightBytes = utf8ByteLength(currentChars[i+1])
          const lower = (m.pages[1] as number - 1) * M04_MIN_SEGMENT_BYTES + M04_DOCUMENT_SEGMENT_BYTES - rightBytes + 1
          const upper = (m.pages[1] as number) * M04_DOCUMENT_SEGMENT_BYTES
          if (lower <= cut && cut <= upper) possible.add(cut)
        }
        if (!constrainCut(m.pages[1] as number,minCut(m.pages[1] as number),maxCut(m.pages[1] as number),possible)) return unknown()
      }
      for (const other of observed) {
        const otherChars = Array.from(other.excerpt)
        if (other.line === m.line) {
          const endKnown = !m.excerpt_truncated || currentChars.length < M04_MAX_EXCERPT_CODEPOINTS
          const otherEndKnown = !other.truncated || otherChars.length < M04_MAX_EXCERPT_CODEPOINTS
          if (endKnown && (other.first + otherChars.length > m.excerpt_start_column + currentChars.length || other.endByte > m.end_byte)) return unknown()
          if (otherEndKnown && (m.excerpt_start_column + currentChars.length > other.first + otherChars.length || m.end_byte > other.endByte)) return unknown()
          if (!m.excerpt_truncated) {
            if (other.first + otherChars.length > m.excerpt_start_column + currentChars.length || other.endByte > m.end_byte) return unknown()
            if ((!other.truncated) !== (other.first === 1 && otherChars.length === currentChars.length)) return unknown()
            if (firstLiteralOffset(m.excerpt, other.query) + 1 !== other.column) return unknown()
          }
          if (!other.truncated) {
            if (m.excerpt_start_column + currentChars.length > other.first + otherChars.length || m.end_byte > other.endByte) return unknown()
            if ((!m.excerpt_truncated) !== (m.excerpt_start_column === 1 && currentChars.length === otherChars.length)) return unknown()
            if (firstLiteralOffset(other.excerpt, q.query) + 1 !== m.column) return unknown()
          }
          const overlapStart = Math.max(m.excerpt_start_column, other.first)
          const overlapEnd = Math.min(m.excerpt_start_column + currentChars.length, other.first + otherChars.length)
          if (overlapStart < overlapEnd) {
            if (currentChars.slice(overlapStart - m.excerpt_start_column, overlapEnd - m.excerpt_start_column).join('')
                !== otherChars.slice(overlapStart - other.first, overlapEnd - other.first).join('')) return unknown()
            const currentByte = m.start_byte + utf8ByteLength(currentChars.slice(0, overlapStart - m.excerpt_start_column).join(''))
            const otherByte = other.startByte + utf8ByteLength(otherChars.slice(0, overlapStart - other.first).join(''))
            if (currentByte !== otherByte) return unknown()
          } else if (m.excerpt_start_column + currentChars.length <= other.first) {
            const gap = other.first - m.excerpt_start_column - currentChars.length
            const byteGap = other.startByte - m.end_byte
            if (gap > byteGap || byteGap > 4 * gap) return unknown()
          } else {
            const gap = m.excerpt_start_column - other.first - otherChars.length
            const byteGap = m.start_byte - other.endByte
            if (gap > byteGap || byteGap > 4 * gap) return unknown()
          }
        } else if (m.line > other.line) {
          const otherEndKnown = !other.truncated || otherChars.length < M04_MAX_EXCERPT_CODEPOINTS
          if (m.start_byte < other.endByte + (m.line - other.line) + m.excerpt_start_column - 1) return unknown()
          if (otherEndKnown && m.line === other.line + 1 && m.start_byte > other.endByte + 1 + 4 * (m.excerpt_start_column - 1)) return unknown()
        } else {
          const endKnown = !m.excerpt_truncated || currentChars.length < M04_MAX_EXCERPT_CODEPOINTS
          if (other.startByte < m.end_byte + (other.line - m.line) + other.first - 1) return unknown()
          if (endKnown && other.line === m.line + 1 && other.startByte > m.end_byte + 1 + 4 * (other.first - 1)) return unknown()
        }
      }
      observed.push({line:m.line,first:m.excerpt_start_column,excerpt:m.excerpt,startByte:m.start_byte,endByte:m.end_byte,
        truncated:m.excerpt_truncated,query:q.query,column:m.column})
      lastLine = m.line; lastEnd = m.end_byte; lastComplete = !m.excerpt_truncated
      if (m.excerpt_truncated) truncated++
    }
    searches.push({ query: q.query, matchingLines: q.matching_lines, shown: q.shown, omitted: q.omitted, truncated })
  }
  // Individual cut constraints must admit a common sequence of segment lengths.
  // Necessary geometry only: no reconstruction or authentication of unseen bytes.
  let reachable = new Set<number>([0])
  for (let k=1; k<=segmentCount; k++) {
    const domain = cuts.get(k) ?? {lo:minCut(k),hi:maxCut(k),allowed:null}
    const next = new Set<number>()
    for (let end=domain.lo; end<=domain.hi; end++) {
      if (domain.allowed !== null && !domain.allowed.has(end)) continue
      if (k === segmentCount) {
        if ([...reachable].some(start=>end-start>=1 && end-start<=M04_DOCUMENT_SEGMENT_BYTES)) next.add(end)
      } else {
        for (let size=M04_MIN_SEGMENT_BYTES; size<=M04_DOCUMENT_SEGMENT_BYTES; size++) {
          if (reachable.has(end-size)) { next.add(end); break }
        }
      }
    }
    if (!next.size) return unknown()
    reachable = next
  }
  for (const short of d.searches) {
    for (const long of d.searches) {
      if (short.query !== long.query && long.query.includes(short.query)) {
        const longShown = new Set<number>(long.matches.map((m: Dict) => m.line as number))
        const minLongShown = longShown.size ? Math.min(...longShown) : Infinity
        let exclusive = 0
        for (const m of short.matches) {
          if (!longShown.has(m.line) && (!long.omitted || m.line > minLongShown)) exclusive++
        }
        if (short.matching_lines < long.matching_lines + exclusive) return unknown()
      }
    }
  }
  const visibleRuns: Array<{line:number;first:number;text:string}> = []
  for (const item of [...observed].sort((a,b)=>a.line-b.line || a.first-b.first)) {
    const prior = visibleRuns[visibleRuns.length - 1]
    if (prior && prior.line === item.line) {
      const end = prior.first + Array.from(prior.text).length
      if (item.first <= end) {
        prior.text += Array.from(item.excerpt).slice(end - item.first).join('')
        continue
      }
    }
    visibleRuns.push({line:item.line,first:item.first,text:item.excerpt})
  }
  for (const q of d.searches) {
    const shown = new Map<number,number>()
    for (const m of q.matches) shown.set(m.line,m.column)
    const visible = new Set<number>()
    for (const run of visibleRuns) {
      const at = firstLiteralOffset(run.text,q.query)
      if (at >= 0) {
        visible.add(run.line)
        const reported = shown.get(run.line)
        if (reported !== undefined && run.first + at < reported) return unknown()
      }
    }
    const missing = [...visible].filter(line => !shown.has(line))
    if (missing.length > q.omitted || (missing.length > 0
        && (shown.size === 0 || Math.max(...missing) >= Math.min(...shown.keys())))) return unknown()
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
