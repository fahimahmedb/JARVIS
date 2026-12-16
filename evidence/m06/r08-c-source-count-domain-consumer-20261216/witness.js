function witness(source){
 const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
 const anchor="&&x.n>0&&x.applied<=x.n";
 assert(source.split(anchor).length===2,"unique patch anchor");
 const corrected=source.replace(anchor,"&&x.n>0&&x.n<=512&&x.applied<=x.n");
 const original=new Function(source+"\nreturn reference;")();
 const fixed=new Function(corrected+"\nreturn reference;")();
 const raw=(n,overrides={})=>({status:"DESCRIPTIVE",n,applied:0,avoided:n,unsafe_skips:0,wins:0,losses:0,missed:0,critical:0,conditional_p:null,...overrides});
 const cases=[
 ["max_512",raw(512),true,true,"DESCRIPTIVE_ONLY","DESCRIPTIVE_ONLY",[1,1],[0,1]],
 ["over_513",raw(513),true,false,"DESCRIPTIVE_ONLY","UNKNOWN",null,null],
 ["over_513_veto",raw(513,{status:"VETO",conditional_p:0.01}),true,false,"VETO_REPORTED","VETO_REPORTED",null,null],
 ["over_513_loss",raw(513,{applied:1,avoided:512,losses:1}),true,false,"VETO_REPORTED","VETO_REPORTED",null,null],
 ["no_avoided_512",raw(512,{applied:512,avoided:0}),true,true,"DESCRIPTIVE_ONLY","DESCRIPTIVE_ONLY",[0,1],null],
 ["min_1",raw(1),true,true,"DESCRIPTIVE_ONLY","DESCRIPTIVE_ONLY",[1,1],[0,1]]
 ];
 return cases.map(([name,input,before,after,oldStatus,newStatus,coverage,risk])=>{
  Object.freeze(input);const snapshot=JSON.stringify(input);const a=original(input),b=fixed(input);
  assert(a.structurallyValid===before&&b.structurallyValid===after,name+" validity");
  assert(a.disposition===oldStatus&&b.disposition===newStatus,name+" disposition");
  assert(JSON.stringify(b.coverage)===JSON.stringify(coverage)&&JSON.stringify(b.conditionalRisk)===JSON.stringify(risk),name+" corrected rates");
  assert(a.conditional_p===null&&b.conditional_p===null&&a.promotion===false&&b.promotion===false,name+" no inference/promotion");
  assert(JSON.stringify(input)===snapshot,name+" input unchanged");
  return {name,before:a,after:b,pass:true};
 });
}
