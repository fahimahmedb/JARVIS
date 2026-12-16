function witness(input) {
  const tests=[];
  function check(name, cond) {if(!cond)throw new Error(name);tests.push(name);}
  const rows=input.result.value.rows;
  check("30 unique mission-repetition identities",rows.length===30&&new Set(rows.map(r=>r.s+":"+r.m)).size===30&&rows.every(r=>Number.isInteger(r.s)&&r.s>=0&&r.s<3&&Number.isInteger(r.m)&&r.m>=0&&r.m<10));
  check("each row is six unique valid labels",rows.every(r=>r.order.length===6&&new Set(r.order).size===6&&r.order.every(v=>Number.isInteger(v)&&v>=0&&v<6)));
  const mask=[[0,0,0,1,1,0],[0,0,1,1,0,0],[1,0,0,0,1,0]];
  function scores(q,label) {
    const bySeed=Array.from({length:3},()=>[]);
    for(const r of rows){let pos=r.order.indexOf(label);if(q[r.s][pos]===1)bySeed[r.s].push(r.m);}
    bySeed.forEach(a=>a.sort((x,y)=>x-y));
    const robust=bySeed[0].filter(m=>bySeed[1].includes(m)&&bySeed[2].includes(m));
    return {label,bySeed,counts:bySeed.map(a=>a.length),robust,robustCount:robust.length,pooled:bySeed.reduce((a,b)=>a+b.length,0)};
  }
  const A=scores(mask,0),B=scores(mask,2);
  check("identical count 3 per seed for both labels",A.counts.every(n=>n===3)&&B.counts.every(n=>n===3));
  check("identical pooled success count 9",A.pooled===9&&B.pooled===9);
  check("different exact robust intersections",JSON.stringify(A.robust)==="[2,8]"&&JSON.stringify(B.robust)==="[4]");
  check("robust point contrast 10 pp while direct condition effect is absent by construction",A.robustCount-B.robustCount===1);
  const controlOne=Array.from({length:3},()=>Array(6).fill(1)),controlZero=Array.from({length:3},(_,s)=>Array(6).fill(s===1?0:1));
  check("constant success control",scores(controlOne,0).robustCount===10&&scores(controlOne,2).robustCount===10);
  check("constant by position with one failed repetition control",scores(controlZero,0).robustCount===0&&scores(controlZero,2).robustCount===0);
  return {passed:tests.length,tests,mask,A,B,robustPointContrast:(A.robustCount-B.robustCount)/10,scope:"Constructed order nuisance, no direct condition effect, no real model/estimate; not a new experimental design."};
}
