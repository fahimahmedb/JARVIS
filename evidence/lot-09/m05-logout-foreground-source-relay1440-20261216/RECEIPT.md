# M05 — exact selected view foreground and logout latch source checks (relay 14:40 CET, 2026-12-16)

Verdict: PASS_SCOPE_M05_FOREGROUND_LOGOUT_LATCH_5_OF_5 / NO_CHANGE_REQUIRED_IN_TESTED_SCOPE / PARK_NATIVE_RENDERER_AND_MOBILE.

Main observed and rechecked ac0f098d81e931ec647296857dd318aac7a87965, ETAT blob b90ba54543e43a473ffb9950f8fc3514ed8bbd03. MANDAT 7e70cc8ad2c11bf31135ba49f27c8f24862b2224, AGENTS cc8adf9ab5ba620f242f64898aee50464778d1fc, ROADMAP 5acf037462fd33c29af5c11c6bb14769a6a65a80, roles e52f1f183569cab448fa78afc4eb49ef93c5a4f9, contract b0cb2e80abe1ed6b7aa3fea95b3826ce72bc298d (R02/R03/R09), recovery and testing skills read. PR94 OPEN/DRAFT head 5c10589d4ce4f1b090fd0d11d3ca7a5db040137c. GitHub repository pull/push reported true; role scope isolated evidence only. Reuse 4bb2210a3bb9cf59668810396a8021c8427704d3 (initial visibility/online and cleanup 4/4), 1f0bce35a90b5d35d7c5ece925bd3c83b2b2a714 (reader/presentation), f025c9ee32fedfb8b16c2ad0f6b9397a3e3ddcbf (sparse R3 overlay) without replay. R07 geometry branch remains separate. Old chat physical cessation UNKNOWN; no shared runtime, no product edits or review of concurrent artifacts.

Exact source via GitHub fetch_file at 5c75d007e55593c0ca866972d9fd2e24a1a1717b, path evidence/lot-09/m05-native-ui-preserving-composition-relay-20261216/m05-consultation-view.tsx, returned blob 17f0ba74e647e8b2afe6842d79a1cf873f842272; no independent byte rehash in this lot. Extracted effect and exact manual refresh and form submit handler bodies (JS string lengths 1954/123/75) using unique source anchors. Executed unmodified fragments with synthetic event targets, hook doubles, spy reader, and fetch double that throws; no browser, network, real form submission, React or real reader execution. V8 Chat classic isolated context; version not exposed. The existing native 11-case DOM suite remains NOT_EXECUTED; some scenarios overlap its planned cases, not a second native pass. Distinct from previous startup/cleanup fragment.

Actual output:
```text
PASS pagehide requires pageshow, not unrelated positives
PASS blur requires focus, not unrelated positives
PASS both foreground latches must recover
PASS logout while foreground blocks manual and every positive event
PASS logout while hidden survives foreground recovery
EXPECTED RED pagehide blocks | Error: pagehide blocks expected=1 got=5
EXPECTED RED blur blocks | Error: blur blocks expected=1 got=5
EXPECTED RED manual after logout | Error: manual after logout expected=1 got=2
EXPECTED RED events after logout | Error: events after logout expected=1 got=5
EXPECTED RED manual after logout | Error: manual after logout expected=1 got=2
PASS 5/5; 5/5 expected negative controls
```

Negative controls mutate only temporary strings; expected failures discriminate each relevant latch. No actual product failure claimed. Logout local suspension is not backend or remote provider revocation, persistence, or browser navigation proof. No independent review claimed. Four M05 BLOCKs unchanged: BLOCK_M05_BUILD_AUTHORIZED_PATH, BLOCK_LOCAL_BROWSER_POLICY, BLOCK_APPROVED_RENDERER_FIXTURE_HANDOFF, BLOCK_MOBILE_ENVIRONMENT_ADMISSION. C2 STOP / NON_EXECUTED; F21/F22 PARK. No main/ETAT/PR94, service, runtime, stage, Oracle, Quant, real project, permissions, activation, spending or STOP change. Next material native action: consume exact composed R3 after distinct review, authorized path and existing renderer/fixture handoff, then admitted 11-case native run. Do not replay this fragment merely to duplicate its evidence.

