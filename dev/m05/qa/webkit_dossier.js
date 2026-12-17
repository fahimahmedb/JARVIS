// Offline, non-persistent Apple WebKit test for the DEV dossier.
// The pipeline supplies the validated render envelope. No installed Xcode or new network route.
ObjC.import('Cocoa');
ObjC.import('WebKit');
const targetIds=['presence','reprise','remise','copies','absence','relecture'];
const sizes=[[320,568],[393,852],[430,932]];
const script=`(()=>{
 const D=document.documentElement;
 const keys=['presence','reprise','remise','copies','absence','relecture'];
 const anchors=[...document.querySelectorAll('nav a')];
 const links=[...document.querySelectorAll('a')];
 const closedWidth=D.scrollWidth;
 const sections=keys.map(id=>{
   const el=document.getElementById(id);
   return Boolean(el&&el.tagName==='SECTION'&&el.getAttribute('aria-labelledby')===id+'-heading'&&el.tabIndex===-1);
 });
 const journeys=keys.map(id=>{
   const target=document.getElementById(id);
   const a=anchors.find(x=>x.getAttribute('href')==='#'+id);
   if(!a||!target)return null;
   const linkHeight=Math.round(a.getBoundingClientRect().height);
   a.click();
   const h=document.getElementById(id+'-heading')?.getBoundingClientRect();
   const visible=!!h&&h.top>=-1&&h.top<innerHeight;
   const moved=location.hash==='#'+id;
   const back=target.querySelector('.back');
   const backHeight=Math.round(back?.getBoundingClientRect().height||0);
   back?.click();
   return [linkHeight,backHeight,moved,visible,location.hash==='#sommaire'];
 });
 let openWidth=closedWidth;
 const details=[...document.querySelectorAll('details')].map(d=>{
   const summary=d.querySelector(':scope > summary');
   if(!summary)return false;
   const closed=!d.open;
   summary.click();
   const opened=d.open;
   openWidth=Math.max(openWidth,D.scrollWidth);
   summary.click();
   return closed&&opened&&!d.open;
 });
 return JSON.stringify({
    h1:document.querySelector('h1')?.textContent,
    layout:D.clientWidth,closedWidth,openWidth,
    anchors:anchors.length, links:links.length,sections,journeys,details,
    queueScope:['Demande jamais commencée','une seule fois','Aucun rejeu','ni une reprise du calcul documentaire'].every(t=>(document.getElementById('reprise')?.textContent||'').includes(t)),
    literalScope:JSON.stringify([...document.querySelectorAll('#absence [data-literal-counts] dd')].map(e=>e.textContent))===JSON.stringify(['3','3','0'])&&(document.getElementById('absence')?.textContent||'').includes('ni une mission terminée'),
    briefScope:JSON.stringify([...document.querySelectorAll('#relecture [data-brief-status]')].map(e=>e.getAttribute('data-brief-status')))===JSON.stringify(['COMPTAGE_HISTORIQUE','PREVU','TEST_ARCHIVE','NON_ETABLI','ACTUALITE_NON_VERIFIEE'])&&(document.getElementById('relecture')?.textContent||'').includes('7 documents et 18 références'),
    privateReferenceExposed:['R01','R02','R03','note_de_relecture','revision_note','ligne_LF'].some(t=>D.innerHTML.includes(t))
 });
})()`;
function spin(){ $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.03)); }
function fromData(d){return ObjC.unwrap($.NSString.alloc.initWithDataEncoding(d,$.NSUTF8StringEncoding));}
function gitBlob(html){
 const t=$.NSTask.alloc.init, input=$.NSPipe.pipe, out=$.NSPipe.pipe;
 t.launchPath='/usr/bin/git';t.arguments=['hash-object','--stdin'];t.standardInput=input;t.standardOutput=out;
 t.launch;input.fileHandleForWriting.writeData($(html).dataUsingEncoding($.NSUTF8StringEncoding));
 input.fileHandleForWriting.closeFile;
 const id=fromData(out.fileHandleForReading.readDataToEndOfFile).trim();t.waitUntilExit;
 if(t.terminationStatus!==0)throw Error('Git hash-object failed');
 return id;
}
function measure(html,width,height,zoom,pool){
 const cfg=$.WKWebViewConfiguration.alloc.init;cfg.processPool=pool;
 cfg.websiteDataStore=$.WKWebsiteDataStore.nonPersistentDataStore;
 if(cfg.websiteDataStore.persistent)throw Error('Persistent session refused');
 const view=$.WKWebView.alloc.initWithFrameConfiguration($.NSMakeRect(0,0,width,height),cfg);
 if(zoom!==1)view.pageZoom=zoom;
 view.loadHTMLStringBaseURL(html,$.NSURL.URLWithString('about:blank'));
 const wait=Date.now()+6500;
 while(Date.now()<wait){spin();if(!view.loading&&ObjC.unwrap(view.title))break;}
 let val='',err='';
 view.evaluateJavaScriptCompletionHandler(script,function(o,e){if(o)val=ObjC.unwrap(o);if(e)try{err=ObjC.unwrap(e.localizedDescription);}catch(ignore){}});
 const until=Date.now()+3500;
 while(Date.now()<until&&!val&&!err)spin();
 if(!val)throw Error(err||'No dossier result');
 return JSON.parse(val);
}
function run(argv){
 if(argv.length>1||(argv.length===1&&argv[0]!=='zoom-200'))throw Error('Unexpected argument');
 const zoom=argv.length?2:1;
 $.NSApplication.sharedApplication.setActivationPolicy(2);
 const envelope=JSON.parse(fromData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile));
 const f=envelope?.fixtures?.dossier,h=f?.html;
 if(envelope.schema!=='M05-GENERATED-WEBKIT/1'||typeof h!=='string'||h.length>32768||
    !h.startsWith('<!doctype html>')||!h.endsWith('</html>')||
    !h.includes("default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")||
    /<(?:script|iframe|frame|object|embed|form|input|img|audio|video|link|base)(?:\s|>)/i.test(h)||
    /<(?!\!)[^>]*\s(?:src|srcset|action|poster|on[a-z0-9]+)\s*=/i.test(h)||
    [...h.matchAll(/\shref\s*=\s*"([^"]+)"/g)].map(x=>x[1]).sort().join()!==
      [...targetIds.map(x=>'#'+x),'#sommaire','#sommaire','#sommaire','#sommaire','#sommaire','#sommaire'].sort().join()||
    gitBlob(h)!==f.git_blob)throw Error('Dossier validation refused');
 const control=h.replace('html{scroll-behavior:auto}','html{scroll-behavior:auto}body{min-width:1000px}');
 if(control===h)throw Error('Cannot build width control');
 const pool=$.WKProcessPool.alloc.init,rows=[];
 for(const [w,height] of sizes){
   const r=measure(h,w,height,zoom,pool);
   const pass=r.h1==='Dossier de lecture JARVIS'&&Math.abs(r.layout-w/zoom)<=0.5&&
     r.layout===r.closedWidth&&r.layout===r.openWidth&&r.anchors===6&&r.links===12&&r.queueScope&&r.literalScope&&r.briefScope&&
     r.sections.length===6&&r.sections.every(Boolean)&&r.journeys.length===6&&
     r.journeys.every(j=>j&&j[0]>=44&&j[1]>=44&&j.slice(2).every(Boolean))&&
     r.details.length===7&&r.details.every(Boolean)&&!r.privateReferenceExposed;
   const negative=measure(control,w,height,zoom,pool);
   rows.push({width:w,zoom,row:r,pass:Boolean(pass),controlOverflow:negative.openWidth>negative.layout});
 }
 if(rows.some(r=>!r.pass||!r.controlOverflow))throw Error('FAIL '+JSON.stringify(rows));
 return JSON.stringify(rows,null,2);
}
