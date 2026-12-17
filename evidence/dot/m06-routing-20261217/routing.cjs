// JARVIS M06: documentation and model only; never sends or starts work.
const base='f4c015a33d55eaba33e0dae5d721d2738740f29a';
const head='282082a2888d10457f11be44f089ce669499c860';
function check(read){
const ok=(v,k)=>{if(!v)throw Error(k)};
const ids='M01 M02 M03 M04 M05 M06'.split(' ');
const extra=['Ingénieur transverse','','','R08','R07','R09'];
const old=read('AGENTS.md',true).match(/Rotation Dott : 10 rôles exactement\.\*\* ([^.]+)\./)[1].split(', ');
const reg=read('roles/README.md'), ag=read('AGENTS.md');
const hist=new Map([...reg.matchAll(/\[([^\]]+)\]\(((?:r0\d|ingenieur)[-\w]+\.md)\)/g)].map(m=>[m[1],m[2]]));
const table=s=>s.split('\n').filter(l=>l.startsWith('|')).slice(2).map(l=>l.split('|').slice(1,-1).map(c=>c.trim()));
function validate(r,a){
  const rr=table(r),aa=table(a),order=ids.concat(ids[0]).join('→');
  ok(rr.length===6&&aa.length===6&&a.split(order).length===2&&!a.includes('Rotation Dott : 10'),'rotation');
  const map=new Map();
  rr.forEach(([id,label,hit],i)=>{
    const x=extra[i],p=label.match(/^\[[^\]]+\]\((m0\d-[\w-]+\.md)\)$/)?.[1];
    ok(id===ids[i]&&p?.startsWith(id.toLowerCase()+'-')&&read('roles/'+p).startsWith('# '+id+' — '),'profile');
    ok(hit===id+(x?' + '+x:' seul')&&aa[i][0]===id&&aa[i][1].split(/[ +,]/)[0]===id,'mandate');
    ok((aa[i][1].match(/Ingénieur transverse|R0\d/g)||[]).join(',')===x,'crosswalk');
    map.set(id,id);
    if(!x)return;
    const h=read('roles/'+hist.get(x)).split('\n')[2];
    ok(h.includes('Référence historique, pas de rôle actif distinct')&&h.includes('['+id+']('+p+')'),'archive');
    const key=x==='Ingénieur transverse'?'Transverse':x;
    ok(read('ETAT.md').split('\n')[1].includes(key+'→'+id),'etat');
    const exact=old.filter(v=>v===x||v.endsWith('('+x+')'));
    ok(exact.length===1&&!map.has(x),'legacy');
    map.set(x,id);map.set(exact[0],id);
  });
  ok(old.length===10&&new Set(old).size===10&&old.every(k=>map.has(k)),'coverage');
  return map;
}
const m=validate(reg,ag);
ok((read('roles/README.md',true).match(/^\| M0\d \|/gm)||[]).length===6,'old naive count');
const bad=[[read('roles/README.md',true),read('AGENTS.md',true)],[reg.replace('| M05 |','| M04 |'),ag],
 [reg.replace('M04 + R08','M04 + R07'),ag],[reg,ag.replace('M06→M01','M06→R09')],
 [reg,ag.replace("de l'ancien R07","de l'ancien R08")],[reg+'\n| R09 | x | R09 |',ag]];
