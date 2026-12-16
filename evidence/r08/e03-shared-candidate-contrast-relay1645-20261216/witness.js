function jointContrast(a,b,verdicts){
 const unknown=()=>({status:"UNKNOWN"});
 const validArm=x=>x&&typeof x.scope==="string"&&x.scope.length>0&&Array.isArray(x.ids)&&x.ids.length>0&&x.ids.every(i=>typeof i==="string"&&i.length>0)&&new Set(x.ids).size===x.ids.length&&x.ids.includes(x.selected);
 if(!validArm(a)||!validArm(b)||a.scope!==b.scope||!Array.isArray(verdicts)||!verdicts.every(x=>Array.isArray(x)&&x.length===2&&typeof x[0]==="string"&&["P","F","U"].includes(x[1])))return unknown();
 const ids=new Set([...a.ids,...b.ids]),vm=new Map(verdicts);
 if(vm.size!==verdicts.length||vm.size!==ids.size||[...ids].some(i=>!vm.has(i)))return unknown();
 const known=verdicts.filter(x=>x[1]!=="U").map(([i,v])=>[i,v==="P"?1:0]);
 const variants=x=>[
 {s:0,o:0,req:x.ids.map(i=>[i,0])},
 ...x.ids.filter(i=>i!==x.selected).map(i=>({s:0,o:1,req:[[x.selected,0],[i,1]]})),
 {s:1,o:1,req:[[x.selected,1]]}];
 const feasible=new Set();
 for(const x of variants(a))for(const y of variants(b)){
 const m=new Map();let ok=true;
 for(const [i,v] of [...known,...x.req,...y.req]){if(m.has(i)&&m.get(i)!==v){ok=false;break}m.set(i,v)}
 if(ok)feasible.add([x.s-y.s,x.o-y.o,(x.o-x.s)-(y.o-y.s)].join(","));
 }
 return {status:"DESCRIPTIVE",vectors:[...feasible].sort().map(s=>s.split(",").map(Number))};
}
function witness(){
 const checks=[];function check(name,ok){checks.push({name,pass:!!ok});if(!ok)throw Error(name)}
 const key=v=>v.join(","),setkey=s=>[...s].sort().join(";");
 function oracle(a,b,vs){
 const u=vs.filter(x=>x[1]==="U").map(x=>x[0]),k=new Map(vs.filter(x=>x[1]!=="U").map(([i,v])=>[i,Number(v==="P")])),out=new Set(),ga=[],gb=[];
 for(let m=0;m<(1<<u.length);m++){const w=new Map(k);u.forEach((i,j)=>w.set(i,(m>>j)&1));const s=x=>w.get(x.selected),o=x=>Math.max(...x.ids.map(i=>w.get(i))),sa=s(a),sb=s(b),oa=o(a),ob=o(b);ga.push(oa-sa);gb.push(ob-sb);out.add(key([sa-sb,oa-ob,oa-sa-ob+sb]));}
 return {out,completions:1<<u.length,rect:[Math.min(...ga)-Math.max(...gb),Math.max(...ga)-Math.min(...gb)]};
 }
 const scope="fixture-shared-oracle",arm=(ids,selected)=>({scope,ids,selected});let total=0,completions=0,sharper=0,identical=0,nonoverlap=0,swap=0,identity=0;let example=null;
 for(let n=1;n<=4;n++){
 const universe=Array.from({length:n},(_,i)=>"c"+i),arms=[];
 for(let mask=1;mask<(1<<n);mask++){const ids=universe.filter((_,i)=>mask&(1<<i));for(const selected of ids)arms.push(arm(ids,selected));}
 for(const a of arms)for(const b of arms){
 const ids=[...new Set([...a.ids,...b.ids])].sort();
 for(let t=0;t<3**ids.length;t++){
 let q=t;const vs=ids.map(i=>{const v=["F","P","U"][q%3];q=Math.floor(q/3);return [i,v]});
 const before=JSON.stringify([a,b,vs]),x=jointContrast(a,b,vs),y=oracle(a,b,vs);
 if(x.status!=="DESCRIPTIVE"||setkey(x.vectors.map(key))!==setkey(y.out))throw Error("oracle mismatch "+before);
 if(JSON.stringify([a,b,vs])!==before)throw Error("mutation");
 const reverse=jointContrast(b,a,vs);
 if(setkey(reverse.vectors.map(v=>key(v.map(z=>-z))))!==setkey(y.out))throw Error("swap mismatch");
 swap++;if(!x.vectors.every(v=>v[2]===v[1]-v[0]))throw Error("identity mismatch");identity++;
 const gaps=x.vectors.map(v=>v[2]),lo=Math.min(...gaps),hi=Math.max(...gaps);
 if(lo<y.rect[0]||hi>y.rect[1])throw Error("rectangle not outer");
 if(lo>y.rect[0]||hi<y.rect[1]){sharper++;if(!example)example={a,b,vs,rectangle:y.rect,joint:[lo,hi],vectors:x.vectors}}
 if(a.selected===b.selected&&a.ids.join()===b.ids.join()){identical++;if(setkey(x.vectors.map(key))!=="0,0,0")throw Error("identical mismatch")}
 if(a.ids.every(i=>!b.ids.includes(i))){nonoverlap++;if(lo!==y.rect[0]||hi!==y.rect[1])throw Error("disjoint mismatch")}
 total++;completions+=y.completions;
 }
 }
 }
 check("all universe sizes 1..4 and all union ternary maps",total>0&&completions>=total);
 check("shared completions exhaustive oracle parity",true);
 check("swap and algebraic identity all comparisons",swap===total&&identity===total);
 check("identical selection/pool invariant",identical>0);
 check("disjoint pools independent rectangular extrema",nonoverlap>0);
 check("strictly sharper examples",sharper>0);
 check("inputs preserved on every comparison",true);
 const a=arm(["x","y"],"x"),b=arm(["x","y"],"x"),vs=[["x","U"],["y","U"]];
 check("explicit same unknown selection exact zero",JSON.stringify(jointContrast(a,b,vs).vectors)==="[[0,0,0]]"&&oracle(a,b,vs).rect.join()==="-1,1");
 const bad=[
 [null,b,vs],[{...a,scope:"other"},b,vs],[{...a,scope:""},b,vs],[{...a,ids:[]},b,vs],[{...a,ids:["x","x"]},b,vs],[{...a,selected:"z"},b,vs],[a,b,[["x","U"]]],[a,b,[...vs,["x","P"]]],[a,b,[["x","X"],["y","U"]]],[a,b,[...vs,["z","U"]]]];
 check("ten malformed fixtures UNKNOWN only",bad.every(args=>JSON.stringify(jointContrast(...args))==='{"status":"UNKNOWN"}'));
 return {total,completions,sharper,identical,nonoverlap,swap,identity,example,malformed:bad.length,checks};
}
