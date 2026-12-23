'use strict';
// Drives the shipped app.js handlers without a browser. Does NOT qualify Safari.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync(require('node:path').join(__dirname,'../deploy/conversation/app.js'),'utf8');
class Element{
 constructor(){this.textContent='';this.value='';this.kids=[];this.files=[];this.hidden=false;this.open=false}
 append(e){this.kids.push(e)}
 add(e){this.append(e)}
 replaceChildren(...e){this.kids=e}
 reset(){}
 close(){this.open=false}
}
function memoryStorage(){
 const contents=new Map();
 return {contents,getItem:k=>contents.get(k)||null,setItem:(k,v)=>contents.set(k,v),removeItem:k=>contents.delete(k)};
}
function runtime(handler,storage=memoryStorage()){
 const els=new Map(), get=id=>{if(!els.has(id))els.set(id,new Element());return els.get(id)};
 const calls=[];let uid=1;
 const ctx={document:{getElementById:get,createElement:()=>new Element(),addEventListener(){}},
  window:{addEventListener(){},localStorage:storage}, Option:class{constructor(text,value){this.text=text;this.value=value}},
  crypto:{getRandomValues:b=>b.fill(uid++)},
  fetch:async(url,params)=>{calls.push([url,params]);return handler(url,params)},
  setInterval(){},clearInterval(){},confirm(){throw Error('not expected')}};
 vm.createContext(ctx);vm.runInContext(source,ctx);return {get,calls,ctx};
}
const ok=v=>({ok:true,status:200,async json(){return v}});
const idle=()=>new Promise(resolve=>setImmediate(resolve));
const empty={threads:[],turns:[],expires:2000000000};
test('Open and read only; distinguish excerpts, inference, and receipt',async()=>{
 const cid='a'.repeat(32),tid='b'.repeat(32);
 const evidence={version:1,scope:'Portée bornée',claims:[{text:'Texte exact',witnesses:[{source_number:1,line:3}]}],
     recommendation_status:'MODEL_INFERENCE_NOT_VERIFIED',unknowns:['état actuel'],searches:[{partial:true}]};
 const turn={tid,question:'Question unique',docs:[],status:'done',answer:'Réponse [1]',mission:{commit:'c'.repeat(40),verdict:'SOURCE_EXCERPTS_MATCHED',tool_steps:2},
  receipt:{conversation:cid,request:tid,seconds:2,citations:[{number:1,name:'note.md',sha256:'f'.repeat(64)}],
    verified_sources:[{path:'note.md'}],decision_evidence:evidence}};
 const heads=[{title:'Question unique',cid}];
 const env=runtime(url=>ok({...empty,threads:heads,turns:url.endsWith(cid)?[turn]:[]}));
 await idle();assert.ok(env.calls.every(([,p])=>!p.method));
 const all=[];function walk(e){all.push(e.textContent);e.kids.forEach(walk)}walk(env.get('feed'));
 for(const text of ['Extraits retrouvés','note.md:3','interprétation du modèle','Recherche partielle','Reçu complet',cid,tid])assert.ok(all.some(t=>t?.includes(text)),text);
 assert.equal(JSON.parse(all.find(t=>t?.startsWith('{'))).request,tid);
});
test('lost send acknowledgement: GET only until the original request is found',async()=>{
 let payload=null,published=false;
 const env=runtime((url,p)=>{
  if(url==='/send'){payload=JSON.parse(p.body);throw Error('transport interrupted')}
  if(url.endsWith(payload?.cid||'not-an-id')&&!published)return {ok:false,status:404,async json(){return {code:'THREAD_UNAVAILABLE',error:'Conversation indisponible'}}};
  return ok(!published?empty:{...empty,threads:[{cid:payload.cid,title:'Une décision'}],turns:[{tid:payload.tid,question:'Une décision',docs:[],status:'queued'}]});
 });
 await idle();env.get('question').value='Une décision';
 const send=()=>env.get('send').onsubmit({preventDefault(){}});
 await send();assert.equal(env.get('submit').disabled,true);await send();
 assert.equal(env.calls.filter(([url])=>url==='/send').length,1);
 published=true;await vm.runInContext('read()',env.ctx);
 assert.match(env.get('status').textContent,/Admission retrouvée/);
 assert.equal(env.calls.filter(([url])=>url==='/send').length,1);
});

test('closing the Mac after POST: restore correlation only, then GET; no replay',async()=>{
 const storage=memoryStorage();let received=null;let withheld=true;
 const dispatch=(url,p)=>{
  if(url==='/send'){received=JSON.parse(p.body);throw Error('ack lost')}
  if(url.endsWith(received?.cid||'not-an-id')&&withheld)return {ok:false,status:404,async json(){return {code:'THREAD_UNAVAILABLE',error:'Conversation indisponible'}}};
  return ok(!received||withheld?empty:{...empty,threads:[{cid:received.cid,title:'Texte privé'}],turns:[{tid:received.tid,question:'Texte privé',docs:[],status:'queued'}]});
 };
 const a=runtime(dispatch,storage);await idle();a.get('question').value='Texte privé';
 await a.get('send').onsubmit({preventDefault(){}});
 const saved=JSON.parse(storage.contents.values().next().value);
 assert.deepEqual(saved,{cid:received.cid,tid:received.tid});
 const reopened=runtime(dispatch,storage);await idle();
 assert.match(reopened.get('status').textContent,/Admission non confirmée/);
 await reopened.get('send').onsubmit({preventDefault(){}});
 assert.ok(reopened.calls.every(([u])=>u!=='/send'));
 withheld=false;await vm.runInContext('read()',reopened.ctx);
 assert.equal(storage.contents.size,0);assert.match(reopened.get('status').textContent,/Admission retrouvée/);
 assert.equal(a.calls.filter(([u])=>u==='/send').length,1);
});
test('unavailable recovery storage does not submit',async()=>{
 const storage=memoryStorage();storage.setItem=()=>{throw Error('storage unavailable')};
 const env=runtime(()=>ok(empty),storage);await idle();
 await env.get('send').onsubmit({preventDefault(){}});
 assert.equal(env.calls.filter(([u])=>u==='/send').length,0);
 assert.match(env.get('status').textContent,/Rien n’a été envoyé/);
});

test('server-side error is not proof of no effect; keep checkpoint during failed reads',async()=>{
 const storage=memoryStorage();let seen=false;
 const bad=()=>({ok:false,status:500,async json(){return {error:'Erreur serveur'}}});
 const a=runtime((u)=>{if(u==='/send'){seen=true;return bad()}return seen?bad():ok(empty)},storage);
 await idle();await a.get('send').onsubmit({preventDefault(){}});
 assert.equal(storage.contents.size,1);assert.equal(a.get('submit').disabled,true);
 const b=runtime(()=>bad(),storage);await idle();assert.equal(storage.contents.size,1);
 await b.get('send').onsubmit({preventDefault(){}});
 assert.equal(b.calls.filter(([u])=>u==='/send').length,0);
});
