"use strict";
function witness() {
  const N=40, modes=["independent","identical","disjoint"];
  const rows=[];
  for(const k of [2,1]) for(const mode of modes) {
    let a=0,b=0,both=0,either=0;
    for(let i=0;i<N;i++) for(let j=0;j<N;j++) {
      const A=i<k, B=mode==="independent"?j<k:mode==="identical"?i<k:i>=k&&i<2*k;
      a+=Number(A);b+=Number(B);both+=Number(A&&B);either+=Number(A||B);
    }
    rows.push({k,mode,n:N*N,a,b,both,either});
  }
  const expected=[156,80,160,79,40,80], checks=[];
  for(let i=0;i<rows.length;i++){
    const r=rows[i];
    checks.push(["margins_"+r.k+"_"+r.mode,r.a===r.k*N&&r.b===r.k*N]);
    checks.push(["union_"+r.k+"_"+r.mode,r.either===expected[i]&&r.either===r.a+r.b-r.both]);
    checks.push(["intersection_"+r.k+"_"+r.mode,r.both<=Math.min(r.a,r.b)]);
  }
  checks.push(["split_budget_all_modes",rows.filter(r=>r.k===1).every(r=>r.either<=80)]);
  checks.push(["nominal_route_level_insufficient_in_two_modes",rows.filter(r=>r.k===2&&r.either>80).length===2]);
  return {rows,checks:checks.map(([name,pass])=>({name,pass})),passed:checks.filter(x=>x[1]).length,total:checks.length};
}
