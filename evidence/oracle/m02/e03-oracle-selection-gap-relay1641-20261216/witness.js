function witness(){
 const checks=[];function check(name,condition){checks.push({name,pass:!!condition});if(!condition)throw Error(name)}
 function bounds(v,k){
  const s=v[k],others=v.filter((_,i)=>i!==k);
  return {selected:[+(s==="P"),+(s!=="F")],opportunity:[+v.includes("P"),+v.some(x=>x!=="F")],gap:[+(s==="F"&&others.includes("P")),+(s!=="P"&&others.some(x=>x!=="F"))]};
 }
 function completions(v){return v.reduce((acc,x)=>acc.flatMap(a=>(x==="U"?[0,1]:[+(x==="P")]).map(y=>[...a,y])),[[]])}
 function oracle(v,k){const rows=completions(v).map(a=>{let s=a[k],o=Math.max(...a);return {selected:s,opportunity:o,gap:o-s}});let b={};for(const key of ["selected","opportunity","gap"]){const values=rows.map(r=>r[key]);b[key]=[Math.min(...values),Math.max(...values)]}return {bounds:b,n:rows.length}}
 const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 check("P chosen, U alternative",eq(bounds(["P","U"],0),{selected:[1,1],opportunity:[1,1],gap:[0,0]}));
 check("F chosen, U alternative",eq(bounds(["F","U"],0),{selected:[0,0],opportunity:[0,1],gap:[0,1]}));
 check("U chosen, P alternative",eq(bounds(["U","P"],0),{selected:[0,1],opportunity:[1,1],gap:[0,1]}));
 check("all F",eq(bounds(["F","F"],0),{selected:[0,0],opportunity:[0,0],gap:[0,0]}));
 check("F chosen, P alternative",eq(bounds(["F","P"],0),{selected:[0,0],opportunity:[1,1],gap:[1,1]}));
 check("single unknown candidate: selection loss zero",eq(bounds(["U"],0),{selected:[0,1],opportunity:[0,1],gap:[0,0]}));
 const a=bounds(["F","P","F","F"],1),b=bounds(["F","P","F","F"],0);
 check("same oracle opportunity, opposite selected success",eq(a.opportunity,b.opportunity)&&a.selected[0]===1&&b.selected[0]===0&&a.gap[0]===0&&b.gap[0]===1);
 let states=0,expanded=0;
 for(let n=1;n<=4;n++){let vs=[[]];for(let i=0;i<n;i++)vs=vs.flatMap(v=>["P","F","U"].map(x=>[...v,x]));
  for(const v of vs)for(let k=0;k<n;k++){let o=oracle(v,k);states++;expanded+=o.n;if(!eq(bounds(v,k),o.bounds))throw Error(`bounds mismatch ${v} ${k}`)}}
 check("exhaustive formula parity",states===426&&expanded===1252);
 return {passed:checks.filter(c=>c.pass).length,total:checks.length,checks,states,expanded,example:{sameCandidates:["F","P","F","F"],selectorA:a,selectorB:b},runtime:"V8 scratch; deterministic fixture only"};
}
