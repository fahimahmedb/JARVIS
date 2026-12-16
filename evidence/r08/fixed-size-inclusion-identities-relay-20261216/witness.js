function witness(){
  const assert=(v,msg)=>{if(!v)throw Error(msg)};
  const edges=n=>Array.from({length:n},(_,i)=>Array.from({length:n-i-1},(_,j)=>[i,i+j+1])).flat();
  function check(n,k,D,p,r){
    if(!Number.isSafeInteger(n)||n<2||n>12||!Number.isSafeInteger(k)||k<0||k>n||!Number.isSafeInteger(D)||D<1||D>1000000||!Array.isArray(p)||p.length!==n||!Array.isArray(r)||r.length!==n*(n-1)/2||!Array.from(p).concat(Array.from(r)).every(x=>Number.isSafeInteger(x)&&x>=0&&x<=D))return {status:"INVALID"};
    const E=edges(n),sum=a=>a.reduce((s,x)=>s+x,0),rows=Array(n).fill(0);
    if(sum(p)!==k*D||sum(r)!==k*(k-1)/2*D)return {status:"INCONSISTENT_GLOBAL"};
    for(let t=0;t<E.length;t++){const [i,j]=E[t],v=r[t];if(v<Math.max(0,p[i]+p[j]-D)||v>Math.min(p[i],p[j]))return {status:"INCONSISTENT_PAIR"};rows[i]+=v;rows[j]+=v}
    if(rows.some((v,i)=>v!==(k-1)*p[i]))return {status:"INCONSISTENT_ROW"};
    if(k===2)return {status:"CONSTRUCTIBLE_PAIR_LAW",masses:r.slice()};
    if(k===n-2){const cp=p.map(x=>D-x),cr=E.map(([i,j],t)=>D-p[i]-p[j]+r[t]);const c=check(n,2,D,cp,cr);return c.status==="CONSTRUCTIBLE_PAIR_LAW"?{status:"CONSTRUCTIBLE_COMPLEMENT_LAW",masses:c.masses}:{status:"INCONSISTENT_COMPLEMENT"}}
    return {status:"NECESSARY_ONLY"};
  }
  const compositions=(n,s)=>n===1?[[s]]:Array.from({length:s+1},(_,x)=>compositions(n-1,s-x).map(a=>[x,...a])).flat();
  function margins(n,D,atoms,complement=false){const E=edges(n),p=Array(n).fill(0),r=Array(E.length).fill(0);for(let t=0;t<E.length;t++){const included=Array.from({length:n},(_,i)=>i).filter(i=>complement?!E[t].includes(i):E[t].includes(i));for(const i of included)p[i]+=atoms[t];for(let j=0;j<E.length;j++)if(E[j].every(i=>included.includes(i)))r[j]+=atoms[t]}return {p,r}}
  const outcomes=[];
  let a=margins(4,4,[1,0,1,1,0,1]);let v=check(4,2,4,a.p,a.r);assert(v.status==="CONSTRUCTIBLE_PAIR_LAW"&&JSON.stringify(v.masses)===JSON.stringify(a.r),"pair law");outcomes.push("positive pair reconstruction");
  assert(check(4,2,4,[2,2,2,2],[1,1,1,1,1,1]).status==="INCONSISTENT_GLOBAL","independent bernoulli");outcomes.push("variable-size coherent marginals rejected for fixed k");
  assert(check(4,2,10,[5,5,5,5],[4,1,1,1,1,2]).status==="INCONSISTENT_ROW","row failure");outcomes.push("global sums and Frechet pass, row mismatch rejected");
  const laws=compositions(6,4), feasible=new Set(laws.map(r=>{const x=margins(4,4,r);return JSON.stringify([x.p,x.r])}));let comparisons=0,accepted=0;
  for(const p of compositions(4,8).filter(p=>p.every(x=>x<=4)))for(const r of laws){const yes=feasible.has(JSON.stringify([p,r])),got=check(4,2,4,p,r).status==="CONSTRUCTIBLE_PAIR_LAW";assert(yes===got,"exhaustive mismatch");comparisons++;accepted+=Number(got)}
  assert(accepted===feasible.size,"exhaustive count");outcomes.push("exact exhaustive agreement");
  const law=[1,0,1,0,0,1,0,1,0,0],m=margins(5,4,law,true),c=check(5,3,4,m.p,m.r);assert(c.status==="CONSTRUCTIBLE_COMPLEMENT_LAW"&&JSON.stringify(c.masses)===JSON.stringify(law),"complement reconstruct");
  let bad=m.r.slice();bad[0]++;bad[1]--;assert(check(5,3,4,m.p,bad).status.startsWith("INCONSISTENT"),"complement perturbation");outcomes.push("complement reconstruction and perturbation rejection");
  const p=[4,4,4,0,0,0],r=edges(6).map(([i,j])=>i<3&&j<3?4:0);assert(check(6,3,4,p,r).status==="NECESSARY_ONLY","necessary only");outcomes.push("general k remains necessary-only");
  const malformed=[[4,2,4,[2,2,2],[1,1,1,1,0,0]],[4,2,4,[2,2,2,2],[1,1,1,1,0]],[4,2,4,[5,1,1,1],[1,1,1,1,0,0]],[4,2,4,[2.5,1.5,2,2],[1,1,1,1,0,0]],[4,2,4,[2,2,2,2],[1,1,,1,0,0]]];for(const args of malformed)assert(check(...args).status==="INVALID","malformed");outcomes.push("five malformed inputs rejected");
  return {groups:outcomes.length,outcomes,grid:{denominator:4,laws:laws.length,feasible:feasible.size,comparisons,accepted},scope:"synthetic exact scaled integers; no provenance, design adherence, variance or product gain"};
}
