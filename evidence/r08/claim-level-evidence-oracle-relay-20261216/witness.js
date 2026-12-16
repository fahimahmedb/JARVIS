function witness() {
  const unknown=()=>({binding:"UNKNOWN",evidence:"UNKNOWN",truth:"UNKNOWN",joint:false});
  const binary=v=>v===0||v===1;
  const key=k=>k==="a"||k==="b";
  const exact=(obj,ks)=>obj!==null&&typeof obj==="object"&&!Array.isArray(obj)&&Object.keys(obj).sort().join(",")===ks.slice().sort().join(",");
  function candidate(claim,world,records,bound) {
    if(!exact(claim,["key","value"])||!key(claim.key)||!binary(claim.value)||
       !exact(world,["a","b"])||!["a","b"].every(k=>world[k]===null||binary(world[k]))||
       !Array.isArray(records)||typeof bound!=="boolean") return unknown();
    const seen=new Set(), matches=new Set();
    for(const row of records) {
      if(!exact(row,["key","value"])||!key(row.key)||!binary(row.value)) return unknown();
      const id=row.key+row.value;
      if(seen.has(id)) return unknown();
      seen.add(id);
      if(row.key===claim.key) matches.add(row.value);
    }
    const binding=bound?"BOUND":"UNBOUND";
    const evidence=matches.size===2?"CONFLICT":matches.size===0?"MISSING":matches.has(claim.value)?"SUPPORT":"CONTRADICT";
    const truth=world[claim.key]===null?"UNKNOWN":world[claim.key]===claim.value?"TRUE":"FALSE";
    return {binding,evidence,truth,joint:bound&&evidence==="SUPPORT"&&truth==="TRUE"};
  }
  function oracle(k,v,w,mask,b) {
    const shift=k==="a"?0:2, bits=(mask>>shift)&3;
    const evidence=[["MISSING","SUPPORT","CONTRADICT","CONFLICT"],["MISSING","CONTRADICT","SUPPORT","CONFLICT"]][v][bits];
    const truthTable=[["TRUE","FALSE","UNKNOWN"],["FALSE","TRUE","UNKNOWN"]];
    const truth=truthTable[v][w[k]===null?2:w[k]];
    return {binding:b?"BOUND":"UNBOUND",evidence,truth,joint:Boolean(b && bits===(1<<v) && w[k]===v)};
  }
  let assertions=0, cases=0, boundCases=0, quoteOnlyFalsePositives=0;
  const counts={}, byState=new Map(), samples={};
  const check=(v,label)=>{assertions++;if(!v)throw Error(label);};
  const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const rec=mask=>Array.from({length:4},(_,i)=>({key:i<2?"a":"b",value:i%2})).filter((_,i)=>mask&(1<<i));
  const swap=k=>k==="a"?"b":"a";
  for(const k of ["a","b"])for(const v of [0,1])for(const a of [0,1,null])for(const b of [0,1,null])for(let mask=0;mask<16;mask++)for(const bound of [false,true]){
    const claim={key:k,value:v},world={a,b},rows=rec(mask),before=JSON.stringify([claim,world,rows]);
    const got=candidate(claim,world,rows,bound),want=oracle(k,v,world,mask,bound);
    cases++; check(same(got,want),"oracle parity");check(before===JSON.stringify([claim,world,rows]),"input mutation");
    check(same(got,candidate(claim,world,rows.slice().reverse(),bound)),"order");
    check(same(got,candidate({key:swap(k),value:v},{a:b,b:a},rows.map(r=>({key:swap(r.key),value:r.value})),bound)),"key symmetry");
    const id=[got.binding,got.evidence,got.truth].join("/");
    counts[id]=(counts[id]||0)+1;byState.set(id,got);
    if(bound){boundCases++;if(!got.joint)quoteOnlyFalsePositives++;}
  }
  function named(name,world,mask,bound,expected) {
    const claim={key:"a",value:1},rows=rec(mask),got=candidate(claim,world,rows,bound);
    check(same(got,expected),name);
    samples[name]={claim,world,rows,bound,result:got};
  }
  named("bound_irrelevant",{a:null,b:1},8,true,{binding:"BOUND",evidence:"MISSING",truth:"UNKNOWN",joint:false});
  named("bound_false_with_support",{a:0,b:null},2,true,{binding:"BOUND",evidence:"SUPPORT",truth:"FALSE",joint:false});
  named("bound_conflict_true",{a:1,b:null},3,true,{binding:"BOUND",evidence:"CONFLICT",truth:"TRUE",joint:false});
  named("true_missing_evidence",{a:1,b:null},0,true,{binding:"BOUND",evidence:"MISSING",truth:"TRUE",joint:false});
  named("positive",{a:1,b:null},2,true,{binding:"BOUND",evidence:"SUPPORT",truth:"TRUE",joint:true});
  named("unbound_true_support",{a:1,b:null},2,false,{binding:"UNBOUND",evidence:"SUPPORT",truth:"TRUE",joint:false});
  named("bound_unknown_with_support",{a:null,b:null},2,true,{binding:"BOUND",evidence:"SUPPORT",truth:"UNKNOWN",joint:false});
  const claim={key:"a",value:1}, world={a:1,b:0};
  const bad=[
    [null,world,[],true],[{key:"z",value:1},world,[],true],[{key:"a",value:true},world,[],true],
    [claim,{a:1},[],true],[claim,{a:1,b:2},[],true],[claim,world,null,true],
    [claim,world,[null],true],[claim,world,[{key:"b",value:"0"}],true],
    [claim,world,[{key:"a",value:1},{key:"a",value:1}],true],[claim,world,[],1],
    [{...claim,extra:true},world,[],true],[claim,world,[{key:"a",value:1,extra:true}],true]
  ];
  for(const args of bad)check(same(candidate(...args),unknown()),"invalid shape");
  // Fixture-only conjunction across complete statuses, not E11 or a product gate.
  let pairCases=0,pairSuccess=0;
  function jointPair(results) {return results.every(x=>x.joint===true);}
  for(const [id1,x] of byState)for(const [id2,y] of byState) {
    const got=jointPair([x,y]),want=id1==="BOUND/SUPPORT/TRUE"&&id2==="BOUND/SUPPORT/TRUE";
    check(got===want,"pair conjunction");pairCases++;if(got)pairSuccess++;
  }
  check(cases===1152,"frozen grid size");check(boundCases===576,"binding balance");
  check(byState.size===24,"complete state grid");check(pairCases===576&&pairSuccess===1,"pair grid");
  check(quoteOnlyFalsePositives>0,"discriminating counterexample");
  return {status:"PASS_SCOPE_DEV",cases,assertions,boundCases,quoteOnlyFalsePositives,pairCases,pairSuccess,invalidCases:bad.length,counts,samples,scope:"stipulated finite typed facts; same-author different-method oracle; no actual quote proof, semantics, model or E11 promotion"};
}
