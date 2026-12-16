function summarize(run){
 const id=x=>typeof x==="string"&&x.length>0;
 if(!run||!id(run.run)||!id(run.mission)||!Array.isArray(run.events)||run.events.length>4096)return null;
 let sum=0,seen=new Set();
 for(const e of run.events){
   if(!e||!id(e.id)||!id(e.artifact)||!Number.isSafeInteger(e.cost)||e.cost<0||seen.has(e.id))return null;
   seen.add(e.id);sum+=e.cost;if(!Number.isSafeInteger(sum))return null;
 }
 return sum;
}
function attribute(a,b,checkpoint){
 const A=summarize(a),B=summarize(b);
 if(A===null||B===null)return {status:"UNKNOWN",reason:"INVALID_LEDGER",rawDelta:null,tail:null};
 const rawDelta=B-A;
 const reply=(status,reason,tail=null)=>({status,reason,A,B,rawDelta,tail});
 if(a.mission!==b.mission)return reply("NOT_PREFIX","MISSION_MISMATCH");
 if(a.run!==b.run)return reply("NOT_PREFIX","DISTINCT_RUN");
 if(!a.events.length||b.events.length<=a.events.length)return reply("NOT_PREFIX","NO_NONEMPTY_EXTENSION");
 if(!checkpoint||checkpoint.run!==a.run||checkpoint.mission!==a.mission||checkpoint.lastEvent!==a.events[a.events.length-1].id)return reply("UNKNOWN","CHECKPOINT_UNBOUND");
 for(let i=0;i<a.events.length;i++){
   const x=a.events[i],y=b.events[i];
   if(x.id!==y.id||x.artifact!==y.artifact||x.cost!==y.cost)return reply("NOT_PREFIX","PREFIX_MISMATCH");
 }
 const tail=b.events.slice(a.events.length).reduce((s,e)=>s+e.cost,0);
 return reply("PREFIX_FIXTURE_MATCH","EXACT_ORDERED_PREFIX_AND_CHECKPOINT_LABEL",tail);
}
function witness(){
 const event=(id,cost,artifact=id+"-v1")=>({id,cost,artifact}),run=(events,run="r",mission="m")=>({events,run,mission});
 const a=run([event("x",2),event("y",3)]),b=run([...a.events,event("z",4)]),cp={run:"r",mission:"m",lastEvent:"y"};
 const checks=[],check=(name,got,want)=>checks.push({name,got,want,pass:JSON.stringify(got)===JSON.stringify(want)});
 const f=(x,y,k=cp)=>attribute(x,y,k),st=(x,y,k=cp)=>f(x,y,k).status;
 check("nominal",f(a,b),{status:"PREFIX_FIXTURE_MATCH",reason:"EXACT_ORDERED_PREFIX_AND_CHECKPOINT_LABEL",A:5,B:9,rawDelta:4,tail:4});
 const independent=run(b.events,"r2"),changed=run([event("u",2),event("y",3),event("z",4)]);
 check("same_totals_distinct_run",[f(a,independent).rawDelta,f(a,independent).tail,st(a,independent)],[4,null,"NOT_PREFIX"]);
 check("same_totals_changed_prefix",[f(a,changed).rawDelta,f(a,changed).tail,st(a,changed)],[4,null,"NOT_PREFIX"]);
 check("reorder",st(a,run([a.events[1],a.events[0],b.events[2]])),"NOT_PREFIX");
 check("changed_artifact",st(a,run([event("x",2,"x-v2"),a.events[1],b.events[2]])),"NOT_PREFIX");
 check("changed_cost_same_total",st(a,run([event("x",3),event("y",2),b.events[2]])),"NOT_PREFIX");
 check("duplicate",st(a,run([...b.events,event("x",0)])),"UNKNOWN");
 check("sparse",st(a,run(Array(3))),"UNKNOWN");
 check("missing_event",st(a,run([a.events[0],b.events[2]])),"NOT_PREFIX");
 check("wrong_checkpoint",st(a,b,{...cp,lastEvent:"x"}),"UNKNOWN");
 check("unknown_checkpoint",st(a,b,null),"UNKNOWN");
 check("wrong_mission",st(a,run(b.events,"r","other")),"NOT_PREFIX");
 check("empty_prefix",st(run([]),b),"NOT_PREFIX");
 check("no_extension",st(a,a),"NOT_PREFIX");
 check("overflow",st(a,run([event("x",Number.MAX_SAFE_INTEGER),event("y",1)])),"UNKNOWN");
 check("bad_cost",st(a,run([event("x",null)])),"UNKNOWN");
 check("bad_artifact",st(a,run([event("x",2,"")])),"UNKNOWN");
 let prefixes=0,mutated=0,reordered=0,independentRuns=0,errors=[];
 for(let i=0;i<5;i++)for(let j=0;j<5;j++)for(let k=0;k<5;k++)for(let l=0;l<5;l++){
   let x=run([event("x",i),event("y",j)]),y=run([...x.events,event("z",k),event("w",l)]);
   prefixes++;let got=f(x,y);if(got.status!=="PREFIX_FIXTURE_MATCH"||got.tail!==k+l||got.rawDelta!==k+l)errors.push(["prefix",i,j,k,l]);
   let m=run([event("u",i),x.events[1],...y.events.slice(2)]);mutated++;got=f(x,m);if(got.status!=="NOT_PREFIX"||got.rawDelta!==k+l||got.tail!==null)errors.push(["mutated",i,j,k,l]);
   let rev=run([x.events[1],x.events[0],...y.events.slice(2)]);reordered++;got=f(x,rev);if(got.status!=="NOT_PREFIX"||got.tail!==null)errors.push(["reorder",i,j,k,l]);
   independentRuns++;got=f(x,run(y.events,"different"));if(got.status!=="NOT_PREFIX"||got.tail!==null||got.rawDelta!==k+l)errors.push(["independent",i,j,k,l]);
 }
 check("bounded_family_exact",errors.length,0);
 return {scope:"synthetic ledger labels only; authentic run/checkpoint, complete accounting and causal attribution not demonstrated",checks,passed:checks.filter(x=>x.pass).length,total:checks.length,prefixes,mutated,reordered,independentRuns,errors,example:{a,b,checkpoint:cp,continued:f(a,b),independent:f(a,independent),changed:f(a,changed)}};
}
