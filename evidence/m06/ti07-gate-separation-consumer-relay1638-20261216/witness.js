function witness(robustResult, majorityResult) {
  const tests=[];
  function check(name, cond) { if(!cond) throw new Error(name); tests.push(name); }
  const n=72,z=1.959963984540054,alpha=.025;
  function wilsonLower(k,n) {
    const p=k/n, zz=z*z;
    return (p+zz/(2*n)-z*Math.sqrt(p*(1-p)/n+zz/(4*n*n)))/(1+zz/n);
  }
  function cdf(k,n,p) {
    let mass=(1-p)**n,sum=mass;
    for(let i=0;i<k;i++){ mass*=((n-i)/(i+1))*p/(1-p); sum+=mass; }
    return sum;
  }
  function cpUpper(k,n) {
    if(k===n)return 1;
    let lo=0,hi=1;
    for(let i=0;i<60;i++){let p=(lo+hi)/2;if(cdf(k,n,p)>alpha)lo=p;else hi=p;}
    return (lo+hi)/2;
  }
  function robustGate(x) {
    const lower=wilsonLower(x.robust,n);
    return {k:x.robust,n,firstSeed:x.perSeed[0],family:x.familyRobust,lower,
      pass:x.robust*10>=n*9 && lower>=.8 && x.familyRobust.every(k=>k*5>=12*4)};
  }
  const A=robustGate(robustResult.result.a),B=robustGate(robustResult.result.b);
  check("M02 input counts and first seed match pinned result",A.k===65&&B.k===51&&A.firstSeed===65&&B.firstSeed===65&&A.family.reduce((a,b)=>a+b,0)===65&&B.family.reduce((a,b)=>a+b,0)===51);
  const m=majorityResult.result;
  check("M02 panel result supports distinct estimand",m.iid.majority===112&&m.iid.denominator===125&&m.low.majority===21&&m.high.majority===30);
  const upper0=cpUpper(0,n),upper7=cpUpper(7,n);
  check("closed-form zero discordance",Math.abs(upper0-(1-alpha**(1/n)))<1e-14);
  check("CP upper7 root",Math.abs(cdf(7,n,upper7)-alpha)<1e-12&&upper7>7/n);
  const match={p10:0,p01:0,lower:-upper0,pass:-upper0>=-.05};
  const all={p10:0,p01:7,lower:-upper7,pass:-upper7>=-.05};
  check("B/Hmatch human numerical predicate only",match.pass&&!B.pass);
  check("A/Hall robust numerical predicate only",A.pass&&!all.pass);
  check("A/Hmatch both numerical predicates",A.pass&&match.pass);
  const sameBaseline={robust:A.k,qualityDelta:(A.k-A.k)/n,cpuDelta:0,humanTimeDelta:0};
  check("identical baseline no attributed gain",sameBaseline.qualityDelta===0&&sameBaseline.cpuDelta===0&&sameBaseline.humanTimeDelta===0);
  return {passed:tests.length,tests,A,B,match,all,sameBaseline,scope:"Synthetic numerical predicates only; not qualification, not product run."};
}
