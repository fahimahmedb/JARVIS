function witness(){
 const tests=[];function check(n,c){if(!c)throw Error(n);tests.push(n);}
 const seeds=[101,202,303], missions=Array.from({length:72},(_,i)=>({id:i,family:Math.floor(i/12),pos:i%12}));
 const table=disjoint=>missions.flatMap(m=>seeds.map((seed,s)=>({id:m.id,seed,pass:!(m.family===0?(disjoint?m.pos===2*s||m.pos===2*s+1:m.pos<2):(disjoint?m.pos===s:m.pos===0))})));
 function summarize(rows){
  const lookup=new Map(), expected=new Set(missions.flatMap(m=>seeds.map(s=>m.id+":"+s)));
  for(const row of rows){const key=row.id+":"+row.seed;if(!expected.has(key)||lookup.has(key)||typeof row.pass!=="boolean")return {status:"UNKNOWN"};lookup.set(key,row.pass);}
  if(lookup.size!==expected.size)return {status:"UNKNOWN"};
  const perFamilySeed=Array.from({length:6},(_,f)=>seeds.map(s=>missions.filter(m=>m.family===f&&lookup.get(m.id+":"+s)).length));
  const perSeed=seeds.map((_,j)=>perFamilySeed.reduce((a,x)=>a+x[j],0));
  const familyRobust=Array.from({length:6},(_,f)=>missions.filter(m=>m.family===f&&seeds.every(s=>lookup.get(m.id+":"+s))).length);
  return {status:"COMPLETE_FIXTURE",perFamilySeed,perSeed,totalRunsPass:perSeed.reduce((a,x)=>a+x,0),familyRobust,robust:familyRobust.reduce((a,x)=>a+x,0)};
 }
 const A=table(false),B=table(true),a=summarize(A),b=summarize(B);
 const eq=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
 check("216 assigned rows each",A.length===216&&B.length===216);
 check("identical all 18 family/seed margins",eq(a.perFamilySeed,b.perFamilySeed)&&a.perFamilySeed[0].every(x=>x===10)&&a.perFamilySeed.slice(1).every(xs=>xs.every(x=>x===11)));
 check("same 65/72 each seed",a.perSeed.every(x=>x===65)&&eq(a.perSeed,b.perSeed));
 check("same pooled 195/216",a.totalRunsPass===195&&b.totalRunsPass===195);
 check("overlapping failures robust 65",a.robust===65&&eq(a.familyRobust,[10,11,11,11,11,11]));
 check("disjoint failures robust 51",b.robust===51&&eq(b.familyRobust,[6,9,9,9,9,9]));
 const lo=Math.max(0,72-3*7),hi=72-7;
 check("both sharp global bounds attained",b.robust===lo&&a.robust===hi);
 check("all sharp family bounds attained",a.familyRobust.every((x,f)=>x===12-Math.max(...a.perFamilySeed[f].map(z=>12-z)))&&b.familyRobust.every((x,f)=>x===Math.max(0,12-b.perFamilySeed[f].reduce((z,y)=>z+12-y,0))));
 check("numeric draft robust count predicate differs",a.robust>=65&&Math.min(...a.familyRobust)>=10&&!(b.robust>=65&&Math.min(...b.familyRobust)>=10));
 check("order permutation invariance",eq(a,summarize([...A].reverse()))&&eq(b,summarize([...B].sort((x,y)=>y.seed-x.seed||x.id-y.id))));
 check("one missing row unknown",summarize(A.slice(1)).status==="UNKNOWN");
 check("same length duplicate replaces missing row unknown",summarize([A[1],...A.slice(1)]).status==="UNKNOWN");
 check("extra duplicate unknown",summarize([...A,A[0]]).status==="UNKNOWN");
 check("unexpected seed unknown",summarize([{...A[0],seed:404},...A.slice(1)]).status==="UNKNOWN");
 let min=3,max=-1,small=0;
 for(let f0=0;f0<3;f0++)for(let f1=0;f1<3;f1++)for(let f2=0;f2<3;f2++){
  const unionCount=3-new Set([f0,f1,f2]).size;
  let intersection=0;for(let m=0;m<3;m++)if(m!==f0&&m!==f1&&m!==f2)intersection++;
  if(unionCount!==intersection)throw Error("small oracle mismatch");
  min=Math.min(min,intersection);max=Math.max(max,intersection);small++;
 }
 check("27/27 small oracle comparisons and extrema",small===27&&min===0&&max===2);
 return {passed:tests.length,tests,a,b,globalBounds:[lo,hi],small:{count:small,min,max}};
}
