function witness(){
 const checks=[];function check(name,condition){checks.push({name,pass:!!condition});if(!condition)throw Error(name)}
 function pair(before,after,ids){
  const valid=(rows)=>rows.length===ids.length&&new Set(rows.map(r=>r.id)).size===ids.length&&rows.every(r=>ids.includes(r.id)&&typeof r.pass==="boolean");
  if(!valid(before)||!valid(after))return {status:"UNKNOWN_INCOMPLETE_PAIR"};
  const a=new Map(before.map(r=>[r.id,r.pass])),b=new Map(after.map(r=>[r.id,r.pass]));
  const t={tt:0,tf:0,ft:0,ff:0};for(const id of ids)t[(a.get(id)?"t":"f")+(b.get(id)?"t":"f")]++;
  return {status:"COMPLETE",...t,before:t.tt+t.tf,after:t.tt+t.ft,delta:t.ft-t.tf};
 }
 const ids=Array.from({length:20},(_,i)=>"m"+i),before=ids.map((id,i)=>({id,pass:i<12}));
 const A=ids.map((id,i)=>({id,pass:i<14})),B=ids.map((id,i)=>({id,pass:i<6||i>=12}));
 const a=pair(before,A,ids),b=pair(before,B,ids);
 check("A expected table",a.tt===12&&a.tf===0&&a.ft===2&&a.ff===6);
 check("B expected table",b.tt===6&&b.tf===6&&b.ft===8&&b.ff===0);
 check("equal margins",a.before===12&&b.before===12&&a.after===14&&b.after===14);
 check("equal net gain",a.delta===2&&b.delta===2);
 check("different repair and regression",a.ft!==b.ft&&a.tf!==b.tf);
 check("permutation invariance",JSON.stringify(pair([...before].reverse(),[...B].reverse(),ids))===JSON.stringify(b));
 check("duplicate replacing missing identity",pair(before,[...A.slice(0,-1),A[0]],ids).status==="UNKNOWN_INCOMPLETE_PAIR");
 check("missing identity",pair(before,A.slice(0,-1),ids).status==="UNKNOWN_INCOMPLETE_PAIR");
 check("unexpected identity",pair(before,[...A.slice(0,-1),{id:"unexpected",pass:true}],ids).status==="UNKNOWN_INCOMPLETE_PAIR");
 let tables=0,margins=0;
 for(let n=1;n<=20;n++)for(let x=0;x<=n;x++)for(let y=0;y<=n;y++){
  const repairs=[],regressions=[];
  for(let tt=0;tt<=n;tt++){const tf=x-tt,ft=y-tt,ff=n-tt-tf-ft;if(tf>=0&&ft>=0&&ff>=0){repairs.push(ft);regressions.push(tf);tables++;}}
  margins++;
  if(Math.min(...repairs)!==Math.max(0,y-x)||Math.max(...repairs)!==Math.min(n-x,y)||Math.min(...regressions)!==Math.max(0,x-y)||Math.max(...regressions)!==Math.min(x,n-y))throw Error(`bounds n=${n} x=${x} y=${y}`);
 }
 check("all enumerated bounds",margins===3309);
 return {checks,passed:checks.filter(c=>c.pass).length,total:checks.length,margins,tables,A:a,B:b,repairBounds:[2,8],regressionBounds:[0,6],runtime:"V8 scratch; deterministic fixture only"};
}
