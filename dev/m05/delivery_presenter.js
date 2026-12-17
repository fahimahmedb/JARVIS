/* M05 DEV · Fail-closed presentation of an already verified local delivery.
 * This component guards browser ordering/visibility. It grants no permissions,
 * runs no network requests and substitutes for neither authentication nor STOP.
 */
function createDeliveryPresenter(root, options={}) {
  if(!root || !root.ownerDocument)throw Error('Missing local presentation root');
  const doc=root.ownerDocument, win=doc.defaultView;
  const schedule=options.schedule||(cb=>win.setTimeout(cb,options.visibleMs||30000));
  const cancel=options.cancel||(id=>win.clearTimeout(id));
  const key=/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/;
  const pin=/^[a-f0-9]{64}$/;
  const natural=x=>Number.isSafeInteger(x)&&x>=0;
  let generation=0, stopFloor=0, pending=null, timer=null, stopped=false, disposed=false;
  root.setAttribute('aria-live','polite');
  root.setAttribute('aria-atomic','true');

  function replace(state,title,paragraph,detail) {
    const header=doc.createElement('h2'), body=doc.createElement('p');
    header.textContent=title;
    body.textContent=paragraph;
    const nodes=[header,body];
    if(detail){
      const stat=doc.createElement('p');
      if(detail.kind==='literal_absence'){
        stat.setAttribute('data-literal-counts','');
        stat.textContent=detail.paths+' pièces · '+detail.queries+' recherches · 0 occurrence.';
      } else {
        stat.setAttribute('data-delivery-count','');
        stat.textContent='Références relues : '+detail.count;
      }
      nodes.push(stat);
    }
    root.setAttribute('data-presentation',state);
    root.replaceChildren(...nodes);
  }
  function disarm(){
    if(timer!==null){cancel(timer);timer=null;}
  }
  function neutral(reason='refresh'){
    disarm();
    generation++;
    pending=null;
    if(stopped){
      replace('stopped','Lecture suspendue','Aucune remise n’est affichée après STOP.');
    } else if(reason==='hidden'){
      replace('hidden','Remise masquée','Une nouvelle vérification est nécessaire au retour.');
    } else if(reason==='offline'){
      replace('offline','Connexion indisponible','L’ancienne remise n’est pas affichée.');
    } else if(reason==='unconfirmed'){
      replace('unconfirmed','Remise non confirmée','Les preuves attendues ne correspondent pas.');
    } else {
      replace('checking','Vérification en cours','Aucun résultat n’est affiché en attendant.');
    }
  }
  function begin(expected){
    if(disposed||stopped)return null;
    neutral();
    const kind=expected?.kind===undefined?'delivery':expected.kind;
    const digest=kind==='literal_absence'?expected?.report_sha256:expected?.delivery_sha256;
    if(!expected||typeof expected.request_id!=='string'||!key.test(expected.request_id)||
       !natural(expected.attempt)||expected.attempt===0||
       !['delivery','literal_absence'].includes(kind)||typeof digest!=='string'||!pin.test(digest)||
       !natural(expected.min_stop_epoch)||expected.min_stop_epoch<stopFloor){
      neutral('unconfirmed');return null;
    }
    stopFloor=expected.min_stop_epoch;
    const token=generation;
    pending={token,request_id:expected.request_id,attempt:expected.attempt,kind,digest};
    return token;
  }
  function stop(epoch){
    if(disposed||!natural(epoch)||epoch<stopFloor)return false;
    stopFloor=epoch;
    stopped=true;
    neutral();
    return true;
  }
  function resume(epoch){
    if(disposed||!stopped||!natural(epoch)||epoch<=stopFloor)return false;
    stopFloor=epoch;
    stopped=false;
    neutral();
    return true;
  }
  function accept(token,value){
    if(disposed||stopped||!pending||pending.token!==token)return false;
    const same=!!value&&value.request_id===pending.request_id&&value.attempt===pending.attempt;
    if(same&&value.stopped===true&&natural(value.stop_epoch)&&value.stop_epoch>=stopFloor){
      stop(value.stop_epoch);return false;
    }
    const kind=value?.kind===undefined?'delivery':value.kind;
    if(!same||kind!==pending.kind||value.stopped!==false||!natural(value.stop_epoch)||value.stop_epoch!==stopFloor){
      neutral('unconfirmed');return false;
    }
    const negative=kind==='literal_absence';
    const good=negative?value.report_sha256===pending.digest&&natural(value.paths)&&value.paths>0&&
       natural(value.queries)&&value.queries>0&&value.matched_lines===0&&value.no_retry===true&&
       value.mission_executed===false&&value.review_status==='DEV_REQUESTED_LITERALS_ABSENT':
       value.delivery_sha256===pending.digest&&natural(value.count);
    if(!good){neutral('unconfirmed');return false;}
    const shown=++generation;
    pending=null;
    if(negative){
      replace('literal-absence','Aucune occurrence dans les recherches couvertes',
              'Ce constat ne conclut ni sur le reste du dossier, ni à une mission terminée.',
              {kind,paths:value.paths,queries:value.queries});
    } else {
      replace('verified','Remise vérifiée','Demande '+value.request_id+', tentative '+value.attempt+'.',value);
    }
    timer=schedule(()=>{if(!disposed&&generation===shown)neutral();});
    return true;
  }
  function onHide(){ if(!disposed)neutral('hidden'); }
  function onOffline(){ if(!disposed)neutral('offline'); }
  function onVisibility(){ if(doc.visibilityState==='hidden')onHide(); }
  win.addEventListener('pagehide',onHide);
  win.addEventListener('offline',onOffline);
  doc.addEventListener('visibilitychange',onVisibility);
  neutral();
  return {begin,accept,stop,resume,invalidate:neutral,dispose(){
    if(disposed)return;
    stopped=true;neutral();disposed=true;
    win.removeEventListener('pagehide',onHide);
    win.removeEventListener('offline',onOffline);
    doc.removeEventListener('visibilitychange',onVisibility);
  }};
}
