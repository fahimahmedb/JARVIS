"use strict";
function witness() {
  const n=1000, both=600, onlyA=80, onlyB=20, neither=300;
  function tail(k,p,hi) {
    const d=1000n, a=BigInt(p), b=d-a, den=d**BigInt(n);
    let sum=0n, comb=1n;
    for(let i=0;i<=n;i++) {
      if(hi ? i>=k : i<=k) sum+=comb*a**BigInt(i)*b**BigInt(n-i);
      if(i<n) comb=comb*BigInt(n-i)/BigInt(i+1);
    }
    const compare=40n*sum-den;
    return {p_per_thousand:p,k,tail:hi?"upper":"lower",sign_vs_1_over_40:compare<0n?-1:compare>0n?1:0,probability_floor_9dp:Number(sum*1000000000n/den)/1e9};
  }
  const tails=[tail(80,60,true),tail(80,70,true),tail(20,25,false),tail(20,35,false)];
  const lower=60-35, upper=70-25;
  const checks=[
    ["complete_counts",both+onlyA+onlyB+neither===n],
    ["observed_delta_6pp_crosses_point_5pp",onlyA-onlyB===60&&onlyA-onlyB>=50],
    ["upper_tail_060_below",tails[0].sign_vs_1_over_40===-1],
    ["upper_tail_070_above",tails[1].sign_vs_1_over_40===1],
    ["lower_tail_025_above",tails[2].sign_vs_1_over_40===1],
    ["lower_tail_035_below",tails[3].sign_vs_1_over_40===-1],
    ["difference_bound_strict_positive_but_under_5pp",lower>0&&upper<50&&tails.every((x,i)=>x.sign_vs_1_over_40===[-1,1,1,-1][i])]
  ];
  return {n,both,onlyA,onlyB,neither,observed_delta_pp:6,tails,cp_difference_open_bracket_pp:[lower/10,upper/10],checks:checks.map(([name,pass])=>({name,pass})),passed:checks.filter(x=>x[1]).length,total:checks.length};
}