## Executed harness function (exact function used; reproducibility wrapper not executed)
```js
function verify(source) {
 const unique=(s,a,b)=>{if(s.split(a).length!==2)throw Error("anchor "+a);const i=s.indexOf(a)+a.length,j=s.indexOf(b,i);if(j<0)throw Error("end "+b);return s.slice(i,j)};
 const fragment="  const signingOut = useRef(false)\n"+unique(source,"  const signingOut = useRef(false)\n","\n  }, [])")+"\n  }, [])";
 const manual=unique(source,'type="button" onClick={() => {\n','\n          }}>Actualiser');
 const logout=unique(source,'<form method="post" action="/auth/logout" onSubmit={() => {\n','\n          }}>');
 const eq=(got,want,tag)=>{if(JSON.stringify(got)!==JSON.stringify(want))throw Error(tag+" expected="+JSON.stringify(want)+" got="+JSON.stringify(got))};
 function target(){const m=new Map();return {addEventListener(n,f){if(!m.has(n))m.set(n,new Set());m.get(n).add(f)},removeEventListener(n,f){m.get(n)?.delete(f)},fire(n){for(const f of [...(m.get(n)||[])])f()}}}
 function mount(f=fragment,m=manual,l=logout){
  const events=[],document=Object.assign(target(),{visibilityState:"visible"}),window=Object.assign(target(),{fetch(){throw Error("real request forbidden")}}),navigator={onLine:true},reader={current:null};
  const obj={refresh(reason){events.push("read:"+(reason||"explicit"))},suspend(){events.push("suspend")},dispose(){events.push("dispose")}};
  let cleanup;
  const ctx={document,window,navigator,reader,useRef:v=>({current:v}),useEffect:f=>{cleanup=f()},setNetworkOnline(){},createConsultationReader:()=>obj,setPresentation(){throw Error("unexpected publication")},receiveConsultation(){throw Error("unexpected reducer")}};
  const handlers=Function(...Object.keys(ctx),f+"\nreturn {manual:()=>{"+m+"},logout:()=>{"+l+"}}")(...Object.values(ctx));
  const reads=()=>events.filter(x=>x.startsWith("read:")).length;
  return {events,document,window,navigator,handlers,reads,cleanup};
 }
 const cases=[
  ["pagehide requires pageshow, not unrelated positives",(f,m,l)=>{const s=mount(f,m,l);s.window.fire("pagehide");s.window.fire("focus");s.window.fire("online");s.document.fire("visibilitychange");s.handlers.manual();eq(s.reads(),1,"pagehide blocks");s.window.fire("pageshow");eq(s.reads(),2,"pageshow recovers");s.cleanup()}],
  ["blur requires focus, not unrelated positives",(f,m,l)=>{const s=mount(f,m,l);s.window.fire("blur");s.window.fire("pageshow");s.window.fire("online");s.document.fire("visibilitychange");s.handlers.manual();eq(s.reads(),1,"blur blocks");s.window.fire("focus");eq(s.reads(),2,"focus recovers");s.cleanup()}],
  ["both foreground latches must recover",(f,m,l)=>{const s=mount(f,m,l);s.window.fire("pagehide");s.window.fire("blur");s.window.fire("pageshow");eq(s.reads(),1,"one latch insufficient");s.window.fire("focus");eq(s.reads(),2,"both recovered");s.cleanup()}],
  ["logout while foreground blocks manual and every positive event",(f,m,l)=>{const s=mount(f,m,l);s.handlers.logout();eq(s.events.slice(-1),["suspend"],"logout immediate suspend");s.handlers.manual();eq(s.reads(),1,"manual after logout");for(const e of ["focus","online","pageshow"])s.window.fire(e);s.document.fire("visibilitychange");eq(s.reads(),1,"events after logout");s.cleanup()}],
  ["logout while hidden survives foreground recovery",(f,m,l)=>{const s=mount(f,m,l);s.window.fire("pagehide");s.window.fire("blur");s.handlers.logout();s.window.fire("pageshow");s.window.fire("focus");s.handlers.manual();eq(s.reads(),1,"hidden logout stays blocked");s.cleanup()}]
 ];
 const log=[];for(const [n,c] of cases){c(fragment,manual,logout);log.push("PASS "+n)}
 const replace=(s,a,b)=>{if(s.split(a).length!==2)throw Error("mutant anchor "+a);return s.replace(a,b)};
 const mutants=[
 [0,replace(fragment,"foreground.current.pageShown && ",""),manual,logout,"pagehide blocks"],
 [1,replace(fragment,"&& foreground.current.focused",""),manual,logout,"blur blocks"],
 [3,fragment,replace(manual,"!signingOut.current && ",""),logout,"manual after logout"],
 [3,replace(fragment,"!signingOut.current && ",""),manual,logout,"events after logout"],
 [3,fragment,manual,replace(logout,"signingOut.current = true","signingOut.current = false"),"manual after logout"]
 ];
 for(const [i,f,m,l,tag] of mutants){let err="";try{cases[i][1](f,m,l)}catch(e){err=String(e)}if(!err.includes(tag))throw Error("negative not discriminating "+tag+" "+err);log.push("EXPECTED RED "+tag+" | "+err)}
 return {log,fragmentLength:fragment.length,manualLength:manual.length,logoutLength:logout.length};
}
```
For separate reproduction, call verify with exact selected view text after checking its Git blob; log the returned log array.
