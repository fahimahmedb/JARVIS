function witness(){
  const gcd=(a,b)=>b===0n?(a<0n?-a:a):gcd(b,a%b);
  const F=(n,d=1n)=>{n=BigInt(n);d=BigInt(d);if(!d)throw Error("zero denominator");if(d<0n){n=-n;d=-d;}const g=gcd(n,d);return [n/g,d/g]};
  const add=([a,b],[c,d])=>F(a*d+b*c,b*d),mul=([a,b],[c,d])=>F(a*c,b*d),div=([a,b],[c,d])=>F(a*d,b*c),eq=([a,b],[c,d])=>a===c&&b===d,show=([a,b])=>`${a}/${b}`;
  const sum=xs=>xs.reduce(add,F(0)),weights=[F(1,4),F(1,4),F(1,2)],all=Array.from({length:8},(_,i)=>[i>>2&1,i>>1&1,i&1]);
  const complete=x=>Boolean((x[0]||x[1])&&x[2]);
  const law=atoms=>atoms.map(x=>({x,p:F(1,atoms.length)}));
  const stats=(atoms)=>{const a=law(atoms),ret=a.filter(v=>complete(v.x)),pe=sum(ret.map(v=>v.p)),pi=all[0].map((_,i)=>sum(a.filter(v=>v.x[i]).map(v=>v.p)));if(pe[0]===0n)return {pi,pe,q:null,ret};const q=pi.map((_,i)=>div(sum(ret.filter(v=>v.x[i]).map(v=>v.p)),pe));return {pi,pe,q,ret}};
  const target=y=>sum(weights.map((w,i)=>mul(w,F(y[i]))));
  const expectation=(s,y,p)=>{if(!p||p.some(x=>x[0]===0n))return null;return div(sum(s.ret.map(v=>mul(v.p,sum(weights.map((w,i)=>v.x[i]?div(mul(w,F(y[i])),p[i]):F(0)))))),s.pe)};
  const P=stats(all),Q=stats([[0,0,0],[1,1,1]]),Z=stats([[1,0,1],[0,1,0]]),N=stats([[1,1,0],[0,0,1]]),C=stats([[1,0,1],[0,1,1]]);
  const out=[];const test=(name,ok)=>{if(!ok)throw Error(name);out.push(name)};
  const y=[1,0,0];
  test("1 same marginal pi, distinct conditional q",P.pi.every((v,i)=>eq(v,Q.pi[i]))&&P.pe[0]>0n&&Q.pe[0]>0n&&P.q.some((v,i)=>!eq(v,Q.q[i])));
  test("2 naive conditional expectation biased",!eq(expectation(P,y,P.pi),target(y))&&!eq(expectation(Q,y,Q.pi),target(y)));
  let checks=0;for(const s of [P,Q])for(const outcomes of all){if(!eq(expectation(s,outcomes,s.q),target(outcomes)))throw Error("conditional HT");checks++;}
  test("3 conditional HT exact across both plans and all binary outcomes",checks===16);
  test("4 positivity loss despite report probability >0",Z.pe[0]>0n&&Z.q[1][0]===0n&&expectation(Z,[0,1,0],Z.q)===null);
  test("5 impossible complete report",N.pe[0]===0n&&N.q===null&&expectation(N,y,N.q)===null);
  test("6 certain report unchanged",eq(C.pe,F(1))&&C.q.every((v,i)=>eq(v,C.pi[i]))&&all.every(o=>eq(expectation(C,o,C.q),target(o))));
  const report=s=>({pi:s.pi.map(show),P_complete:show(s.pe),q:s.q?.map(show)??null,naive_y100:s.pe[0]&&s.pi.every(v=>v[0])?show(expectation(s,y,s.pi)):null,corrected_y100:s.q&&s.q.every(v=>v[0])?show(expectation(s,y,s.q)):null});
  return {groups:out,pass:out.length,conditional_expectation_checks:checks,target_y100:show(target(y)),P:report(P),Q:report(Q),Z:report(Z),N:report(N),C:report(C)};
}

// Execute in an ECMAScript environment:
// console.log(JSON.stringify(witness()));
