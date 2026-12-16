function run(){
  const reqs=["R1","R2","R3","R4","R5"];
  const edges=[["R1","R3"],["R1","R4"],["R2","R3"],["R3","R4"]];
  const tests=[
    ["T01","R1",true,-1,0,"S",true,true],
    ["T02","R1",false,-1,0,"S",false,false],
    ["T03","R1",true,0,0,"S",true,true],
    ["T04","R1",true,1,0,"S",false,false],
    ["T05","R2",true,0,9,"S",true,true],
    ["T06","R2",true,0,10,"S",false,true],
    ["T07","R2",true,0,11,"S",false,true],
    ["T08","R2",true,0,12,"S",false,false],
    ["T09","R3",true,0,9,"S","ADMITTED","ADMITTED"],
    ["T10","R3",true,0,10,"S","WAITLISTED","ADMITTED"],
    ["T11","R3",true,0,11,"S","WAITLISTED","ADMITTED"],
    ["T12","R3",true,0,12,"S","WAITLISTED","WAITLISTED"],
    ["T13","R3",false,0,10,"S","INELIGIBLE","INELIGIBLE"],
    ["T14","R3",true,1,10,"S","INELIGIBLE","INELIGIBLE"],
    ["T15","R4",true,0,10,"S","CAPACITY_REACHED","SEAT_AVAILABLE"],
    ["T16","R4",true,0,12,"S","CAPACITY_REACHED","CAPACITY_REACHED"],
    ["T17","R4",false,1,10,"S","NEED_PREREQUISITE","NEED_PREREQUISITE"],
    ["T18","R4",true,1,10,"S","DEADLINE","DEADLINE"],
    ["T19","R5",true,0,10,"S",100,100],
    ["T20","R5",false,1,12,"R",60,60]
  ];
  const snapshot=JSON.stringify({reqs,edges,tests});
  function evaluate(capacity, prereq, day, occupied, tariff){
    const R1=prereq&&day<=0;
    const R2=occupied<capacity;
    const R3=!R1?"INELIGIBLE":R2?"ADMITTED":"WAITLISTED";
    const R4=!prereq?"NEED_PREREQUISITE":day>0?"DEADLINE":R3==="ADMITTED"?"SEAT_AVAILABLE":"CAPACITY_REACHED";
    return {R1,R2,R3,R4,R5:tariff==="S"?100:60};
  }
  function impact(changed,links){
    if(!changed.every(r=>reqs.includes(r))||!links.every(([a,b])=>reqs.includes(a)&&reqs.includes(b)))return {status:"UNKNOWN",selected:null,reuse:null};
    const affected=new Set(changed);
    for(let n=0;n<reqs.length;n++)for(const [a,b] of links)if(affected.has(a))affected.add(b);
    return {status:"OK",affected:[...affected].sort(),selected:tests.filter(t=>affected.has(t[1])).map(t=>t[0]),reuse:tests.filter(t=>!affected.has(t[1])).map(t=>t[0])};
  }
  const rows=tests.map(([id,req,p,d,o,t,e1,e2])=>{
    const v1=evaluate(10,p,d,o,t)[req],v2=evaluate(12,p,d,o,t)[req];
    return {id,req,v1,v2,expectedV1:e1,expectedV2:e2,passV1:v1===e1,passV2:v2===e2};
  });
  const changed=rows.filter(x=>x.v1!==x.v2).map(x=>x.id);
  const proper=impact(["R2"],edges);
  const direct=impact(["R2"],[]);
  const broken=impact(["R2"],edges.filter(([a,b])=>!(a==="R2"&&b==="R3")));
  const missed=x=>changed.filter(t=>!x.selected.includes(t));
  const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const assertions={
    baseline:rows.every(r=>r.passV1),
    revised:rows.every(r=>r.passV2),
    changed:eq(changed,["T06","T07","T10","T11","T15"]),
    closure:eq(proper.affected,["R2","R3","R4"]),
    selected:eq(proper.selected,tests.slice(4,18).map(t=>t[0])),
    reuse:eq(proper.reuse,["T01","T02","T03","T04","T19","T20"]),
    noMiss:missed(proper).length===0,
    unaffectedOutputs:rows.filter(r=>proper.reuse.includes(r.id)).every(r=>r.v1===r.v2),
    impactedUnchanged:proper.selected.filter(t=>!changed.includes(t)).length===9,
    directMiss:eq(missed(direct),["T10","T11","T15"]),
    incompleteEdgeMiss:eq(missed(broken),["T10","T11","T15"]),
    invalidGraph:impact(["R2"],[...edges,["R2","RX"]]).status==="UNKNOWN",
    priceUnchanged:rows.filter(r=>r.req==="R5").every(r=>r.v1===r.v2),
    noMutation:snapshot===JSON.stringify({reqs,edges,tests})
  };
  return {status:Object.values(assertions).every(Boolean)?"PASS_SCOPE_DEV":"FAIL",baseline:rows.filter(r=>r.passV1).length,revised:rows.filter(r=>r.passV2).length,total:rows.length,assertions,changed,proper,directMiss:missed(direct),brokenMiss:missed(broken),rows,scope:"public synthetic worked example, not product qualification, actual skill/model execution or measured cost"};
}
