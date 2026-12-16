function run(exactRawReference,sourceStatusReference,reportedTail,oracle){
 const tests=[];
 function record(name,pass,actual){tests.push({name,pass,actual});}
 for(const o of oracle){
  const got=reportedTail(o.n,o.errors);
  record("CPython Fraction "+o.n+"/"+o.errors,got.p===o.p&&got.below===o.below,got);
 }
 const nominal=(n=59)=>({status:"DESCRIPTIVE",n,applied:0,avoided:n,unsafe_skips:0,wins:0,losses:0,missed:0,critical:0,conditional_p:null,promotion:false});
 const expected=(x,disposition="DESCRIPTIVE_ONLY",valid=true)=>({disposition,structurallyValid:valid,coverage:valid?(x.avoided===0?[0,1]:x.avoided===x.n?[1,1]:[x.avoided,x.n]):null,conditionalRisk:valid&&x.avoided>0?[0,1]:null,conditional_p:null,promotion:false});
 const check=(name,x,disposition,valid,fn=sourceStatusReference)=>{
  const before=JSON.stringify(x),got=fn(x),want=expected(x,disposition,valid);
  record(name,JSON.stringify(got)===JSON.stringify(want)&&JSON.stringify(x)===before,got);
 };
 const p58=oracle.find(o=>o.n===58).p,p59=oracle.find(o=>o.n===59).p;
 check("above exact threshold",{...nominal(58),conditional_p:p58,status:"NOT_ESTABLISHED"},"DESCRIPTIVE_ONLY",true);
 check("below exact threshold",{...nominal(),conditional_p:p59,status:"BELOW_5PCT_ON_ASSUMPTIONS"},"DESCRIPTIVE_ONLY",true);
 check("null descriptive",nominal(),"DESCRIPTIVE_ONLY",true);
 const wrong={...nominal(),conditional_p:p59,status:"NOT_ESTABLISHED"};
 check("baseline accepts wrong status",wrong,"DESCRIPTIVE_ONLY",true,exactRawReference);
 check("wrong status",wrong,"UNKNOWN",false);
 check("wrong p same side",{...nominal(),conditional_p:0.04,status:"BELOW_5PCT_ON_ASSUMPTIONS"},"UNKNOWN",false);
 const {conditional_p,...missing}=nominal();check("missing p",missing,"UNKNOWN",false);
 const none={...nominal(1),applied:1,avoided:0};
 check("no avoided null",none,"DESCRIPTIVE_ONLY",true);
 check("no avoided numeric",{...none,conditional_p:1,status:"NOT_ESTABLISHED"},"UNKNOWN",false);
 const critical={...none,critical:1,status:"VETO"};
 check("critical null",critical,"VETO_REPORTED",true);
 check("critical numeric",{...critical,conditional_p:1},"VETO_REPORTED",false);
 check("loss numeric veto",{...nominal(60),applied:1,avoided:59,losses:1,conditional_p:p59,status:"VETO"},"VETO_REPORTED",true);
 check("spurious veto",{...nominal(),status:"VETO"},"VETO_REPORTED",false);
 return {engine:"ECMAScript V8 isolate",tests,passed:tests.filter(t=>t.pass).length,total:tests.length};
}
