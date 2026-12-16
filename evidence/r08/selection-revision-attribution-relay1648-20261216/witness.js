function witness(){
  const bounds=(n,s,o,f,d)=>{
    if(![n,s,o,f,d].every(Number.isSafeInteger)||n<1||s<0||o<s||o>n||f<0||f>n-s||d<0||d>s)throw Error("INVALID");
    return [Math.max(0,f-(n-o)),Math.min(f,o-s)];
  };
  let classes=0,tables=0,points=0,checks=0;
  const assert=(x,msg)=>{checks++;if(!x)throw Error(msg)};
  const groups=new Map();
  for(let n=1;n<=12;n++){
    // cells (S,O,R): 000,001,010,011,110,111
    for(let a=0;a<=n;a++)for(let b=0;b<=n-a;b++)for(let c=0;c<=n-a-b;c++)for(let e=0;e<=n-a-b-c;e++)for(let j=0;j<=n-a-b-c-e;j++){
      const k=n-a-b-c-e-j, s=j+k,o=c+e+j+k,f=b+e,d=j,r=b+e+k,h=e;
      const key=[n,s,o,f,d].join(",");
      if(!groups.has(key))groups.set(key,new Set());
      groups.get(key).add(h);tables++;
      assert(r-s===f-d,"net");
      assert(o-s===c+e,"gap");
      assert(f===b+h,"repair split");
    }
  }
  for(const [key,values] of groups){
    const args=key.split(",").map(Number),[lo,hi]=bounds(...args);
    assert(values.size===hi-lo+1,"support size");
    for(let h=lo;h<=hi;h++)assert(values.has(h),"support hole");
    assert([...values].every(v=>v>=lo&&v<=hi),"outside bounds");
    classes++;if(lo===hi)points++;
    if(args[1]===args[2]||args[0]===args[2])assert(lo===hi,"negative control");
  }
  const twinA=[1,2,2,0,1,2],twinB=[3,0,0,2,1,2];
  const summarize=([a,b,c,e,j,k])=>({n:a+b+c+e+j+k,s:j+k,o:c+e+j+k,f:b+e,d:j,r:b+e+k,h:e});
  const A=summarize(twinA),B=summarize(twinB);
  assert(A.n===8&&A.s===3&&A.o===5&&A.f===2&&A.d===1&&A.r===4&&A.h===0,"twinA");
  assert(B.n===8&&B.s===3&&B.o===5&&B.f===2&&B.d===1&&B.r===4&&B.h===2,"twinB");
  assert(bounds(8,3,5,2,1).join(",")==="0,2","twin bounds");
  for(const x of [[0,0,0,0,0],[8,6,5,0,0],[8,3,9,0,0],[8,3,5,6,0],[8,3,5,2,4],[8,3,5,-1,0],[8,3,5,1.2,0],[8,-1,5,1,0],[8,3,5,1,-1]]){
    let rejected=false;try{bounds(...x)}catch(e){rejected=e.message==="INVALID"}assert(rejected,"invalid");
  }
  return {status:"PASS",tables,classes,point_identified_classes:points,checks,twinA:A,twinB:B,example_bounds:bounds(8,3,5,2,1),invalid_rejected:9,scope:"synthetic complete binary statuses; no causal inference"};
}
