function run(){
  "use strict";
  const dense=a=>Array.isArray(a)&&Array.from({length:a.length},(_,i)=>Object.hasOwn(a,i)).every(Boolean);
  const validID=x=>typeof x==="string"&&x.length>0;
  const unknown=()=>({status:"UNKNOWN"});
  const states=[[0,0,0],[0,0,1],[0,1,0],[0,1,1],[1,1,0],[1,1,1]];
  function vector([s,o,r]){
    return [s,o,r,(1-s)*o*r,(1-s)*(1-o)*r,s*(1-r)];
  }
  function joint(scope,A,B,labels){
    if(!validID(scope)||!dense(labels))return unknown();
    const checkArm=a=>a&&typeof a==="object"&&!Array.isArray(a)&&
      dense(a.pool)&&a.pool.length>0&&a.pool.every(validID)&&new Set(a.pool).size===a.pool.length&&
      validID(a.selected)&&a.pool.includes(a.selected)&&validID(a.final);
    if(!checkArm(A)||!checkArm(B))return unknown();
    const all=new Set([...A.pool,A.final,...B.pool,B.final]);
    const known=new Map();
    for(const entry of labels){
      if(!dense(entry)||entry.length!==2||!validID(entry[0])||!all.has(entry[0])||known.has(entry[0])||!["P","F","U"].includes(entry[1]))return unknown();
      known.set(entry[0],entry[1]);
    }
    if(known.size!==all.size)return unknown();
    const pairs=new Set(),deltas=new Set();
    for(const a of states)for(const b of states){
      const fixed=new Map([...known].filter(([,v])=>v!=="U").map(([k,v])=>[k,v==="P"?1:0]));
      let ok=true;const clauses=[];
      const force=(id,v)=>{if(fixed.has(id)&&fixed.get(id)!==v)ok=false;else fixed.set(id,v);};
      const apply=(arm,[s,o,r])=>{
        force(arm.selected,s);force(arm.final,r);
        if(o===0)for(const id of arm.pool)force(id,0);
        else if(s===0)clauses.push(arm.pool.filter(id=>id!==arm.selected));
      };
      apply(A,a);apply(B,b);
      if(!ok||clauses.some(cl=>!cl.some(id=>fixed.get(id)!==0)))continue;
      pairs.add(a.join(",")+"|"+b.join(","));
      const av=vector(a),bv=vector(b);
      deltas.add(av.map((v,i)=>v-bv[i]).join(","));
    }
    return pairs.size?{status:"DESCRIPTIVE",pairs:[...pairs].sort(),deltas:[...deltas].sort()}:unknown();
  }
  let checks=0,comparisons=0,assignments=0,sharperPairs=0,noOp=0,sameFinal=0;
  const groups={};
  function assert(v,label){checks++;if(!v)throw Error(label);}
  function group(k,fn){fn();groups[k]=true;}
  const eq=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
  const arm=(pool,selected,final)=>({pool,selected,final});
  const binary=(map,a)=>[map.get(a.selected),Number(a.pool.some(id=>map.get(id)===1)),map.get(a.final)];
  // Independent full assignment oracle: no use of candidate state constraints.
  function brute(A,B,labels){
    const unknowns=labels.filter(([,v])=>v==="U").map(([id])=>id);
    const fixed=new Map(labels.filter(([,v])=>v!=="U").map(([id,v])=>[id,Number(v==="P")]));
    const out=new Set(),ds=new Set();
    for(let bits=0;bits<2**unknowns.length;bits++){
      const m=new Map(fixed);
      unknowns.forEach((id,i)=>m.set(id,(bits>>i)&1));
      const a=binary(m,A),b=binary(m,B);
      out.add(a.join(",")+"|"+b.join(","));
      // direct branch definitions of repair classes, independent of vector()
      const measure=([s,o,r])=>[s,o,r,Number(s===0&&o===1&&r===1),Number(s===0&&o===0&&r===1),Number(s===1&&r===0)];
      const l=measure(a),rr=measure(b);
      ds.add(l.map((v,i)=>v-rr[i]).join(","));
    }
    return {pairs:[...out].sort(),deltas:[...ds].sort(),count:2**unknowns.length};
  }
  const parseStates=p=>p.split("|").map(s=>s.split(",").map(Number));
  group("same_selected_final_unknown",()=>{
    const A=arm(["x","y"],"x","x"), B=arm(["x"],"x","x");
    const j=joint("fixture",A,B,[["x","U"],["y","P"]]);
    assert(j.status==="DESCRIPTIVE","no-op status");
    assert(j.pairs.every(p=>parseStates(p).every(([s,o,r])=>s===r)),"no-op impossible repairs");
    assert(j.deltas.every(d=>d.split(",").slice(2).every(v=>v==="0")),"no-op final/repair deltas");
  });
  group("reused_other_candidate",()=>{
    const A=arm(["x","y"],"x","y"),B=arm(["x"],"x","x");
    const j=joint("fixture",A,B,[["x","F"],["y","U"]]);
    assert(j.pairs.length===2,"reused candidate two states");
    assert(j.pairs.every(p=>{const [s,o,r]=parseStates(p)[0];return r===0||o===1;}),"reused alternative excludes no-opportunity repair");
  });
  group("new_candidate",()=>{
    const A=arm(["x","y"],"x","z"),B=arm(["x"],"x","x");
    const j=joint("fixture",A,B,[["x","F"],["y","U"],["z","P"]]);
    assert(eq(j.pairs.map(p=>parseStates(p)[0]),[[0,0,1],[0,1,1]]),"novel candidate allows both attribution classes");
  });
  group("shared_final",()=>{
    const A=arm(["x"],"x","z"),B=arm(["y"],"y","z");
    const j=joint("fixture",A,B,[["x","P"],["y","F"],["z","U"]]);
    assert(j.pairs.length===2,"shared final states");
    assert(j.deltas.every(d=>d.split(",")[2]==="0"),"shared final contrast zero");
  });
  group("disjoint_and_known",()=>{
    const A=arm(["x"],"x","x"),B=arm(["y"],"y","y");
    const j=joint("fixture",A,B,[["x","U"],["y","U"]]);
    assert(j.pairs.length===4,"distinct variables not coupled by U equality");
    const k=joint("fixture",A,B,[["x","P"],["y","F"]]);
    assert(eq(k.pairs,["1,1,1|0,0,0"])&&eq(k.deltas,["1,1,1,0,0,0"]),"known control");
  });
  group("malformed",()=>{
    const A=arm(["x"],"x","x"),B=arm(["y"],"y","y"),L=[["x","U"],["y","U"]];
    const cases=[
      ["",A,B,L],["fixture",arm(["x","x"],"x","x"),B,L],
      ["fixture",arm(["x",,"y"],"x","x"),B,L],
      ["fixture",arm(["x"],"z","x"),B,L],
      ["fixture",arm(["x"],"x","z"),B,L],
      ["fixture",A,B,[["x","U"],["y","X"]]],
      ["fixture",A,B,[...L,["z","P"]]],
      ["fixture",A,B,[...L,["x","P"]]],
      ["fixture",A,B,[["x","U"],,["y","U"]]],
      ["fixture",A,B,[["x",],"y"]],
      ["fixture",A,B,[["x","U"]]],
      ["fixture",arm([],"x","x"),B,L],
      ["fixture",null,B,L],
      ["fixture",A,B,null],
      ["fixture",A,B,[["x","U"],["y",undefined]]]
    ];
    for(const args of cases)assert(joint(...args).status==="UNKNOWN","invalid input "+JSON.stringify(args));
  });
  group("exhaustive",()=>{
    for(let n=1;n<=3;n++){
      const ids=Array.from({length:n},(_,i)=>"c"+i), arms=[];
      for(let mask=1;mask<2**n;mask++){
        const pool=ids.filter((_,i)=>mask&(1<<i));
        for(const selected of pool)for(const final of ids)arms.push(arm(pool,selected,final));
      }
      for(const A of arms)for(const B of arms){
        if(new Set([...A.pool,A.final,...B.pool,B.final]).size!==n)continue;
        for(let l=0;l<3**n;l++){
          const labels=ids.map((id,i)=>[id,["F","P","U"][Math.floor(l/3**i)%3]]);
          const before=JSON.stringify([A,B,labels]);
          const j=joint("fixture",A,B,labels),o=brute(A,B,labels);
          comparisons++;assignments+=o.count;
          assert(j.status==="DESCRIPTIVE","valid status");
          assert(eq(j.pairs,o.pairs),"state pairs parity");
          assert(eq(j.deltas,o.deltas),"derived deltas parity");
          const sw=joint("fixture",B,A,labels);
          assert(eq(sw.pairs,j.pairs.map(p=>p.split("|").reverse().join("|")).sort()),"swap states");
          assert(eq(sw.deltas,j.deltas.map(d=>d.split(",").map(x=>String(-Number(x))).join(",")).sort()),"swap deltas");
          assert(before===JSON.stringify([A,B,labels]),"no mutation");
          const ap=new Set(j.pairs.map(p=>p.split("|")[0])),bp=new Set(j.pairs.map(p=>p.split("|")[1]));
          if(j.pairs.length<ap.size*bp.size)sharperPairs++;
          if(A.selected===A.final||B.selected===B.final){
            noOp++;
            assert(j.pairs.every(p=>{const [a,b]=parseStates(p);return (A.selected!==A.final||a[0]===a[2])&&(B.selected!==B.final||b[0]===b[2]);}),"no-op exhaustive");
          }
          if(A.final===B.final){
            sameFinal++;
            assert(j.deltas.every(d=>d.split(",")[2]==="0"),"shared final exhaustive");
          }
        }
      }
    }
    assert(sharperPairs>0,"strictly sharper nonempty");
  });
  return {status:"PASS",groups,checks,comparisons,assignments,sharperPairs,noOp,sameFinal,invalidCases:15,scope:"synthetic n=1..3; common verdict variable stipulated; no model, no real data, no independent trials"};
}
