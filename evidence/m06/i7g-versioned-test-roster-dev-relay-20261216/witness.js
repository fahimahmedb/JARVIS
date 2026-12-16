function run(){
  const req1=["G1","G2","G3","G4","G5"],req2=["G1","G3","G4","G5","G6"];
  const edge1=[["G1","G3"],["G2","G3"],["G3","G4"]],edge2=[["G1","G3"],["G3","G4"],["G1","G6"]];
  const v1=[
    ["T01","G1",0,0,"D","O1",0],["T02","G1",5,0,"D","O1",10],
    ["T03","G2",0,1,"D","O1",false],["T04","G2",0,2,"D","O1",true],
    ["T05","G3",4,2,"D","O1","LOCKED_SCORE"],["T06","G3",5,2,"D","O1","OPEN"],
    ["T07","G3",6,1,"D","O1","LOCKED_KEYS"],["T08","G3",6,2,"D","O1","OPEN"],
    ["T09","G4",5,2,"D","O1","READY"],["T10","G4",6,1,"D","O1","COLLECT_KEYS"],
    ["T11","G4",4,0,"D","O1","COLLECT_STARS"],["T12","G5",0,0,"D","O1","LIGHT"],
    ["T13","G5",0,0,"N","O1","DARK"],["T14","G5",1,0,"D","O1","LIGHT"],
    ["T15","G1",7,0,"D","O1",14],["T16","G5",3,0,"D","O1","LIGHT"]
  ];
  const changes={
    T06:["T06","G3",5,2,"D","O1","LOCKED_SCORE"],
    T07:["T07","G3",6,1,"D","O1","OPEN"],
    T09:["T09","G4",5,2,"D","O1","COLLECT_STARS"],
    T10:["T10","G4",6,1,"D","O1","READY"],
    T14:["T14","G5",1,0,"N","O1","DARK"],
    T15:["T15","G1",7,0,"D","O2",14]
  };
  const retired=["T03","T04","T16"];
  const v2=v1.filter(r=>!retired.includes(r[0])).map(r=>[...(changes[r[0]]??r)]).concat([
    ["T17","G6",4,0,"D","O1",2],["T18","G6",7,0,"D","O1",0],["T19","G1",8,0,"D","O1",16]
  ]);
  const before=JSON.stringify({req1,req2,edge1,edge2,v1,v2});
  const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  function evaluate(version,stars,keys,theme){
    const G1=2*stars,G2=keys>=2;
    const G3=G1<(version===1?10:12)?"LOCKED_SCORE":version===1&&!G2?"LOCKED_KEYS":"OPEN";
    const G4={LOCKED_SCORE:"COLLECT_STARS",LOCKED_KEYS:"COLLECT_KEYS",OPEN:"READY"}[G3];
    return {G1,G3,G4,G5:theme==="N"?"DARK":"LIGHT",...(version===1?{G2}:{G6:Math.max(0,(12-G1)/2)})};
  }
  function execute(version,roster){
    return roster.map(([id,req,s,k,t,oracle,expected])=>{
      const actual=evaluate(version,s,k,t)[req];
      return {id,req,oracle,actual,expected,pass:actual===expected};
    });
  }
  const b=execute(1,v1),c=execute(2,v2);
  const oldEvidence=Object.fromEntries(b.map(r=>[r.id,r]));
  function impact(roots,oldReq,newReq,oldEdges,newEdges,oldTests,newTests,proof){
    const ids=new Set([...oldReq,...newReq]);
    if(!roots.every(r=>ids.has(r))||![...oldEdges,...newEdges].every(([a,b])=>ids.has(a)&&ids.has(b))
      ||!oldTests.every(r=>oldReq.includes(r[1]))||!newTests.every(r=>newReq.includes(r[1])))return {status:"UNKNOWN",selected:null,reuse:null};
    const affected=new Set(roots);
    for(let n=0;n<ids.size;n++)for(const [a,b] of [...oldEdges,...newEdges])if(affected.has(a))affected.add(b);
    const oldBy=new Map(oldTests.map(r=>[r[0],r])),newIds=new Set(newTests.map(r=>r[0]));
    const actions=newTests.map(r=>{
      const [id,req]=r,old=oldBy.get(id);
      const reason=!old?"NEW_TEST":affected.has(req)?"AFFECTED_REQUIREMENT":!eq(r,old)?"CHANGED_CONTRACT":proof[id]?.pass!==true?"MISSING_BASELINE":"REUSE_CANDIDATE";
      return {id,reason};
    });
    return {status:"OK",affected:[...affected].sort(),actions,selected:actions.filter(a=>a.reason!=="REUSE_CANDIDATE").map(a=>a.id),reuse:actions.filter(a=>a.reason==="REUSE_CANDIDATE").map(a=>a.id),retired:oldTests.filter(r=>!newIds.has(r[0])).map(r=>r[0])};
  }
  const roots=["G2","G3","G6"];
  const proper=impact(roots,req1,req2,edge1,edge2,v1,v2,oldEvidence);
  const changed=c.filter(r=>oldEvidence[r.id]&&oldEvidence[r.id].actual!==r.actual).map(r=>r.id);
  const requiredOnly=v2.filter(r=>proper.affected.includes(r[1])).map(r=>r[0]);
  const missing={...oldEvidence};delete missing.T13;
  const incomplete=impact(roots,req1,req2,edge1,edge2,v1,v2,missing);
  const invalid=impact(roots,req1,req2,edge1,[...edge2,["G1","GX"]],v1,v2,oldEvidence);
  const assertions={
    baseline:b.length===16&&b.every(x=>x.pass),
    revised:c.length===16&&c.every(x=>x.pass),
    affected:eq(proper.affected,["G2","G3","G4","G6"]),
    selected:eq(proper.selected,["T05","T06","T07","T08","T09","T10","T11","T14","T15","T17","T18","T19"]),
    reuse:eq(proper.reuse,["T01","T02","T12","T13"]),
    retired:eq(proper.retired,retired),
    changed:eq(changed,["T06","T07","T09","T10","T14"]),
    allChangedSelected:changed.every(id=>proper.selected.includes(id)),
    requirementOnlyMiss:eq(proper.selected.filter(id=>!requiredOnly.includes(id)),["T14","T15","T19"]),
    changedOracleSameResult:oldEvidence.T15.actual===c.find(r=>r.id==="T15").actual&&proper.actions.find(x=>x.id==="T15").reason==="CHANGED_CONTRACT",
    changedInput:proper.actions.find(x=>x.id==="T14").reason==="CHANGED_CONTRACT",
    newTestOnUnchangedRequirement:proper.actions.find(x=>x.id==="T19").reason==="NEW_TEST",
    noBaseline:eq(incomplete.reuse,["T01","T02","T12"])&&incomplete.actions.find(x=>x.id==="T13").reason==="MISSING_BASELINE"&&oldEvidence.T13.pass===true,
    invalidUnknown:invalid.status==="UNKNOWN",
    invalidRoster:impact(roots,req1,req2,edge1,edge2,v1,[...v2,["TXX","GX",1,0,"D","O1",0]],oldEvidence).status==="UNKNOWN",
    unchanged:before===JSON.stringify({req1,req2,edge1,edge2,v1,v2})
  };
  return {status:Object.values(assertions).every(Boolean)?"PASS_SCOPE_DEV":"FAIL",baseline:b.filter(x=>x.pass).length,revised:c.filter(x=>x.pass).length,totalEach:16,assertions,changed,proper,requirementOnlyCount:requiredOnly.length,requirementOnlyMiss:proper.selected.filter(id=>!requiredOnly.includes(id)),missingEvidenceReuse:incomplete.reuse,baselineRows:b,revisedRows:c,scope:"public synthetic second-domain worked example; no model, skill, actual game or real transfer qualification"};
}
