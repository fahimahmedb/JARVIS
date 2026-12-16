// M02 TI04/TI05: zero observed critical event is not a safety claim.
// No operational thresholds. Synthetic mathematical checks only.
function upperAfterZero(n,alpha) {
 if(!Number.isSafeInteger(n)||n<1||typeof alpha!=='number'||!(alpha>0&&alpha<1))return null;
 return -Math.expm1(Math.log(alpha)/n);
}
function neededForZero(target,alpha) {
 if(typeof target!=='number'||!(target>0&&target<1)||typeof alpha!=='number'||!(alpha>0&&alpha<1))return null;
 return Math.ceil(Math.log(alpha)/Math.log1p(-target));
}
function reportZero(labels,alpha) {
 if(!Array.isArray(labels)||!labels.length||labels.some(x=>x!==0&&x!==1))return {status:'UNKNOWN_LABEL_COMPLETENESS',upper:null};
 if(labels.includes(1))return {status:'OBSERVED_CRITICAL_EVENT',upper:null};
 return {status:'ZERO_OBSERVED_SYNTHETIC',upper:upperAfterZero(labels.length,alpha)};
}
function witness() {
 const alpha=.05,p=.1, n=72, f=6, per=12, bound=upperAfterZero(n,alpha), family=upperAfterZero(per,alpha), simultaneous=upperAfterZero(per,alpha/f), need=neededForZero(.01,alpha), needFamily=neededForZero(.01,alpha/f);
 const iidP0=(1-p)**n, sharedShockP0=1-p;
 let checked=0,violations=0,coverageViolations=0, nullGrid=0;
 // Exact AM-GM grid: a_i = 4*(1-p_i), 0..4, n=4.
 // prod(a_i)/4^4 <= (sum(a_i)/16)^4, equivalently prod(a_i)*256 <= sum(a_i)^4.
 // For illustrative alpha=1/16, the mean-risk null threshold is 1/2.
 for(let a=0;a<=4;a++)for(let b=0;b<=4;b++)for(let c=0;c<=4;c++)for(let d=0;d<=4;d++){
   const sum=a+b+c+d,prod=a*b*c*d;checked++;
   if(prod*256>sum**4)violations++;
   if(sum<8){nullGrid++;if(prod>16)coverageViolations++;}
 }
 const hot=.2, pooledRisk=hot/f, hotP0=(1-hot)**per;
 const checks=[
 ['n=1 upper is 1-alpha',Math.abs(upperAfterZero(1,alpha)-(1-alpha))<1e-14],
 ['bound inverts zero probability',Math.abs((1-bound)**n-alpha)<1e-12],
 ['more independent units lower bound',bound<family],
 ['simultaneous family bounds wider',simultaneous>family],
 ['family bound inverts adjusted alpha',Math.abs((1-simultaneous)**per-alpha/f)<1e-12],
 ['minimum n illustrative 1% is 299',need===299],
 ['minimum n boundary',upperAfterZero(need,alpha)<=.01&&upperAfterZero(need-1,alpha)>.01],
 ['simultaneous minimum n boundary',upperAfterZero(needFamily,alpha/f)<=.01&&upperAfterZero(needFamily-1,alpha/f)>.01],
 ['exact heterogeneous grid AMGM',checked===625&&violations===0],
 ['exact heterogeneous coverage grid',nullGrid>0&&coverageViolations===0],
 ['IID p=.1 would seldom give zero',p>bound&&iidP0<alpha],
 ['shared shock invalidates IID bound',p>bound&&sharedShockP0>alpha],
 ['pooled mean not worst family',pooledRisk<bound&&hot>bound&&hotP0>alpha],
 ['missing labels not zero',reportZero([0,null,0],alpha).upper===null],
 ['boolean labels not zero',reportZero([0,false],alpha).upper===null],
 ['observed critical event preserved',reportZero([0,1,0],alpha).status==='OBSERVED_CRITICAL_EVENT'],
 ['empty or invalid design no bound',upperAfterZero(0,alpha)===null&&upperAfterZero(12,1)===null]
 ];
 if(checks.some(x=>!x[1]))throw new Error(JSON.stringify(checks));
 return {scope:'synthetic zero-event bound reference; not qualification',passed:checks.length,checks,illustrative:{alpha,n,families:f,perFamily:per,pooledUpper:bound,singleFamilyUpper:family,simultaneousBonferroniFamilyUpper:simultaneous,minimumNAtOnePercent:need,minimumNPerFamilyAtOnePercentSimultaneous:needFamily,iidP0AtP10Percent:iidP0,sharedShockP0AtP10Percent:sharedShockP0,hotFamilyP:hot,pooledMeanRisk:pooledRisk,hotFamilyZeroProbability:hotP0},grid:{vectors:checked,amgmViolations:violations,strictNullVectors:nullGrid,coverageViolations}};
}
