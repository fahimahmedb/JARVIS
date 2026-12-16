// TI07/TI02 — candidate alternative when independent but heterogeneous mission laws
// do not justify a pooled IID binomial guarantee. Evidence-only, no adoption.
// Base main c40178fcf47db9aa1344ee78046975927d12654a.
// Strategy c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0, PR5 draft annex
// 4ae4234fcc89dfae7b25ed1ebfc33a3e98b25f10 at bff2ee0cd8ada57276f949162111e1b838d908d3.
// Reuse fixed-family component counterexample 447cd874728cd19066115190c0bd3db4ee3d5d83,
// IID NI envelope 14fa8276aa749ac49e9908097bf9be1dfcb73160 and power planning
// 4f67bd54188c28d1b372e6fa1055412ca2aa0525. No rerun of previous experiments.
// Pre-registered mathematics: X_i in {-1,0,1}, equal weights, mutually independent,
// potentially non-identical laws, H0 mean_i E[X_i] <= -m, 0<m<1.
// For fixed 0<=lambda<=1/(1-m), product_i(1+lambda*(X_i+m)) is nonnegative.
// Its expectation is the product of nonnegative means, <=1 by AM-GM under H0.
// Thus each fixed product, and any fixed convex mixture of such products,
// rejects at e>=1/alpha with P(false rejection)<=alpha by Markov.
// Choosing the best lambda after observation without adjustment is NOT covered.
// This is a fixed-design candidate TEST of a margin, not a confidence interval,
// not adopted, not a solution to dependence, missing outcomes or weighted targets.
// Fixture n=3, probabilities in quarters, n=4 probabilities in halves; m=1/4,
// alpha=1/4 solely to make finite enumeration discriminating. Enumerate all null
// laws on grid and every outcome path; verify E<=1 and tail<=alpha for full,
// half lambda and equal fixed mixture; check normalisation and nontriviality.
// Full lambda gives factors 0,1/(1-m),2/(1-m), so all ties e=(1-m)^(-n).
// Pre-specified exact all-ties sample thresholds at alpha 1/20 and 1/40:
// for m=1/20: n=59,72; for m=1/50: n=149,183. Verify predecessor fails.
// These are only thresholds of this particular rejection rule on all ties,
// not power, not a necessary sample size or a JARVIS gate. No actual corpus.
function witness(){
 const configs=[{n:3,d:4},{n:4,d:2}];
 const stats=[];
 for(const {n,d} of configs){
  const grid=[];
  for(let l=0;l<=d;l++)for(let t=0;t<=d-l;t++)grid.push([l,t,d-l-t]);
  const D=BigInt(d)**BigInt(n),fD=3n**BigInt(n),hD=6n**BigInt(n),mixD=2n*fD*hD;
  const paths=[];
  function generate(xs=[],f=1n,h=1n){
   if(xs.length===n){const m=f*hD+h*fD;paths.push({xs,f,h,m,rf:f>=4n*fD,rh:h>=4n*hD,rm:m>=4n*mixD});return}
   for(let j=0;j<3;j++)generate([...xs,j],f*[0n,4n,8n][j],h*[3n,7n,11n][j])
  } generate();
  const out={n,d,lawVectors:0,nullVectors:0,normalised:0,expectationFull:0,expectationHalf:0,expectationMixture:0,tailFull:0,tailHalf:0,tailMixture:0,productCrossCheck:0,nonzeroNullTailFull:0,nonzeroNullTailHalf:0,nonzeroNullTailMixture:0,maxFull:0,maxHalf:0,maxMixture:0};
  function scan(laws=[]){
   if(laws.length<n){for(const law of grid)scan([...laws,law]);return}
   out.lawVectors++;
   // mean_i E[X_i]<=-1/4, using exact integer arithmetic
   if(4*laws.reduce((s,z)=>s+z[2]-z[0],0)>-n*d)return;
   out.nullVectors++;
   let mass=0n,ef=0n,eh=0n,em=0n,rf=0n,rh=0n,rm=0n;
   for(const p of paths){
    const w=p.xs.reduce((a,j,i)=>a*BigInt(laws[i][j]),1n);
    mass+=w;ef+=w*p.f;eh+=w*p.h;em+=w*p.m;
    if(p.rf)rf+=w;if(p.rh)rh+=w;if(p.rm)rm+=w;
   }
   if(mass===D)out.normalised++;
   if(ef<=D*fD)out.expectationFull++;
   if(eh<=D*hD)out.expectationHalf++;
   if(em<=D*mixD)out.expectationMixture++;
   if(4n*rf<=D)out.tailFull++;
   if(4n*rh<=D)out.tailHalf++;
   if(4n*rm<=D)out.tailMixture++;
   const directF=laws.reduce((a,[l,t,w])=>a*BigInt(4*t+8*w),1n);
   const directH=laws.reduce((a,[l,t,w])=>a*BigInt(3*l+7*t+11*w),1n);
   if(ef===directF&&eh===directH&&em===directF*hD+directH*fD)out.productCrossCheck++;
   if(rf>0n)out.nonzeroNullTailFull++;if(rh>0n)out.nonzeroNullTailHalf++;if(rm>0n)out.nonzeroNullTailMixture++;
   out.maxFull=Math.max(out.maxFull,Number(rf));out.maxHalf=Math.max(out.maxHalf,Number(rh));out.maxMixture=Math.max(out.maxMixture,Number(rm));
  }scan();
  out.pathCount=paths.length;out.denominator=Number(D);stats.push(out)
 }
 const thresholds=[];
 for(const [mDen,alphaDen,expected] of [[20,20,59],[20,40,72],[50,20,149],[50,40,183]]){
   const b=BigInt(mDen),a=b-1n,A=BigInt(alphaDen);
   const hit=n=>A*a**BigInt(n)<=b**BigInt(n);
   let n=1;while(!hit(n)&&n<=1000)n++;
   thresholds.push({m:[1,mDen],alpha:[1,alphaDen],expected,n,pass:n===expected&&hit(n)&&!hit(n-1)})
 }
 const checks=[
 ["grid n3 3375 laws",stats[0].lawVectors===3375],
 ["grid n4 1296 laws",stats[1].lawVectors===1296],
 ["nonempty null grids",stats.every(s=>s.nullVectors>0)],
 ["all outcome masses normalised",stats.every(s=>s.normalised===s.nullVectors)],
 ["all full expectations <=1",stats.every(s=>s.expectationFull===s.nullVectors)],
 ["all half expectations <=1",stats.every(s=>s.expectationHalf===s.nullVectors)],
 ["all fixed-mixture expectations <=1",stats.every(s=>s.expectationMixture===s.nullVectors)],
 ["all full tails <=1/4",stats.every(s=>s.tailFull===s.nullVectors)],
 ["all half tails <=1/4",stats.every(s=>s.tailHalf===s.nullVectors)],
 ["all mixture tails <=1/4",stats.every(s=>s.tailMixture===s.nullVectors)],
 ["direct product matches enumeration",stats.every(s=>s.productCrossCheck===s.nullVectors)],
 ["nontrivial null rejection",stats.some(s=>s.nonzeroNullTailFull>0)&&stats.some(s=>s.nonzeroNullTailHalf>0)&&stats.some(s=>s.nonzeroNullTailMixture>0)],
 ["all 4 exact all-ties thresholds and predecessors",thresholds.every(t=>t.pass)]
 ].map(([name,pass])=>({name,pass}));
 return {stats,thresholds,checks,passed:checks.filter(c=>c.pass).length,total:checks.length,all_pass:checks.every(c=>c.pass),execution_authorized:false}
}
