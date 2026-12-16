function witness(){
 const n=8,gcd=(a,b)=>b?gcd(b,a%b):Math.abs(a),rat=(a,b)=>{if(!b)return null;const g=gcd(a,b);return [a/g,b/g]},key=x=>x.join("/");
 function tableStats(t){
  const L=[0,0,0],R=[0,0,0];let diag=0,doSum=0;
  for(let i=0;i<3;i++)for(let j=0;j<3;j++){const v=t[3*i+j];L[i]+=v;R[j]+=v;if(i===j)diag+=v;doSum+=v*(i-j)**2;}
  if(L.some(x=>x===0)||R.some(x=>x===0))return null;
  let de=0;for(let i=0;i<3;i++)for(let j=0;j<3;j++)de+=L[i]*R[j]*(i-j)**2;
  if(!de||de-n*doSum<=0)return null;
  return {table:t.slice(),raw:rat(diag,n),kappa:rat(de-n*doSum,de),extreme:t[2]+t[6],L,R,doSum,de};
 }
 function pairOracle(t){
  const pairs=[];for(let i=0;i<3;i++)for(let j=0;j<3;j++)for(let z=0;z<t[3*i+j];z++)pairs.push([i,j]);
  const N=pairs.length,diag=pairs.filter(([x,y])=>x===y).length,extreme=pairs.filter(([x,y])=>Math.abs(x-y)===2).length;
  const obs=pairs.reduce((s,[x,y])=>s+(x-y)**2,0);
  let exp=0;for(const [x] of pairs)for(const [,y] of pairs)exp+=(x-y)**2;
  return {n:N,raw:rat(diag,N),kappa:rat(exp-N*obs,exp),extreme,obs,exp};
 }
 const seen=new Map();let enumerated=0,eligible=0,collision=null;
 function visit(t,rem){
  if(t.length===8){const full=[...t,rem];enumerated++;const s=tableStats(full);if(!s)return;eligible++;
   const k=key(s.raw)+"|"+key(s.kappa),old=seen.get(k)||{};
   if(s.extreme===0){if(old.positive&&!collision)collision=[s,old.positive];if(!old.zero)old.zero=s;}
   else{if(old.zero&&!collision)collision=[old.zero,s];if(!old.positive)old.positive=s;}
   seen.set(k,old);return;
  }
  for(let v=0;v<=rem;v++)visit([...t,v],rem-v);
 }
 visit([],n);
 if(enumerated!==12870)throw Error("enumeration count");
 const oracle=collision?.map(x=>pairOracle(x.table))??null;
 if(collision){for(let i=0;i<2;i++){const a=collision[i],b=oracle[i];if(b.n!==n||key(a.raw)!==key(b.raw)||key(a.kappa)!==key(b.kappa)||a.extreme!==b.extreme||a.doSum!==b.obs||a.de!==b.exp)throw Error("oracle mismatch");}
  if(collision[0].extreme!==0||collision[1].extreme<=0||key(collision[0].raw)!==key(collision[1].raw)||key(collision[0].kappa)!==key(collision[1].kappa))throw Error("collision mismatch");
 }
 return {n,enumerated,eligible,collision,oracle,verdict:collision?"COLLISION_FOUND":"NO_COLLISION_IN_FROZEN_SCOPE"};
}
// Evaluate this file and call witness().
