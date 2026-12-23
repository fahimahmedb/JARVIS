'use strict';
const $=id=>document.getElementById(id);
let cid='',after='',version='',seq=0,busy=false,pending=false,unconfirmed=null;
const uuid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
// Recovery pointer only: never store text, project, response, cookie, or an instruction to send.
const ackKey='jarvis:pending-ack:v1';
function loadAck(){
 try{
  const x=JSON.parse(window.localStorage.getItem(ackKey));
  return x&&/^[a-f0-9]{32}$/.test(x.cid)&&/^[a-f0-9]{32}$/.test(x.tid)?{cid:x.cid,tid:x.tid}:null;
 }catch{return null}
}
function saveAck(x){try{window.localStorage.setItem(ackKey,JSON.stringify({cid:x.cid,tid:x.tid}));return true}catch{return false}}
function clearAck(x){try{if(x&&loadAck()?.tid===x.tid)window.localStorage.removeItem(ackKey)}catch{}}
unconfirmed=loadAck();
if(unconfirmed)cid=unconfirmed.cid;
function wipe(){
 closeWorkshop();
 seq++; cid=after=version=''; pending=false;unconfirmed=null;
 $('feed').replaceChildren(); $('threads').replaceChildren(); $('send').reset();
 $('authUntil').textContent=$('files').textContent=$('status').textContent=$('error').textContent='';
 $('gate').hidden=false; $('app').hidden=true;
}
async function api(url,data){
 const r=await fetch(url,{headers:{'X-Jarvis':'1','Content-Type':'application/json'},cache:'no-store',...(data?{method:'POST',body:JSON.stringify(data)}:{})});
 if(r.status===403) wipe();
 const v=await r.json(); if(!r.ok)throw Object.assign(Error(v.error),{code:v.code,http:r.status});return v;
}
function item(tag,text,parent=$('feed'),cls=''){
 const e=document.createElement(tag);e.className=cls;e.textContent=text;parent.append(e);return e;
}
function draw(v){
 const f=$('feed'),snap=JSON.stringify(v);
 if(snap===version)return;
 const bottom=f.scrollHeight-f.scrollTop-f.clientHeight<100||!version;
 version=snap; $('authUntil').textContent='Autorisation du profil jusqu’au '+new Date(v.expires*1000).toLocaleString('fr-FR')+'. Ouvrir le chat ne la prolonge pas.'; $('threads').replaceChildren(new Option('Nouvelle conversation',''));
 for(const t of v.threads)$('threads').add(new Option(t.title+' · '+t.cid.slice(0,8),t.cid));
 $('threads').value=cid; f.replaceChildren();
 if(!v.turns.length){item('h1','Bonjour, Fahim');item('p','Pose une question ou joins un texte. Tu pourras retrouver la réponse sur ton autre appareil.')}
 for(const t of v.turns){
  item('p',t.question,f,'user');
  item('small','Demande '+t.tid.slice(0,8)+' · Conversation '+cid.slice(0,8),f);
  if(t.docs.length)item('small',t.docs.map(d=>d.name).join(' · '));
  if (t.review && !t.receipt?.skill) {
    item('strong', 'État Git · ' + t.review.revision.slice(0, 7));
    item('p', 'Acquis — ' + t.review.observed);
    item('p', 'À vérifier — ' + t.review.open);
  }
  let label = t.receipt?.skill ? 'JARVIS · Sources vérifiées' : (t.review ? 'Avis du modèle à vérifier' : 'JARVIS');
  if (t.mission) {
    const sha7 = t.mission.commit ? t.mission.commit.slice(0, 7) : 'sans SHA';
    if (t.mission.verdict === 'SOURCE_EXCERPTS_MATCHED') label = 'Extraits retrouvés dans Git (' + sha7 + ')';
    else if (t.mission.verdict === 'VERIFIED') label = 'Ancien contrôle des citations (' + sha7 + '), pas une validation métier';
    else if (t.mission.verdict === 'REJECTED_BY_VERIFIER') label = 'JARVIS · Vérificateur indépendant : contradiction bloquée';
    else if (t.mission.verdict === 'ABSTAIN_INSUFFICIENT_EVIDENCE') label = 'JARVIS · Abstention honnête (' + sha7 + ')';
    else if (t.mission.verdict === 'REFUSED_MUTATION_REQUEST') label = 'JARVIS · Refus lecture seule';
  }
  item('div', label, f, t.mission?.verdict === 'REJECTED_BY_VERIFIER' ? 'badge blocked' : 'badge');
  if (t.mission) {
    item('small', 'P0: ' + (t.mission.p0_status || '—') + ' · Étapes outils: ' + t.mission.tool_steps + (t.mission.p0_receipt_sha256 ? ' · Reçu P0: ' + t.mission.p0_receipt_sha256.slice(0, 12) : ''), f, 'mission-meta');
  }
  item('p',t.answer||({queued:'En attente',running:'Réponse en cours… Tu peux fermer cet écran.',unknown:'Résultat indéterminé. Aucun renvoi automatique. Ouvre un nouveau fil.',stopped:'Traitement arrêté.'})[t.status]);
  if(t.receipt){
   const ev=t.receipt.decision_evidence;
   if(ev?.version===1){
    item('small',ev.scope,f,'mission-meta');
    const sources=t.receipt.verified_sources||[];
    for(const fact of ev.claims||[]){
     const refs=(fact.witnesses||[]).map(w=>{
      const source=sources[w.source_number-1];
      return source ? '['+w.source_number+'] '+source.path+':'+w.line : '['+w.source_number+']';
     });
     item('p',fact.text+' · '+refs.join(', '),f);
    }
    for(const u of ev.unknowns||[])item('small','Non établi : '+u,f);
    if(ev.recommendation_status==='MODEL_INFERENCE_NOT_VERIFIED')item('p','La recommandation est une interprétation du modèle, pas un fait vérifié.',f);
    else if(ev.recommendation_status==='WITHHELD')item('p','Aucune recommandation établie.',f);
    if(ev.searches?.some(s=>s.partial))item('small','Recherche partielle : une absence de résultat ne prouve pas une absence dans le projet.',f);
   }
   for(const c of t.receipt.citations)item('p','['+c.number+'] '+c.name+' · '+c.sha256.slice(0,12));
   const d=item('details','');item('summary','Reçu complet · '+t.receipt.seconds+' s',d);item('pre',JSON.stringify(t.receipt,null,2),d);
  }
 }
 const last=v.turns.at(-1);after=last?.tid||'';pending=!!last&&last.status!=='done';
 $('submit').disabled=busy||pending||!!unconfirmed; if(bottom)f.scrollTop=f.scrollHeight;
}
async function read(first=false){
 if(!unconfirmed){const x=loadAck();if(x){unconfirmed=x;cid=x.cid}}
 const n=++seq;
 try{
  let v=await api('/chat?cid='+cid);if(n!==seq)return;
  if(first&&!cid&&v.threads.length){cid=v.threads[0].cid;return read()}
  if(unconfirmed && v.turns.some(t=>t.tid===unconfirmed.tid)){
   $('status').textContent='Admission retrouvée pour la demande '+unconfirmed.tid.slice(0,8)+'. Aucun renvoi.';
   clearAck(unconfirmed);unconfirmed=null;
  }
  $('gate').hidden=true;$('app').hidden=false;draw(v);
 }catch(e){if(n===seq&&e.code==='THREAD_UNAVAILABLE'&&cid&&unconfirmed?.cid===cid){
   $('feed').replaceChildren();$('threads').replaceChildren(new Option('Nouvelle conversation',''));
   $('gate').hidden=true;$('app').hidden=false;
   $('status').textContent='Admission non confirmée pour '+unconfirmed.tid.slice(0,8)+'. Relecture seule, aucun renvoi. Nouveau est réservé à une demande indépendante.';
   $('submit').disabled=true;return;
  }
  if(n===seq&&e.code==='THREAD_UNAVAILABLE'&&cid){cid=after=version='';pending=false;$('feed').replaceChildren();$('threads').replaceChildren();$('status').textContent='Cette conversation n’est plus disponible.';return read()}
  if(n===seq&&unconfirmed&&e.http!==403){
   $('feed').replaceChildren();$('threads').replaceChildren(new Option('Nouvelle conversation',''));version='';$('submit').disabled=true;return;
  }
  if(n===seq){wipe();$('error').textContent='Connexion interrompue. Actualise pour retrouver le fil.'}}
}
$('pair').onsubmit=async e=>{
 e.preventDefault(); const code=$('code').value.trim();$('code').value='';
 try{await api('/pair',{code});await read(true)}catch{$('error').textContent='Code invalide, expiré ou accès suspendu.'}
};
$('tsLogin').onclick=async()=>{
 $('error').textContent='';
 try{await api('/pair',{tailscale:true});await read(true)}catch{$('error').textContent='Connexion automatique Tailscale indisponible ou accès suspendu.'}
};
$('threads').onchange=()=>{clearAck(unconfirmed);unconfirmed=null;cid=$('threads').value;version=after='';$('feed').replaceChildren();$('send').reset();$('files').textContent=$('status').textContent='';$('submit').disabled=true;read()};
$('new').onclick=()=>{$('threads').value='';$('threads').onchange()};
$('docs').onchange=()=>{$('files').textContent=Array.from($('docs').files,x=>x.name).join(', ')};
$('send').onsubmit=async e=>{
 e.preventDefault();if(busy||pending||unconfirmed)return;
 const existing=loadAck();if(existing){unconfirmed=existing;cid=existing.cid;await read();return;}
 busy=true;seq++;$('submit').disabled=$('threads').disabled=$('new').disabled=true;
 let attempted=false;
 const id=cid||uuid(),tid=uuid(),question=$('question').value,files=Array.from($('docs').files);
 $('status').textContent='';
 try{
  if(files.length>5||files.reduce((s,f)=>s+f.size,0)>12000)throw Error('Maximum 5 pièces et 12 Ko au total.');
  const docs=await Promise.all(files.map(async f=>({name:f.name,text:await f.text()})));
  if(!saveAck({cid:id,tid})){
   throw Error('Impossible de conserver le repère de reprise sur cet appareil. Rien n’a été envoyé.');
  }
  attempted=true;
  await api('/send',{cid:id,tid,question,docs,after});
  clearAck({cid:id,tid});
  $('status').textContent='Demande '+tid.slice(0,8)+' enregistrée · conversation '+id.slice(0,8)+'. Tu peux fermer cet écran.';
  cid=id;$('send').reset();$('files').textContent='';version='';
 }catch(err){
  if(attempted && ![403,409].includes(err.http)){
   cid=id;unconfirmed={cid:id,tid};version='';
   $('status').textContent='Réception non confirmée pour '+tid.slice(0,8)+'. Relecture seule, aucun renvoi. Utilise Nouveau uniquement pour une autre demande.';
  }else{if(attempted)clearAck({cid:id,tid});if(!$('app').hidden)$('status').textContent=err.message+' Vérifie le fil avant tout nouvel envoi.'}
 }
 finally{busy=false;$('threads').disabled=$('new').disabled=false;if(!$('app').hidden)await read();$('submit').disabled=pending||!!unconfirmed}
};
for(const name of ['stop','leave'])$(name).onclick=async()=>{
 if(name==='stop'&&!confirm('Révoquer les deux appareils et bloquer toutes les réponses en cours ? La réactivation nécessitera le terminal.'))return;
 try{await api(name==='stop'?'/stop':'/logout',{});wipe()}catch{wipe();$('error').textContent='Action non confirmée. Vérifie la connexion.'}
};
document.addEventListener('visibilitychange',()=>{if(document.hidden){closeWorkshop();$('feed').replaceChildren();$('threads').replaceChildren();version='';seq++}else if(!busy)read()});
window.addEventListener('pageshow',e=>{if(e.persisted){wipe();read(true)}});
setInterval(()=>{if(!busy&&!document.hidden&&!$('app').hidden)read()},2500);read(true);

