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
const rawHidden = () => expect(screen.queryByLabelText(projectionLabel)).toBeNull()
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
    const callsBeforeDisclosure = fetcher.mock.calls.length
    openRaw()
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
    await screen.findByText('Session non valide — aucune donnée conservée.')
    await act(async () => { old.resolve(reply()); await old.promise })
    cleared()
    expect(screen.getByText('Session non valide — aucune donnée conservée.')).not.toBeNull()
  })

  it('clears on pagehide, rejects late data, and does not refetch after logout submission', async () => {
    await mountReady()
    openRaw()
    const old = deferred()
    fetcher.mockReturnValueOnce(old.promise)
    fireEvent.click(screen.getByRole('button', { name: 'Actualiser' }))
    fireEvent(window, new Event('pagehide'))
    await act(async () => { old.resolve(reply()); await old.promise })
    cleared()
    fetcher.mockResolvedValueOnce(reply())
    fireEvent(window, new Event('pageshow'))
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
    fireEvent(window, new Event('blur'))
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
    changed.document.searches[0].matches[0].excerpt = changed.document.searches[0].matches[0].excerpt.replace(/^z/, 'y')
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
    await screen.findByText('Source indisponible — état UNKNOWN, aucune donnée conservée.')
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
