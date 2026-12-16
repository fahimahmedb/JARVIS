/** Mounted inside the existing renderer only for the server-declared DEV consultation mode. */
import '../../styles.css'
import '../redesign/tokens/index.css'
import { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Button } from '../../components/ui/button'
import { createConsultationReader, type ConsultationSnapshot } from './m05-consultation-core'
import { summarizeProjection, canDiscloseProjection, receiveConsultation, isProofOpen, toggleProof, type ConsultationPresentation } from './m05-consultation-summary'

type ProofProps = { snapshot: ConsultationSnapshot; detailOpen: boolean; onToggle: () => void }
function Details({ snapshot, detailOpen, onToggle }: ProofProps) {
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
      <DocumentEvidence snapshot={snapshot} detailOpen={detailOpen} onToggle={onToggle} />
    </div>
  )
}

/** Presentation only: references and coverage are reported by the pinned DEV source. */
function DocumentEvidence({ snapshot, detailOpen, onToggle }: ProofProps) {
  const summary = summarizeProjection(snapshot.document)
  const rawAllowed = canDiscloseProjection(snapshot.document)
  return (
    <section aria-label="Preuve documentaire" className="space-y-2 rounded-md border p-4">
      <h2 className="font-semibold">Projection documentaire synthétique M04</h2>
      <p className="break-all">Empreinte annoncée par la source : {snapshot.document_sha256}</p>
      {summary.kind === 'unknown' ? (
        <p role="status">Projection incohérente ou non reconnue — couverture et résultat UNKNOWN. Aucun détail présenté.</p>
      ) : (
        <>
          <div aria-label="Synthèse documentaire" className="space-y-2">
            <p>Couverture annoncée du contrôleur : COMPLETE_VERIFIED. Projection destinée au modèle : EXCERPTS_ONLY.</p>
            <p>Résultat métier : UNKNOWN. Aucune décision ni qualification déduite des recherches.</p>
            <p>Les termes PASS_FIXTURE et BLOCK_LATE sont des littéraux de recherche, non des verdicts métier.</p>
            <p>Source : {summary.path} — {summary.sourceBytes} octets, {summary.segmentCount} segments.</p>
            <p>Lignes LF correspondantes par recherche (ni occurrences ni total distinct entre recherches) :</p>
            {summary.searches.length === 0 ? <p>Aucune recherche rapportée.</p> : (
              <ul className="space-y-2">
                {summary.searches.map(q => (
                  <li key={q.query} className="break-all rounded border p-2">
                    <p className="font-medium">{q.query}</p>
                    <p>{q.matchingLines} ligne(s) correspondante(s), {q.shown} montrée(s), {q.omitted} omise(s), {q.truncated} extrait(s) tronqué(s).</p>
                  </li>
                ))}
              </ul>
            )}
            <p>Réception effective par le modèle : {summary.modelReceipt}. Une absence de correspondance ne prouve pas une absence de fait.</p>
            <p>Lecture par le propriétaire : non attestée par cette vue ({summary.ownerReading}).</p>
          </div>
          {rawAllowed ? (
            <Button size="touch" variant="outline" type="button" aria-expanded={detailOpen}
              onClick={onToggle}>{detailOpen ? 'Masquer la preuve brute' : 'Afficher la preuve brute'}</Button>
          ) : <p role="status">Détail indisponible : champs non reconnus dans la projection reçue.</p>}
          {rawAllowed && detailOpen && (
            <div className="space-y-2" aria-label="Références annoncées">
              <p className="break-all">Commit : {summary.commit}</p>
              <p className="break-all">Blob : {summary.sourceBlob}</p>
              <p className="break-all">SHA-256 source : {summary.sourceSha256}</p>
              <section aria-label="Convention des coordonnées" className="space-y-1">
                <p>Coordonnées annoncées : line, column et excerpt_start_column à partir de 1 (lignes séparées par LF, colonnes en points de code Unicode). start_byte inclus, end_byte exclu : intervalle de l’extrait dans les octets UTF-8 du blob annoncé ; pages : indices à partir de 0 des segments qui recouvrent cet intervalle.</p>
                <p>Les lignes visuelles ne sont pas ces coordonnées. Concordance au blob non vérifiée par cette vue (UNKNOWN).</p>
              </section>
              <pre className="whitespace-pre-wrap break-all text-xs" aria-label="Projection complète reçue">
                {JSON.stringify(snapshot.document, null, 2)}
              </pre>
            </div>
          )}
        </>
      )}
    </section>
  )
}

