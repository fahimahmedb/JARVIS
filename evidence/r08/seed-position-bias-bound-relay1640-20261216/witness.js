function witness() {
 const labels=[0,1,2,3,4,5], offsets=[0,1,5,2,4,3];
 const checks={};
 function check(k,x){if(!x)throw Error(k);checks[k]=(checks[k]||0)+1;}
 const range=n=>Array.from({length:n},(_,i)=>i);
 function matchings(xs){if(!xs.length)return [[]];return xs.slice(1).flatMap(y=>matchings(xs.filter(x=>x!==xs[0]&&x!==y)).map(m=>[[xs[0],y],...m]));}
 function schedule(pairs){
   const rows=[];
   function extend(s){
     if(s===3)return true;
     const counts=labels.map(i=>pairs[s].includes(i)?1:2),row=[];
     function fill(m){
       if(m===10){rows.push(row.slice());if(extend(s+1))return true;rows.pop();return false;}
       for(const r of labels)if(counts[r]&&!rows.some(t=>t[m]===r)){
         counts[r]--;row.push(r);if(fill(m+1))return true;row.pop();counts[r]++;
       }return false;
     }return fill(0);
   }
   if(!extend(0))return null;return rows;
 }
 function analyze(rows){
   const orders=rows.map(row=>row.map(r=>offsets.map(o=>(o+r)%6)));
   const P=range(3).map(()=>range(6).map(()=>range(6).map(()=>0)));
   const A=range(3).map(()=>range(6).map(()=>range(6).map(()=>0)));
   orders.forEach((seed,s)=>seed.forEach(order=>order.forEach((a,p)=>{P[s][p][a]++;if(p>0)A[s][order[p-1]][a]++;})));
   check("30_rows_and_each_order_permutation",orders.length===3&&orders.every(seed=>seed.length===10&&seed.every(o=>new Set(o).size===6)));
   check("seed_position_1_or_2",P.flat(2).every(n=>n===1||n===2));
   check("pooled_position_5",labels.every(p=>labels.every(a=>P.reduce((t,s)=>t+s[p][a],0)===5)));
   check("seed_adjacency_1_or_2",A.every(s=>labels.every(a=>labels.every(b=>a===b?s[a][b]===0:s[a][b]===1||s[a][b]===2))));
   check("pooled_adjacency_5",labels.every(a=>labels.every(b=>A.reduce((t,s)=>t+s[a][b],0)===(a===b?0:5))));
   check("distinct_positions_per_mission_condition",range(10).every(m=>labels.every(a=>new Set(orders.map(seed=>seed[m].indexOf(a))).size===3)));
   check("each_label_30_observations",labels.every(a=>P.flat().reduce((t,p)=>t+p[a],0)===30));
   const contrasts=[];
   for(const a of labels)for(const b of labels.filter(b=>b>a)){
     const diff=P.map(s=>s.map(p=>p[a]-p[b]));
     const numerator=diff.flat().reduce((t,d)=>t+Math.max(0,d),0);
     const l1=diff.flat().reduce((t,d)=>t+Math.abs(d),0);
     check("half_l1",l1===2*numerator);
     const q=diff.map(s=>s.map(d=>+(d>0)));
     const sums=labels.map(a=>orders.reduce((t,seed,s)=>t+seed.reduce((v,o)=>v+q[s][o.indexOf(a)],0),0));
     check("maximizer_actual_row_counts",sums[a]-sums[b]===numerator);
     check("seed_invariant_position_nuisance_cancels",labels.every(p=>diff.reduce((t,s)=>t+s[p],0)===0));
     contrasts.push({a,b,numerator,q,sums});
   }
   const max=Math.max(...contrasts.map(c=>c.numerator));
   check("analytic_lower_bound",max>=5&&contrasts.reduce((t,c)=>t+2*c.numerator,0)===144);
   return {rows,position:P,adjacency:A,numerators:contrasts.map(({a,b,numerator})=>({a,b,numerator})),max,witness:contrasts.find(c=>c.numerator===max)};
 }
 const pairs=matchings(labels);check("15_distinct_matchings",pairs.length===15&&new Set(pairs.map(JSON.stringify)).size===15);
 const reference=analyze(range(3).map(s=>range(10).map(m=>(m+2*s)%6)));
 const candidates=pairs.map(omitted=>{const rows=schedule(omitted);return rows?{omitted,...analyze(rows)}:{omitted,infeasible:true};});
 const feasible=candidates.filter(c=>!c.infeasible);
 check("reference_matching_feasible",feasible.some(c=>c.max===reference.max&&c.omitted.every(p=>p[1]-p[0]===1)));
 const best=Math.min(...feasible.map(c=>c.max));
 return {checks,reference,candidates,best,best_count:feasible.filter(c=>c.max===best).length,denominator:30,lower_bound:5};
}
