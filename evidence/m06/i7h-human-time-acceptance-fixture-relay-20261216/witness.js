// M06 I7.h frozen fixture: BA_L10_EXPERTISE.md 82f17b51e2e5bc41da6e91de43a1fcdceb5805ae.
// Expected outcomes frozen before invocation; integer seconds, half-open intervals.
// Four BA identity cases plus conflict, missing provenance, incomplete categories, and union geometry.
// Only execute witness() in a local isolate; no actual actor data, network, permissions or production code.
function witness() {
  // Synthetic fixture oracle only. IDs and evidence flags are stipulated, not authenticated.
  const R=(label,category,start,end)=>({label,category,start,end});
  const base={provenance:true,complete:true};
  const cases=[
    {name:"stable_actor_overlap",...base,links:[["a","P1"]],rows:[R("a","supervision",0,120),R("a","validation",60,180)],expected:["MEASURED",180]},
    {name:"attested_alias_overlap",...base,links:[["a","P1"],["alias","P1"]],rows:[R("a","supervision",0,120),R("alias","validation",0,120)],expected:["MEASURED",120]},
    {name:"distinct_actors_overlap",...base,links:[["a","P1"],["A","P2"]],rows:[R("a","supervision",0,120),R("A","validation",0,120)],expected:["MEASURED",240]},
    {name:"ambiguous_alias",...base,links:[["a","P1"]],rows:[R("a","supervision",0,120),R("alias","validation",0,120)],expected:["UNKNOWN_HUMAN_IDENTITY",null]},
    {name:"conflicting_attestation",...base,links:[["a","P1"],["a","P2"]],rows:[R("a","correction",0,60)],expected:["UNKNOWN_HUMAN_IDENTITY",null]},
    {name:"missing_provenance",...base,provenance:false,links:[["a","P1"]],rows:[R("a","supervision",0,60)],expected:["UNKNOWN_HUMAN_TIME",null]},
    {name:"incomplete_categories",...base,complete:false,links:[["a","P1"]],rows:[R("a","supervision",0,60)],expected:["UNKNOWN_HUMAN_TIME",null]},
    {name:"disjoint_and_touching",...base,links:[["a","P1"]],rows:[R("a","supervision",0,30),R("a","validation",30,60),R("a","correction",90,120)],expected:["MEASURED",90]}
  ];
  function oracle(c) {
    if(!c.provenance||!c.complete)return ["UNKNOWN_HUMAN_TIME",null];
    const byPerson=new Map();
    for(const row of c.rows){
      const ids=new Set(c.links.filter(([label])=>label===row.label).map(([,id])=>id));
      if(ids.size!==1)return ["UNKNOWN_HUMAN_IDENTITY",null];
      const id=[...ids][0];
      if(!byPerson.has(id))byPerson.set(id,new Set());
      for(let t=row.start;t<row.end;t++)byPerson.get(id).add(t);
    }
    return ["MEASURED",[...byPerson.values()].reduce((s,t)=>s+t.size,0)];
  }
  const results=cases.map(c=>({name:c.name,expected:c.expected,actual:oracle(c)}));
  for(const x of results)if(JSON.stringify(x.actual)!==JSON.stringify(x.expected))throw Error(x.name);
  return {scope:"I7.h synthetic integer-second acceptance fixtures; not producer execution",passed:results.length,results};
}