function Consultation() {
  const [presentation, setPresentation] = useState<ConsultationPresentation>({view:{kind:'unavailable'}, openKey:null})
  const [networkOnline, setNetworkOnline] = useState(navigator.onLine !== false)
  const view = presentation.view
  const reader = useRef<ReturnType<typeof createConsultationReader> | null>(null)
  const signingOut = useRef(false)
  // A positive but unrelated event must not undo an observed pagehide or blur.
  const foreground = useRef({ pageShown: true, focused: true })
  const visible = () => foreground.current.pageShown && foreground.current.focused
    && document.visibilityState === 'visible' && navigator.onLine !== false
  useEffect(() => {
    const current = createConsultationReader(window.fetch.bind(window), next => {
      setPresentation(previous => receiveConsultation(previous, next))
    })
    reader.current = current
    const resume = () => {
      setNetworkOnline(navigator.onLine !== false)
      if (!signingOut.current && visible()) void current.refresh('resume')
      else current.suspend()
    }
    const suspend = () => {
      setNetworkOnline(navigator.onLine !== false)
      current.suspend()
    }
    const focus = () => { foreground.current.focused = true; resume() }
    const blur = () => { foreground.current.focused = false; suspend() }
    const pageshow = () => { foreground.current.pageShown = true; resume() }
    const pagehide = () => { foreground.current.pageShown = false; suspend() }
    document.addEventListener('visibilitychange', resume)
    window.addEventListener('focus', focus)
    window.addEventListener('online', resume)
    window.addEventListener('pageshow', pageshow)
    window.addEventListener('blur', blur)
    window.addEventListener('offline', suspend)
    window.addEventListener('pagehide', pagehide)
    resume()
    return () => {
      current.dispose()
      reader.current = null
      document.removeEventListener('visibilitychange', resume)
      window.removeEventListener('focus', focus)
      window.removeEventListener('online', resume)
      window.removeEventListener('pageshow', pageshow)
      window.removeEventListener('blur', blur)
      window.removeEventListener('offline', suspend)
      window.removeEventListener('pagehide', pagehide)
    }
  }, [])
  return (
    <main className="h-dvh overflow-y-auto bg-background text-foreground">
      <div className="mx-auto max-w-3xl space-y-4 p-4 text-sm">
        <h1 className="text-xl font-semibold">JARVIS — Consultation DEV</h1>
        <p>Fixture synthétique. Aucun outil, modèle, commande ni accès projet réel.</p>
        <p aria-label="Connectivité du navigateur" aria-live="polite">
          Réseau navigateur : {networkOnline ? 'en ligne (indication locale uniquement ; disponibilité du service non garantie)' : 'hors ligne (indication locale)'}.
        </p>
        <p aria-label="Disponibilité de la source" aria-live="polite">
          Source de consultation : {view.kind === 'ready' ? 'réponse reçue — instantané, fraîcheur UNKNOWN, pas live' :
            view.kind === 'loading' ? 'lecture en cours' :
            view.kind === 'signed-out' ? 'session non valide' : 'indisponible ou non vérifiée'}.
        </p>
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
        {view.kind === 'ready' ? <Details snapshot={view.snapshot} detailOpen={isProofOpen(presentation)}
          onToggle={() => setPresentation(previous => toggleProof(previous, view))} /> :
          <p role="status">{view.kind === 'loading' ? 'Lecture en cours — état UNKNOWN.' :
            view.kind === 'signed-out' ? 'Session non valide — aucune donnée affichée.' :
            'Source indisponible — état UNKNOWN, aucune donnée affichée.'}</p>}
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
