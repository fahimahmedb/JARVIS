function witness() {
  const close=(a,b)=>Math.abs(a-b)<=1e-12;
  let assertions=0;
  function check(ok,label){if(!ok)throw Error(label); assertions++;}
  // Rows: [origin, score units / 2, binary outcome].
  function rawRel(rows,byOrigin) {
    const keys=[...new Set(rows.map(r=>byOrigin?r[0]+":"+r[1]:String(r[1])))];
    return keys.reduce((acc,k)=>{
      const g=rows.filter(r=>(byOrigin?r[0]+":"+r[1]:String(r[1]))===k);
      return acc+g.length/rows.length*(g[0][1]/2-g.reduce((s,r)=>s+r[2],0)/g.length)**2;
    },0);
  }
  function count(rows) {
    const m=new Map();
    for(const [o,p,y] of rows){
      const k=o+":"+p;
      const v=m.get(k)||{o,p,n:0,positive:0};
      v.n++;v.positive+=y;m.set(k,v);
    }
    return [...m.values()];
  }
  function compose(cells){
    const N=cells.reduce((s,c)=>s+c.n,0);
    let strat=0,pool=0,gap=0,brier=0;
    for(const c of cells){
      const p=c.p/2;
      strat+=c.n/N*(p-c.positive/c.n)**2;
      brier+=(c.positive*(1-p)**2+(c.n-c.positive)*p*p)/N;
    }
    for(const score of [...new Set(cells.map(c=>c.p))]){
      const group=cells.filter(c=>c.p===score);
      const n=group.reduce((s,c)=>s+c.n,0);
      const y=group.reduce((s,c)=>s+c.positive,0);
      pool+=n/N*(score/2-y/n)**2;
      for(let i=0;i<group.length;i++)for(let j=i+1;j<group.length;j++){
        const a=group[i],b=group[j];
        gap+=a.n*b.n/n/N*(a.positive/a.n-b.positive/b.n)**2;
      }
    }
    return {strat,pool,gap,brier};
  }
  const opts=[];for(let p=0;p<=2;p++)for(let y=0;y<=1;y++)opts.push([p,y]);
  let rosters=0,strict=0;
  for(const a of opts)for(const b of opts)for(const c of opts)for(const d of opts){
    const rows=[[0,...a],[0,...b],[1,...c],[1,...d]];
    const m=compose(count(rows));
    check(close(m.strat,rawRel(rows,true)),"strat");
    check(close(m.pool,rawRel(rows,false)),"pooled");
    check(close(m.brier,rows.reduce((s,r)=>s+(r[1]/2-r[2])**2,0)/4),"brier");
    check(close(m.strat-m.pool,m.gap),"gap identity");
    check(m.strat+1e-12>=m.pool&&m.gap>=0,"nonnegative");
    const rev=compose(count([...rows].reverse()));
    check(Object.keys(m).every(k=>close(m[k],rev[k])),"permutation");
    if(m.gap>1e-12)strict++;
    rosters++;
  }
  const aligned=compose(count([[0,1,0],[0,1,0],[1,1,0],[1,1,0]]));
  const opposed=compose(count([[0,1,0],[0,1,0],[1,1,1],[1,1,1]]));
  check(close(aligned.strat,opposed.strat)&&close(aligned.brier,opposed.brier),"same scalars");
  check(close(aligned.pool,.25)&&close(opposed.pool,0),"different pooled reliability");
  check(close(aligned.gap,0)&&close(opposed.gap,.25),"gap controls");
  check(rosters===1296,"grid size");
  return {status:"PASS_SCOPE_R08_ORIGIN_RELIABILITY_POOLING_DEV",rosters,assertions,strict_positive_gap_rosters:strict,aligned,opposed,limits:"Synthetic ordered rosters, not independent samples; numerical tolerance 1e-12. No population inference or product adoption."};
}
