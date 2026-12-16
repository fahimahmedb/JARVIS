function candidate(rows){
  const statuses=new Set(["P","F","U"]);
  const unknown=()=>({status:"UNKNOWN"});
  if(!Array.isArray(rows)||rows.length===0||rows.length>3)return unknown();
  const ids=new Set();
  for(const row of rows){
    if(!row||typeof row!=="object"||Array.isArray(row)||typeof row.id!=="string"||!row.id.trim()||ids.has(row.id)||row.roster_complete!==true||!Array.isArray(row.candidates)||row.candidates.length===0||row.candidates.length>2||!Array.from(row.candidates).every(x=>statuses.has(x))||!Number.isSafeInteger(row.selected)||row.selected<0||row.selected>=row.candidates.length||!statuses.has(row.final))return unknown();
    ids.add(row.id);
  }
  const options=x=>x==="U"?[0,1]:[x==="P"?1:0];
  const key=(a,b,c)=>`${a},${b},${c}`;
  let vectors=new Set(["0,0,0"]);
  for(const row of rows){
    const others=row.candidates.filter((_,i)=>i!==row.selected);
    const other=others.includes("P")?[1]:others.includes("U")?[0,1]:[0];
    const local=new Set();
    for(const s of options(row.candidates[row.selected]))for(const x of other)for(const r of options(row.final)){
      const o=Math.max(s,x),repair=(1-s)*r;
      local.add(key(repair*o,repair*(1-o),s*(1-r)));
    }
    const next=new Set();
    for(const x of vectors)for(const y of local){
      const a=x.split(",").map(Number),b=y.split(",").map(Number);
      next.add(key(a[0]+b[0],a[1]+b[1],a[2]+b[2]));
    }
    vectors=next;
  }
  return {status:"DESCRIPTIVE",vectors:[...vectors].sort().map(x=>x.split(",").map(Number))};
}

function witness(candidate){
  const vals=["P","F","U"],patterns=[];
  for(const a of vals)for(const f of vals){patterns.push({candidates:[a],selected:0,final:f});for(const b of vals)patterns.push({candidates:[a,b],selected:0,final:f})}
  let checks=0,groups=0,completions=0,reversals=0;
  const assert=(x,msg)=>{checks++;if(!x)throw Error(msg)};
  const row=(p,id)=>({id:String(id),roster_complete:true,...p,candidates:[...p.candidates]});
  const oracle=rows=>{
    const flattened=rows.flatMap(r=>[...r.candidates,r.final]),ans=new Set();
    const arr=[];
    function enumerate(i){
      if(i<flattened.length){
        for(const v of flattened[i]==="U"?[0,1]:[flattened[i]==="P"?1:0]){arr.push(v);enumerate(i+1);arr.pop()}
        return;
      }
      completions++;
      let offset=0,h=0,k=0,d=0;
      for(const row of rows){
        const values=arr.slice(offset,offset+row.candidates.length);
        const s=values[row.selected],r=arr[offset+row.candidates.length];
        offset+=row.candidates.length+1;
        if(!s&&r){if(values.some(x=>x===1))h++;else k++}
        if(s&&!r)d++;
      }
      ans.add([h,k,d].join(","));
    }
    enumerate(0);
    return [...ans].sort().map(x=>x.split(",").map(Number));
  };
  function check(indices){
    const rows=indices.map((i,j)=>row(patterns[i],j)),before=JSON.stringify(rows);
    const expected=oracle(rows),actual=candidate(rows);
    assert(actual.status==="DESCRIPTIVE","status");
    assert(JSON.stringify(actual.vectors)===JSON.stringify(expected),"oracle parity "+indices);
    assert(JSON.stringify(rows)===before,"input mutated");
    assert(JSON.stringify(candidate(rows))===JSON.stringify(actual),"determinism");
    groups++;
  }
  assert(patterns.length===36,"36 patterns");
  for(let a=0;a<36;a++){check([a]);for(let b=a;b<36;b++){check([a,b]);for(let c=b;c<36;c++)check([a,b,c])}}
  for(const p of patterns.filter(x=>x.candidates.length===2)){
    const a=row(p,0),b={...a,candidates:[...a.candidates].reverse(),selected:1};
    assert(JSON.stringify(candidate([a]))===JSON.stringify(candidate([b])),"roster reversal");
    reversals++;
  }
  const x=row({candidates:["F","U"],selected:0,final:"P"},0),y=row({candidates:["U"],selected:0,final:"U"},1);
  const xout=candidate([x]),yout=candidate([y]);
  assert(JSON.stringify(xout.vectors)===JSON.stringify([[0,1,0],[1,0,0]]),"impossible joint maxima");
  assert(JSON.stringify(yout.vectors)===JSON.stringify([[0,0,0],[0,0,1],[0,1,0]]),"unknown single");
  assert([...new Set(yout.vectors.map(([h,k,d])=>h+k-d))].sort().join(",")==="-1,0,1","net support");
  const complete=[row({candidates:["F","P"],selected:0,final:"P"},0),row({candidates:["P"],selected:0,final:"F"},1),row({candidates:["F"],selected:0,final:"P"},2)];
  assert(JSON.stringify(candidate(complete).vectors)===JSON.stringify([[1,1,1]]),"complete singleton");
  const invalid=[null,[],[null],[{}],[{...x,id:" "}],[x,{...x}],[{...x,roster_complete:false}],[{...x,roster_complete:undefined}],[{...x,selected:2}],[{...x,selected:0.5}],[{...x,selected:-1}],[{...x,candidates:[]}],[{...x,candidates:["P","Q"]}],[{...x,final:"?"}],[{...x,candidates:["P","F","U"]}],[x,y,{...x,id:"2"},{...x,id:"3"}],[{...x,candidates:"P"}],[{...x,roster_complete:1}]];
  for(const a of invalid)assert(JSON.stringify(candidate(a))==='{"status":"UNKNOWN"}',"guard");
  return {status:"PASS",patterns:patterns.length,groups,oracle_completions:completions,checks,reversals,invalid_rejected:invalid.length,marginal_maxima_counterexample:xout.vectors,unknown_single:yout.vectors,complete:candidate(complete).vectors};
}
