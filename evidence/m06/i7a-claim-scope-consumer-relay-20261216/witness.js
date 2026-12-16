function run(){
  const ev=(project,version,value,scopeVerified=true)=>({project,version,key:"a",value,scopeVerified,bound:true,source:"same-synthetic-document"});
  const old=ev("A","v1",1);
  const current=ev("A","v2",1);
  const expect=(evidence,truth,joint)=>({evidence,truth,joint});
  const cases=[
    {name:"historical_positive",project:"A",version:"v1",oracle:1,rows:[old],expected:expect("SUPPORT","TRUE",true)},
    {name:"current_unknown_same_receipt",project:"A",version:"v2",oracle:null,rows:[old],expected:expect("MISSING","UNKNOWN",false)},
    {name:"current_true_same_historical_receipt",project:"A",version:"v2",oracle:1,rows:[old],expected:expect("MISSING","TRUE",false)},
    {name:"current_false_same_historical_receipt",project:"A",version:"v2",oracle:0,rows:[old],expected:expect("MISSING","FALSE",false)},
    {name:"current_positive_new_scope_same_document",project:"A",version:"v2",oracle:1,rows:[current],expected:expect("SUPPORT","TRUE",true)},
    {name:"other_project_same_version",project:"B",version:"v1",oracle:null,rows:[old],expected:expect("MISSING","UNKNOWN",false)},
    {name:"same_context_conflict",project:"A",version:"v2",oracle:1,rows:[current,ev("A","v2",0)],expected:expect("CONFLICT","TRUE",false)},
    {name:"different_verified_context_not_current_conflict",project:"A",version:"v2",oracle:1,rows:[current,ev("A","v1",0)],expected:expect("SUPPORT","TRUE",true)},
    {name:"unestablished_context_possible_conflict",project:"A",version:"v2",oracle:1,rows:[current,ev("A","v1",0,false)],expected:expect("UNKNOWN_SCOPE","TRUE",false)}
  ];
  function classify(c){
    const relevant=c.rows.filter(r=>r.key==="a"&&r.bound);
    const applicable=relevant.filter(r=>r.scopeVerified===true&&r.project===c.project&&r.version===c.version);
    const values=new Set(applicable.map(r=>r.value));
    const truth=c.oracle===null?"UNKNOWN":c.oracle===1?"TRUE":"FALSE";
    const evidence=relevant.some(r=>r.scopeVerified!==true)?"UNKNOWN_SCOPE":values.size===0?"MISSING":values.size===2?"CONFLICT":values.has(1)?"SUPPORT":"CONTRADICT";
    return {evidence,truth,joint:evidence==="SUPPORT"&&truth==="TRUE"};
  }
  const before=JSON.stringify(cases);
  const results=cases.map(c=>{const actual=classify(c);return {name:c.name,actual,expected:c.expected,pass:JSON.stringify(actual)===JSON.stringify(c.expected)}});
  const extra={identicalEvidenceOppositeTruth:JSON.stringify(cases[2].rows)===JSON.stringify(cases[3].rows)&&results[2].actual.truth==="TRUE"&&results[3].actual.truth==="FALSE",sameDocumentNewScope:old.source===current.source&&results[1].actual.joint===false&&results[4].actual.joint===true,inputsPreserved:before===JSON.stringify(cases)};
  return {status:results.every(r=>r.pass)&&Object.values(extra).every(Boolean)?"PASS_SCOPE_DEV":"FAIL",pass:results.filter(r=>r.pass).length,total:results.length,results,extra,scope:"finite stipulated project/version-specific propositions; no general semantic oracle, no actual source, access, learning or product qualification"};
}
