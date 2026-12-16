function run(){
  const fixed=[["A",48,52,30,35],["B",55,57,40,45],["C",42,45,38,40],["K",40,40,45,45],["K2",40,40,45,45],["M",46,47,25,28]];
  const m=fixed.find(x=>x[0]==="M"),eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  function inequalities(x,y){
    const sd=x[1]-y[2],cd=y[3]-x[4];
    return [sd>=0,cd>=0,sd>0,cd>0,Math.min(sd,cd)>=0&&Math.max(sd,cd)>0];
  }
  const specs=[
    [["I",46,46,20,25],[false,true,false,false,false],["A","B","I","M"]],
    [["I",47,47,20,25],[true,true,false,false,false],["A","B","I","M"]],
    [["I",48,48,20,25],[true,true,true,false,true],["A","B","I"]],
    [["I",51,51,20,25],[true,true,true,false,true],["A","B","I"]],
    [["E",47,47,15,20],[true,true,false,true,true],["A","B","E"]]
  ];
  const rows=specs.map(([x,expectedVector,expectedFrontier])=>{
    const options=[...fixed,x];
    const actualVector=inequalities(x,m);
    const actualFrontier=options.filter(y=>options.filter(z=>z[0]!==y[0]).every(z=>!inequalities(z,y)[4])).map(y=>y[0]).sort();
    return {id:x[0],salary:x[1],actualVector,expectedVector,actualFrontier,expectedFrontier,pass:eq(actualVector,expectedVector)&&eq(actualFrontier,expectedFrontier)};
  });
  return {pass:rows.filter(r=>r.pass).length,total:rows.length,status:rows.every(r=>r.pass)?"PASS_TARGETED_DIAGNOSTIC":"FAIL_TARGETED_DIAGNOSTIC",rows};
}