$('mission').onchange = () => {
  const role = $('mission').value;
  if (!role) return;
  const question = $('question');
  const prompt = question.value.replace(/^\/jalon M0[1-6]\s*/, '');
  question.value = ['/jalon', role, prompt].filter(Boolean).join(' ');
  $('mission').value = '';
  question.focus();
};
$('missionPrefill').onclick = () => {
  const question = $('question');
  if (!question.value.trim().startsWith('/mission ')) {
    question.value = '/mission jarvis ' + question.value.replace(/^\/jalon M0[1-6]\s*/, '');
  }
  question.focus();
};

const targets = {bilan:'Bilan', suite:'Prochaine action', preuves:'Critères et preuves'};
const labels = {
  queued:'En attente', building:'Proposition de Qwen', testing:'Évaluation',
  staging:'Préproduction', ready:'Prête à activer', live:'En service',
  revoked:'Révoquée', rolled_back:'Version précédente restaurée',
  interrupted:'Interrompue', cancelled:'Annulée', rejected:'Refusée'
};
let refreshLab, labGeneration = 0, lastDisplay = '', changing = false;
function closeWorkshop() {
  clearInterval(refreshLab);
  labGeneration++;
  $('lab').close();
  $('trials').replaceChildren();
  $('labError').textContent = '';
  $('automatic').checked = false;
  lastDisplay = '';
}
function makeButton(parent, title, action) {
  const button = item('button', title, parent);
  button.onclick = action;
}
function renderTrials(trials) {
  const signature = JSON.stringify(trials);
  if (signature === lastDisplay) return;
  lastDisplay = signature;
  const list = $('trials');
  list.replaceChildren();
  if (!trials.length) item('p', 'Aucun essai lancé pour le moment.', list);
  for (const trial of trials) {
    const row = item('section','',list,'trial');
    item('strong',targets[trial.target],row);
    item('span',labels[trial.status],row,'phase ' + trial.status);
    item('div',new Date(trial.created*1000).toLocaleString('fr-FR') + ' · ' + trial.id.slice(0,8),row,'stamp');
    if (trial.reason) item('p',trial.reason,row);
    const r = trial.report;
    if (r) {
      item('p',r.valid+' cas conformes · '+r.refused+' refus attendus · '+r.seconds+' s',row);
      if (r.comparison) {
        const c = r.comparison;
        item('p','M05 · Champs recopiés à l’identique : '+c.reference_fields+' → '+c.candidate_fields+' sur '+c.expected_fields+'. Appels par bilan : '+c.reference_calls+' → '+c.candidate_calls+'.',row);
      }
      const details = item('details','',row);
      item('summary','Aperçu M05 et preuve de version',details);
      item('pre',r.example,details);
      item('p','Version Git locale '+r.commit+' · Évaluateur '+r.judge.slice(0,12),details);
    }
    const act = action => () => updateWorkshop({action,id:trial.id});
    if (trial.status==='ready') makeButton(row,'Activer',act('publish'));
    if (trial.status==='live') {
      makeButton(row,'Essayer sur M05',()=>{
        closeWorkshop();
        $('new').click();
        $('question').value='/jalon M05'+(trial.target==='bilan'?'':' '+trial.target);
        $('question').focus();
      });
      makeButton(row,'Retour arrière',act('undo'));
    }
    if (['queued','building','testing','staging','ready'].includes(trial.status))
      makeButton(row,'Annuler',act('cancel'));
  }
}
async function updateWorkshop(change) {
  if (!$('lab').open || changing) return;
  const serial = ++labGeneration;
  if (change) {
    changing=true;
    $('startLab').disabled=true;
    $('labError').textContent='';
  }
  try {
    const data=await api('/workshop',change);
    if (serial===labGeneration) renderTrials(data.trials);
  } catch(e) {
    if (serial===labGeneration) $('labError').textContent=e.message;
  } finally {
    if (change) {
      changing=false;
      $('startLab').disabled=false;
    }
  }
}
$('startLab').onclick=()=>{
  updateWorkshop({action:'start',target:$('target').value,id:uuid(),auto:$('automatic').checked});
  $('automatic').checked=false;
};
$('openLab').onclick=()=>{
  $('lab').showModal();
  updateWorkshop();
  refreshLab=setInterval(()=>{if(!document.hidden) updateWorkshop()},3000);
};
$('closeLab').onclick=closeWorkshop;
$('lab').oncancel=closeWorkshop;
