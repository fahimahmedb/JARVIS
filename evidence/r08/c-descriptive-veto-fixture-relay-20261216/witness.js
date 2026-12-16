function witness(){
 const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
 const keys=["n","applied","avoided","unsafe_skips","wins","losses","missed","critical"];
 const int=v=>Number.isSafeInteger(v)&&v>=0;
 const known=new Set(["VETO","DESCRIPTIVE","BELOW_5PCT_ON_ASSUMPTIONS","NOT_ESTABLISHED"]);
 const gcd=(a,b)=>b?gcd(b,a%b):a;
 const ratio=(a,b)=>b===0?null:[a/gcd(a,b),b/gcd(a,b)];
 // A synthetic reference, not a normative schema or consumer.
 function reference(raw){
  const valid=raw!==null&&typeof raw==="object"&&!Array.isArray(raw);
  const x=valid?raw:{};
  const veto=x.status==="VETO"||[x.critical,x.losses].some(v=>int(v)&&v>0);
  const structurallyValid=valid&&known.has(x.status)&&keys.every(k=>int(x[k]))&&x.n>0&&x.applied<=x.n&&x.avoided===x.n-x.applied&&x.unsafe_skips<=x.avoided&&x.wins<=x.applied&&x.losses<=x.applied-x.wins&&x.missed<=x.avoided&&x.critical<=x.n&&(x.conditional_p===undefined||x.conditional_p===null||typeof x.conditional_p==="number"&&Number.isFinite(x.conditional_p)&&x.conditional_p>=0&&x.conditional_p<=1);
  // A reported veto is retained conservatively, not certified as an actual event.
  return {disposition:veto?"VETO_REPORTED":structurallyValid?"DESCRIPTIVE_ONLY":"UNKNOWN",structurallyValid,coverage:structurallyValid?ratio(x.avoided,x.n):null,conditionalRisk:structurallyValid?ratio(x.unsafe_skips,x.avoided):null,conditional_p:null,promotion:false};
 }
 const x={status:"BELOW_5PCT_ON_ASSUMPTIONS",n:4,applied:1,avoided:3,unsafe_skips:1,wins:1,losses:0,missed:0,critical:0,conditional_p:0.01};
 const out=[],group=(name,ok)=>{assert(ok,name);out.push(name)};
 const ref=reference(x);
 const noP={...x};delete noP.conditional_p;
 const variant=[{...x,conditional_p:1},{...x,conditional_p:null},noP,{...x,independent:true,frozen:true},{...x,status:"NOT_ESTABLISHED"},{...x,status:"DESCRIPTIVE"}];
 group("valid p, absence, caller flags and ordinary statuses do not change C",ref.disposition==="DESCRIPTIVE_ONLY"&&ref.conditional_p===null&&variant.every(v=>JSON.stringify(reference(v))===JSON.stringify(ref)));
 const veto=[{status:"VETO"},{...x,status:"VETO",conditional_p:NaN},{...x,status:"VETO",n:false},{...x,status:"VETO",unsafe_skips:6}];
 group("explicit veto preserved despite malformed report",veto.every(v=>reference(v).disposition==="VETO_REPORTED"&&!reference(v).structurallyValid&&reference(v).conditional_p===null&&!reference(v).promotion));
 const positive=[{status:"DESCRIPTIVE",critical:1},{...x,losses:1},{...x,critical:1,n:0},{...x,status:"UNRECOGNIZED",losses:1}];
 group("reported positive critical/loss takes precedence",positive.every(v=>reference(v).disposition==="VETO_REPORTED"&&reference(v).conditional_p===null&&!reference(v).promotion));
 const malformed=[{...x,status:"UNKNOWN"},{...x,applied:true},{...x,unsafe_skips:4},{...x,avoided:2},{...x,wins:2},{...x,critical:-1},{...x,conditional_p:NaN},{...x,conditional_p:1.1},{...x,conditional_p:"0.01"},null,{...x,n:Infinity}];
 group("malformed without veto remains unknown",malformed.every(v=>reference(v).disposition==="UNKNOWN"&&reference(v).coverage===null&&reference(v).conditionalRisk===null&&reference(v).conditional_p===null));
 const zero={...x,n:2,applied:2,avoided:0,unsafe_skips:0};const noN={...x};delete noN.n;
 group("zero avoided or absent/zero n not imputed",reference(zero).disposition==="DESCRIPTIVE_ONLY"&&reference(zero).conditionalRisk===null&&reference(zero).coverage[0]===0&&[noN,{...x,n:0}].every(v=>reference(v).disposition==="UNKNOWN"));
 let comparisons=0,reportedVeto=0;
 for(let n=1;n<=4;n++)for(let applied=0;applied<=n;applied++){const a=n-applied;for(let unsafe=0;unsafe<=a;unsafe++)for(let wins=0;wins<=applied;wins++)for(let losses=0;losses<=applied-wins;losses++)for(let missed=0;missed<=a;missed++)for(let critical=0;critical<=n;critical++){
 const v={status:"BELOW_5PCT_ON_ASSUMPTIONS",n,applied,avoided:a,unsafe_skips:unsafe,wins,losses,missed,critical,conditional_p:0.001};
 const r=reference(v),shouldVeto=losses>0||critical>0;
 assert(r.structurallyValid&&r.disposition===(shouldVeto?"VETO_REPORTED":"DESCRIPTIVE_ONLY")&&r.conditional_p===null&&!r.promotion,"enumerated disposition");
 assert(r.coverage[0]*n===a*r.coverage[1],"coverage oracle");
 assert(a===0?r.conditionalRisk===null:r.conditionalRisk[0]*a===unsafe*r.conditionalRisk[1],"conditional rate oracle");
 comparisons++;reportedVeto+=Number(shouldVeto);
 }}
 group("finite enumeration matches arithmetic reference",comparisons>0);
 const rawA=Object.freeze({...x,status:"VETO",conditional_p:0.01}),rawB={...x,status:"BAD",conditional_p:null},rawC={...rawB};delete rawC.conditional_p;
 const raw=[rawA,rawB,rawC],before=raw.map(v=>JSON.stringify(v));raw.forEach(reference);group("raw evidence untouched; absent and null remain distinct",raw.every((v,i)=>JSON.stringify(v)===before[i])&&before[1]!==before[2]);
 return {groups:out.length,tests:out,comparisons,reportedVeto,malformed:malformed.length,scope:"synthetic fixture reference for M02 current C; no actual consumer, source integration, inference or qualification"};
}
