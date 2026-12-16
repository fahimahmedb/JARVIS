// M02 TI07: prospective synthetic numerical witness only; no real corpus.
// Frozen controls below. Run witness() in a local JS interpreter.
// Two-way single-measure ICC: absolute agreement A, consistency C.
// No threshold, sampling model, confidence interval or product policy selected.
function icc(rows) {
  if (!Array.isArray(rows) || rows.length < 2 || rows.some(r => !Array.isArray(r) || r.length !== 2 || r.some(x => typeof x !== 'number' || !Number.isFinite(x)))) return null;
  const n=rows.length,k=2,mean=a=>a.reduce((s,v)=>s+v,0)/a.length;
  const rm=rows.map(mean), cm=[mean(rows.map(r=>r[0])),mean(rows.map(r=>r[1]))],g=mean(rm);
  const MSR=k*rm.reduce((s,x)=>s+(x-g)**2,0)/(n-1);
  const MSC=n*cm.reduce((s,x)=>s+(x-g)**2,0)/(k-1);
  const MSE=rows.reduce((s,r,i)=>s+r.reduce((t,x,j)=>t+(x-rm[i]-cm[j]+g)**2,0),0)/((n-1)*(k-1));
  const A=MSR+(k-1)*MSE+k*(MSC-MSE)/n,C=MSR+(k-1)*MSE;
  if (![MSR,MSC,MSE,A,C].every(Number.isFinite)) return null;
  return {n,MSR,MSC,MSE,absolute:A>0?(MSR-MSE)/A:null,consistency:C>0?(MSR-MSE)/C:null,meanDifference:cm[1]-cm[0]};
}
function witness() {
  const close=(a,b)=>typeof a==='number'&&Math.abs(a-b)<1e-12;
  const same=[[0,0],[1,1],[2,2],[3,3]],shift=[[0,2],[1,3],[2,4],[3,5]],high=shift.map(r=>r.map(x=>x+20)),all=shift.concat(high);
  const p=icc(same),a=icc(shift),b=icc(high),pool=icc(all),constant=icc([[1,1],[1,1]]),offsetConstant=icc([[1,3],[1,3]]);
  const swap=icc(shift.map(r=>[r[1],r[0]])),scale=icc(shift.map(r=>r.map(x=>10*x+7)));
  const checks=[
    ['variable perfect absolute',close(p.absolute,1)],
    ['variable perfect consistency',close(p.consistency,1)],
    ['systematic offset absolute exact 5/11',close(a.absolute,5/11)],
    ['systematic offset consistency exact 1',close(a.consistency,1)],
    ['mean offset observed 2',close(a.meanDifference,2)],
    ['same offset high family absolute 5/11',close(b.absolute,5/11)],
    ['pool absolute exact 405/412',close(pool.absolute,405/412)],
    ['pool consistency 1',close(pool.consistency,1)],
    ['pool masks weaker within-family absolute agreement',pool.absolute>a.absolute&&pool.absolute>b.absolute],
    ['constant perfect point undefined',constant.absolute===null&&constant.consistency===null],
    ['constant offset absolute zero consistency undefined',close(offsetConstant.absolute,0)&&offsetConstant.consistency===null],
    ['swap preserves agreement reverses difference',close(swap.absolute,a.absolute)&&close(swap.consistency,a.consistency)&&close(swap.meanDifference,-2)],
    ['positive affine transform preserves ICC',close(scale.absolute,a.absolute)&&close(scale.consistency,a.consistency)],
    ['missing row invalid',icc([[0,1],[2]])===null],
    ['nonfinite invalid',icc([[0,1],[2,Infinity]])===null],
    ['too few rows invalid',icc([[0,1]])===null]
  ];
  if(checks.some(x=>!x[1]))throw new Error(JSON.stringify(checks));
  return {scope:'synthetic point reference',passed:checks.length,checks,results:{perfect:p,shift:a,high:b,pooled:pool,constant,offsetConstant,swap,scale}};
}
