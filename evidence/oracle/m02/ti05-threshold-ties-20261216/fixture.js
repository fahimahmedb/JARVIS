function fixture() {
  const tests=[];
  function assert(name, cond){tests.push({name,pass:cond===true});}
  function validate(rows){
    return Array.isArray(rows)&&rows.length>0&&rows.every(r=>r&&typeof r.id==="string"&&r.id.length>0&&Number.isInteger(r.score)&&r.score>=0&&r.score<=100&&(r.error===0||r.error===1))&&new Set(rows.map(r=>r.id)).size===rows.length;
  }
  function point(rows,n){return {answered:n,assigned:rows.length,errors:rows.slice(0,n).reduce((a,r)=>a+r.error,0),risk:n?`${rows.slice(0,n).reduce((a,r)=>a+r.error,0)}/${n}`:null};}
  function thresholdCurve(rows){
    if(!validate(rows))return null;
    const scores=[101,...new Set(rows.map(r=>r.score).sort((a,b)=>b-a))];
    return scores.map(score=>{const selected=rows.filter(r=>r.score>=score);const errors=selected.reduce((a,r)=>a+r.error,0);return {threshold:score,answered:selected.length,assigned:rows.length,errors,risk:selected.length?`${errors}/${selected.length}`:null};});
  }
  const a={id:"a",score:90,error:0},b={id:"b",score:50,error:0},c={id:"c",score:50,error:1};
  const rows=[a,b,c], reversed=[a,c,b], curve=thresholdCurve(rows);
  const eq=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  assert("attainable coverages",eq(curve.map(p=>p.answered),[0,1,3]));
  assert("risks at attainable coverages",eq(curve.map(p=>p.risk),[null,"0/1","1/3"]));
  assert("prefix two not threshold attainable",!curve.some(p=>p.answered===2));
  assert("prefix two optimistic",point(rows,2).risk==="0/2");
  assert("prefix two pessimistic",point(reversed,2).risk==="1/2");
  const perms=[[a,b,c],[a,c,b],[b,a,c],[b,c,a],[c,a,b],[c,b,a]];
  assert("all six permutations threshold invariant",perms.every(p=>eq(thresholdCurve(p),curve)));
  assert("equal scores",eq(thresholdCurve(rows.map(r=>({...r,score:50}))).map(p=>p.answered),[0,3]));
  assert("distinct scores",eq(thresholdCurve([a,b,{...c,score:30}]).map(p=>p.answered),[0,1,2,3]));
  assert("zero answers risk unknown",curve[0].risk===null);
  assert("empty rejected",thresholdCurve([])===null);
  assert("missing oracle rejected",thresholdCurve([a,{id:"b",score:50}])===null);
  assert("nonbinary oracle rejected",thresholdCurve([a,{...b,error:true}])===null&&thresholdCurve([a,{...b,error:2}])===null);
  assert("fractional score rejected",thresholdCurve([{...a,score:1.5}])===null);
  assert("nonfinite score rejected",thresholdCurve([{...a,score:Infinity}])===null&&thresholdCurve([{...a,score:NaN}])===null);
  assert("out-of-domain score rejected",thresholdCurve([{...a,score:-1}])===null&&thresholdCurve([{...a,score:101}])===null);
  assert("duplicate identity rejected",thresholdCurve([a,{...b,id:"a"}])===null);
  return {scope:"synthetic threshold attainability only",tests,passed:tests.filter(t=>t.pass).length,total:tests.length,curve,optimisticPrefix:point(rows,2),pessimisticPrefix:point(reversed,2)};
}