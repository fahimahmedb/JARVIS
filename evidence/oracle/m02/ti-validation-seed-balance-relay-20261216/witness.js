function witness() {
 const N=6, base=[0,1,5,2,4,3], checks=[];
 function ok(name,cond){checks.push({name,pass:!!cond});if(!cond)throw Error(name)}
 function rows(n, seeds){return Array.from({length:seeds},(_,s)=>Array.from({length:n},(_,m)=>({s,m,order:base.map(k=>(k+m+2*s)%N)}))).flat()}
 function count(rs){let pos=Array.from({length:N},()=>Array(N).fill(0)), adj=Array.from({length:N},()=>Array(N).fill(0));for(let {order} of rs){order.forEach((v,i)=>{pos[v][i]++;if(i>0)adj[order[i-1]][v]++})}return {pos,adj}}
 const all=rows(10,3), grouped=Array.from({length:3},(_,s)=>count(all.filter(x=>x.s===s))), pool=count(all);
 const range=(x,a,b)=>x>=a&&x<=b, everyPos=(c,f)=>c.pos.flat().every(f), everyAdj=(c,f)=>c.adj.every((row,i)=>row.every((v,j)=>i===j?v===0:f(v))), sum=a=>a.flat().reduce((x,y)=>x+y,0);
 ok("each row is a permutation",all.every(x=>x.order.length===N&&new Set(x.order).size===N&&x.order.every(v=>Number.isInteger(v)&&range(v,0,5))));
 ok("30 unique mission-seed assignments",all.length===30&&new Set(all.map(x=>x.s+":"+x.m)).size===30);
 ok("within-seed exact equality impossible by divisibility",10%N!==0&&30%N===0);
 ok("within seed position counts 1 or 2",grouped.every(c=>everyPos(c,x=>range(x,1,2))));
 ok("pooled position counts exactly five",everyPos(pool,x=>x===5));
 ok("within seed directed adjacent counts 1 or 2; diagonal zero",grouped.every(c=>everyAdj(c,x=>range(x,1,2))));
 ok("pooled directed adjacent counts five; diagonal zero",everyAdj(pool,x=>x===5));
 ok("three distinct positions per mission and label",Array.from({length:10},(_,m)=>all.filter(x=>x.m===m)).every(rs=>base.every(v=>new Set(rs.map(x=>x.order.indexOf(v))).size===3)));
 const balanced12=Array.from({length:3},(_,s)=>count(rows(12,3).filter(x=>x.s===s)));
 ok("12 missions exact positions within seed",balanced12.every(c=>everyPos(c,x=>x===2)));
 ok("12 missions exact directed pairs within seed",balanced12.every(c=>everyAdj(c,x=>x===2)));
 ok("integer totals",sum(pool.pos)===180&&sum(pool.adj)===150&&grouped.every(c=>sum(c.pos)===60&&sum(c.adj)===50));
 const success=Array(N).fill(0);
 for(const {s,order} of all){if(s===0)success[order[0]]++}
 ok("seed-0-only first-position response differs despite pooled balance",Math.max(...success)===2&&Math.min(...success)===1&&success.reduce((a,b)=>a+b,0)===10);
 return {checks,base,rows:all,grouped,pool,balanced12,syntheticSuccessCounts:success,perConditionDenominator:30,contrastNumerator:1,contrastDenominator:30};
}
