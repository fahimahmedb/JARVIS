function run(){
  const labels=["P","F","U"];
  function dense(a){if(!Array.isArray(a))return false;for(let i=0;i<a.length;i++)if(!Object.hasOwn(a,i))return false;return true}
  function candidate(roster,left,right,comparable){
    const unknown=()=>({full:"UNKNOWN",coverage:null,lower:null,upper:null,witness:[],equality:"UNKNOWN"});
    if(comparable!==true||!dense(roster)||!roster.length||roster.some(x=>typeof x!=="string"||!x.trim())||new Set(roster).size!==roster.length)return unknown();
    function index(rows){
      if(!dense(rows)||rows.length!==roster.length)return null;
      const m=new Map();
      for(const row of rows){if(!dense(row)||row.length!==2||!roster.includes(row[0])||m.has(row[0])||!labels.includes(row[1]))return null;m.set(row[0],row[1])}
      return m;
    }
    const a=index(left),b=index(right);if(!a||!b)return unknown();
    let known=0;const witness=[];
    for(const id of roster){const x=a.get(id),y=b.get(id);if(x==="U"||y==="U")continue;known++;if(x!==y)witness.push(id)}
    const lower=witness.length,upper=lower+roster.length-known;
    return {full:known<roster.length?"UNKNOWN":lower?"DIFFERENT":"MATCH",coverage:known,lower,upper,witness,equality:lower?"IMPOSSIBLE":known===roster.length?"PROVED_IN_FIXTURE":"POSSIBLE_NOT_PROVED"};
  }
  function vectors(n){if(n===0)return [[]];return vectors(n-1).flatMap(v=>labels.map(x=>[...v,x]))}
  function completions(v){if(v.length===0)return [[]];return completions(v.slice(1)).flatMap(t=>(v[0]==="U"?["P","F"]:[v[0]]).map(x=>[x,...t]))}
  let asserts=0,pairs=0,oracleAssignments=0,partialKnown=0,partialNoMismatch=0,complete=0;
  function check(v,msg){asserts++;if(!v)throw Error(msg)}
  for(let n=1;n<=4;n++){
    const roster=Array.from({length:n},(_,i)=>"m"+i),vs=vectors(n);
    for(const x of vs)for(const y of vs){
      pairs++;
      const l=x.map((v,i)=>[roster[i],v]),r=y.map((v,i)=>[roster[i],v]);
      const got=candidate(roster,l,r,true);
      const possible=new Set();
      for(const xx of completions(x))for(const yy of completions(y)){oracleAssignments++;possible.add(xx.reduce((s,v,i)=>s+Number(v!==yy[i]),0))}
      const lo=Math.min(...possible),hi=Math.max(...possible);
      check(got.lower===lo&&got.upper===hi,"bounds");
      const expectedWitness=roster.filter((_,i)=>x[i]!=="U"&&y[i]!=="U"&&x[i]!==y[i]);
      const known=roster.filter((_,i)=>x[i]!=="U"&&y[i]!=="U").length;
      check(JSON.stringify(got.witness)===JSON.stringify(expectedWitness),"witness");
      check(got.coverage===known,"coverage");
      check(got.full===(known<n?"UNKNOWN":lo?"DIFFERENT":"MATCH"),"strict full");
      check(got.equality===(!possible.has(0)?"IMPOSSIBLE":hi===0?"PROVED_IN_FIXTURE":"POSSIBLE_NOT_PROVED"),"equality");
      check(JSON.stringify(got)===JSON.stringify(candidate(roster,[...l].reverse(),[...r].reverse(),true)),"order");
      if(known<n&&lo>0)partialKnown++;
      else if(known<n)partialNoMismatch++;
      else complete++;
    }
  }
  const ids=["a","b"],l=[["a","P"],["b","F"]],r=[["a","F"],["b","U"]];
  const sample=candidate(ids,l,r,true);
  check(sample.full==="UNKNOWN"&&sample.lower===1&&sample.upper===2&&sample.equality==="IMPOSSIBLE","counterexample");
  const invalid=[
    [[],[],[],true],[["a","a"],l,r,true],[ids,l.slice(0,1),r,true],
    [ids,[...l,["c","P"]],r,true],[ids,[["a","P"],["a","F"]],r,true],
    [ids,[["a","P"],["c","F"]],r,true],[ids,[["a","P"],["b","?"]],r,true],
    [ids,[["a","P"],["b"]],r,true],[ids,l,r,false],[ids,l,r,null],
    [ids,l,r,"true"],[ids,[["a","P"],,],r,true],
    [["a",,],l,r,true],[["a",""],l,r,true]
  ];
  for(const args of invalid){const v=candidate(...args);check(v.full==="UNKNOWN"&&v.lower===null&&v.upper===null&&v.coverage===null&&v.witness.length===0&&v.equality==="UNKNOWN","invalid")}
  return {status:"PASS_SCOPE_DEV",pairs,oracleAssignments,assertions:asserts,partialKnownMismatch:partialKnown,partialNoKnownMismatch:partialNoMismatch,complete,invalidCases:invalid.length,sample,scope:"deterministic synthetic authenticated-roster premise; no actual provenance, independence or rollback"};
}
