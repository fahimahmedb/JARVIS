function witness(){
  const tests=[];
  function assert(name,ok){if(!ok)throw Error(name);tests.push(name);}
  const A=[2,6,0],B=[5,0,3],ns=[16,32,64,128];
  function valid(n,w){
    if(!Number.isInteger(n)||n<0||n>128||!Array.isArray(w)||w.length!==3||
       !w.every(x=>Number.isSafeInteger(x)&&x>=0&&x<=64)||w.every(x=>x===0))throw Error("domain");
  }
  function dist(n,w){
    valid(n,w);const p=w.map(BigInt);let x=[1n];
    for(let i=0;i<n;i++){
      const y=Array(x.length+2).fill(0n);
      for(let j=0;j<x.length;j++)for(let k=0;k<3;k++)y[j+k]+=x[j]*p[k];
      x=y;
    }
    const den=BigInt(w.reduce((a,b)=>a+b,0))**BigInt(n);
    if(x.reduce((a,b)=>a+b,0n)!==den)throw Error("mass");
    return {x,den};
  }
  function conv(a,b){
    const x=Array(a.x.length+b.x.length-1).fill(0n);
    for(let i=0;i<a.x.length;i++)if(a.x[i]!==0n)for(let j=0;j<b.x.length;j++)if(b.x[j]!==0n)x[i+j]+=a.x[i]*b.x[j];
    const den=a.den*b.den;
    if(x.reduce((a,b)=>a+b,0n)!==den)throw Error("conv mass");
    return {x,den};
  }
  function tails(x){let sum=0n;const r=Array(x.length);for(let i=x.length-1;i>=0;i--){sum+=x[i];r[i]=sum;}return r;}
  function oracle(n,k){
    const x=Array(2*n+1).fill(0n);
    function walk(i,s,v){
      if(i===n){x[s+n]+=v;return;}
      const p=i<n-k?A:B;
      for(let j=0;j<3;j++)walk(i+1,s+j-1,v*BigInt(p[j]));
    }
    walk(0,0,1n);return x;
  }
  let small=0;
  for(let n=1;n<=6;n++)for(let k=0;k<=n;k++){
    const a=conv(dist(n-k,A),dist(k,B)).x,b=oracle(n,k);
    if(!a.every((v,i)=>v===b[i]))throw Error("small oracle");
    small++;
  }
  assert("all_27_ordered_path_oracles",small===27);
  let grid=0,tailComparisons=0,rows=[];
  function ratio(num,den){return {num:num.toString(),den:den.toString(),decimal_floor_6:Number(num*1000000n/den)/1000000};}
  let largestGridSize={num:0n,den:1n,n:null,weights:null};
  for(const n of ns){
    const den=8n**BigInt(n);
    const max=Array(2*n+1).fill(0n);
    const maximizing=Array(2*n+1).fill(0);
    for(let k=0;k<=n;k++){
      const d=conv(dist(n-k,A),dist(k,B));if(d.den!==den)throw Error("endpoint den");
      const ts=tails(d.x);
      for(let i=0;i<ts.length;i++)if(ts[i]>max[i]){max[i]=ts[i];maximizing[i]=k;}
    }
    assert("monotone_envelope_"+n,max[0]===den&&max.every((v,i)=>i===0||v<=max[i-1]));
    const i=max.findIndex(v=>20n*v<=den),cut=i<0?null:i-n;
    assert("minimal_certificate_"+n,i<0?max.every(v=>20n*v>den):(20n*max[i]<=den&&(i===0||20n*max[i-1]>den)));
    for(let j=0;j<=8;j++){
      const w=A.map((a,k)=>a*(8-j)+B[k]*j);
      if(w[2]-w[0]!==-16||w.reduce((a,b)=>a+b,0)!==64)throw Error("null grid law");
      for(const law of [w,[w[0]+w[2],w[1],0]]){
        const d=dist(n,law),ts=tails(d.x);
        for(let l=0;l<ts.length;l++){
          if(ts[l]*den>max[l]*d.den)throw Error("grid envelope "+n+" "+j+" "+l);
          tailComparisons++;
        }
        const num=i<0?0n:ts[i];if(20n*num>d.den)throw Error("null size");
        if(num*largestGridSize.den>largestGridSize.num*d.den)largestGridSize={num,den:d.den,n,weights:law};
        grid++;
      }
    }
    const alternatives=[[0,8,0],[4,0,4],[3,0,5],[8,0,0]].map(weights=>{
      const d=dist(n,weights),num=i<0?0n:tails(d.x)[i];
      if(num<0n||num>d.den)throw Error("power domain");
      return {weights,...ratio(num,d.den)};
    });
    assert("all_loss_never_rejected_"+n,alternatives[3].num==="0");
    rows.push({n,cutoff:cut,certified_tail:i<0?null:ratio(max[i],den),maximizing_k:i<0?null:maximizing[i],
      predecessor_tail:i>0?ratio(max[i-1],den):null,alternatives});
  }
  assert("all_null_grid_tails",grid===72&&tailComparisons===18*ns.reduce((s,n)=>s+2*n+1,0));
  assert("all_ties_can_and_cannot_certify_by_n",rows.some(r=>r.alternatives[0].decimal_floor_6===1)&&rows.some(r=>r.alternatives[0].decimal_floor_6===0));
  const invalid=[[-1,[1,2,1]],[129,[1,2,1]],[1.5,[1,2,1]],[8,[1,-1,1]],[8,[1,0]],[8,[0,0,0]],[8,[1,2,1.5]],[8,[1,2,65]]];
  let bad=0;for(const [n,w] of invalid){let ok=false;try{dist(n,w);}catch(e){ok=true;}if(ok)bad++;}
  assert("invalid_domain",bad===invalid.length);
  return {status:"PASS_SCOPE_TI07_PAIRED_NONINFERIORITY_ENVELOPE_ARITHMETIC",assertions:tests.length,tests,small_exact_oracles:small,
    null_grid_laws:grid,tailComparisons,largestGridSize:{n:largestGridSize.n,weights:largestGridSize.weights,...ratio(largestGridSize.num,largestGridSize.den)},
    rows,domain_rejections:bad,normalization:"checked every convolution and distribution",environment:"ECMAScript V8 scratch exact BigInt; no product execution",adoption:"PARK",C2:"STOP/NON_EXECUTED"};
}
