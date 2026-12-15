// Test-only, read-only observation of the admitted synthetic native view.
// Does not launch a browser, navigate, click, fetch, or establish authority.
export function observeMobile(doc, win) {
  const heading = 'JARVIS — Consultation DEV'
  const marker = 'Fixture synthétique. Aucun outil, modèle, commande ni accès projet réel.'
  const text = e => (e.textContent ?? '').trim()
  const all = (root, selector) => Array.from(root.querySelectorAll(selector))
  const num = n => Number.isFinite(n) ? n : null
  const metrics = e => {
    const r = e.getBoundingClientRect()
    return {x:num(r.x), y:num(r.y), width:num(r.width), height:num(r.height),
      clientWidth:num(e.clientWidth), scrollWidth:num(e.scrollWidth),
      clientHeight:num(e.clientHeight), scrollHeight:num(e.scrollHeight)}
  }
  const single = a => a.length === 1 ? metrics(a[0]) : null
  const mains = all(doc, 'main')
  if (mains.length !== 1) return {subject:'NOT_RECOGNIZED'}
  const main = mains[0], titles = all(main, 'h1'), paragraphs = all(main, 'p')
  if (titles.length !== 1 || text(titles[0]) !== heading || !paragraphs.some(e => text(e) === marker)) {
    return {subject:'NOT_RECOGNIZED'}
  }
  const labelled = label => all(main, `[aria-label="${label}"]`)
  const buttons = all(main, 'button')
  const control = label => {
    const found = buttons.filter(e => text(e) === label)
    const raw = found.length === 1 ? found[0].getAttribute('aria-expanded') : null
    return {count:found.length, geometry:single(found), expanded:raw === 'true' || raw === 'false' ? raw : null}
  }
  const summary = labelled('Synthèse documentaire'), proof = labelled('Projection complète reçue')
  const coordinates = labelled('Convention des coordonnées')
  const statuses = all(main, '[role="status"]')
  const statusCount = label => statuses.filter(e => text(e) === label).length
  const v = win.visualViewport
  return {
    subject:'SYNTHETIC_MARKER_RECOGNIZED_ONLY',
    viewport:{width:num(win.innerWidth),height:num(win.innerHeight),dpr:num(win.devicePixelRatio),
      visual:v ? {width:num(v.width),height:num(v.height),offsetLeft:num(v.offsetLeft),offsetTop:num(v.offsetTop),scale:num(v.scale)} : null},
    document:metrics(doc.documentElement),main:metrics(main),
    summary:{count:summary.length,geometry:single(summary)},
    proof:{count:proof.length,geometry:single(proof)},
    coordinates:{count:coordinates.length,geometry:single(coordinates)},
    refresh:control('Actualiser'),logout:control('Se déconnecter'),
    show:control('Afficher la preuve brute'),hide:control('Masquer la preuve brute'),
    loading:statusCount('Lecture en cours — état UNKNOWN.'),
    unavailable:statusCount('Source indisponible — état UNKNOWN, aucune donnée affichée.'),
    signedOut:statusCount('Session non valide — aucune donnée affichée.'),
    incoherent:statusCount('Projection incohérente ou non reconnue — couverture et résultat UNKNOWN. Aucun détail présenté.')
  }
}
