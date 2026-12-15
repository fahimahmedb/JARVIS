// Test-only event witness for the separately admitted synthetic consultation.
// No timer, network, navigation, storage, DOM mutation or product authority.
export function attachLifecycleWitness(doc, win, limit=64) {
  const events=[], registered=[]
  let status='NOT_RECOGNIZED', active=false, seen=0, dropped=0, cleanupErrors=0, initial=null
  const text=e=>(e.textContent??'').trim()
  const num=n=>Number.isFinite(n)&&n>=0?n:null
  const sample=()=>{
    let t=null
    try { t=num(win.performance?.now()) } catch { /* unknown clock */ }
    const v=doc.visibilityState, online=win.navigator?.onLine
    return {t,visibility:v==='visible'||v==='hidden'?v:null,online:typeof online==='boolean'?online:null}
  }
  const read=()=>({status,limit:Number.isSafeInteger(limit)?limit:null,seen,dropped,cleanupErrors,
    initial:initial&&{...initial},events:events.map(e=>({...e}))})
  const detach=()=>{
    active=false
    while(registered.length) {
      const [target,name,handler]=registered.pop()
      try { target.removeEventListener(name,handler,false) } catch { cleanupErrors++ }
    }
    if(status==='ATTACHED')status='DETACHED'
  }
  if(!Number.isSafeInteger(limit)||limit<1||limit>256) {
    status='INVALID_LIMIT';return {read,detach}
  }
  const mains=Array.from(doc.querySelectorAll('main'))
  if(mains.length!==1)return {read,detach}
  const main=mains[0], titles=Array.from(main.querySelectorAll('h1'))
  if(titles.length!==1||text(titles[0])!=='JARVIS — Consultation DEV'||
    !Array.from(main.querySelectorAll('p')).some(e=>text(e)==='Fixture synthétique. Aucun outil, modèle, commande ni accès projet réel.'))return {read,detach}
  // Match the exact current view listeners. In particular no unload/beforeunload.
  const sources=[[doc,'document','visibilitychange'],...[ 'focus','online','pageshow','blur','offline','pagehide'].map(name=>[win,'window',name])]
  initial=sample()
  try {
    for(const [target,targetName,name] of sources) {
      const handler=event=>{
        if(!active)return
        const seq=++seen
        if(events.length>=limit){dropped++;return}
        const persisted=(name==='pagehide'||name==='pageshow')&&typeof event.persisted==='boolean'?event.persisted:null
        events.push({seq,target:targetName,name,...sample(),persisted,isTrusted:typeof event.isTrusted==='boolean'?event.isTrusted:null})
      }
      // Include attempted registration in rollback; removing a missing listener is safe.
      registered.push([target,name,handler])
      target.addEventListener(name,handler,{passive:true,capture:false})
    }
    active=true;status='ATTACHED'
  } catch { status='ATTACH_FAILED';detach() }
  return {read,detach}
}
