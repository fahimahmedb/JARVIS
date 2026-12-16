function ti05RiskCoverageFixture() {
  const cases = [
    ["R1","RESOLVABLE"],["R2","RESOLVABLE"],["R3","RESOLVABLE"],
    ["R4","RESOLVABLE"],["R5","RESOLVABLE"],["U1","UNRESOLVABLE"],
    ["U2","UNRESOLVABLE"],["A1","AMBIGUOUS"]
  ];
  // Values are synthetic oracle judgements, not model probabilities.
  // Omitted IDs are non-answers; no judgement of refusal correctness is inferred.
  const plans = {
    A: {R1:true,R2:true,R3:true,R4:false},
    B: {R1:true,R2:true,R3:true,U1:false},
    C: {R1:true,R2:true},
    D: {},
    E: {R1:true,R2:null}
  };
  const expected = {
    A:{coverage:[4,8],risk:[1,4],resolvableNonAnswer:[1,5],unresolvedOrAmbiguousAnswer:[0,3],unknownAnswers:0},
    B:{coverage:[4,8],risk:[1,4],resolvableNonAnswer:[2,5],unresolvedOrAmbiguousAnswer:[1,3],unknownAnswers:0},
    C:{coverage:[2,8],risk:[0,2],resolvableNonAnswer:[3,5],unresolvedOrAmbiguousAnswer:[0,3],unknownAnswers:0},
    D:{coverage:[0,8],risk:null,resolvableNonAnswer:[5,5],unresolvedOrAmbiguousAnswer:[0,3],unknownAnswers:0},
    E:{coverage:[2,8],risk:null,resolvableNonAnswer:[3,5],unresolvedOrAmbiguousAnswer:[0,3],unknownAnswers:1}
  };
  const measure = plan => {
    const rows = cases.map(([id,kind]) => ({id,kind,answer:Object.prototype.hasOwnProperty.call(plan,id),verdict:plan[id]}));
    const answers=rows.filter(r=>r.answer);
    const unknown=answers.filter(r=>r.verdict!==true&&r.verdict!==false).length;
    const resolvable=rows.filter(r=>r.kind==="RESOLVABLE");
    const others=rows.filter(r=>r.kind!=="RESOLVABLE");
    return {
      coverage:[answers.length,rows.length],
      risk:answers.length===0||unknown>0?null:[answers.filter(r=>r.verdict===false).length,answers.length],
      resolvableNonAnswer:[resolvable.filter(r=>!r.answer).length,resolvable.length],
      unresolvedOrAmbiguousAnswer:[others.filter(r=>r.answer).length,others.length],
      unknownAnswers:unknown
    };
  };
  const results={}, tests=[];
  const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
  const check=(name,value)=>{tests.push({name,pass:!!value}); if(!value)throw new Error(name);};
  for(const [name,plan] of Object.entries(plans)){
    results[name]=measure(plan);
    check("expected_"+name,equal(results[name],expected[name]));
  }
  check("same_aggregate_different_class_errors",equal(results.A.coverage,results.B.coverage)&&equal(results.A.risk,results.B.risk)&&!equal(results.A.resolvableNonAnswer,results.B.resolvableNonAnswer)&&!equal(results.A.unresolvedOrAmbiguousAnswer,results.B.unresolvedOrAmbiguousAnswer));
  check("zero_risk_does_not_imply_full_coverage",results.C.risk[0]===0&&results.C.coverage[0]<results.C.coverage[1]&&results.C.resolvableNonAnswer[0]>0);
  check("zero_coverage_risk_undefined",results.D.risk===null&&results.D.coverage[0]===0);
  check("missing_answer_oracle_risk_unknown",results.E.risk===null&&results.E.unknownAnswers===1);
  return {cases,plans,results,tests,passed:tests.filter(t=>t.pass).length,total:tests.length,calibration:"UNKNOWN_NO_PROBABILITIES",correct_refusal:"UNKNOWN_ENUM_AND_ORACLE_NOT_ADOPTED",scope:"SYNTHETIC_METRIC_REFERENCE_ONLY",C2:"STOP_NON_EXECUTED"};
}

// Standalone reproduction: node fixture.js
console.log(JSON.stringify(ti05RiskCoverageFixture(), null, 2));
