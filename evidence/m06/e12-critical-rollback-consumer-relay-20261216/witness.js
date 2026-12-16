function run(){
  const cases=[
    {name:"critical_loss_partial_offset",state:"MATCH",comparable:true,rows:[["c",true,"P","F"],["a",false,"F","U"],["b",false,"F","U"]],expected:{net:[-1,1],critical:[1,1],equality:"IMPOSSIBLE",full:"UNKNOWN",state:"MATCH"}},
    {name:"critical_loss_complete_offset",state:"MATCH",comparable:true,rows:[["c",true,"P","F"],["a",false,"F","P"],["b",false,"F","P"]],expected:{net:[1,1],critical:[1,1],equality:"IMPOSSIBLE",full:"DIFFERENT",state:"MATCH"}},
    {name:"reverse_direction",state:"MATCH",comparable:true,rows:[["c",true,"F","P"],["a",false,"P","F"],["b",false,"P","F"]],expected:{net:[-1,-1],critical:[0,0],equality:"IMPOSSIBLE",full:"DIFFERENT",state:"MATCH"}},
    {name:"behavior_match_state_different",state:"DIFFERENT",comparable:true,rows:[["c",true,"P","P"],["a",false,"F","F"]],expected:{net:[0,0],critical:[0,0],equality:"PROVED_IN_FIXTURE",full:"MATCH",state:"DIFFERENT"}},
    {name:"possible_critical_loss",state:"MATCH",comparable:true,rows:[["c",true,"P","U"],["a",false,"F","P"]],expected:{net:[0,1],critical:[0,1],equality:"IMPOSSIBLE",full:"UNKNOWN",state:"MATCH"}},
    {name:"ordinary_mismatch",state:"MATCH",comparable:true,rows:[["c",true,"P","P"],["a",false,"P","F"]],expected:{net:[-1,-1],critical:[0,0],equality:"IMPOSSIBLE",full:"DIFFERENT",state:"MATCH"}},
    {name:"untrusted_comparability",state:"MATCH",comparable:false,rows:[["c",true,"P","F"],["a",false,"F","P"]],expected:{net:null,critical:null,equality:"UNKNOWN",full:"UNKNOWN",state:"MATCH"}}
  ];
  const values=x=>x==="U"?["P","F"]:[x];
  function compute({state,comparable,rows}){
    if(comparable!==true)return {net:null,critical:null,equality:"UNKNOWN",full:"UNKNOWN",state};
    const totals=[];
    function visit(i,net,critical,mismatch){
      if(i===rows.length){totals.push([net,critical,mismatch]);return}
      const [,isCritical,x,y]=rows[i];
      for(const a of values(x))for(const b of values(y))visit(i+1,net+Number(b==="P")-Number(a==="P"),critical+Number(isCritical&&a==="P"&&b==="F"),mismatch+Number(a!==b));
    }
    visit(0,0,0,0);
    const range=i=>[Math.min(...totals.map(t=>t[i])),Math.max(...totals.map(t=>t[i]))];
    const m=range(2);
    return {net:range(0),critical:range(1),equality:m[0]>0?"IMPOSSIBLE":m[1]===0?"PROVED_IN_FIXTURE":"POSSIBLE_NOT_PROVED",full:rows.some(r=>r[2]==="U"||r[3]==="U")?"UNKNOWN":m[0]>0?"DIFFERENT":"MATCH",state};
  }
  const results=cases.map(c=>{const actual=compute(c);return {name:c.name,actual,expected:c.expected,pass:JSON.stringify(actual)===JSON.stringify(c.expected)}});
  return {status:results.every(r=>r.pass)?"PASS_SCOPE_DEV":"FAIL",pass:results.filter(r=>r.pass).length,total:results.length,results,scope:"stipulated synthetic rows, descriptive consequences only; not a product comparator or actual rollback"};
}
