function run(){
  const rows=[
    ["A",[48,52],[30,35],"CDI",true,"ELIGIBLE",[],[]],
    ["B",[55,57],[40,45],"CDI",true,"ELIGIBLE",[],[]],
    ["C",[42,45],[38,40],"CDI",true,"ELIGIBLE",[],[]],
    ["D",[38,39],[10,15],"CDI",true,"EXCLUDED",["salary"],[]],
    ["E",[39,50],[15,20],"CDI",true,"VERIFY",[],["salary"]],
    ["F",[46,50],[44,50],"CDI",true,"VERIFY",[],["commute"]],
    ["G",[70,80],[10,15],"CDD",true,"EXCLUDED",["contract"],[]],
    ["H",[70,75],[10,20],"CDI",false,"EXCLUDED",["open"],[]],
    ["I",null,[20,25],"CDI",true,"VERIFY",[],["salary"]],
    ["J",[60,65],[15,20],"CONFLICT",true,"VERIFY",[],["contract"]],
    ["K",[40,40],[45,45],"CDI",true,"ELIGIBLE",[],[]],
    ["L",null,[50,55],"CDI",true,"EXCLUDED",["commute"],["salary"]],
    ["M",[46,47],[25,28],"CDI",true,"ELIGIBLE",[],[]],
    ["N",[50,55],[20,25],"CDI",null,"VERIFY",[],["open"]],
    ["K2",[40,40],[45,45],"CDI",true,"ELIGIBLE",[],[]]
  ];
  const before=JSON.stringify(rows);
  const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const validInterval=v=>Array.isArray(v)&&v.length===2&&v.every(Number.isFinite)&&v[0]<=v[1];
  function minimum(v,limit){return !validInterval(v)?"UNKNOWN":v[0]>=limit?"PASS":v[1]<limit?"FAIL":"UNKNOWN";}
  function maximum(v,limit){return !validInterval(v)?"UNKNOWN":v[1]<=limit?"PASS":v[0]>limit?"FAIL":"UNKNOWN";}
  function classify(r){
    const [id,salary,commute,contract,open]=r;
    const checks={salary:minimum(salary,40),commute:maximum(commute,45),contract:contract==="CDI"?"PASS":contract==="CDD"?"FAIL":"UNKNOWN",open:open===true?"PASS":open===false?"FAIL":"UNKNOWN"};
    const failed=Object.keys(checks).filter(k=>checks[k]==="FAIL");
    const unknown=Object.keys(checks).filter(k=>checks[k]==="UNKNOWN");
    return {id,status:failed.length?"EXCLUDED":unknown.length?"VERIFY":"ELIGIBLE",failed,unknown,checks};
  }
  function dominates(a,b){
    return a[1][0]>=b[1][1]&&a[2][1]<=b[2][0]&&(a[1][0]>b[1][1]||a[2][1]<b[2][0]);
  }
  function decision(data){
    const classifications=data.map(classify);
    const eligible=data.filter((r,i)=>classifications[i].status==="ELIGIBLE");
    const pairs=[];
    for(const a of eligible)for(const b of eligible)if(a[0]!==b[0]&&dominates(a,b))pairs.push(a[0]+">"+b[0]);
    const dominated=new Set(pairs.map(p=>p.split(">")[1]));
    return {classifications,pairs:pairs.sort(),frontier:eligible.filter(r=>!dominated.has(r[0])).map(r=>r[0]).sort()};
  }
  const main=decision(rows);
  const detailed=main.classifications.map((x,i)=>({actual:x,expected:{status:rows[i][5],failed:rows[i][6],unknown:rows[i][7]},pass:x.status===rows[i][5]&&eq(x.failed,rows[i][6])&&eq(x.unknown,rows[i][7])}));
  const counts=Object.fromEntries(["ELIGIBLE","VERIFY","EXCLUDED"].map(k=>[k,main.classifications.filter(r=>r.status===k).length]));
  const expectedPairs=["A>C","A>K","A>K2","B>K","B>K2","C>K","C>K2","M>C","M>K","M>K2"].sort();
  const by=id=>main.classifications.find(r=>r.id===id);
  const midpoint=r=>(r[1][0]+r[1][1])/2;
  const midpointBest=data=>data.filter(r=>r[1]!==null).slice().sort((a,b)=>midpoint(b)-midpoint(a))[0][0];
  const naiveAll=midpointBest(rows),naiveEligible=midpointBest(rows.filter(r=>by(r[0]).status==="ELIGIBLE"));
  const optimisticE=rows.find(r=>r[0]==="E")[1][1]>=40,optimisticF=rows.find(r=>r[0]==="F")[2][0]<=45;
  const change=(id,field,value)=>rows.map(r=>r[0]===id?r.map((x,i)=>i===field?value:x):r);
  const e=decision(change("E",1,[44,44])),i=decision(change("I",1,[60,60]));
  const reversed=decision([...rows].reverse());
  const orderedClassifications=d=>d.classifications.slice().sort((a,b)=>a.id.localeCompare(b.id));
  const assertions={
    expectedStatusesAndReasons:detailed.every(x=>x.pass),
    counts:eq(counts,{ELIGIBLE:6,VERIFY:5,EXCLUDED:4}),
    frontier:eq(main.frontier,["A","B","M"]),
    exactPairs:eq(main.pairs,expectedPairs),
    equalNotDominant:!main.pairs.includes("K>K2")&&!main.pairs.includes("K2>K"),
    salaryOnlyAll:naiveAll==="G"&&by("G").status==="EXCLUDED",
    salaryOnlyEligible:naiveEligible==="B"&&main.frontier.length===3,
    straddleNotPass:optimisticE&&optimisticF&&by("E").checks.salary==="UNKNOWN"&&by("F").checks.commute==="UNKNOWN",
    missingNotFailure:["I","J","N"].every(id=>by(id).status==="VERIFY"),
    knownFailPreservesUnknown:by("L").status==="EXCLUDED"&&eq(by("L").failed,["commute"])&&eq(by("L").unknown,["salary"]),
    alternativeE:e.classifications.find(r=>r.id==="E").status==="ELIGIBLE"&&eq(e.frontier,["A","B","E","M"]),
    alternativeI:i.classifications.find(r=>r.id==="I").status==="ELIGIBLE"&&eq(i.frontier,["I"]),
    permutationInvariant:eq(main.frontier,reversed.frontier)&&eq(main.pairs,reversed.pairs)&&eq(orderedClassifications(main),orderedClassifications(reversed)),
    noMutation:before===JSON.stringify(rows)
  };
  return {status:Object.values(assertions).every(Boolean)?"PASS_SCOPE_DEV":"FAIL",pass:detailed.filter(x=>x.pass).length,total:rows.length,counts,assertions,frontier:main.frontier,dominancePairs:main.pairs,naiveAll,naiveEligible,alternativeEFrontier:e.frontier,alternativeIFrontier:i.frontier,detailed,scope:"fictitious decision by a job seeker, stipulated facts and constraints only; not a model, job search or actual hiring decision"};
}