for (const pair of bad){let rejected=false;try{validate(...pair)}catch(e){if(!/^(rotation|profile|mandate|crosswalk)$/.test(e.message))throw e;rejected=true}ok(rejected,'negative');}
// Synthetic inputs. "plan" returns a list of hypothetical targets, never dispatches.
const job=(id,change={})=>({id,lot:id,admitted:true,state:'idle',...change});
function plan(events,prior=[],pause=null,global='open'){
  if(global!=='open')return [];
  if(pause&&!(Number.isFinite(pause.s)&&pause.s>=60&&pause.complete===true&&pause.empty===true&&pause.revalidated===true))return [];
  const busy=new Set(prior.filter(t=>t.active).map(t=>m.get(t.id)));
  const lots=new Set(prior.filter(t=>t.excluded!==true||t.active).map(t=>t.lot));
  const owners=new Map();
  for(const t of events){
    const who=m.get(t.id);
    if(!t.lot)continue;
    if(!who){lots.add(t.lot);continue;}
    if(owners.has(t.lot)&&owners.get(t.lot)!==who)lots.add(t.lot);
    owners.set(t.lot,who);
    if(['working','owner-reserved'].includes(t.state))busy.add(who);
    const retry=t.state==='failure'&&t.reconciled===true&&t.singleWriter===true&&t.replacementUnused===true;
    if(t.admitted!==true||!(t.state==='idle'||retry))lots.add(t.lot);
  }
  const out=[];
  for(const t of events){
    if(!ids.includes(t.id)||!t.lot||t.admitted!==true||busy.has(t.id)||lots.has(t.lot))continue;
    busy.add(t.id);lots.add(t.lot);out.push(t.id);
  }
  return out;
}
let cases=0;
const test=(expected,...args)=>{ok(plan(...args).join(' ')===expected,'model '+(cases+1));cases++};
const all=ids.map(x=>job(x)),one=[job('M03')];
test(ids.join(' '),all);test(ids.join(' '),all.concat(all));
test(ids.join(' '),old.map(x=>job(x)));
test('',[...m.keys()].filter(x=>!ids.includes(x)).concat('M05-R07','R8','M07','M03 ','unknown').map(x=>job(x)));
test('',[job('M03'),job('M04',{lot:'M03'})]);
test('M03',[job('M03'),job('M03',{lot:'other'})]);
for(const id of old.slice(6))test('',[job(m.get(id))],[{id,active:true,lot:'old'}]);
test('M03',[job('M04'),...one],[{id:'R08',lot:'M04',excluded:'unknown'}]);
test('M04',[job('M04')],[{id:'R08',lot:'M04',excluded:true}]);
for(const state of ['STOP','owner-reserved','working','effect-unknown','delivery-unknown','receipt-unknown','quota','denied','safety','failure',null])
  test('M03',[job('M02',{state}),...one]);
test('',[job('M02',{admitted:false}),job('M03',{admitted:'unknown'})]);
const fail=job('M03',{state:'failure',reconciled:true,singleWriter:true,replacementUnused:true});
test('M03',[fail,fail]);
for(const k of ['reconciled','singleWriter','replacementUnused'])test('',[{...fail,[k]:false}]);
const resume={s:60,complete:true,empty:true,revalidated:true};
test('M03',one,[],resume);
for(const p of [{s:59},{s:NaN},{complete:false},{empty:false},{revalidated:false}])test('',one,[],{...resume,...p});
for(const g of ['STOP','shared-quota','unknown'])test('',all,[],null,g);
for(const state of ['STOP','receipt-unknown','delivery-unknown','effect-unknown','safety','denied']){
  const pair=[job('R07',{lot:'L',state}),job('M05',{lot:'L'})];
  test('M03',[...pair,...one]);test('M03',[...pair.reverse(),...one]);
}
test('',[job('M02',{state:'receipt-unknown'}),job('M02')]);
test('',[job('M02'),job('M02',{state:'STOP'})]);
test('',[job('M05',{lot:'L'})],[{id:'R08',lot:'L',excluded:true,active:true}]);
test('M04',[job('M04',{lot:'new'})],[{id:'R08',lot:'old',excluded:'unknown'}]);
test('',[job('M03'),job('M03',{state:'working',lot:'old'})]);
test('M03',[job('unknown',{lot:'L',state:'receipt-unknown'}),job('M06',{lot:'L'}),...one]);
const result={head,base,roles:ids,legacy:old.slice(6).map(k=>[k,m.get(k)]),negative:bad.length,synthetic:cases,live:'NOT_TESTED'};
return result;
}
if(typeof require==='function'&&require.main===module){
  const read=(p,b=false)=>require('node:child_process').execFileSync('git',
    ['--no-replace-objects','-c','protocol.allow=never','cat-file','blob',(b?base:head)+':'+p],
    {encoding:'utf8',maxBuffer:2000000});
  console.log(JSON.stringify(check(read)));
}
