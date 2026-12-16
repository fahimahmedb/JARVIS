function run(){
  const fixed=[["A",48,52,30,35],["B",55,57,40,45],["C",42,45,38,40],["K",40,40,45,45],["K2",40,40,45,45],["M",46,47,25,28]];
  const baseline=["A","B","M"];
  const before=JSON.stringify(fixed);
  const eq=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  const sort=x=>[...x].sort();
  const scenarios=[];
  const add=(id,outcome,eligible,option,expected)=>scenarios.push({id,outcome,eligible,option,expected:sort(expected)});
  for(let n=39;n<=50;n++)add("E",n,n>=40,["E",n,n,15,20],n<40?baseline:n<47?["A","B","E","M"]:["A","B","E"]);
  for(let n=44;n<=50;n++)add("F",n,n<=45,["F",46,50,n,n],n===44?["A","B","F","M"]:baseline);
  for(const n of [0,39,40,46,47,51,52,56,57,100])add("I",n,n>=40,["I",n,n,20,25],n<40?baseline:n<47?["A","B","I","M"]:n<52?["A","B","I"]:n<57?["B","I"]:["I"]);
  add("J","CDI",true,["J",60,65,15,20],["J"]);add("J","CDD",false,["J",60,65,15,20],baseline);
  add("N",true,true,["N",50,55,20,25],["A","B","N"]);add("N",false,false,["N",50,55,20,25],baseline);
  function frontier(options){
    const dominates=(a,b)=>a[1]>=b[2]&&a[4]<=b[3]&&(a[1]>b[2]||a[4]<b[3]);
    return sort(options.filter(b=>!options.some(a=>a[0]!==b[0]&&dominates(a,b))).map(x=>x[0]));
  }
  function evaluateEligibility({id,outcome,option}){
    if(id==="J")return outcome==="CDI";
    if(id==="N")return outcome===true;
    return option[1]>=40&&option[4]<=45;
  }
  const rows=scenarios.map(s=>{
    const eligible=evaluateEligibility(s);
    const actual=frontier(eligible?[...fixed,s.option]:fixed);
    return {id:s.id,outcome:s.outcome,eligible,expectedEligible:s.eligible,frontier:actual,expected:s.expected,removed:baseline.filter(x=>!actual.includes(x)),changed:!eq(actual,baseline),pass:eligible===s.eligible&&eq(actual,s.expected)};
  });
  const joint=frontier([...fixed,["J",60,65,15,20],["F",46,50,44,44]]);
  const maxima=Object.fromEntries(["E","F","I","J","N"].map(id=>[id,Math.max(...rows.filter(r=>r.id===id).map(r=>r.removed.length))]));
  const checks={
    baseline:eq(frontier(fixed),baseline),
    scenarioCount:rows.length===33,
    allConditionalRows:rows.every(r=>r.pass),
    maxRemoval:eq(maxima,{E:1,F:0,I:3,J:3,N:1}),
    f45EligibleNoChange:rows.some(r=>r.id==="F"&&r.outcome===45&&r.eligible&&!r.changed),
    nonadditive:eq(joint,["J"])&&rows.some(r=>r.id==="F"&&r.outcome===44&&r.frontier.includes("F")),
    noMutation:before===JSON.stringify(fixed)
  };
  return {status:Object.values(checks).every(Boolean)?"PASS_SCOPE_DEV":"FAIL",pass:rows.filter(r=>r.pass).length,total:rows.length,joint:{frontier:joint,expected:["J"],pass:eq(joint,["J"])},maxima,checks,rows,scope:"conditional synthetic single-field resolutions; no probabilities, query cost, real evidence or model evaluation"};
}
