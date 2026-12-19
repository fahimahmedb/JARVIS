// New justified advice views: only synthetic files, macOS WKWebView, not iOS.
ObjC.import('Cocoa');
ObjC.import('WebKit');
const measureDOM = "(()=>{const d=document.documentElement;\n const heading=document.querySelector(\"h1\")?.textContent;\n const t=document.querySelector(\"main\")?.dataset.checkProfile;\n const ps=[...document.querySelectorAll(\"main > p > strong\")].map(e=>e.textContent);\n const links=[...document.querySelectorAll(\"a[href^='#avis-justification-']\")];\n const det=document.querySelector(\"details\");\n if(links.length&&det&&!det.open) det.querySelector(\"summary\")?.click();\n return JSON.stringify({h1:heading,decisionFirst:ps[0]===\"Recommandation :\",limite:ps[1]===\"Limite :\",\n    action:ps[2]===\"Décision attendue :\",states:t,\n    cites:links.map(e=>{const target=document.querySelectorAll(e.getAttribute(\"href\"));\n      return [e.getBoundingClientRect().width>0,target.length,target[0]?.textContent?.startsWith(\"Un résultat\")]}),\n    oldResult:document.body.textContent.includes(\"git.source\"),\n    unavailable:document.body.textContent.includes(\"avis indisponible\"),\n    counts:[...document.querySelectorAll(\"dd\")].map(e=>e.textContent),\n    width:d.clientWidth,scroll:d.scrollWidth});\n })()";
const fromData = d => ObjC.unwrap($.NSString.alloc.initWithDataEncoding(d, $.NSUTF8StringEncoding));
function git(args, input) {
  const proc=$.NSTask.alloc.init, out=$.NSPipe.pipe;
  proc.launchPath='/usr/bin/git'; proc.arguments=args; proc.standardOutput=out;
  const inp=input===undefined?null:$.NSPipe.pipe;
  if(inp) proc.standardInput=inp;
  proc.launch;
  if(inp) {inp.fileHandleForWriting.writeData($(input).dataUsingEncoding($.NSUTF8StringEncoding)); inp.fileHandleForWriting.closeFile;}
  const result=fromData(out.fileHandleForReading.readDataToEndOfFile);
  proc.waitUntilExit;
  if(proc.terminationStatus!==0) throw Error('Cannot read/verify pinned Git object. Use a checkout containing both source commits.');
  return result;
}
function spin(){ $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.03)); }
function makeView(width,height,pool,zoom) {
  const cfg=$.WKWebViewConfiguration.alloc.init; cfg.processPool=pool;
  cfg.websiteDataStore=$.WKWebsiteDataStore.nonPersistentDataStore;
  if(cfg.websiteDataStore.persistent) throw Error('Persistent session refused');
  const view=$.WKWebView.alloc.initWithFrameConfiguration($.NSMakeRect(0,0,width,height),cfg);
  if(zoom!==1) view.pageZoom=zoom;
  return view;
}
function measure(html,view,heading){
  view.loadHTMLStringBaseURL(html,$.NSURL.URLWithString('about:blank'));
  const time=Date.now()+6500;
  while(Date.now()<time){
    spin();
    if(view.loading||!ObjC.unwrap(view.title))continue;
    let val='',err='';
    view.evaluateJavaScriptCompletionHandler(measureDOM,function(result,error){
      if(result)val=ObjC.unwrap(result);if(error)try{err=ObjC.unwrap(error.localizedDescription)}catch(ex){}
    });
    let until=Math.min(time,Date.now()+1000);
    while(Date.now()<until&&!val&&!err)spin();
    if(val){const row=JSON.parse(val);if(!heading||row.h1===heading)return row;}
  }
  throw Error('No matching WebKit response');
}

function run(argv) {
 $.NSApplication.sharedApplication.setActivationPolicy(2);
 const p=JSON.parse(fromData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile));
 if(Object.keys(p).sort().join()!=="conflict,facts,neutral,nominal")throw Error("Need exact four DEV views.");
 for(const part of Object.values(p)){
  if(typeof part.html!=="string"||part.html.length>65536||!part.html.startsWith("<!doctype html>")
     ||!part.html.includes("default-src 'none'")||git(["hash-object","--stdin"],part.html).trim()!==part.blob)
      throw Error("Exact bounded DEV fixture required");
 }
 const shots=[];
 for(const zoom of [1,2])for(const [w,h] of [[320,568],[393,852],[430,932]]){
  const pool=$.WKProcessPool.alloc.init, view=makeView(w,h,pool,zoom);
  const a=measure(p.nominal.html,view,"Comptage documentaire vérifié");
  // Same h1 is expected for decision variants; force a neutral page between
  // loads so we cannot accidentally accept the preceding DOM.
  const neutral=measure(p.neutral.html,view,"Contrôle non disponible pour cette demande");
  const b=measure(p.conflict.html,view,"Comptage documentaire vérifié");
  const reset=measure(p.neutral.html,view,"Contrôle non disponible pour cette demande");
  const f=measure(p.facts.html,view,"Comptage documentaire vérifié");
  for(const [x,count] of [[a,1],[b,2],[f,0],[neutral,0],[reset,0]]){
   if(x.scroll>x.width||x.cites.length!==count||x.cites.some(m=>!m[0]||m[1]!==1||!m[2]))
      throw Error("Bad bound citation or overflow");
  }
  if([a,b,f].some(x=>!x.decisionFirst||!x.limite||!x.action||x.counts.join()!=="7,19,3,3,3")
    ||!a.oldResult||!b.oldResult||!f.unavailable||f.oldResult
    ||[neutral,reset].some(x=>x.counts.length||x.oldResult))
      throw Error("Result/decision/citation semantics mismatch");
  shots.push({width:w,zoom,links_nominal:a.cites.length,links_conflict:b.cites.length,neutral_has_counts:false});
 }
 return JSON.stringify({scope:"M05 new justified advice in macOS WebKit only",shots,
                         safari_ios:false,live_route:false});
}
