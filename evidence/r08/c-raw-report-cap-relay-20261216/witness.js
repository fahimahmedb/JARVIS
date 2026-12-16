function run(reference,singleRawReference){
 const nominal=n=>({status:"DESCRIPTIVE",n,applied:0,avoided:n,unsafe_skips:0,wins:0,losses:0,missed:0,critical:0,conditional_p:0.01});
 const tests=[];
 function check(name,input,fn,expected){
  const before=JSON.stringify(input);const actual=fn(input);
  const pass=JSON.stringify(actual)===JSON.stringify(expected)&&JSON.stringify(input)===before;
  tests.push({name,pass,actual}); 
 }
 const valid={disposition:"DESCRIPTIVE_ONLY",structurallyValid:true,coverage:[1,1],conditionalRisk:[0,1],conditional_p:null,promotion:false};
 const invalid={disposition:"UNKNOWN",structurallyValid:false,coverage:null,conditionalRisk:null,conditional_p:null,promotion:false};
 const veto={...invalid,disposition:"VETO_REPORTED"};
 check("raw maximum",nominal(512),singleRawReference,valid);
 check("raw above maximum",nominal(513),singleRawReference,invalid);
 check("raw explicit veto", {...nominal(513),status:"VETO"},singleRawReference,veto);
 check("raw loss veto", {...nominal(513),applied:1,avoided:512,losses:1},singleRawReference,veto);
 check("abstract unchanged",nominal(513),reference,valid);
 check("missed structure",{...nominal(512),missed:1},singleRawReference,invalid);
 check("critical structure",{...nominal(512),critical:1},singleRawReference,veto);
 check("malformed count",{...nominal(512),n:"512"},singleRawReference,invalid);
 return {engine:"ECMAScript V8 isolate",tests,passed:tests.filter(t=>t.pass).length,total:tests.length};
}
