function witness(){
 const assert=(ok,msg)=>{if(!ok)throw Error(msg)};
 const gcd=(a,b)=>b?gcd(b,a%b):a;
 const rat=(a,b)=>{const g=gcd(a,b);return [a/g,b/g]};
 const cmp=(a,b)=>a[0]*b[1]-b[0]*a[1];
 const equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const names=["P","S","F","U","X"];
 function bound(n,v){
   const unknown={status:"UNKNOWN",coverage:null,risk:null,undefinedPossible:null,conditional_p:null,promotion:false};
   if(!Number.isSafeInteger(n)||n<=0||n>1000000||!v||typeof v!=="object"||Array.isArray(v)||Object.keys(v).length!==5||!names.every(k=>Object.hasOwn(v,k)&&Number.isSafeInteger(v[k])&&v[k]>=0&&v[k]<=n))return unknown;
   const {P,S,F,U,X}=v;
   if(P+S+F+U+X!==n)return unknown;
   const A=S+F+U,m=A+X;
   return {status:"DESCRIPTIVE_COMPLETION_BOUNDS",coverage:[rat(A,n),rat(m,n)],risk:m===0?null:[rat(F,m),rat(F+U+X,m)],undefinedPossible:A===0,conditional_p:null,promotion:false};
 }
 const v=(P,S,F,U,X)=>({P,S,F,U,X});
 const compositions=(k,n)=>k===1?[[n]]:Array.from({length:n+1},(_,x)=>compositions(k-1,n-x).map(a=>[x,...a])).flat();
 function oracle(n,{P,S,F,U,X}){
   let cov=null,risk=null,undef=false,completions=0;
   const add=(range,q)=>range===null?[q,q]:[cmp(q,range[0])<0?q:range[0],cmp(q,range[1])>0?q:range[1]];
   for(const [xp,xs,xf] of compositions(3,X))for(let uf=0;uf<=U;uf++){
     const a=S+F+U+xs+xf;
     cov=add(cov,rat(a,n));if(a===0)undef=true;else risk=add(risk,rat(F+uf+xf,a));completions++;
   }
   return {cov,risk,undef,completions};
 }
 const groups=[],group=(name,ok)=>{assert(ok,name);groups.push(name)};
 const complete=bound(5,v(2,2,1,0,0));group("complete collapse",equal(complete.coverage,[[3,5],[3,5]])&&equal(complete.risk,[[1,3],[1,3]])&&!complete.undefinedPossible);
 const partial=bound(8,v(2,1,1,2,2));group("incomplete sharp endpoints",equal(partial.coverage,[[1,2],[3,4]])&&equal(partial.risk,[[1,6],[5,6]])&&!partial.undefinedPossible);
 const never=bound(3,v(3,0,0,0,0)),maybe=bound(3,v(2,0,0,0,1)),always=bound(3,v(2,0,0,1,0));
 group("denominator states distinct",never.risk===null&&never.undefinedPossible&&equal(maybe.risk,[[0,1],[1,1]])&&maybe.undefinedPossible&&equal(always.risk,[[0,1],[1,1]])&&!always.undefinedPossible);
 let count=0,completions=0;
 for(let n=1;n<=8;n++)for(const a of compositions(5,n)){const x=v(...a),r=bound(n,x),o=oracle(n,x);assert(equal(r.coverage,o.cov)&&equal(r.risk,o.risk)&&r.undefinedPossible===o.undef&&r.conditional_p===null&&!r.promotion,"enumerated oracle");count++;completions+=o.completions;}
 group("all count-composition endpoints match independent completion enumeration",count>0);
 let refinements=0;
 for(let n=1;n<=6;n++)for(const a of compositions(5,n)){const x=v(...a),r=bound(n,x);for(const [from,to] of [["X","P"],["X","S"],["X","F"],["X","U"],["U","S"],["U","F"]]){if(!x[from])continue;const y={...x,[from]:x[from]-1,[to]:x[to]+1},s=bound(n,y);
 assert(cmp(s.coverage[0],r.coverage[0])>=0&&cmp(s.coverage[1],r.coverage[1])<=0,"coverage monotonic");
 assert(!s.undefinedPossible||r.undefinedPossible,"undefined cannot newly appear");
 if(s.risk!==null){assert(r.risk!==null&&cmp(s.risk[0],r.risk[0])>=0&&cmp(s.risk[1],r.risk[1])<=0,"risk monotonic");}refinements++;
 }}
 group("refinement monotonicity",refinements>0);
 const malformed=[[0,v(0,0,0,0,0)],[null,v(1,0,0,0,0)],[2,v(1,0,0,0,0)],[2,v(1,true,0,0,0)],[2,v(3,0,0,0,-1)],[2,{P:1,S:1,F:0,U:0}],[2,{...v(1,1,0,0,0),extra:0}],[2,v(1,0.5,0.5,0,0)],[2,null]];
 const raw=Object.freeze(v(1,1,0,0,0)),before=JSON.stringify(raw);bound(2,raw);
 group("malformed count or universe unknown; raw unchanged",malformed.every(([n,x])=>{const r=bound(n,x);return r.status==="UNKNOWN"&&r.risk===null&&r.coverage===null&&r.conditional_p===null&&!r.promotion})&&JSON.stringify(raw)===before);
 const base=bound(4,v(1,1,0,1,1)),low=bound(4,v(1,3,0,0,0)),high=bound(4,v(1,1,2,0,0));group("complete-case ambiguity",equal(base.risk,[[0,1],[2,3]])&&equal(low.risk,[[0,1],[0,1]])&&equal(high.risk,[[2,3],[2,3]]));
 return {groups:groups.length,tests:groups,countCompositions:count,completionCases:completions,oneObservationRefinements:refinements,malformed:malformed.length,example:partial,scope:"sharp logical bounds among completions of synthetic counts; no statistical inference, authentication, adoption or model qualification"};
}
