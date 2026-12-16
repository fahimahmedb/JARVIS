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
export { safeNameSegment, validDocumentPath }
