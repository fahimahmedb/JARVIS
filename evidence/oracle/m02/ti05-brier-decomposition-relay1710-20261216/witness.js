// M02 / E10-TI05: pre-specified descriptive arithmetic only; not a new product metric.
// Base c40178fcf47db9aa1344ee78046975927d12654a.
// Strategy c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0, candidate annex
// 4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10, E10.
// REUSE probability-event receipt 2575c9d096437c992a7c4c7c23f9cae1e6e713dd,
// risk/coverage 78318b2b01e8582bdd69f27d43034187cff430cf, paired bounds
// 543ffd8d6569a5f2f3a8aabb126792d5f47c0660. No rerun or model.
// Pre-specified: same four synthetic assignments with y=[0,0,1,1].
// A=[2,2,2,2], B=[0,0,0,4], C=[1,1,3,3] (probabilities /4).
// Expect Brier A=B=1/4 but exact-score reliability A=0, B=1/12.
// C has smaller Brier=1/16 but nonzero reliability=1/16;
// coarse one-bin reliability C=0 must not be interpreted as exact-score reliability.
// Verify decomposition using exact rational arithmetic; for this fixture only,
// exhaustively verify 5^4 forecasts, no statistical sample or confidence claim.
// No new threshold, no real corpus, no adoption, no runtime, no C2.
function witness(){
 const gcd=(a,b)=>{a=Math.abs(a);b=Math.abs(b);while(b){[a,b]=[b,a%b]}return a||1};
 const q=(n,d=1)=>{if(!Number.isSafeInteger(n)||!Number.isSafeInteger(d)||d<=0)throw Error("fraction");const g=gcd(n,d);return [n/g,d/g]};
 const add=(a,b)=>q(a[0]*b[1]+b[0]*a[1],a[1]*b[1]);
 const neg=a=>q(-a[0],a[1]);const sub=(a,b)=>add(a,neg(b));const mul=(a,b)=>q(a[0]*b[0],a[1]*b[1]);const sq=a=>mul(a,a);
 const eq=(a,b)=>a[0]===b[0]&&a[1]===b[1];
 const sum=a=>a.reduce(add,q(0));
 const y=[0,0,1,1], n=y.length, base=q(2,4), uncertainty=mul(base,sub(q(1),base));
 function metrics(p){
   if(p.length!==n||p.some(x=>!Number.isInteger(x)||x<0||x>4))throw Error("invalid forecast");
   const groups=[...new Set(p)].map(s=>{const ix=p.map((v,i)=>v===s?i:-1).filter(i=>i>=0);return {p:q(s,4),f:q(ix.reduce((a,i)=>a+y[i],0),ix.length),w:q(ix.length,n)}});
   const brier=mul(q(1,n),sum(p.map((s,i)=>sq(sub(q(s,4),q(y[i]))))));
   const reliability=sum(groups.map(g=>mul(g.w,sq(sub(g.p,g.f)))));
   const resolution=sum(groups.map(g=>mul(g.w,sq(sub(g.f,base)))));
   const meanP=q(p.reduce((a,b)=>a+b,0),4*n);
   return {brier,reliability,resolution,uncertainty,one_bin_reliability:sq(sub(meanP,base)),identity:eq(brier,add(sub(reliability,resolution),uncertainty))};
 }
 const A=metrics([2,2,2,2]),B=metrics([0,0,0,4]),C=metrics([1,1,3,3]);
 let checked=0,identities=0;
 for(let a=0;a<5;a++)for(let b=0;b<5;b++)for(let c=0;c<5;c++)for(let d=0;d<5;d++){checked++;if(metrics([a,b,c,d]).identity)identities++}
 const checks=[
 ["A Brier 1/4",eq(A.brier,q(1,4))],["B Brier 1/4",eq(B.brier,q(1,4))],
 ["A exact reliability zero",eq(A.reliability,q(0))],["B exact reliability 1/12",eq(B.reliability,q(1,12))],
 ["B resolution 1/12",eq(B.resolution,q(1,12))],["C Brier 1/16",eq(C.brier,q(1,16))],
 ["C exact reliability 1/16",eq(C.reliability,q(1,16))],["C resolution 1/4",eq(C.resolution,q(1,4))],
 ["C coarse one-bin reliability zero",eq(C.one_bin_reliability,q(0))],
 ["A/B/C exact decomposition",A.identity&&B.identity&&C.identity],
 ["all 625 forecast vectors satisfy exact decomposition",checked===625&&identities===625]
 ].map(([name,pass])=>({name,pass}));
 return {A,B,C,checked,identities,checks,passed:checks.filter(c=>c.pass).length,total:checks.length,all_pass:checks.every(c=>c.pass),execution_authorized:false};
}
