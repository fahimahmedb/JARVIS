function witness() {
  const tests=[];
  function check(name, condition){if(!condition)throw Error(name);tests.push(name);}
  const bits=Array.from({length:8},(_,i)=>[i&1,(i>>1)&1,(i>>2)&1]);
  function summarize(w,d){
    const total=w.reduce((a,b)=>a+b,0);
    const margins=[0,1,2].map(j=>w.reduce((a,x,i)=>a+x*bits[i][j],0));
    const majority=w.reduce((a,x,i)=>a+(bits[i].reduce((z,y)=>z+y,0)>=2?x:0),0);
    check("normalized "+w.join(","),total===d&&w.every(x=>Number.isSafeInteger(x)&&x>=0));
    return {denominator:d,margins,majority};
  }
  function iid(n,d){return summarize(bits.map(xs=>xs.reduce((a,b)=>a*(b?n:d-n),1)),d**3);}
  const a=iid(4,5);
  check("IID individual p=4/5",a.margins.every(x=>x===100));
  check("IID majority agrees with polynomial",a.majority===3*4*4*5-2*4**3&&a.majority===112);
  // Exchangeable distributions on individual triples, with integer masses / 30.
  const lo=summarize(bits.map(xs=>{const k=xs.reduce((a,b)=>a+b,0);return k===1?3:k===3?21:0;}),30);
  const hi=summarize(bits.map(xs=>{const k=xs.reduce((a,b)=>a+b,0);return k===2?6:k===3?12:0;}),30);
  check("same marginal low and high",lo.margins.every(x=>x===24)&&hi.margins.every(x=>x===24));
  check("different majority 7/10 and 1",lo.majority===21&&hi.majority===30);
  const allAgree=summarize(bits.map(xs=>{const k=xs.reduce((a,b)=>a+b,0);return k===0?1:k===3?4:0;}),5);
  check("perfect agreement majority equals individual",allAgree.majority===4&&allAgree.margins.every(x=>x===4));
  const diffs={individual:(17*5-4*20)/(20*5),iidMajority:(17*125-112*20)/(20*125),loMajority:(17*30-21*20)/(20*30),hiMajority:(17*30-30*20)/(20*30)};
  check("comparison sign changes",diffs.individual>0&&diffs.iidMajority<0&&diffs.loMajority>0&&diffs.hiMajority<0);
  let count=0,min=11,max=-1,lowWitness,highWitness;
  for(let k0=0;k0<=10;k0++)for(let k1=0;k1<=10-k0;k1++)for(let k2=0;k2<=10-k0-k1;k2++){
    const k3=10-k0-k1-k2;
    if(k1+2*k2+3*k3!==24)continue;
    count++;const m=k2+k3;
    if(m<min){min=m;lowWitness=[k0,k1,k2,k3];}
    if(m>max){max=m;highWitness=[k0,k1,k2,k3];}
  }
  check("grid extrema attained",count>0&&min===7&&max===10);
  const half=iid(1,2),zero=iid(0,5),one=iid(5,5);
  check("IID controls p=.5,0,1",half.majority===4&&zero.majority===0&&one.majority===125);
  return {tests,passed:tests.length,iid:a,low:lo,high:hi,perfectAgreement:allAgree,differences:diffs,grid:{count,minTenths:min,maxTenths:max,lowWitness,highWitness}};
}
