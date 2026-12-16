function witness(){
const ids=["a","b","c","d","e","f"], mk=(v,c)=>ids.map((id,i)=>({id,v:v[i],cpu:c[i]}));
const a=mk("PPFFTF",[2,3,5,4,6,4]),b=mk("PPPFTF",[2,3,8,7,12,8]),c=mk("PPPFTF",[2,3,9,8,12,9]),d=mk("PPPFTF",[1,2,4,4,6,3]);
function summarize(rows,cap){
 if(rows.length!==ids.length||new Set(rows.map(r=>r.id)).size!==ids.length||rows.some(r=>!ids.includes(r.id)||!["P","F","T","U"].includes(r.v)||r.cpu!==null&&(!Number.isFinite(r.cpu)||r.cpu<0||r.cpu>cap)))return null;
 const p=rows.filter(r=>r.v==="P").length,u=rows.filter(r=>r.v==="U").length,n=rows.length,cpu=rows.some(r=>r.cpu===null)?null:rows.reduce((s,r)=>s+r.cpu,0);
 return {p,u,n,bounds:[p/n,(p+u)/n],cpu,mean:cpu>0&&u===0?p/cpu:null};
}
function compare(x,y){
 if(!x||!y)return null;
 const deltaCPU=x.cpu===null||y.cpu===null?null:y.cpu-x.cpu,deltaP=x.u||y.u?null:y.p-x.p;
 return {deltaCPU,deltaP,deltaRate:deltaP===null?null:deltaP/x.n,marginal:deltaCPU>0&&deltaP!==null?deltaP/deltaCPU:null};
}
const A=summarize(a,6),B=summarize(b,12),C=summarize(c,12),D=summarize(d,12);
const ab=compare(A,B),bc=compare(B,C),ad=compare(A,D),eq=compare(A,summarize(mk("PPPFTF",[2,3,5,4,6,4]),12));
const u=summarize(mk("PPUFTF",[2,3,8,7,12,8]),12),missing=summarize(mk("PPPFTF",[2,3,null,7,12,8]),12);
const cases=[
["nominal",A.p===2&&A.cpu===24&&B.p===3&&B.cpu===40&&ab.deltaRate===1/6&&ab.deltaCPU===16&&ab.marginal===1/16&&A.mean===1/12&&B.mean===3/40&&B.mean<A.mean],
["plateau",bc.deltaCPU===3&&bc.deltaP===0&&bc.marginal===0],
["less_cost",ad.deltaCPU===-4&&ad.deltaP===1&&ad.marginal===null],
["equal_cost",eq.deltaCPU===0&&eq.deltaP===1&&eq.marginal===null],
["unknown",u.bounds[0]===2/6&&u.bounds[1]===3/6&&u.mean===null&&compare(A,u).marginal===null],
["missing_cost",missing.cpu===null&&compare(A,missing).marginal===null],
["duplicate",summarize([...a.slice(0,5),a[0]],6)===null],
["substitute",summarize([...a.slice(0,5),{id:"g",v:"P",cpu:1}],6)===null],
["cap",summarize(mk("PPFFTF",[2,3,5,4,7,4]),6)===null],
["negative",summarize(mk("PPFFTF",[-1,3,5,4,6,4]),6)===null],
["nonfinite",summarize(mk("PPFFTF",[Infinity,3,5,4,6,4]),6)===null],
["permutation",JSON.stringify(A)===JSON.stringify(summarize([...a].reverse(),6))]
];
return {cases:cases.map(([id,pass])=>({id,pass})),passed:cases.filter(x=>x[1]).length,total:cases.length,fixtures:{a,b,c,d},A,B,C,D,ab,bc,ad,eq,u,missing};
}
