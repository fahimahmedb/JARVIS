function witness() {
  const tests=[];
  function assert(name,condition){if(!condition)throw Error(name);tests.push(name);}
  const C=[[1n]];
  for(let n=1;n<=128;n++) C.push(Array.from({length:n+1},(_,k)=>(C[n-1][k-1]??0n)+(C[n-1][k]??0n)));
  const reject=Array.from({length:129},(_,m)=>{
    let tail=0n;const r=Array(m+1).fill(false);
    for(let w=m;w>=0;w--){tail+=C[m][w];r[w]=m>0&&20n*tail<=(1n<<BigInt(m));}
    return r;
  });
  assert("small_cutoffs",!reject[0][0]&&reject[4].every(x=>!x)&&reject[5][5]&&reject[6][6]&&!reject[6][5]);
  assert("monotone_rejection",reject.every(r=>r.every((v,i)=>!v||r.slice(i).every(Boolean))));
  function mass(n,weights){
    if(!Number.isInteger(n)||n<1||n>128||!Array.isArray(weights)||weights.length!==3||
       !weights.every(x=>Number.isSafeInteger(x)&&x>=0&&x<=16)||weights.every(x=>x===0))throw Error("domain");
    const [l,t,w]=weights.map(BigInt),d=l+t+w;
    const powers=x=>Array.from({length:n+1},(_,i)=>x**BigInt(i));
    const L=powers(l),T=powers(t),W=powers(w);
    let total=0n,event=0n;
    for(let m=0;m<=n;m++)for(let k=0;k<=m;k++){
      const v=C[n][m]*C[m][k]*T[n-m]*W[k]*L[m-k];
      total+=v;if(reject[m][k])event+=v;
    }
    const den=d**BigInt(n);
    if(total!==den||event>den)throw Error("normalization");
    return {event,den};
  }
  function oracle(n,weights){
    let event=0n,total=0n;
    function walk(i,l,w,v){
      if(i===n){
        total+=v;
        // Independent conditional fair-coin enumeration over each binary string.
        const m=l+w;let tail=0,all=2**m;
        for(let mask=0;mask<all;mask++){
          let b=mask,k=0;while(b){k+=b%2;b=Math.floor(b/2);}
          if(k>=w)tail++;
        }
        if(m>0&&20*tail<=all)event+=v;
        return;
      }
      for(let k=0;k<3;k++)walk(i+1,l+(k===0?1:0),w+(k===2?1:0),v*BigInt(weights[k]));
    }
    walk(0,0,0,1n);return {event,den:total};
  }
  let small=0;
  for(let n=1;n<=8;n++)for(let l=0;l<=4;l++)for(let w=0;w<=4-l;w++){
    const weights=[l,4-l-w,w],a=mass(n,weights),b=oracle(n,weights);
    if(a.event!==b.event||a.den!==b.den)throw Error("oracle "+n+" "+weights);
    small++;
  }
  assert("all_120_exact_small_oracles",small===120);
  const ns=[16,32,64,128],alt=[[1,12,3],[3,8,5],[7,0,9]];
  assert("same_absolute_effect",alt.every(a=>a.reduce((x,y)=>x+y,0)===16&&a[2]-a[0]===2));
  function decimal(a){return Number(a.event*1000000n/a.den)/1000000;}
  function raw(a){return {num:a.event.toString(),den:a.den.toString(),decimal_floor_6:decimal(a)};}
  let max={event:0n,den:1n},maxCase=null,nullCases=0;
  for(const n of ns){
    const cases=Array.from({length:9},(_,i)=>[i,16-2*i,i]).concat([[3,12,1],[5,8,3],[9,0,7]]);
    for(const weights of cases){
      const a=mass(n,weights);
      if(20n*a.event>a.den)throw Error("null size");
      if(a.event*max.den>max.event*a.den){max=a;maxCase={n,weights};}
      nullCases++;
    }
  }
  assert("all_null_grid_exact",nullCases===48);
  const rows=ns.map(n=>({n,values:alt.map(weights=>({weights,discordance:(weights[0]+weights[2])/16,...raw(mass(n,weights))}))}));
  const a=mass(64,alt[0]),b=mass(64,alt[2]);
  assert("same_effect_different_power",a.event*b.den>b.event*a.den);
  assert("twelve_alternative_cells",rows.length===4&&rows.every(r=>r.values.length===3));
  const invalid=[[0,[1,2,1]],[129,[1,2,1]],[1.5,[1,2,1]],[8,[1,-1,1]],[8,[1,0]],[8,[0,0,0]],[8,[1,2,1.5]],[8,[1,2,17]]];
  let bad=0;for(const [n,w] of invalid){let ok=false;try{mass(n,w)}catch(e){ok=true}if(ok)bad++;}
  assert("invalid_domain",bad===invalid.length);
  return {status:"PASS_SCOPE_TI07_PAIRED_BINARY_POWER_ARITHMETIC",assertions:tests.length,tests,small_exact_oracles:small,null_grid_cases:nullCases,null_grid_max:{...maxCase,...raw(max)},rows,domain_rejections:bad,normalization:"every mass calculation checked",environment:"ECMAScript V8 scratch exact BigInt; no model/product execution",adoption:"PARK",C2:"STOP/NON_EXECUTED"};
}
