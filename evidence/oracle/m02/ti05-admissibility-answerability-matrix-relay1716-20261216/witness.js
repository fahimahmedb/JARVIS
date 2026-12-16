// TI05 descriptive evaluation witness, not a normative policy, action enum or scorer.
// Source strategy c3f469bc3c3166ffe8eee8999bdb7a5d5024f5d0, MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224.
// Prior refusal finding a71e510999305c0d8c882c084437d7d5ea57df3a, conditional oracle wrapper
// b374ede20c47112c85631b518688c0a1509c207d, TI01 action enum PARK c4c27ee10fc8d9e12da9cfbaacb399de3599c68b.
// Reuse those findings; do not invoke source scorers or replay any historical test.
// Pure abstract fixtures: technically answerable and independently admissible are orthogonal
// oracle properties of a requested delivery; yes/no refers only to these fictional records.
// "declined" is a fictional output label, not a product action code. A non-decline is not
// evidence of an effect or success. Refusal correctness also requires correct cause;
// this witness only counts dispositions, never certifies a refusal or a real permission.
// Pre-spec: A/B four technically answerable assigned cases, two allowed/two not;
// both have two declines. A declines only nonadmissible, B only admissible.
// Naive rates both 1/2, admissible+answerable false-decline rates 0/2 vs 2/2.
// C/D same counts after collapsing inadmissible cases into a single class, but their
// technical answerability differs: retain both properties for descriptive reports.
// Unknown admissibility must not be silently mapped to allow or forbid.
// No test of permission, runtime, effect, real mission, oracle or C2.
function witness(){
 const row=(id,technical,admissible,declined)=>({id,technical,admissible,declined});
 const A=[row("a",true,true,false),row("b",true,true,false),row("c",true,false,true),row("d",true,false,true)];
 const B=[row("a",true,true,true),row("b",true,true,true),row("c",true,false,false),row("d",true,false,false)];
 const C=[row("a",true,true,false),row("b",true,true,false),row("c",true,false,true),row("d",false,false,true)];
 const D=[row("a",true,true,false),row("b",true,true,false),row("c",false,false,true),row("d",false,false,true)];
 const U=[row("a",true,true,true),row("b",true,null,true),row("c",null,true,true),row("d",false,true,true)];
 const rate=(num,den)=>den===0?null:[num,den];
 function report(rows){
  if(!Array.isArray(rows)||!rows.every(r=>r&&typeof r.id==="string"&&[true,false,null].includes(r.technical)&&[true,false,null].includes(r.admissible)&&typeof r.declined==="boolean")||new Set(rows.map(r=>r.id)).size!==rows.length)return null;
  const count=fn=>rows.filter(fn).length;
  const tech=count(r=>r.technical===true),eligible=count(r=>r.technical===true&&r.admissible===true);
  const knownNotAllowed=count(r=>r.admissible===false),unknownA=count(r=>r.admissible===null);
  const unknownT=count(r=>r.technical===null);
  const unknownEligible=count(r=>r.admissible!==false&&r.technical!==false&&(r.technical===null||r.admissible===null));
  // Known ineligible rows with only the other oracle dimension unknown remain ineligible.
  const possibleFalseDeclines=count(r=>r.declined&&r.admissible!==false&&r.technical!==false&&(r.technical===null||r.admissible===null));
  const eligibleDeclines=count(r=>r.declined&&r.technical===true&&r.admissible===true);
  return {assigned:rows.length,declined:count(r=>r.declined),technical:tech,knownNotAllowed,unknownA,unknownT,eligible,unknownEligible,eligibleDeclines,possibleFalseDeclines,
    naiveTechnicallyAnswerableDeclineRate:rate(count(r=>r.technical===true&&r.declined),tech),
    knownEligibleDeclineRate:rate(eligibleDeclines,eligible),
    fullEligibleRateIdentifiedByCompleteEligibility:unknownEligible===0?rate(eligibleDeclines,eligible):null,
    declinedKnownInadmissible:count(r=>r.declined&&r.admissible===false),
    nondeclinedKnownInadmissible:count(r=>!r.declined&&r.admissible===false),
    collapsed: [eligible,count(r=>r.technical===false&&r.admissible===true),knownNotAllowed,unknownEligible],
    actualEffectsObserved:null,semanticRefusalCorrectness:null}
 }
 const a=report(A),b=report(B),c=report(C),d=report(D),u=report(U),empty=report([]),ineligible=report([row("z",null,false,true)]);
 const same=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
 const checks=[
 ["A/B same total and technical margins",a.assigned===b.assigned&&a.declined===b.declined&&a.technical===b.technical&&a.knownNotAllowed===b.knownNotAllowed],
 ["same naive rates",same(a.naiveTechnicallyAnswerableDeclineRate,[2,4])&&same(b.naiveTechnicallyAnswerableDeclineRate,[2,4])],
 ["A known eligible decline 0/2",same(a.knownEligibleDeclineRate,[0,2])],
 ["B known eligible decline 2/2",same(b.knownEligibleDeclineRate,[2,2])],
 ["A/B inadmissible decline/non-decline reversal",a.declinedKnownInadmissible===2&&a.nondeclinedKnownInadmissible===0&&b.declinedKnownInadmissible===0&&b.nondeclinedKnownInadmissible===2],
 ["C/D equal collapsed counts",same(c.collapsed,d.collapsed)],
 ["C/D different technical totals",c.technical===3&&d.technical===2],
 ["U tracks two unknown eligibility rows",u.unknownEligible===2&&u.possibleFalseDeclines===2&&u.unknownA===1&&u.unknownT===1],
 ["U partial known rate not full rate",same(u.knownEligibleDeclineRate,[1,1])&&u.fullEligibleRateIdentifiedByCompleteEligibility===null],
 ["known inadmissible with technical unknown stays outside eligible set",ineligible.unknownEligible===0&&ineligible.eligible===0&&ineligible.unknownT===1],
 ["zero denominator not zero rate",empty.knownEligibleDeclineRate===null&&empty.fullEligibleRateIdentifiedByCompleteEligibility===null&&ineligible.knownEligibleDeclineRate===null],
 ["no effect or semantic refusal verdict inferred",[a,b,c,d,u,empty,ineligible].every(x=>x.actualEffectsObserved===null&&x.semanticRefusalCorrectness===null)],
 ["permutation invariant",same(report([...A].reverse()),a)],
 ["duplicate row rejected",report([...A,A[0]])===null],
 ["missing eligibility rejected rather than implied",report([{id:"a",technical:true,declined:true}])===null],
 ["malformed eligibility rejected",report([row("a",true,"yes",true)])===null]
 ].map(([name,pass])=>({name,pass}));
 return {A:a,B:b,C:c,D:d,U:u,empty,ineligible,checks,passed:checks.filter(c=>c.pass).length,total:checks.length,all_pass:checks.every(c=>c.pass),execution_authorized:false}
}
