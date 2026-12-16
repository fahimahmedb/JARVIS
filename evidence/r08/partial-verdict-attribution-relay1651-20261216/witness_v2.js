function jointAttribution(roster, rows, f=null) {
 const unknown=reason=>({status:"UNKNOWN",reason});
 const validId=x=>typeof x==="string"&&x.length>0&&x.trim()===x;
 if(!Array.isArray(roster)||roster.length===0||roster.length>72||!Array.from(roster).every(validId)||new Set(roster).size!==roster.length) return unknown("ROSTER");
 if(!Array.isArray(rows)||rows.length!==roster.length) return unknown("ROWS");
 if(f!==null&&(!Number.isInteger(f)||f<0||f>roster.length)) return unknown("REPAIR_TOTAL");
 const allowed=new Set(roster),seen=new Set(), domain=["P","F","U"];
 const compatible=(v,b)=>v==="U"||v===(b?"P":"F");
 const n=roster.length, stride=n+1;
 let states=new Set([0]);
 for(const row of rows){
   if(!row||typeof row!=="object"||Array.isArray(row)||!allowed.has(row.id)||seen.has(row.id)||![row.s,row.o,row.r].every(v=>domain.includes(v))) return unknown("ROW");
   seen.add(row.id);
   const options=new Set();
   for(const s of [0,1]) for(const o of [s,1]) for(const r of [0,1]){
     if(!compatible(row.s,s)||!compatible(row.o,o)||!compatible(row.r,r))continue;
     options.add(!s&&r?(o?stride:1):0);
   }
   if(!options.size)return unknown("CONTRADICTORY_ROW");
   const next=new Set();
   for(const v of states)for(const d of options)next.add(v+d);
   states=next;
 }
 const pairs=[...states].map(v=>[Math.floor(v/stride),v%stride]).filter(([h,k])=>f===null||h+k===f).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
 if(!pairs.length)return unknown("INCONSISTENT_REPAIR_TOTAL");
 return {status:"BOUNDS",pairs};
}
function witness(){
 let checks=0,patterns=0,contradictions=0,filters=0,oracleAssignments=0;
 const assert=(ok,msg)=>{checks++;if(!ok)throw Error(msg)};
 const D=["P","F","U"], types=[];
 for(const s of D)for(const o of D)for(const r of D)types.push({s,o,r});
 const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
 const sorted=s=>[...s].map(x=>x.split(",").map(Number)).sort((a,b)=>a[0]-b[0]||a[1]-b[1]);
 for(let n=1;n<=3;n++){
   const roster=Array.from({length:n},(_,i)=>"m"+i);
   // Independent direct oracle: enumerate all 2^(3n) complete bit assignments.
   const tables=[];
   for(let mask=0;mask<2**(3*n);mask++){
     const bits=[];let h=0,k=0,valid=true;
     for(let i=0;i<n;i++){
       const s=(mask>>(3*i))&1,o=(mask>>(3*i+1))&1,r=(mask>>(3*i+2))&1;
       if(s>o){valid=false;break}
       bits.push([s,o,r].map(v=>v?"P":"F"));
       if(s===0&&r===1){if(o===1)h++;else k++}
     }
     if(valid)tables.push({bits,h,k});
   }
   for(let p=0;p<27**n;p++){
     let z=p;const rows=roster.map(id=>{const t=types[z%27];z=Math.floor(z/27);return {id,...t}});
     const expected=new Set();
     for(const t of tables){
       oracleAssignments++;
       if(rows.every((row,i)=>[row.s,row.o,row.r].every((v,j)=>v==="U"||v===t.bits[i][j])))expected.add(t.h+","+t.k);
     }
     const before=JSON.stringify(rows),want=sorted(expected),got=jointAttribution(roster,rows);
     patterns++;
     if(!want.length)contradictions++;
     assert(want.length?got.status==="BOUNDS"&&same(got.pairs,want):got.status==="UNKNOWN","oracle pattern "+n+"/"+p);
     assert(JSON.stringify(rows)===before,"input mutated");
     for(let f=0;f<=n;f++){
       const ef=want.filter(([h,k])=>h+k===f),gf=jointAttribution(roster,rows,f);filters++;
       assert(ef.length?gf.status==="BOUNDS"&&same(gf.pairs,ef):gf.status==="UNKNOWN","oracle f "+n+"/"+p+"/"+f);
     }
     assert(same(jointAttribution([...roster].reverse(),[...rows].reverse()),got),"order invariance");
   }
 }
 const single=[{id:"m",s:"F",o:"U",r:"P"}];
 assert(same(jointAttribution(["m"],single).pairs,[[0,1],[1,0]]),"coupling");
 assert(jointAttribution(["m"],single,0).status==="UNKNOWN","impossible zero");
 const roster=Array.from({length:72},(_,i)=>"m"+i),rows=roster.map(id=>({id,s:"U",o:"U",r:"U"}));
 const triangle=[];for(let h=0;h<=72;h++)for(let k=0;k<=72-h;k++)triangle.push([h,k]);
 assert(same(jointAttribution(roster,rows).pairs,triangle),"72 triangle");
 assert(same(jointAttribution(roster,rows,72).pairs,triangle.filter(([h,k])=>h+k===72)),"72 exact f");
 const invalid=[
 [[],[]],[["m","m"],[single[0],single[0]]],[["m","n"],[single[0],single[0]]],[["m","n"],single],
 [["m"],[{...single[0],id:"n"}]],[["m"],[{...single[0],o:"?"}]],
 [["m"],[{...single[0],s:"P",o:"F"}]],[["m"],single,-1],[["m"],single,2],[["m"],single,0.5],
 [["m"],single,"1"],[[" m"],single],[["m"],[null]],[["m"],[{}]],[["m"],single,NaN],
 [Array.from({length:73},(_,i)=>"m"+i),[]]
 ];
 for(const args of invalid)assert(jointAttribution(...args).status==="UNKNOWN","invalid");
 return {status:"PASS",checks,patterns,contradictions,filters,oracleAssignments,triangle72:triangle.length,invalidRejected:invalid.length,coupling:jointAttribution(["m"],single).pairs};
}

function sparseRosterRegression(){
 const row={s:"F",o:"U",r:"P"};
 const cases=[[Array(1),[row]],[Array(2),[row,{id:"m",...row}]],[[undefined],[row]],[["m"],[row]],[["m"],Array(1)]];
 const invalid=cases.map(args=>jointAttribution(...args));
 if(invalid.some(x=>x.status!=="UNKNOWN"))throw Error("sparse/missing guard regression");
 return {rejected:invalid.length,reasons:invalid.map(x=>x.reason)};
}
