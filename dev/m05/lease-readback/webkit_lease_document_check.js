// Synthetic M03 confidential readback display only. macOS WebKit, never Safari/iOS.
ObjC.import('Cocoa');
ObjC.import('WebKit');
const measureDOM = "(()=>{const d=document.documentElement;return JSON.stringify({\n  h1:document.querySelector(\"h1\")?.textContent,\n  mode:document.querySelector(\"main\")?.dataset.checkProfile,\n  bodyWidth:d.clientWidth,\n  scrollWidth:d.scrollWidth,\n  counters:Array.from(document.querySelectorAll(\"dd\"),e=>e.textContent),\n  zeroStatement:document.body.textContent.includes('Aucune occurrence dans le périmètre'),\n  mainCount:document.querySelectorAll(\"main\").length,\n  unsafe:document.querySelectorAll(\"a[href],img,iframe,script,form,object\").length,\n  network:performance.getEntriesByType(\"resource\").length,\n  oldReady:document.body.textContent.includes(\"Comptage documentaire vérifié\")\n    || document.body.textContent.includes(\"Documents contrôlés\")\n});})()";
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
function measure(html,view,heading,zeroExpected){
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
    if(val){const row=JSON.parse(val);if(row.h1===heading && row.zeroStatement===zeroExpected)return row;}
  }
  throw Error('No matching WebKit response');
}

function run(argv) {
  $.NSApplication.sharedApplication.setActivationPolicy(2);
  const p=JSON.parse(fromData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile));
  const exact=Object.keys(p).sort().join()==='fixture,neutral,zero';
  if(!exact) throw Error('Expected only only the three approved synthetic bodies');
  for(const x of Object.values(p)){
    if(typeof x.html!=='string'||x.html.length>65536||!x.html.startsWith('<!doctype html>')
       ||!x.html.includes("default-src 'none'")||!x.html.includes("DONNÉES FICTIVES")
       ||git(['hash-object','--stdin'],x.html).trim()!==x.blob) throw Error('Exact synthetic body required');
  }
  const expected=['7','14','7','7','14'];
  const expectedZero=['7','14','0','0','0'];
  const sizes=[[320,568],[393,852],[430,932]];
  const rows=[];
  for(const zoom of [1,2]) for(const [w,h] of sizes){
    const pool=$.WKProcessPool.alloc.init, view=makeView(w,h,pool,zoom);
    const positive=measure(p.fixture.html,view,'Comptage documentaire vérifié',false);
    const zero=measure(p.zero.html,view,'Comptage documentaire vérifié',true);
    const neutral=measure(p.neutral.html,view,'Contrôle non disponible pour cette demande',false);
    for(const row of [positive,zero,neutral]){
      if(row.mainCount!==1||row.scrollWidth>row.bodyWidth||row.unsafe||row.network) throw Error('Invalid/off-screen document');
    }
    if(positive.mode!=='verified-dev'||positive.counters.join()!==expected.join()) throw Error('Counter mismatch');
    if(zero.mode!=='verified-dev'||zero.counters.join()!==expectedZero.join()) throw Error('Verified zero mismatch');
    if(neutral.mode!=='unavailable'||neutral.counters.length||neutral.oldReady) throw Error('Stale counters');
    rows.push({width:w,height:h,zoom,positive,zero,neutral});
  }
  return JSON.stringify({test:'M05_MACOS_WEBKIT_DEV_LEASE_READBACK',nominal_git_blob:p.fixture.blob,
     zero_git_blob:p.zero.blob,neutral_git_blob:p.neutral.blob,rows,webkit_macos:true,safari_ios:false,live_channel:false});
}
