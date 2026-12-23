'use strict';
const $=id=>document.getElementById(id);
let cid='',after='',version='',seq=0,busy=false,pending=false;
const uuid=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('');
function wipe(){
 seq++; cid=after=version=''; pending=false;
 $('feed').replaceChildren(); $('threads').replaceChildren(); $('send').reset();
 $('files').textContent=$('status').textContent=$('error').textContent='';
 $('gate').hidden=false; $('app').hidden=true;
}
async function api(url,data){
 const r=await fetch(url,{headers:{'X-Jarvis':'1','Content-Type':'application/json'},cache:'no-store',...(data?{method:'POST',body:JSON.stringify(data)}:{})});
 if(r.status===403) wipe();
 const v=await r.json(); if(!r.ok) throw Error(v.error); return v;
}
function item(tag,text,parent=$('feed'),cls=''){
 const e=document.createElement(tag);e.className=cls;e.textContent=text;parent.append(e);return e;
}
function draw(v){
 const f=$('feed'),snap=JSON.stringify(v);
 if(snap===version)return;
 const bottom=f.scrollHeight-f.scrollTop-f.clientHeight<100||!version;
 version=snap; $('threads').replaceChildren(new Option('Nouvelle conversation',''));
 for(const t of v.threads)$('threads').add(new Option(t.title,t.cid));
 $('threads').value=cid; f.replaceChildren();
 if(!v.turns.length){item('h1','Bonjour, Fahim');item('p','Pose une question ou joins un texte. Tu pourras retrouver la réponse sur ton autre appareil.')}
 for(const t of v.turns){
  item('p',t.question,f,'user');
  if(t.docs.length)item('small',t.docs.map(d=>d.name).join(' · '));
  if (t.review) {
    item('strong', 'État Git · ' + t.review.revision.slice(0, 7));
    item('p', 'Acquis — ' + t.review.observed);
    item('p', 'À vérifier — ' + t.review.open);
  }
  item('div', t.review ? 'Avis du modèle à vérifier' : 'JARVIS');
  item('p',t.answer||({queued:'En attente',running:'Réponse en cours… Tu peux fermer cet écran.',unknown:'Résultat indéterminé. Aucun renvoi automatique. Ouvre un nouveau fil.',stopped:'Traitement arrêté.'})[t.status]);
  if(t.receipt){
   for(const c of t.receipt.citations)item('p','['+c.number+'] '+c.name+' · '+c.sha256.slice(0,12));
   const d=item('details','');item('summary','Reçu complet · '+t.receipt.seconds+' s',d);item('pre',JSON.stringify(t.receipt,null,2),d);
  }
 }
 const last=v.turns.at(-1);after=last?.tid||'';pending=!!last&&last.status!=='done';
 $('submit').disabled=busy||pending; if(bottom)f.scrollTop=f.scrollHeight;
}
async function read(first=false){
 const n=++seq;
 try{
  let v=await api('/chat?cid='+cid);if(n!==seq)return;
  if(first&&!cid&&v.threads.length){cid=v.threads[0].cid;return read()}
  $('gate').hidden=true;$('app').hidden=false;draw(v);
 }catch(e){if(n===seq){wipe();$('error').textContent='Connexion interrompue. Actualise pour retrouver le fil.'}}
}
$('pair').onsubmit=async e=>{
 e.preventDefault(); const code=$('code').value.trim();$('code').value='';
 try{await api('/pair',{code});await read(true)}catch{$('error').textContent='Code invalide, expiré ou accès suspendu.'}
};
$('threads').onchange=()=>{cid=$('threads').value;version=after='';$('feed').replaceChildren();$('send').reset();$('files').textContent=$('status').textContent='';$('submit').disabled=true;read()};
$('new').onclick=()=>{$('threads').value='';$('threads').onchange()};
$('docs').onchange=()=>{$('files').textContent=Array.from($('docs').files,x=>x.name).join(', ')};
$('send').onsubmit=async e=>{
 e.preventDefault();if(busy||pending)return;
 busy=true;seq++;$('submit').disabled=$('threads').disabled=$('new').disabled=true;
 const id=cid||uuid(),question=$('question').value,files=Array.from($('docs').files);
 $('status').textContent='';
 try{
  if(files.length>5||files.reduce((s,f)=>s+f.size,0)>12000)throw Error('Maximum 5 pièces et 12 Ko au total.');
  const docs=await Promise.all(files.map(async f=>({name:f.name,text:await f.text()})));
  await api('/send',{cid:id,tid:uuid(),question,docs,after});
  cid=id;$('send').reset();$('files').textContent='';version='';
 }catch(err){$('status').textContent=err.message+' Vérifie le fil avant tout nouvel envoi.'}
 finally{busy=false;$('threads').disabled=$('new').disabled=false;if(!$('app').hidden)await read();$('submit').disabled=pending}
};
for(const name of ['stop','leave'])$(name).onclick=async()=>{
 if(name==='stop'&&!confirm('Révoquer les deux appareils et bloquer toutes les réponses en cours ? La réactivation nécessitera le terminal.'))return;
 try{await api(name==='stop'?'/stop':'/logout',{});wipe()}catch{wipe();$('error').textContent='Action non confirmée. Vérifie la connexion.'}
};
document.addEventListener('visibilitychange',()=>{if(document.hidden){$('feed').replaceChildren();$('threads').replaceChildren();version='';seq++}else if(!busy)read()});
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
