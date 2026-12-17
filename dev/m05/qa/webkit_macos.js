// M05 | synthetic offline fixtures | macOS WebKit only, not Safari iOS.
// From a checkout containing the pinned objects: osascript -l JavaScript dev/m05/qa/webkit_macos.js
// No installation, file writes, browser-profile access or external requests.
// stdin-json reads the four strings as a JSON object; exact Git blob IDs are verified before rendering.
ObjC.import('Cocoa');
ObjC.import('WebKit');
const spec = {
  "tournee": {
    "blob": "6dc02b3004efacbb30f6fd5cba19dcdbe5275aa2",
    "source": "0f75dc5326d86f67ed163950c6dc2a7b1e87d42e:dev/m05/autonomy.html",
    "count": 6,
    "heading": "Passage autonome de cinq demandes"
  },
  "mission": {
    "blob": "b8c183aa2c8341717aedd569193c7284fff464e3",
    "source": "372bf191360f171703d4cae08b22d6dcaf26e5cf:evidence/dot/m03-service-20261217/consultation.html",
    "count": 1,
    "heading": "Lecture documentaire"
  },
  "comparaison": {
    "blob": "86918742fe4b2c71a8645a5cde926e487de6dba4",
    "source": "372bf191360f171703d4cae08b22d6dcaf26e5cf:evidence/dot/m03-service-20261217/comparaison.html",
    "count": 1,
    "heading": "Comparaison documentaire"
  },
  "copie": {
    "blob": "0e9bf4868962479a7e5efa1bc0a2029ebf139380",
    "source": "0f75dc5326d86f67ed163950c6dc2a7b1e87d42e:dev/m05/recovery.html",
    "count": 1,
    "heading": "Lire le résultat d’une copie vérifiée"
  }
};
const sizes = [[393, 852], [430, 932]];
const control = '<!doctype html><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'"><title>Control</title><h1>Control</h1><div style="width:1000px">overflow</div>';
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
const measureDOM = "(()=>{const D=document.documentElement;const blocks=[...document.querySelectorAll('details')];const h1=document.querySelector('h1')?.textContent;const before=D.scrollWidth;const states=blocks.map(d=>{const s=d.querySelector(':scope > summary');if(!s)return null;const isClosed=!d.open;const r=s.getBoundingClientRect();const keyboard=s.tabIndex; s.click();const opened=d.open;const sw=D.scrollWidth;const shown=[...d.children].filter(e=>e!==s).some(e=>e.getBoundingClientRect().height>0);s.click();return [isClosed,opened,!d.open,shown,Math.round(r.height),Math.round(r.width),sw,keyboard] });return JSON.stringify({h1,viewport:innerWidth,before,toggles:states.length,cycle:states.every(s=>s&&s.slice(0,4).every(Boolean)),minH:states.length?Math.min(...states.map(s=>s[4])):null,minW:states.length?Math.min(...states.map(s=>s[5])):null,openSW:Math.max(before,...states.filter(Boolean).map(s=>s[6])),allFocus:states.every(s=>s&&s[7]>=0)})})()";
function spin(){ $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.03)); }
function measure(html,width,height,pool){
  const cfg=$.WKWebViewConfiguration.alloc.init; cfg.processPool=pool;
  cfg.websiteDataStore=$.WKWebsiteDataStore.nonPersistentDataStore;
  if(cfg.websiteDataStore.persistent) throw Error('Persistent session refused');
  const view=$.WKWebView.alloc.initWithFrameConfiguration($.NSMakeRect(0,0,width,height),cfg);
  view.loadHTMLStringBaseURL(html,$.NSURL.URLWithString('about:blank'));
  let until=Date.now()+6500;
  while(Date.now()<until){spin();if(ObjC.unwrap(view.title))break;}
  let val='',err='';
  view.evaluateJavaScriptCompletionHandler(measureDOM,function(result,error){
    if(result)val=ObjC.unwrap(result);if(error)try{err=ObjC.unwrap(error.localizedDescription)}catch(ex){}
  });
  until=Date.now()+3500;while(Date.now()<until&&!val&&!err){spin();}
  if(!val)throw Error(err||'No WebKit response');return JSON.parse(val);
}
function run(argv){
  $.NSApplication.sharedApplication.setActivationPolicy(2); // No visible window or Dock item.
  if(argv.length>1 || (argv.length&&argv[0]!=='stdin-json')) throw Error('Unexpected argument.');
  const input=argv.length?JSON.parse(fromData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile)):{};
  const pool=$.WKProcessPool.alloc.init, rows=[];
  for(const name of Object.keys(spec).concat(['overflow_control'])){
    const item=spec[name], h=item?(argv.length?input[name]:git(['cat-file','blob',item.blob])):control;
    if(item && (typeof h!=='string' || git(['hash-object','--stdin'],h).trim()!==item.blob))throw Error('Fixture mismatch: '+name);
    for(const [w,ht] of sizes){
      const r=measure(h,w,ht,pool);
      const pass=item? r.h1===item.heading&&r.viewport===w&&r.before===w&&r.openSW===w&&r.toggles===item.count&&r.cycle&&r.minH>=44&&r.minW>=44&&r.allFocus : r.viewport===w&&r.before>w&&r.openSW>w;
      rows.push({name,width:w,result:r,pass:Boolean(pass)});
    }
  }
  if(rows.some(row=>!row.pass)) throw Error('FAIL '+JSON.stringify(rows));
  return JSON.stringify(rows,null,2);
}