function witness(){
 const codes=["P","F","U"], labels=["R","P","A","S"];
 const dense=a=>Array.isArray(a)&&Array.from({length:a.length},(_,i)=>Object.hasOwn(a,i)).every(Boolean);
 const validId=x=>typeof x==="string"&&x.length>0;
 const validState=x=>dense(x)&&x.length===3&&x.every(v=>codes.includes(v));
 function possible(s){
  const ans=[];
  for(let i=0;i<3;i++)if(s.slice(0,i).every(v=>v!=="F")&&s[i]!=="P")ans.push(i);
  if(s.every(v=>v!=="F"))ans.push(3);
  return ans;
 }
 function diag(roster,rows){
  if(!dense(roster)||roster.length<1||roster.length>2||!roster.every(validId)||new Set(roster).size!==roster.length||!dense(rows)||rows.length!==roster.length)return null;
  if(rows.some(r=>!r||!Object.hasOwn(r,"id")||!Object.hasOwn(r,"state")||!validId(r.id)||!validState(r.state)||!roster.includes(r.id))||new Set(rows.map(r=>r.id)).size!==roster.length)return null;
  const byId=new Map(rows.map(r=>[r.id,r.state])), states=roster.map(id=>byId.get(id));
  const stage=Array.from({length:3},(_,i)=>{
   const p=states.filter(s=>s[i]==="P").length,f=states.filter(s=>s[i]==="F").length,u=states.length-p-f;
   return {p,f,u,lower:p,upper:p+u,n:states.length};
  });
  const choices=states.map(possible);
  let vs=new Set(["0,0,0,0"]);
  for(const opts of choices){
   const next=new Set();
   for(const v of vs)for(const j of opts){const z=v.split(",").map(Number);z[j]++;next.add(z.join(","));}
   vs=next;
  }
  const vectors=[...vs].sort();
  const bounds=labels.map((_,i)=>{const a=vectors.map(v=>Number(v.split(",")[i]));return [Math.min(...a),Math.max(...a)];});
  return {stage,choices,vectors,bounds};
 }
 // Independent oracle: enumerate all binary bit strings, then filter against known observations.
 function oracle(states){
  const n=states.length,vs=new Set(),row=states.map(()=>new Set()),stage=Array.from({length:3},()=>[]);
  for(let mask=0;mask<2**(3*n);mask++){
   const full=states.map((s,i)=>s.map((_,j)=>((mask>>(3*i+j))&1)?"P":"F"));
   if(!states.every((s,i)=>s.every((v,j)=>v==="U"||v===full[i][j])))continue;
   const cnt=[0,0,0,0];
   full.forEach((s,i)=>{const f=s.indexOf("F"),k=f<0?3:f;cnt[k]++;row[i].add(k);});
   vs.add(cnt.join(","));
   for(let j=0;j<3;j++)stage[j].push(full.filter(s=>s[j]==="P").length);
  }
  const vectors=[...vs].sort();
  return {vectors,choices:row.map(s=>[...s].sort((a,b)=>a-b)),bounds:labels.map((_,i)=>{const a=vectors.map(v=>Number(v.split(",")[i]));return [Math.min(...a),Math.max(...a)];}),stage:stage.map(s=>[Math.min(...s),Math.max(...s)])};
 }
 let assertions=0,patterns=0,cohorts=0;
 function ck(ok,why){assertions++;if(!ok)throw new Error(why);}
 const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 function compare(states){
  const roster=states.map((_,i)=>String(i)),rows=states.map((state,i)=>({id:roster[i],state})),x=diag(roster,rows),y=oracle(states);
  ck(eq(x.vectors,y.vectors),"joint vectors");ck(eq(x.choices,y.choices),"row choices");ck(eq(x.bounds,y.bounds),"category bounds");
  ck(eq(x.stage.map(s=>[s.lower,s.upper]),y.stage),"stage bounds");
  ck(x.stage.every((s,j)=>s.p+s.f+s.u===s.n&&s.p===states.filter(t=>t[j]==="P").length&&s.f===states.filter(t=>t[j]==="F").length),"stage counts");
  ck(eq(diag(roster,[...rows].reverse()),x),"row permutation");
 }
 const all=[];for(const a of codes)for(const b of codes)for(const c of codes)all.push([a,b,c]);
 for(const x of all){compare([x]);patterns++;}
 for(const x of all)for(const y of all){compare([x,y]);cohorts++;}
 const one=s=>diag(["a"],[{id:"a",state:s}]);
 ck(eq(one(["F","U","U"]).choices,[[0]]),"known early failure");
 ck(eq(one(["U","F","U"]).choices,[[0,1]]),"unknown prefix");
 const joint=one(["P","P","U"]);
 ck(eq(joint.bounds,[[0,0],[0,0],[0,1],[0,1]])&&joint.vectors.length===2&&!joint.vectors.includes("0,0,1,1"),"incompatible joint extrema");
 const r={id:"a",state:["P","F","U"]},s={id:"b",state:["P","P","P"]};
 const bad=[
 [[],[]],[["a","b"],[r]],[["a","b"],[r,r]],[["a"],[s]],[["a"],[{id:"a",state:["P","X","U"]}]],
 [Array(1),[r]],[["a"],Array(1)],[["a"],[{id:"a",state:["P",,"U"]}]],
 [["a","b","c"],[r,s,{id:"c",state:["P","P","P"]}]], [["a","a"],[r,r]]
 ];
 for(const [ids,rows] of bad)ck(diag(ids,rows)===null,"invalid accepted");
 return {status:"PASS_SCOPE_DEV",patterns,cohorts,assertions,invalidCases:bad.length,examples:{knownEarlyFailure:one(["F","U","U"]),unknownPrefix:one(["U","F","U"]),joint},scope:"synthetic relaxed completion model; descriptive only; no real roster custody, model, causal or statistical inference"};
}
