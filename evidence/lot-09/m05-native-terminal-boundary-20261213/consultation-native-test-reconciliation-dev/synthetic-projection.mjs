import { createHash } from 'node:crypto'

// Test-only witness constructed from a concrete UTF-8 document, not a runtime
// projection or a native qualification. Use the M04 page/excerpt contract.
export function syntheticProjection(source, queries) {
  const data = Buffer.from(source, 'utf8')
  const cuts = [0]
  while (cuts.at(-1) < data.length) {
    let end = Math.min(cuts.at(-1) + 16384, data.length)
    while (end < data.length && (data[end] & 0xc0) === 0x80) end--
    cuts.push(end)
  }
  const lines = source.split('\n')
  const searches = queries.map(query => {
    let offset = 0
    const hits = []
    for (const [i, line] of lines.entries()) {
      const at = line.indexOf(query)
      if (at >= 0) {
        const column = Array.from(line.slice(0, at)).length
        const chars = Array.from(line)
        const first = Math.max(0, column - 60)
        const excerpt = chars.slice(first, first + 240).join('')
        const start = offset + Buffer.byteLength(chars.slice(0, first).join(''))
        const end = start + Buffer.byteLength(excerpt)
        const pages = cuts.slice(0,-1).flatMap((cut, j) => cut < end && cuts[j+1] > start ? [j] : [])
        hits.push({line:i+1,column:column+1,excerpt_start_column:first+1,excerpt,
          excerpt_truncated:first>0 || first+240<chars.length,start_byte:start,end_byte:end,pages})
      }
      offset += Buffer.byteLength(line) + 1
    }
    return {query,matching_lines:hits.length,shown:Math.min(3,hits.length),omitted:Math.max(0,hits.length-3),
      selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:hits.slice(-3)}
  })
  return {commit:'a'.repeat(40),path:'synthetic-fixture.md',
    source_blob:createHash('sha1').update(`blob ${data.length}\0`).update(data).digest('hex'),
    source_sha256:createHash('sha256').update(data).digest('hex'),source_bytes:data.length,segment_count:cuts.length-1,
    controller_coverage:'COMPLETE_VERIFIED',model_coverage:'EXCERPTS_ONLY',
    search_semantics:'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',searches}
}
