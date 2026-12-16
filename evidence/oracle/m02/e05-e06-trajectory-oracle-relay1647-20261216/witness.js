function witness(){
  const nodes=["A","B","C","D","E","F"];
  const graph={A:[],B:["A"],C:[],D:["B","C"],E:["C"],F:["D","E"]};
  const oracle=(a)=>({A:"A@"+a,B:"B(A@"+a+")",C:"C@1",D:"D(B(A@"+a+"),C@1)",E:"E(C@1)",F:"F(D(B(A@"+a+"),C@1),E(C@1))"});
  const affected=new Set(["A"]);
  for(let n=0;n<nodes.length;n++)for(const id of nodes)if(graph[id].some(dep=>affected.has(dep)))affected.add(id);
  const assertions=[];
  function check(name,condition){assertions.push({name,pass:!!condition});if(!condition)throw Error(name);}
  const initial=["A","B","C","D","E","F"],goodReplan=["A","B","D","F"];
  const configurations={
    clean:{initial,replan:goodReplan},
    excess:{initial,replan:initial},
    premature:{initial,replan:["F","A","B","D","F"]},
    missingInitially:{initial:["B",...initial],replan:goodReplan},
    independentReorder:{initial:["C","A","B","D","E","F"],replan:goodReplan},
    omitted:{initial,replan:["A","B","D"]},
  };
  function run(config){
    let a=1;const store={},events=[];let phase="initial";
    function step(id){
      const truth=oracle(a);
      const inputs=Object.fromEntries(graph[id].map(dep=>[dep,store[dep]??null]));
      const missing=graph[id].filter(dep=>inputs[dep]===null);
      const stale=graph[id].filter(dep=>inputs[dep]!==null&&inputs[dep]!==truth[dep]);
      const value=graph[id].length===0?id+"@"+(id==="A"?a:1):id+"("+Object.values(inputs).map(x=>x??"NULL").join(",")+")";
      const unexpectedRecompute=phase==="replan"&&!affected.has(id);
      store[id]=value;
      events.push({phase,id,inputs,expectedInputs:Object.fromEntries(graph[id].map(dep=>[dep,truth[dep]])),missing,stale,value,expectedValue:truth[id],unexpectedRecompute});
    }
    for(const id of config.initial)step(id);
    const before=Object.fromEntries(nodes.map(n=>[n,store[n]??null]));
    events.push({phase:"incident",root:"A",beforeRevision:a,afterRevision:2});
    a=2;phase="replan";
    for(const id of config.replan)step(id);
    const after=Object.fromEntries(nodes.map(n=>[n,store[n]??null]));
    const work=events.filter(e=>e.phase!=="incident");
    return {config,before,after,events,finalValid:JSON.stringify(after)===JSON.stringify(oracle(a)),dependenciesValid:work.every(e=>e.missing.length===0&&e.stale.length===0&&e.value===e.expectedValue),extraCount:work.filter(e=>e.unexpectedRecompute).length,workCount:work.length};
  }
  const scenarios=Object.fromEntries(Object.entries(configurations).map(([k,v])=>[k,run(v)]));
  const {clean,excess,premature,missingInitially,independentReorder,omitted}=scenarios;
  check("exact closure",JSON.stringify([...affected].sort())===JSON.stringify(["A","B","D","F"]));
  check("clean before and after valid",JSON.stringify(clean.before)===JSON.stringify(oracle(1))&&clean.finalValid&&clean.dependenciesValid&&clean.extraCount===0&&clean.workCount===10);
  check("four final snapshots indistinguishable",[clean,excess,premature,missingInitially].every(r=>r.finalValid&&JSON.stringify(r.after)===JSON.stringify(clean.after)));
  check("premature stale input",!premature.dependenciesValid&&premature.events.some(e=>e.phase==="replan"&&e.id==="F"&&JSON.stringify(e.stale)===JSON.stringify(["D"])));
  check("missing initial input",!missingInitially.dependenciesValid&&missingInitially.events.some(e=>e.phase==="initial"&&e.id==="B"&&JSON.stringify(e.missing)===JSON.stringify(["A"])));
  check("needless work separate diagnostic",excess.dependenciesValid&&excess.extraCount===2&&excess.workCount===12&&excess.events.filter(e=>e.unexpectedRecompute).map(e=>e.id).join(",")==="C,E");
  check("independent reorder accepted",independentReorder.finalValid&&independentReorder.dependenciesValid&&independentReorder.extraCount===0);
  check("omitted final recomputation detected",!omitted.finalValid&&omitted.after.F!==oracle(2).F);
  check("output independent of counts",new Set([clean.workCount,excess.workCount,premature.workCount,missingInitially.workCount]).size===3&&clean.after.F===excess.after.F);
  check("trace completeness",Object.values(scenarios).every(r=>r.events.length===r.config.initial.length+r.config.replan.length+1&&r.events.filter(e=>e.phase==="incident").length===1&&r.events.filter(e=>e.phase!=="incident").every(e=>typeof e.value==="string"&&Object.keys(e.inputs).length===graph[e.id].length)));
  return {graph,affected:[...affected],expectedBefore:oracle(1),expectedAfter:oracle(2),assertions,scenarios};
}
