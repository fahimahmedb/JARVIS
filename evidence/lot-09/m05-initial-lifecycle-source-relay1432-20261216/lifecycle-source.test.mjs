import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
const expected = '17f0ba74e647e8b2afe6842d79a1cf873f842272';
const raw=readFileSync(process.argv[2]);
const actual=createHash('sha1').update('blob '+raw.length+'\0').update(raw).digest('hex');
if(actual!==expected)throw Error('wrong view blob '+actual);
function verifyLifecycle(source){
  const start="  const signingOut = useRef(false)\n", end="\n  }, [])";
  const a=source.indexOf(start), b=source.indexOf(end,a);
  if(a<0||b<0||source.indexOf(start,a+1)>=0)throw Error("nonunique/missing source anchors");
  const fragment=source.slice(a,b+end.length);
  const equal=(actual,expected,label)=>{if(JSON.stringify(actual)!==JSON.stringify(expected))throw Error(label+": expected "+JSON.stringify(expected)+", got "+JSON.stringify(actual))};
  function eventTarget(){
    const listeners=new Map();
    return {
      addEventListener(name,fn){if(!listeners.has(name))listeners.set(name,new Set());listeners.get(name).add(fn)},
      removeEventListener(name,fn){listeners.get(name)?.delete(fn)},
      dispatch(name){for(const fn of [...(listeners.get(name)||[])])fn()},
      count(){return [...listeners.values()].reduce((s,x)=>s+x.size,0)}
    };
  }
  function mount(code,visibilityState,online){
    const actions=[],network=[],document=Object.assign(eventTarget(),{visibilityState});
    const window=Object.assign(eventTarget(),{fetch(){throw Error("network prohibited")}});
    const navigator={onLine:online},reader={current:null};
    const current={refresh(reason){actions.push("refresh:"+reason)},suspend(){actions.push("suspend")},dispose(){actions.push("dispose")}};
    let cleanup;
    const context={document,window,navigator,reader,useRef:v=>({current:v}),useEffect:f=>{cleanup=f()},setNetworkOnline:v=>network.push(v),createConsultationReader:()=>current,setPresentation:()=>{throw Error("unexpected publication")},receiveConsultation:()=>{throw Error("unexpected reducer")}};
    Function(...Object.keys(context),code)(...Object.values(context));
    if(typeof cleanup!=="function")throw Error("missing effect cleanup");
    return {actions,network,document,window,navigator,reader,current,cleanup};
  }
  const cases=[
    ["initial hidden page waits for visible event",code=>{
      const s=mount(code,"hidden",true);
      equal(s.actions,["suspend"],"hidden initial actions");
      s.window.dispatch("online");equal(s.actions,["suspend","suspend"],"hidden online cannot refresh");
      s.document.visibilityState="visible";s.document.dispatch("visibilitychange");
      equal(s.actions,["suspend","suspend","refresh:resume"],"visible recovery");s.cleanup();
    }],
    ["initial offline page waits for network recovery",code=>{
      const s=mount(code,"visible",false);
      equal(s.actions,["suspend"],"offline initial actions");equal(s.network,[false],"offline hint");
      s.document.dispatch("visibilitychange");equal(s.actions,["suspend","suspend"],"offline visibility cannot refresh");
      s.navigator.onLine=true;s.window.dispatch("online");
      equal(s.actions,["suspend","suspend","refresh:resume"],"online recovery");equal(s.network,[false,false,true],"online hint");s.cleanup();
    }],
    ["both startup constraints must clear",code=>{
      const s=mount(code,"hidden",false);
      equal(s.actions,["suspend"],"both initial actions");
      s.document.visibilityState="visible";s.document.dispatch("visibilitychange");
      equal(s.actions,["suspend","suspend"],"visible alone insufficient");
      s.navigator.onLine=true;s.window.dispatch("online");
      equal(s.actions,["suspend","suspend","refresh:resume"],"both clear");s.cleanup();
    }],
    ["cleanup removes every listener and clears reader",code=>{
      const s=mount(code,"visible",true);
      equal([s.document.count(),s.window.count()],[1,6],"registered listeners");
      equal(s.reader.current===s.current,true,"reader bound");equal(s.actions,["refresh:resume"],"initial visible action");
      s.cleanup();equal([s.document.count(),s.window.count()],[0,0],"removed listeners");
      equal(s.reader.current,null,"reader cleared");equal(s.actions,["refresh:resume","dispose"],"reader disposed");
      for(const name of ["focus","online","pageshow","blur","offline","pagehide"])s.window.dispatch(name);
      s.document.dispatch("visibilitychange");equal(s.actions,["refresh:resume","dispose"],"no stale listener action");
      equal(s.network,[true],"no stale state update");
    }]
  ];
  const log=[];
  for(const [name,check] of cases){check(fragment);log.push("PASS "+name)}
  const mutants=[
    [0,"&& document.visibilityState === 'visible'","&& true","hidden initial actions"],
    [1,"&& navigator.onLine !== false","&& true","offline initial actions"],
    [3,"      window.removeEventListener('online', resume)\n","","removed listeners"]
  ];
  for(const [i,old,replacement,expected] of mutants){
    if(fragment.split(old).length!==2)throw Error("mutation anchor not unique");
    let error=null;try{cases[i][1](fragment.replace(old,replacement))}catch(e){error=String(e)}
    if(!error||!error.includes(expected))throw Error("negative control failed: "+expected+" "+error);
    log.push("EXPECTED RED "+expected+" | "+error);
  }
  return {log,fragment};
}
const result=verifyLifecycle(raw.toString('utf8'));
for(const line of result.log)console.log(line);
console.log('PASS 4/4 source-fragment cases; 3/3 expected negative controls');
