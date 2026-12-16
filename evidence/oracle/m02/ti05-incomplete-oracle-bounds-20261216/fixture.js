function fixture() {
  const tests=[];
  function check(name, actual, expected){const pass=JSON.stringify(actual)===JSON.stringify(expected);tests.push({name,actual,expected,pass});}
  // All counts are for a fixed set of assignments. Null labels are unresolved, not false.
  function risk(labels) {
    if(!Array.isArray(labels)||labels.some(x=>x!==null&&x!==0&&x!==1)) return null;
    const n=labels.length, e=labels.filter(x=>x===1).length, u=labels.filter(x=>x===null).length;
    return n===0?null:{low:e,high:e+u,den:n,qualified:u===0};
  }
  // One fixed binary event; p is an integer in tenths. Return exact integer numerator over 100*n.
  function brier(rows){
    if(!Array.isArray(rows)||!rows.length||rows.some(r=>!Array.isArray(r)||r.length!==2||!Number.isInteger(r[0])||r[0]<0||r[0]>10||![0,1,null].includes(r[1])))return null;
    let low=0,high=0,missing=0;
    for(const [p,y] of rows){
      const a=p*p,b=(10-p)*(10-p);
      if(y===null){low+=Math.min(a,b);high+=Math.max(a,b);missing++;}
      else {low+=y===0?a:b;high+=y===0?a:b;}
    }
    return {low,high,den:100*rows.length,qualified:missing===0};
  }
  function completions(labels) {
    const j=labels.indexOf(null);
    if(j===-1)return [labels];
    return [0,1].flatMap(v=>completions(labels.map((x,i)=>i===j?v:x)));
  }
  const labels=[1,0,null];
  check("risk_bounds_missing_answer_label",risk(labels),{low:1,high:2,den:3,qualified:false});
  check("risk_bounds_match_all_label_completions",completions(labels).map(x=>x.reduce((s,t)=>s+t,0)),[1,2]);
  check("zero_answers_undefined",risk([]),null);
  check("invalid_boolean_not_binary_label",risk([true]),null);
  check("complete_oracle_point",risk([1,0,0]),{low:1,high:1,den:3,qualified:true});
  const A=[0,null,null], B=[1,0,0];
  const differences=completions(A).map(x=>x.reduce((s,t)=>s+t,0)-B.reduce((s,t)=>s+t,0));
  check("complete_case_ranking_not_identified", [Math.min(...differences),Math.max(...differences)],[-1,1]);
  const rows=[[9,1],[8,0],[2,null],[5,null]];
  check("brier_missing_labels_fixed_probability_event",brier(rows),{low:94,high:154,den:400,qualified:false});
  const sums=completions(rows.map(r=>r[1])).map(ys=>rows.reduce((s,r,i)=>s+(r[0]-10*ys[i])**2,0));
  check("brier_bounds_match_exhaustive_oracle", [Math.min(...sums),Math.max(...sums)],[94,154]);
  check("missing_probability_not_imputed",brier([[null,1]]),null);
  check("undefined_event_not_inferred_from_empty_rows",brier([]),null);
  check("equal_loss_missing_label_not_qualified",brier([[5,null]]),{low:25,high:25,den:100,qualified:false});
  check("complete_event_labels_point",brier([[9,1],[8,0]]),{low:65,high:65,den:200,qualified:true});
  return {runtime:"V8 code-mode scratch",count:tests.length,passed:tests.filter(t=>t.pass).length,tests};
}
