// DEV candidate for the native Vitest ui project; no server or network is started.
import { webcrypto } from 'node:crypto'
import { TextEncoder } from 'node:util'
import { act, fireEvent, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import projection from './m05-consultation-projection.fixture.json'
import { mountConsultation } from './m05-consultation-view'

// Track the real React roots for cleanup; do not mock React rendering.
const roots = vi.hoisted(() => [] as Array<{ unmount(): void }>)
vi.mock('react-dom/client', async importOriginal => {
  const actual = await importOriginal<typeof import('react-dom/client')>()
  return { ...actual, createRoot: (...args: Parameters<typeof actual.createRoot>) => {
    const root = actual.createRoot(...args)
    roots.push(root)
    return root
  } }
})

const sample = {
  scope: ['owned', 'p1', 't1'], environment: 'SYNTHETIC_DEV_ONLY',
  execution: 'UNKNOWN', verified_completion: 'UNKNOWN', document: projection,
  document_sha256: 'f9efbcdc7b2935dafb3b4b1cfaed19ecd115385bb7098619c1172971f63fdb61',
  status: {
    source: 'PINNED_CLOSED_DEV', scope: ['owned', 'p1', 't1'],
    source_sha256: 'a'.repeat(64), captured_at: 1760000000, observed_at: 1760000001,
    freshness: 'UNKNOWN', fleet_sentinel: 'PRESENT_OBSERVED', profile_sentinel: 'ABSENT_OBSERVED',
    raw_tasks: [['a', 'done', 1, null, null], ['b', 'running', 2, null, 7]],
    execution: 'UNKNOWN', stop_barrier: 'UNKNOWN', quiescence: 'UNKNOWN', verified_completion: 'UNKNOWN'
  }
}
const reply = (status = 200) => ({ status, json: async () => structuredClone(sample) }) as Response
function deferred() {
  let resolve!: (value: Response) => void
  const promise = new Promise<Response>(r => { resolve = r })
  return { promise, resolve }
}
const fetcher = vi.fn<typeof fetch>()
let host: HTMLDivElement
let browserOnline = true
const projectionLabel = 'Projection complète reçue'
const summaryLabel = 'Synthèse documentaire'
const visible = () => expect(screen.queryByLabelText(summaryLabel)).not.toBeNull()
const summaryText = () => screen.getByLabelText(summaryLabel).textContent ?? ''
const coordinateLabel = 'Convention des coordonnées'
const rawHidden = () => {
  expect(screen.queryByLabelText(projectionLabel)).toBeNull()
  expect(screen.queryByLabelText(coordinateLabel)).toBeNull()
}
const cleared = () => { expect(screen.queryByLabelText(summaryLabel)).toBeNull(); rawHidden() }
const openRaw = () => {
  rawHidden()
  fireEvent.click(screen.getByRole('button', { name: 'Afficher la preuve brute' }))
  expect(screen.queryByLabelText(projectionLabel)).not.toBeNull()
}
async function mountReady() {
  fetcher.mockResolvedValueOnce(reply())
  await act(async () => { mountConsultation() })
  await waitFor(visible)
}

beforeEach(() => {
  browserOnline = true
  host = document.createElement('div')
  host.id = 'root'
  document.body.append(host)
  fetcher.mockReset()
  vi.stubGlobal('fetch', fetcher)
  // Use real Node WebCrypto for this DOM witness; jsdom may not supply subtle.
  vi.stubGlobal('crypto', webcrypto)
  vi.stubGlobal('TextEncoder', TextEncoder)
  vi.spyOn(document, 'visibilityState', 'get').mockReturnValue('visible')
  vi.spyOn(window.navigator, 'onLine', 'get').mockImplementation(() => browserOnline)
})
afterEach(async () => {
  await act(async () => { while (roots.length) roots.pop()!.unmount() })
  host.remove()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

describe('M05 native consultation view — synthetic DEV only', () => {
  it('renders the reported M04 summary, exact proof on demand and UNKNOWN on observed raw states', async () => {
    await mountReady()
    expect(fetcher).toHaveBeenCalledTimes(1)
    expect(fetcher).toHaveBeenCalledWith('/api/status', expect.objectContaining({
      method: 'GET', cache: 'no-store', credentials: 'same-origin', redirect: 'error'
    }))
    rawHidden()
    expect(screen.getByLabelText(summaryLabel).textContent).toContain('Résultat métier : UNKNOWN.')
    expect(screen.getByLabelText(summaryLabel).textContent).toContain('Réception effective par le modèle : UNKNOWN')
    expect(screen.getByLabelText(summaryLabel).textContent).toContain('Lecture par le propriétaire : non attestée par cette vue (UNKNOWN)')
    expect(screen.getByLabelText(summaryLabel).textContent).not.toContain('Le modèle ne reçoit que')
    expect(screen.getByLabelText(summaryLabel).textContent).toContain('1 extrait(s) tronqué(s)')
    expect(screen.getByLabelText(summaryLabel).textContent).toContain('Lignes LF correspondantes par recherche (ni occurrences ni total distinct entre recherches)')
    const callsBeforeDisclosure = fetcher.mock.calls.length
    openRaw()
    const coordinateText = screen.getByLabelText(coordinateLabel).textContent
    expect(coordinateText).toContain('lignes séparées par LF, colonnes en points de code Unicode')
    expect(coordinateText).toContain('line, column et excerpt_start_column à partir de 1')
    expect(coordinateText).toContain('start_byte inclus, end_byte exclu')
    expect(coordinateText).toContain('intervalle de l’extrait dans les octets UTF-8 du blob annoncé')
    expect(coordinateText).toContain('pages : indices à partir de 0 des segments qui recouvrent cet intervalle')
    expect(coordinateText).toContain('Les lignes visuelles ne sont pas ces coordonnées.')
    expect(coordinateText).toContain('Concordance au blob non vérifiée par cette vue (UNKNOWN).')
    expect(JSON.parse(screen.getByLabelText(projectionLabel).textContent!)).toEqual(projection)
    expect(screen.getByRole('button', { name: 'Masquer la preuve brute' }).getAttribute('aria-expanded')).toBe('true')
    fireEvent.click(screen.getByRole('button', { name: 'Masquer la preuve brute' }))
    rawHidden()
    expect(fetcher).toHaveBeenCalledTimes(callsBeforeDisclosure)
    expect(host.textContent).toContain('STOP flotte : PRESENT_OBSERVED')
    expect(host.textContent).toContain('Barrière, quiescence, exécution et achèvement vérifié : UNKNOWN.')
    expect(host.textContent).toContain('["a","done",1,null,null] — achèvement vérifié : UNKNOWN')
    expect(host.textContent).toContain('EXCERPTS_ONLY')
    expect(screen.getAllByRole('button')).toHaveLength(3)
    const logout = screen.getByRole('button', { name: 'Se déconnecter' }).closest('form')!
    expect(logout.getAttribute('method')).toBe('post')
    expect(logout.getAttribute('action')).toBe('/auth/logout')
  })

  it('clears immediately on refresh and does not restore an older response after 401', async () => {
    await mountReady()
    openRaw()
    const old = deferred()
    fetcher.mockReturnValueOnce(old.promise).mockResolvedValueOnce(reply(401))
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    cleared()
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    const rejectedSignal = fetcher.mock.calls.at(-1)?.[1]?.signal
    await screen.findByText('Session non valide — aucune donnée affichée.')
    expect(rejectedSignal?.aborted).toBe(true)
    await act(async () => { old.resolve(reply()); await old.promise })
    cleared()
    expect(screen.getByText('Session non valide — aucune donnée affichée.')).not.toBeNull()
    // A discarded non-200 body must be cancelled, without a new read or old disclosure.
    fetcher.mockResolvedValueOnce(reply())
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    await waitFor(visible)
    rawHidden()
    openRaw()
    const beforeUnavailable = fetcher.mock.calls.length
    fetcher.mockResolvedValueOnce(reply(503))
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    const unavailableSignal = fetcher.mock.calls.at(-1)?.[1]?.signal
    await screen.findByText('Source indisponible — état UNKNOWN, aucune donnée affichée.')
    cleared()
    expect(unavailableSignal?.aborted).toBe(true)
    expect(fetcher).toHaveBeenCalledTimes(beforeUnavailable + 1)
    fetcher.mockResolvedValueOnce(reply())
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    await waitFor(visible)
    rawHidden()
    expect(fetcher.mock.calls.at(-1)?.[1]?.signal?.aborted).toBe(false)
  })

  it('clears on pagehide, rejects late data, and does not refetch after logout submission', async () => {
    await mountReady()
    openRaw()
    const old = deferred()
    fetcher.mockReturnValueOnce(old.promise)
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    fireEvent(window, new Event('pagehide'))
    cleared()
    const hiddenCalls = fetcher.mock.calls.length
    fireEvent(window, new Event('online'))
    fireEvent(window, new Event('focus'))
    fireEvent(document, new Event('visibilitychange'))
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    expect(fetcher).toHaveBeenCalledTimes(hiddenCalls)
    cleared()
    await act(async () => { old.resolve(reply()); await old.promise })
    cleared()
    const restored = deferred()
    fetcher.mockReturnValueOnce(restored.promise)
    fireEvent(window, new Event('pageshow'))
    expect(fetcher).toHaveBeenCalledTimes(hiddenCalls + 1)
    fireEvent(window, new Event('online'))
    fireEvent(window, new Event('focus'))
    fireEvent(document, new Event('visibilitychange'))
    expect(fetcher).toHaveBeenCalledTimes(hiddenCalls + 1)
    cleared()
    await act(async () => { restored.resolve(reply()); await restored.promise })
    await waitFor(visible)
    rawHidden()
    openRaw()
    const logout = screen.getByRole('button', { name: 'Se déconnecter' }).closest('form')!
    // Prevent jsdom navigation; actual server logout is tested by the HTTP fixture.
    logout.addEventListener('submit', event => event.preventDefault(), { once: true })
    fireEvent.submit(logout)
    cleared()
    const calls = fetcher.mock.calls.length
    fireEvent(window, new Event('focus'))
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    expect(fetcher).toHaveBeenCalledTimes(calls)
    cleared()
  })

  it('refuses to present inconsistent reported counts, even though transport returned 200', async () => {
    const bad = structuredClone(sample)
    bad.document.searches[0].shown = 999
    fetcher.mockResolvedValueOnce({ status: 200, json: async () => bad } as Response)
    await act(async () => { mountConsultation() })
    await screen.findByText('Projection incohérente ou non reconnue — couverture et résultat UNKNOWN. Aucun détail présenté.')
    cleared()
    expect(screen.queryByRole('button', { name: 'Afficher la preuve brute' })).toBeNull()
    expect(screen.getByText('STOP flotte : PRESENT_OBSERVED')).not.toBeNull()
    // The integrated M04 producer also rejects coherent-looking counts and invalid excerpts.
    for (const corrupt of [
      (d: typeof sample) => { d.document.searches[0].matching_lines = 3; d.document.searches[0].omitted = 2 },
      (d: typeof sample) => { d.document.searches[0].matches[0].excerpt = 'x'.repeat(70) },
      (d: typeof sample) => { d.document.searches[0].matches[0].end_byte-- },
      (d: typeof sample) => { d.document.searches[0].matches[0].pages = [0] },
      (d: typeof sample) => { d.document.searches[0].matches[0].excerpt_truncated = false },
      (d: typeof sample) => {
        // A complete first line begins at byte zero, not at an arbitrary offset.
        d.document.source_bytes = 22; d.document.segment_count = 1
        const hit = { line: 1, column: 1, excerpt_start_column: 1, excerpt: 'Q', excerpt_truncated: false, start_byte: 5, end_byte: 6, pages: [0] }
        d.document.searches = [{ query: 'Q', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit] }]
      },
      (d: typeof sample) => {
        // A later visible literal is not the first occurrence of this LF line.
        d.document.source_bytes = 3; d.document.segment_count = 1
        const hit = { line: 1, column: 3, excerpt_start_column: 1, excerpt: 'Q Q', excerpt_truncated: false, start_byte: 0, end_byte: 3, pages: [0] }
        d.document.searches = [{ query: 'Q', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit] }]
      },
      (d: typeof sample) => {
        // Two separate LF lines must leave at least one byte between their excerpts.
        d.document.source_bytes = 3; d.document.segment_count = 1
        const first = { line: 1, column: 1, excerpt_start_column: 1, excerpt: 'Q', excerpt_truncated: false, start_byte: 0, end_byte: 1, pages: [0] }
        d.document.searches = [{ query: 'Q', matching_lines: 2, shown: 2, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first, { ...first, line: 2, start_byte: 1, end_byte: 2 }] }]
      },
      (d: typeof sample) => {
        // Two queries cannot report different visible bytes at the same coordinates.
        const existing = d.document.searches[1], hit = existing.matches[0]
        d.document.searches.push({ ...existing, query: 'FINAL', matches: [{ ...hit, column: 1, excerpt: hit.excerpt.replace('PASS_FIXTURE', 'PUSS_FIXTURE') }] })
      },
      (d: typeof sample) => {
        // Identical visible coordinates cannot refer to shifted byte intervals.
        const existing = d.document.searches[1], hit = existing.matches[0]
        d.document.searches.push({ ...existing, query: 'FINAL', matches: [{ ...hit, column: 1, start_byte: hit.start_byte - 1, end_byte: hit.end_byte - 1 }] })
      },
      (d: typeof sample) => {
        // Different queries on LF lines need the minimum number of separator bytes.
        d.document.source_bytes = 100; d.document.segment_count = 1
        const first = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A', excerpt_truncated: false, start_byte: 10, end_byte: 11, pages: [0] }
        const second = { ...first, line: 4, excerpt: 'B', start_byte: 12, end_byte: 13 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => {
        // Adjacent scalar windows on one line must have adjacent UTF-8 byte intervals.
        d.document.source_bytes = 4000; d.document.segment_count = 1
        const first = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A' + '😀'.repeat(239), excerpt_truncated: true, start_byte: 1000, end_byte: 1957, pages: [0] }
        const second = { ...first, column: 301, excerpt_start_column: 241, excerpt: 'x'.repeat(60) + 'B', start_byte: 1958, end_byte: 2019 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => {
        // A known complete line cannot have a disjoint continuation in another search.
        d.document.source_bytes = 1000; d.document.segment_count = 1
        const first = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A', excerpt_truncated: false, start_byte: 10, end_byte: 11, pages: [0] }
        const second = { ...first, column: 100, excerpt_start_column: 40, excerpt: 'x'.repeat(60) + 'B', excerpt_truncated: true, start_byte: 49, end_byte: 110 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => {
        // A visible literal cannot coexist with an absent-search claim.
        d.document.source_bytes = 1000; d.document.segment_count = 1
        const hit = { line: 2, column: 1, excerpt_start_column: 1, excerpt: 'A B', excerpt_truncated: false, start_byte: 10, end_byte: 13, pages: [0] }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [hit] }, { query: 'B', matching_lines: 0, shown: 0, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [] }]
      },
      (d: typeof sample) => {
        // A visible literal can cross two adjacent excerpts of one LF line.
        d.document.source_bytes = 600; d.document.segment_count = 1
        const first = { line: 1, column: 1, excerpt_start_column: 1, excerpt: 'A' + 'x'.repeat(238) + 'X', excerpt_truncated: true, start_byte: 0, end_byte: 240, pages: [0] }
        const second = { ...first, column: 301, excerpt_start_column: 241, excerpt: 'Y' + 'x'.repeat(59) + 'B' + 'x'.repeat(179), start_byte: 240, end_byte: 480 }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }, { query: 'XY', matching_lines: 0, shown: 0, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [] }]
      },
      (d: typeof sample) => {
        // Every line matching AB also matches A, including omitted lines.
        d.document.source_bytes = 17; d.document.segment_count = 1
        const hits = [4, 5, 6].map(line => ({ line, column: 1, excerpt_start_column: 1, excerpt: 'AB', excerpt_truncated: false, start_byte: (line - 1) * 3, end_byte: (line - 1) * 3 + 2, pages: [0] }))
        d.document.searches = [{ query: 'A', matching_lines: 3, shown: 3, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: hits }, { query: 'AB', matching_lines: 6, shown: 3, omitted: 3, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: hits }]
      },
      (d: typeof sample) => {
        // Two individually possible page claims cannot assign the same byte to different pages.
        d.document.source_bytes = 16484; d.document.segment_count = 2
        const first = { line: 1, column: 16204, excerpt_start_column: 16144, excerpt: 'x'.repeat(60) + 'A' + 'x'.repeat(179), excerpt_truncated: true, start_byte: 16143, end_byte: 16383, pages: [0] }
        const second = { ...first, column: 16443, excerpt_start_column: 16383, excerpt: 'x'.repeat(60) + 'B' + 'x'.repeat(41), start_byte: 16382, end_byte: 16484, pages: [1] }
        d.document.searches = [{ query: 'A', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [first] }, { query: 'B', matching_lines: 1, shown: 1, omitted: 0, selection: 'LAST_MATCHING_LINES_IN_FILE_ORDER', matches: [second] }]
      },
      (d: typeof sample) => { d.document.source_bytes = 32769; d.document.segment_count = 3; d.document.searches[0].matches[0].pages = [0, 2] },
      (d: typeof sample) => { d.document.path = 'docs/file.md\u202e' },
    ]) {
      fetcher.mockResolvedValueOnce(reply())
      fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
      await waitFor(visible)
      rawHidden()
      openRaw()
      const malformed = structuredClone(sample)
      corrupt(malformed)
      fetcher.mockResolvedValueOnce({ status: 200, json: async () => malformed } as Response)
      fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
      await screen.findByText('Projection incohérente ou non reconnue — couverture et résultat UNKNOWN. Aucun détail présenté.')
      cleared()
      expect(screen.queryByRole('button', { name: 'Afficher la preuve brute' })).toBeNull()
      expect(screen.getByText('STOP flotte : PRESENT_OBSERVED')).not.toBeNull()
    }
    fetcher.mockResolvedValueOnce(reply())
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    await waitFor(visible)
    rawHidden()
  })

  it('preserves disclosure preference only for a continuous successful read of the same proof', async () => {
    await mountReady()
    openRaw()
    const pending = deferred()
    fetcher.mockReturnValueOnce(pending.promise)
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    cleared()
    await act(async () => { pending.resolve(reply()); await pending.promise })
    await waitFor(() => expect(screen.queryByLabelText(projectionLabel)).not.toBeNull())
    expect(JSON.parse(screen.getByLabelText(projectionLabel).textContent!)).toEqual(projection)
    // A delayed timer callback must not restore the previously opened proof.
    const expired = deferred()
    const realNow = performance.now.bind(performance)
    let offset = 0
    const clock = vi.spyOn(performance, 'now').mockImplementation(() => realNow() + offset)
    try {
      fetcher.mockReturnValueOnce(expired.promise)
      fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
      cleared()
      const signal = fetcher.mock.calls.at(-1)?.[1]?.signal
      expect(signal?.aborted).toBe(false)
      offset = 8001
      await act(async () => { expired.resolve(reply()); await expired.promise })
      cleared()
      expect(signal?.aborted).toBe(true)
      expect(screen.getByText('Source indisponible — état UNKNOWN, aucune donnée affichée.')).not.toBeNull()
    } finally { clock.mockRestore() }
    fetcher.mockResolvedValueOnce(reply())
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    await waitFor(visible)
    rawHidden()
    // A rejection after the monotone deadline must also cancel the signal.
    openRaw()
    let rejectExpired!: (reason: Error) => void
    const expiredFailure = new Promise<Response>((_, reject) => { rejectExpired = reject })
    let failureOffset = 0
    const failureClock = vi.spyOn(performance, 'now').mockImplementation(() => realNow() + failureOffset)
    try {
      const beforeFailure = fetcher.mock.calls.length
      fetcher.mockReturnValueOnce(expiredFailure)
      fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
      cleared()
      const failureSignal = fetcher.mock.calls.at(-1)?.[1]?.signal
      expect(failureSignal?.aborted).toBe(false)
      failureOffset = 8001
      await act(async () => { rejectExpired(new Error('synthetic expired rejection')); await expiredFailure.catch(() => {}) })
      cleared()
      expect(failureSignal?.aborted).toBe(true)
      expect(screen.getByText('Source indisponible — état UNKNOWN, aucune donnée affichée.')).not.toBeNull()
      expect(fetcher).toHaveBeenCalledTimes(beforeFailure + 1)
    } finally { failureClock.mockRestore() }
    fetcher.mockResolvedValueOnce(reply())
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    await waitFor(visible)
    rawHidden()
    openRaw()
    fireEvent(window, new Event('blur'))
    cleared()
    const blurredCalls = fetcher.mock.calls.length
    fireEvent(window, new Event('online'))
    fireEvent(document, new Event('visibilitychange'))
    fireEvent(window, new Event('pageshow'))
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    expect(fetcher).toHaveBeenCalledTimes(blurredCalls)
    cleared()
    fetcher.mockResolvedValueOnce(reply())
    fireEvent(window, new Event('focus'))
    await waitFor(visible)
    rawHidden()
  })

  it('does not reopen changed decoded proof under identical advertised pins', async () => {
    await mountReady()
    openRaw()
    const changed = structuredClone(sample)
    // Change content while preserving the M04 literal, column and UTF-8 byte interval.
    changed.document.searches[0].matches[0].excerpt = changed.document.searches[0].matches[0].excerpt.replace(/^z/, 'y')
    expect(changed.document.searches[0].matches[0].excerpt).not.toBe(projection.searches[0].matches[0].excerpt)
    fetcher.mockResolvedValueOnce({ status: 200, json: async () => changed } as Response)
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    cleared()
    await waitFor(visible)
    rawHidden()
    openRaw()
    expect(JSON.parse(screen.getByLabelText(projectionLabel).textContent!)).toEqual(changed.document)
  })

  it('keeps reported summary but hides raw detail containing unrecognized evaluator-only fields', async () => {
    await mountReady()
    const summaryBefore = summaryText()
    expect(summaryBefore.length).toBeGreaterThan(0)
    openRaw()
    const extended = { ...structuredClone(sample), document: { ...structuredClone(projection), capture: 'EVAL_ONLY_SENTINEL' } }
    fetcher.mockResolvedValueOnce({ status: 200, json: async () => extended } as Response)
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    cleared()
    await screen.findByText('Détail indisponible : champs non reconnus dans la projection reçue.')
    visible()
    expect(summaryText()).toBe(summaryBefore)
    rawHidden()
    expect(screen.queryByRole('button', { name: 'Afficher la preuve brute' })).toBeNull()
    expect(host.textContent).not.toContain('EVAL_ONLY_SENTINEL')
  })

  it('keeps the summary but hides raw detail when a search has an unrecognized evaluator-only field', async () => {
    await mountReady()
    const summaryBefore = summaryText()
    expect(summaryBefore.length).toBeGreaterThan(0)
    openRaw()
    const extended = structuredClone(sample)
    Object.assign(extended.document.searches[0], { capture: 'EVAL_ONLY_SEARCH_SENTINEL' })
    fetcher.mockResolvedValueOnce({ status: 200, json: async () => extended } as Response)
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    cleared()
    await screen.findByText('Détail indisponible : champs non reconnus dans la projection reçue.')
    visible()
    expect(summaryText()).toBe(summaryBefore)
    rawHidden()
    expect(screen.queryByRole('button', { name: 'Afficher la preuve brute' })).toBeNull()
    expect(host.textContent).not.toContain('EVAL_ONLY_SEARCH_SENTINEL')
  })

  it('keeps the summary but hides raw detail when a match has an unrecognized evaluator-only field', async () => {
    await mountReady()
    const summaryBefore = summaryText()
    expect(summaryBefore.length).toBeGreaterThan(0)
    openRaw()
    const extended = structuredClone(sample)
    Object.assign(extended.document.searches[0].matches[0], { capture: 'EVAL_ONLY_MATCH_SENTINEL' })
    fetcher.mockResolvedValueOnce({ status: 200, json: async () => extended } as Response)
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    cleared()
    await screen.findByText('Détail indisponible : champs non reconnus dans la projection reçue.')
    visible()
    expect(summaryText()).toBe(summaryBefore)
    rawHidden()
    expect(screen.queryByRole('button', { name: 'Afficher la preuve brute' })).toBeNull()
    expect(host.textContent).not.toContain('EVAL_ONLY_MATCH_SENTINEL')
  })

  it('consults without WebCrypto, but does not restore an earlier raw detail automatically', async () => {
    vi.stubGlobal('crypto', undefined)
    await mountReady()
    openRaw()
    fetcher.mockResolvedValueOnce(reply())
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    cleared()
    await waitFor(visible)
    rawHidden()
    openRaw()
  })

  it('distinguishes the browser network hint from actual source availability', async () => {
    browserOnline = false
    await act(async () => { mountConsultation() })
    expect(screen.getByLabelText('Connectivité du navigateur').textContent).toContain('hors ligne')
    expect(screen.getByLabelText('Disponibilité de la source').textContent).toContain('indisponible ou non vérifiée')
    expect(fetcher).not.toHaveBeenCalled()

    browserOnline = true
    fetcher.mockRejectedValueOnce(new Error('synthetic source unavailable'))
    fireEvent(window, new Event('online'))
    await screen.findByText('Source indisponible — état UNKNOWN, aucune donnée affichée.')
    expect(screen.getByLabelText('Connectivité du navigateur').textContent).toContain('en ligne')
    expect(screen.getByLabelText('Connectivité du navigateur').textContent).toContain('disponibilité du service non garantie')
    expect(screen.getByLabelText('Disponibilité de la source').textContent).toContain('indisponible ou non vérifiée')
    expect(fetcher).toHaveBeenCalledTimes(1)

    fetcher.mockResolvedValueOnce(reply())
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    await waitFor(visible)
    expect(screen.getByLabelText('Disponibilité de la source').textContent).toContain('réponse reçue')
  })
})
