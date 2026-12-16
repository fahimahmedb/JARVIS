function witness(rows) {
 const checks=[];function check(name,ok){checks.push({name,pass:!!ok});if(!ok)throw Error(name)}
 check("30 unique mission-seed rows and valid permutations",rows.length===30 && new Set(rows.map(r=>r.s+":"+r.m)).size===30 && rows.every(r=>Number.isInteger(r.s)&&r.s>=0&&r.s<3&&Number.isInteger(r.m)&&r.m>=0&&r.m<10&&r.order.slice().sort((a,b)=>a-b).join()==="0,1,2,3,4,5"));
 const pop=n=>{let k=0;while(n){n&=n-1;k++}return k};
 const tab=Array.from({length:3},()=>Array.from({length:64},()=>Array(6).fill(0)));
 for(const {s,m,order} of rows)for(let mask=0;mask<64;mask++)for(let p=0;p<6;p++)if(mask&(1<<p))tab[s][mask][order[p]]|=1<<m;
 function fast(mask){const bs=[tab[0][mask&63],tab[1][(mask>>6)&63],tab[2][(mask>>12)&63]];return {counts:bs.map(x=>x.map(pop)),robust:bs[0].map((x,l)=>pop(x&bs[1][l]&bs[2][l]))}}
 function direct(mask){let counts=Array.from({length:3},()=>Array(6).fill(0)), hit=Array.from({length:10},()=>Array(6).fill(0));for(const {s,m,order} of rows)for(let p=0;p<6;p++)if(mask&(1<<(6*s+p))){counts[s][order[p]]++;hit[m][order[p]]++}return {counts,robust:Array.from({length:6},(_,l)=>hit.filter(x=>x[l]===3).length)}}
 const pairs=[];for(let a=0;a<6;a++)for(let b=a+1;b<6;b++)pairs.push({a,b,n:0,max:-1,mask:null,reverseMax:-1,allN:0,allMax:-1,allMask:null});
 let examined=0,allN=0,stride=0;for(let mask=0;mask<(1<<18);mask++){const x=fast(mask);examined++;const all=x.counts.every(c=>c.every(v=>v===c[0]));if(all)allN++;if(mask%257===0){if(JSON.stringify(x)!==JSON.stringify(direct(mask)))throw Error("stride "+mask);stride++}for(const p of pairs){if(!x.counts.every(c=>c[p.a]===c[p.b]))continue;const d=Math.abs(x.robust[p.a]-x.robust[p.b]);p.n++;p.reverseMax=Math.max(p.reverseMax,Math.abs(x.robust[p.b]-x.robust[p.a]));if(d>p.max){p.max=d;p.mask=mask}if(all){p.allN++;if(d>p.allMax){p.allMax=d;p.allMask=mask}}}}
 check("complete enumeration",examined===262144 && stride===1021);
 check("all-zero and all-one controls",fast(0).robust.every(v=>v===0)&&fast((1<<18)-1).robust.every(v=>v===10));
 check("pair coverage and all-label subset accounting",pairs.length===15&&pairs.every(p=>p.n>=allN&&p.allN===allN&&p.n<=examined&&p.max>=p.allMax&&p.max<=10&&p.max===p.reverseMax));
 for(const p of pairs){for(const [mask,max,all] of [[p.mask,p.max,false],[p.allMask,p.allMax,true]]){const x=direct(mask);check("direct maximizer "+p.a+":"+p.b+":"+all,x.counts.every(c=>c[p.a]===c[p.b]&&(!all||c.every(v=>v===c[0])))&&Math.abs(x.robust[p.a]-x.robust[p.b])===max);}}
 const best=pairs.reduce((a,b)=>a.max>=b.max?a:b),bestAll=pairs.reduce((a,b)=>a.allMax>=b.allMax?a:b);
 function describe(p,all){const mask=all?p.allMask:p.mask;return {a:p.a,b:p.b,max:all?p.allMax:p.max,mask,q:Array.from({length:3},(_,s)=>Array.from({length:6},(_,i)=>(mask>>(s*6+i))&1)),...direct(mask)}}
 return {examined,stride,allN,pairs,best:describe(best,false),bestAll:describe(bestAll,true),checks};
}
