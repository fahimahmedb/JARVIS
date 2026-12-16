function witness() {
  const cases={P:["B1"],R:["A2"],Z:[]};
  const assertions=[];
  function check(name,condition){assertions.push({name,pass:!!condition});if(!condition)throw Error(name);}
  function run(mode,successes,budget=10,flatPrefix=2){
    const ledger=[], checked=[], choices=[];
    let spent=0;
    function pay(events) {
      const total=events.reduce((a,e)=>a+e.cost,0);
      if(spent+total>budget)return false;
      for(const e of events){ledger.push(e);spent+=e.cost;}
      return true;
    }
    function evaluate(leaf){checked.push({leaf,success:successes.includes(leaf)});}
    if(mode==="flat"){
      for(const leaf of ["A1","B1","A2","B2"]){
        if(!pay([{kind:"prefix",id:leaf[0],cost:flatPrefix},{kind:"leaf",id:leaf,cost:1},{kind:"check",id:leaf,cost:1}]))break;
        choices.push(leaf);evaluate(leaf);
      }
    } else {
      if(pay([{kind:"prefix",id:"A",cost:2},{kind:"prefix",id:"B",cost:2}])){
        choices.push("A"); // priority fixed before outcome lookup
        for(const leaf of ["A1","A2"]){
          if(!pay([{kind:"leaf",id:leaf,cost:1},{kind:"check",id:leaf,cost:1}]))break;
          evaluate(leaf);
        }
      }
    }
    return {mode,budget,spent,ledger,choices,checked,success:checked.some(x=>x.success)};
  }
  const scenarios=Object.fromEntries(Object.entries(cases).map(([id,truth])=>[id,{flat:run("flat",truth),tree:run("tree",truth)}]));
  const all=Object.values(scenarios).flatMap(Object.values);
  check("nominal 2 checks and 8 credits",all.every(r=>r.checked.length===2&&r.spent===8));
  check("P winner pruned",scenarios.P.flat.success&&!scenarios.P.tree.success);
  check("R reuse improves search coverage",!scenarios.R.flat.success&&scenarios.R.tree.success);
  check("Z both fail",!scenarios.Z.flat.success&&!scenarios.Z.tree.success);
  check("budget respected",all.every(r=>r.spent<=r.budget));
  check("tree charges rejected prefix",Object.values(scenarios).every(({tree})=>tree.ledger.some(e=>e.kind==="prefix"&&e.id==="B"&&e.cost===2)&&!tree.checked.some(e=>e.leaf[0]==="B")));
  check("ledger reconstructs spend",all.every(r=>r.ledger.reduce((a,e)=>a+e.cost,0)===r.spent));
  check("choices outcome invariant",Object.values(scenarios).every(({flat,tree})=>JSON.stringify(flat.choices)===JSON.stringify(scenarios.Z.flat.choices)&&JSON.stringify(tree.choices)===JSON.stringify(scenarios.Z.tree.choices)));
  const tight=[run("flat",cases.P,7),run("tree",cases.P,7)];
  check("tight budget stop",tight.every(r=>r.spent<=7&&r.checked.length===1));
  const unequal=[run("flat",cases.P,10,3),run("tree",cases.P,10)];
  check("equal checks unequal spend",unequal.every(r=>r.checked.length===2)&&unequal[0].spent===10&&unequal[1].spent===8);
  check("unique leaf checks",[...all,...tight,...unequal].every(r=>new Set(r.checked.map(e=>e.leaf)).size===r.checked.length));
  return {assertions,scenarios,tight,unequal};
}
