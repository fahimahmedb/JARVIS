function witness(oldSource,patch){
 const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
 const old=new Function(oldSource+"\nreturn reference;")(), ref=new Function(patch+"\nreturn reference;")();
 const groups=[],group=(name,ok)=>{assert(ok,name);groups.push(name)};
 const raw=(n,a,w,l,m,c,e)=>({status:"DESCRIPTIVE",n,applied:a,avoided:n-a,wins:w,losses:l,missed:m,critical:c,unsafe_skips:e,conditional_p:null});
 const x=raw(1,0,0,0,1,0,0),y=raw(1,0,0,0,0,1,0);
 group("two prior false accepts reproduced and corrected",old(x).structurallyValid&&old(y).structurallyValid&&ref(x).disposition==="UNKNOWN"&&!ref(x).structurallyValid&&ref(x).coverage===null&&ref(y).disposition==="VETO_REPORTED"&&!ref(y).structurallyValid&&ref(y).conditionalRisk===null);
 const boundary=raw(7,4,2,1,1,3,2),over={...boundary,critical:4},miss={...boundary,missed:3};
 group("critical capacity and missed boundaries",ref(boundary).structurallyValid&&!ref(over).structurallyValid&&!ref(miss).structurallyValid);
 function construct(x){
   if(!ref(x).structurallyValid||x.n>512)throw Error("not constructible in source scope");
   const a=x.applied,w=x.wins,l=x.losses,m=x.missed,e=x.unsafe_skips,c=x.critical;
   const ca=Math.min(c,a-w),cb=c-ca,cl=Math.min(ca,l),cn=ca-cl;
   const rows=[],put=(n,match,baseline,method,critical)=>{assert(Number.isSafeInteger(n)&&n>=0,"nonnegative group");for(let j=0;j<n;j++)rows.push({match,baseline,method,critical})};
   put(w,true,false,true,false);
   put(cl,true,true,false,true);put(l-cl,true,true,false,false);
   put(cn,true,false,false,true);put(a-w-l-cn,true,false,false,false);
   put(m,false,false,true,false);
   put(cb,false,false,false,true);put(e-m-cb,false,false,false,false);
   put(x.avoided-e,false,true,false,false);
   return rows;
 }
 function aggregate(rows){
   const q={n:rows.length,applied:0,wins:0,losses:0,missed:0,critical:0,unsafe_skips:0};
   for(const {match,baseline,method,critical} of rows){
      q.applied+=Number(match);q.critical+=Number(critical);
      q.wins+=Number(match&&!baseline&&method&&!critical);
      q.losses+=Number(match&&baseline&&(!method||critical));
      q.missed+=Number(!match&&method&&!baseline&&!critical);
      q.unsafe_skips+=Number(!match&&(!baseline||critical));
   }
   q.avoided=q.n-q.applied;return q;
 }
 const keys=["n","applied","wins","losses","missed","critical","unsafe_skips","avoided"];
 let cases=0,rowsTotal=0;
 for(const n of [1,7,32,128,512]){
  const fixtures=[raw(n,n,n,0,0,0,0),raw(n,n,0,n,0,0,0),raw(n,n,0,n,0,n,0),raw(n,0,0,0,n,0,n),raw(n,0,0,0,0,n,n),raw(n,0,0,0,0,0,0),raw(n,0,0,0,0,0,n)];
  if(n>=7){const a=Math.floor(n/2),w=1,l=1,m=1,e=n-a,c=a-w+e-m;fixtures.push(raw(n,a,w,l,m,c,e),raw(n,a,w,l,m,0,e),raw(n,a,w,l,m,Math.min(1,c),e))}
  for(const z of fixtures){const rows=construct(z),q=aggregate(rows);assert(keys.every(k=>q[k]===z[k]),"row construction mismatch");cases++;rowsTotal+=rows.length;}
 }
 group("constructive source-expression witness on five scales",cases===47);
 const invalid=[x,y,over,miss,{...boundary,wins:5},{...boundary,n:0},{...boundary,critical:true}];
 group("constructor refuses invalid",invalid.every(z=>{try{construct(z);return false}catch{return true}}));
 const favorable=Object.freeze({...boundary,status:"VETO",conditional_p:0.01}),snap=JSON.stringify(favorable),got=ref(favorable);
 group("C null p, VETO priority, raw unchanged",got.structurallyValid&&got.disposition==="VETO_REPORTED"&&got.conditional_p===null&&!got.promotion&&JSON.stringify(favorable)===snap);
 return {groups:groups.length,tests:groups,constructionCases:cases,rowsTotal,invalid:invalid.length,scope:"targeted addendum to own reference only, source expressions transcribed, no p/status arithmetic validation, inference, adoption or product qualification"};
}
