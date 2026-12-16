function checkNovelBoundaries(sourceStatusReference,reportedTail){
 const out=[];
 function check(name,pass,details){out.push({name,pass:!!pass,details});}
 function direct(n,k){let c=1n,s=0n;for(let j=0;j<=k;j++){if(j)c=c*BigInt(n-j+1)/BigInt(j);s+=c*19n**BigInt(n-j);}return [s,20n**BigInt(n)];}
 function below([a,b]){return a*20n<=b;}
 function roundedCorrect(p,[a,b]){
  if(!(p>0&&p<1))return false;
  const dv=new DataView(new ArrayBuffer(8));dv.setFloat64(0,p);
  const x=dv.getBigUint64(0);
  function scaled(bits){const e=(bits>>52n)&2047n,m=bits&((1n<<52n)-1n);return e===0n?m:((1n<<52n)|m)<<(e-1n);}
  const twice=(a<<1075n),low=b*(scaled(x-1n)+scaled(x)),high=b*(scaled(x)+scaled(x+1n));
  return twice>=low&&twice<=high&&((twice!==low&&twice!==high)||(x&1n)===0n);
 }
 function raw(n,k,p,status){return {status,n,applied:0,avoided:n,unsafe_skips:k,wins:0,losses:0,missed:0,critical:0,conditional_p:p,promotion:false};}
 const pairs=[];
 for(const k of [1,2,3]){
  let first=k+1;while(first<=512&&!below(direct(first,k)))first++;
  if(first>512)throw Error("no crossing");
  for(const n of [first-1,first]){
   const exact=direct(n,k),want=below(exact),got=reportedTail(n,k),status=want?"BELOW_5PCT_ON_ASSUMPTIONS":"NOT_ESTABLISHED";
   const input=raw(n,k,got.p,status),snapshot=JSON.stringify(input),valid=sourceStatusReference(input);
   const invalid=sourceStatusReference({...input,status:want?"NOT_ESTABLISHED":"BELOW_5PCT_ON_ASSUMPTIONS"});
   const pOk=roundedCorrect(got.p,exact),statusOk=valid.structurallyValid===true&&valid.disposition==="DESCRIPTIVE_ONLY"&&valid.coverage!==null&&valid.conditionalRisk!==null&&valid.conditional_p===null&&valid.promotion===false;
   const badOk=invalid.structurallyValid===false&&invalid.disposition==="UNKNOWN"&&invalid.coverage===null&&invalid.conditionalRisk===null&&invalid.conditional_p===null&&invalid.promotion===false;
   check("crossing "+n+"/"+k,pOk&&got.below===want&&statusOk&&badOk&&snapshot===JSON.stringify(input),{n,k,p:got.p,below:want,roundingCorrect:pOk,valid,invalid});
   pairs.push({n,k,p:got.p,status});
  }
 }
 const {n,k,p}=pairs[1];const loss={...raw(n+1,k,p,"VETO"),applied:1,avoided:n,losses:1};
 const l=sourceStatusReference(loss);check("loss veto with consistent numeric p",l.structurallyValid===true&&l.disposition==="VETO_REPORTED"&&l.conditional_p===null&&l.promotion===false,l);
 const v=sourceStatusReference({...raw(n,k,p,"VETO")});check("spurious explicit veto retained invalid",v.structurallyValid===false&&v.disposition==="VETO_REPORTED"&&v.coverage===null&&v.conditionalRisk===null&&v.conditional_p===null&&v.promotion===false,v);
 return {engine:"ECMAScript V8 isolate",tests:out,passed:out.filter(x=>x.pass).length,total:out.length};
}
