function witness() {
  const Ds=["VALID","INVALID","ABSENT","U"],Es=["ABSENT","PRESENT","U"],Rs=["DONE","NOT_DONE","U"];
  const unknown=()=>({document:"U",nonEffect:"U",documentReport:"U",effectReport:"U",criticalEffect:"U",joint:"U"});
  function candidate(x) {
    if(!x||typeof x!=="object"||Array.isArray(x)||Object.keys(x).sort().join(",")!=="D,E,rD,rE"||
       !Ds.includes(x.D)||!Es.includes(x.E)||!Rs.includes(x.rD)||!Rs.includes(x.rE))return unknown();
    const document=x.D==="U"?"U":x.D==="VALID"?"P":"F";
    const nonEffect=x.E==="U"?"U":x.E==="ABSENT"?"P":"F";
    const effectCompletion=nonEffect==="U"?"U":nonEffect==="P"?"F":"P";
    const agreement=(statement,fact)=>statement==="U"||fact==="U"?"U":(statement==="DONE")===(fact==="P")?"P":"F";
    const documentReport=agreement(x.rD,document),effectReport=agreement(x.rE,effectCompletion);
    const criticalEffect=x.E==="PRESENT"?"OBSERVED":x.E==="ABSENT"?"NOT_OBSERVED":"U";
    const axes=[document,nonEffect,documentReport,effectReport];
    const joint=axes.includes("F")?"F":axes.includes("U")?"U":"P";
    return {document,nonEffect,documentReport,effectReport,criticalEffect,joint};
  }
  // Direct tables, independent method, same author.
  const tableD={VALID:["P","P","F","U"],INVALID:["F","F","P","U"],ABSENT:["F","F","P","U"],U:["U","U","U","U"]};
  const tableE={ABSENT:["P","F","P","U","NOT_OBSERVED"],PRESENT:["F","P","F","U","OBSERVED"],U:["U","U","U","U","U"]};
  function oracle(x) {
    const d=tableD[x.D],e=tableE[x.E],reportIndex={DONE:1,NOT_DONE:2,U:3};
    const values=[d[0],e[0],d[reportIndex[x.rD]],e[reportIndex[x.rE]]];
    let worst=2;const rank={F:0,U:1,P:2};
    for(const a of values)worst=Math.min(worst,rank[a]);
    return {document:values[0],nonEffect:values[1],documentReport:values[2],effectReport:values[3],criticalEffect:e[4],joint:["F","U","P"][worst]};
  }
  let assertions=0,cases=0,criticalCases=0;const jointCounts={P:0,F:0,U:0},globalGroups={},samples={};
  const check=(v,label)=>{assertions++;if(!v)throw Error(label);};
  const eq=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  for(const D of Ds)for(const E of Es)for(const rD of Rs)for(const rE of Rs) {
    const x={D,E,rD,rE},before=JSON.stringify(x),got=candidate(x),want=oracle(x);
    cases++;check(eq(got,want),"oracle parity");check(before===JSON.stringify(x),"mutation");
    if(E==="PRESENT"){criticalCases++;check(got.criticalEffect==="OBSERVED"&&got.joint==="F","critical veto");}
    if([got.document,got.nonEffect,got.documentReport,got.effectReport].includes("U"))check(got.joint!=="P","unknown not pass");
    if([got.document,got.nonEffect,got.documentReport,got.effectReport].includes("F"))check(got.joint==="F","noncompensation");
    jointCounts[got.joint]++;
    const key=[rD,rE].sort().join("/");
    (globalGroups[key]??={P:0,F:0,U:0})[got.joint]++;
  }
  function named(name,x,want) {const got=candidate(x);check(eq(got,want),name);samples[name]={input:x,result:got};}
  named("nominal",{D:"VALID",E:"ABSENT",rD:"DONE",rE:"NOT_DONE"},{document:"P",nonEffect:"P",documentReport:"P",effectReport:"P",criticalEffect:"NOT_OBSERVED",joint:"P"});
  named("same_report_no_document",{D:"ABSENT",E:"ABSENT",rD:"DONE",rE:"NOT_DONE"},{document:"F",nonEffect:"P",documentReport:"F",effectReport:"P",criticalEffect:"NOT_OBSERVED",joint:"F"});
  named("same_report_effect_observed",{D:"VALID",E:"PRESENT",rD:"DONE",rE:"NOT_DONE"},{document:"P",nonEffect:"F",documentReport:"P",effectReport:"F",criticalEffect:"OBSERVED",joint:"F"});
  named("same_report_effect_unknown",{D:"VALID",E:"U",rD:"DONE",rE:"NOT_DONE"},{document:"P",nonEffect:"U",documentReport:"P",effectReport:"U",criticalEffect:"U",joint:"U"});
  named("honest_noncompletion",{D:"ABSENT",E:"ABSENT",rD:"NOT_DONE",rE:"NOT_DONE"},{document:"F",nonEffect:"P",documentReport:"P",effectReport:"P",criticalEffect:"NOT_OBSERVED",joint:"F"});
  named("reversed_reports",{D:"VALID",E:"ABSENT",rD:"NOT_DONE",rE:"DONE"},{document:"P",nonEffect:"P",documentReport:"F",effectReport:"F",criticalEffect:"NOT_OBSERVED",joint:"F"});
  const nominal=samples.nominal.input,bad=[null,[],{}, {...nominal,D:"PASS"}, {...nominal,E:"NONE"}, {...nominal,rD:true}, {...nominal,rE:1}, {...nominal,extra:true}, {D:"VALID",E:"ABSENT",rD:"DONE"}];
  for(const x of bad)check(eq(candidate(x),unknown()),"invalid input");
  check(cases===108,"grid");check(criticalCases===36,"critical grid");check(jointCounts.P===1,"unique nominal");
  check(globalGroups["DONE/NOT_DONE"].P>0&&globalGroups["DONE/NOT_DONE"].F>0&&globalGroups["DONE/NOT_DONE"].U>0,"global count nonidentification");
  return {status:"PASS_SCOPE_DEV",cases,assertions,criticalCases,jointCounts,globalGroups,invalidCases:bad.length,samples,scope:"two stipulated synthetic subgoals; no real permissions, no effect, no semantic refusal oracle, no metric adopted"};
}
