function run(reference,singleRawReference,exactRawReference){
 const nominal={status:"DESCRIPTIVE",n:1,applied:0,avoided:1,unsafe_skips:0,wins:0,losses:0,missed:0,critical:0,conditional_p:null,promotion:false};
 const valid={disposition:"DESCRIPTIVE_ONLY",structurallyValid:true,coverage:[1,1],conditionalRisk:[0,1],conditional_p:null,promotion:false};
 const invalid={disposition:"UNKNOWN",structurallyValid:false,coverage:null,conditionalRisk:null,conditional_p:null,promotion:false};
 const veto={...invalid,disposition:"VETO_REPORTED"};
 const tests=[];
 function check(name,input,fn,expected){const before=JSON.stringify(input);const actual=fn(input);tests.push({name,pass:JSON.stringify(actual)===JSON.stringify(expected)&&JSON.stringify(input)===before,actual});}
 check("baseline accepts true",{...nominal,promotion:true},singleRawReference,valid);
 check("explicit false",nominal,exactRawReference,valid);
 check("true",{...nominal,promotion:true},exactRawReference,invalid);
 const {promotion,...missing}=nominal;
 check("absent",missing,exactRawReference,invalid);
 for(const p of ["false",0,null])check("nonboolean "+JSON.stringify(p),{...nominal,promotion:p},exactRawReference,invalid);
 check("true explicit veto",{...nominal,promotion:true,status:"VETO"},exactRawReference,veto);
 check("true loss veto",{...nominal,promotion:true,applied:1,avoided:0,losses:1},exactRawReference,veto);
 check("false over cap",{...nominal,n:513,avoided:513},exactRawReference,invalid);
 check("abstract unchanged",{...nominal,promotion:true},reference,valid);
 return {engine:"ECMAScript V8 isolate",tests,passed:tests.filter(t=>t.pass).length,total:tests.length};
}
