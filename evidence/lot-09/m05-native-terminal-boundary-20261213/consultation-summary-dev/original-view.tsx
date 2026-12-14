/** Mounted inside the existing renderer only for the server-declared DEV consultation mode. */
import '../../styles.css'
import '../redesign/tokens/index.css'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Button } from '../../components/ui/button'
import { createConsultationReader, type ConsultationView, type ConsultationSnapshot } from './m05-consultation-core'

function Details({ snapshot }: { snapshot: ConsultationSnapshot }) {
  const s = snapshot.status
  return (
    <div className="space-y-5">
      <section aria-label="État de la source" className="space-y-2 rounded-md border p-4">
        <h2 className="font-semibold">Source scellée — {s.source}</h2>
        <p>Portée : {snapshot.scope.join(' / ')}</p>
        <p>Capturée : {new Date(s.captured_at * 1000).toISOString()}</p>
        <p>Observée : {new Date(s.observed_at * 1000).toISOString()}</p>
        <p>Fraîcheur : UNKNOWN — observation non live.</p>
        <p className="break-all">SHA-256 : {s.source_sha256}</p>
        <p>STOP flotte : {s.fleet_sentinel}</p>
        <p>STOP profil : {s.profile_sentinel}</p>
        <p>Barrière, quiescence, exécution et achèvement vérifié : UNKNOWN.</p>
      </section>
      <section aria-label="Tâches" className="space-y-2 rounded-md border p-4">
        <h2 className="font-semibold">États bruts ({s.raw_tasks.length})</h2>
        <p>Un état brut done ou running n'est pas une preuve de réussite ni d'activité réelle.</p>
        <ul className="space-y-2">
          {s.raw_tasks.map((row) => (
            <li key={row[0]} className="whitespace-pre-wrap break-all rounded border p-2">
              {JSON.stringify(row)} — achèvement vérifié : UNKNOWN
            </li>
          ))}
        </ul>
      </section>
      <section aria-label="Preuve documentaire" className="space-y-2 rounded-md border p-4">
        <h2 className="font-semibold">Projection documentaire synthétique M04</h2>
        <p>COMPLETE_VERIFIED (couverture contrôleur) / EXCERPTS_ONLY (couverture modèle).</p>
        <p>Les termes PASS_FIXTURE et BLOCK_LATE sont des littéraux de recherche, non des verdicts métier.</p>
        <p className="break-all">Empreinte annoncée par la source : {snapshot.document_sha256}</p>
        <pre className="whitespace-pre-wrap break-all text-xs" aria-label="Projection complète reçue">
          {JSON.stringify(snapshot.document, null, 2)}
        </pre>
      </section>
    </div>
  )
}

function Consultation() {
  const [view, setView] = useState<ConsultationView>({kind:'unavailable'})
  const reader = useRef<ReturnType<typeof createConsultationReader> | null>(null)
  const signingOut = useRef(false)
  const visible = () => document.visibilityState === 'visible' && navigator.onLine !== false
  useEffect(() => {
    const current = createConsultationReader(window.fetch.bind(window), setView)
    reader.current = current
    const resume = () => {
      if (!signingOut.current && visible()) void current.refresh()
      else current.suspend()
    }
    const suspend = () => current.suspend()
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('focus', resume)
    window.addEventListener('online', resume)
    window.addEventListener('pageshow', resume)
    window.addEventListener('blur', suspend)
    window.addEventListener('offline', suspend)
    window.addEventListener('pagehide', suspend)
    resume()
    return () => {
      current.dispose()
      reader.current = null
      document.removeEventListener('visibilitychange', resume)
      window.removeEventListener('focus', resume)
      window.removeEventListener('online', resume)
      window.removeEventListener('pageshow', resume)
      window.removeEventListener('blur', suspend)
      window.removeEventListener('offline', suspend)
      window.removeEventListener('pagehide', suspend)
    }
  }, [])
  return (
    <main className="h-dvh overflow-y-auto bg-background text-foreground">
      <div className="mx-auto max-w-3xl space-y-4 p-4 text-sm">
        <h1 className="text-xl font-semibold">JARVIS — Consultation DEV</h1>
        <p>Fixture synthétique. Aucun outil, modèle, commande ni accès projet réel.</p>
        <div className="flex flex-wrap gap-2">
          <Button size="touch" variant="outline" type="button" onClick={() => {
            if (!signingOut.current && visible()) void reader.current?.refresh()
            else reader.current?.suspend()
          }}>Actualiser</Button>
          <form method="post" action="/auth/logout" onSubmit={() => {
            signingOut.current = true
            reader.current?.suspend()
          }}>
            <Button size="touch" variant="secondary" type="submit">Se déconnecter</Button>
          </form>
        </div>
        {view.kind === 'ready' ? <Details snapshot={view.snapshot} /> :
          <p role="status">{view.kind === 'loading' ? 'Lecture en cours — état UNKNOWN.' :
            view.kind === 'signed-out' ? 'Session non valide — aucune donnée conservée.' :
            'Source indisponible — état UNKNOWN, aucune donnée conservée.'}</p>}
        {view.kind === 'signed-out' && <a className="underline" href="/login">Se connecter</a>}
      </div>
    </main>
  )
}

export function mountConsultation() {
  const root = document.getElementById('root')
  if (!root) throw new Error('Renderer root missing')
  createRoot(root).render(<Consultation />)
}
