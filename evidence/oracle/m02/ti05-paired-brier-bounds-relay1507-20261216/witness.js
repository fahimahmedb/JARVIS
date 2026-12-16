function witness() {
  const tests = [];
  function assert(name, ok) {
    if (!ok) throw Error(name);
    tests.push(name);
  }
  function eq(a,b) { return JSON.stringify(a) === JSON.stringify(b); }
  const sq = (p,y) => (p-4*y)**2;
  const row = (id,a,b,y,event="E") => ({id,a,b,y,event});
  function bounds(rows,event) {
    if (typeof event !== "string" || !event.trim() || !Array.isArray(rows) || !rows.length) throw Error("domain");
    const seen = new Set();
    let al=0,au=0,bl=0,bu=0,dl=0,du=0;
    for (const r of rows) {
      if (!r || typeof r.id!=="string" || !r.id.trim() || seen.has(r.id) || r.event!==event ||
          ![r.a,r.b].every(p=>Number.isInteger(p)&&p>=0&&p<=4) || ![0,1,null].includes(r.y)) throw Error("row domain");
      seen.add(r.id);
      const ys=r.y===null?[0,1]:[r.y];
      const A=ys.map(y=>sq(r.a,y)), B=ys.map(y=>sq(r.b,y)), D=A.map((x,i)=>x-B[i]);
      al+=Math.min(...A);au+=Math.max(...A);
      bl+=Math.min(...B);bu+=Math.max(...B);
      dl+=Math.min(...D);du+=Math.max(...D);
    }
    return {den:16*rows.length,A:[al,au],B:[bl,bu],marginal:[al-bu,au-bl],paired:[dl,du]};
  }
  function enumerated(rows) {
    const values=[];
    function walk(i,sum) {
      if(i===rows.length){values.push(sum);return;}
      const r=rows[i];
      for(const y of r.y===null?[0,1]:[r.y]) walk(i+1,sum+sq(r.a,y)-sq(r.b,y));
    }
    walk(0,0);
    return [Math.min(...values),Math.max(...values)];
  }
  const example=[row("1",0,2,0),row("2",1,1,null)];
  const ex=bounds(example,"E");
  assert("overlap_exact",eq(ex,{den:32,A:[1,9],B:[5,13],marginal:[-12,4],paired:[-4,-4]}));
  assert("overlap_not_ambiguous_paired",ex.A[1]>=ex.B[0]&&ex.paired[1]<0&&ex.marginal[0]<0&&ex.marginal[1]>0);
  assert("sign_reversal_possible",eq(bounds([row("1",0,4,null)],"E").paired,[-16,16]));
  assert("equal_forecasts_zero",eq(bounds([row("1",1,1,null),row("2",3,3,1)],"E").paired,[0,0]));
  assert("complete_point",eq(bounds([row("1",0,2,0),row("2",3,4,1)],"E").paired,[-3,-3]));
  assert("permutation",eq(bounds(example.slice().reverse(),"E"),ex));
  const swap=bounds(example.map(r=>({...r,a:r.b,b:r.a})),"E");
  assert("swap_antisymmetry",eq(swap.paired,[-ex.paired[1],-ex.paired[0]]));
  let n=0,strict=0,exact=0,inclusion=0;
  const configurations=[];
  for(let a=0;a<=4;a++)for(let b=0;b<=4;b++)for(const y of [0,1,null])configurations.push({a,b,y});
  for(const x of configurations)for(const y of configurations){
    const rs=[{id:"1",event:"E",...x},{id:"2",event:"E",...y}];
    const v=bounds(rs,"E");n++;
    if(eq(v.paired,enumerated(rs)))exact++;
    if(v.marginal[0]<=v.paired[0]&&v.paired[1]<=v.marginal[1])inclusion++;
    if(v.marginal[0]<v.paired[0]||v.paired[1]<v.marginal[1])strict++;
  }
  assert("all_5625_configurations",n===5625);
  assert("all_joint_extrema",exact===n);
  assert("all_marginal_inclusions",inclusion===n);
  assert("strict_improvement_exists",strict>0);
  const invalid=[
    ["empty",[],"E"],
    ["missing_id",[{a:0,b:1,y:null,event:"E"}],"E"],
    ["duplicate_id",[row("1",0,1,0),row("1",1,2,null)],"E"],
    ["missing_probability",[row("1",undefined,1,null)],"E"],
    ["off_grid",[row("1",1.5,1,null)],"E"],
    ["out_of_range",[row("1",5,1,null)],"E"],
    ["bad_label",[row("1",1,1,2)],"E"],
    ["missing_label",[row("1",1,1,undefined)],"E"],
    ["missing_common_event",[row("1",1,1,null)],undefined],
    ["different_event",[row("1",1,1,null,"X")],"E"]
  ];
  for(const [name,rs,e] of invalid){
    let rejected=false;try{bounds(rs,e);}catch(err){rejected=true;}
    assert("reject_"+name,rejected);
  }
  return {status:"PASS_SCOPE_TI05_PAIRED_BRIER_ARITHMETIC",assertions:tests.length,tests,configurations:n,exact,inclusion,strict,example:ex,environment:"ECMAScript V8 scratch; integer arithmetic; no product execution",qualification:"UNKNOWN",adoption:"PARK",C2:"STOP/NON_EXECUTED"};
}
