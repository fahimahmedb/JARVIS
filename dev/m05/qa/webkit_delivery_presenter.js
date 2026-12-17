// Execute the M05 display-order component in a non-persistent Apple WebKit fixture.
// Consume JSON {source,git_blob}; only the explicitly pinned component is evaluated.
ObjC.import('Cocoa');
ObjC.import('WebKit');
const COMPONENT_PIN="82d08f2af0807c1263864eb55cafeff0408a4276";
const H='<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>M05 DEV</title><style>body{margin:0;padding:16px;font:16px/1.5 system-ui;color:#14243c;background:#f1f5f8;overflow-wrap:anywhere}main{max-width:640px;margin:auto}section{border:1px solid #d5dfe6;background:#fff;border-radius:12px;padding:14px}h2{font-size:clamp(20px,5vw,25px);line-height:1.2;margin:0 0 8px}p{margin:6px 0}</style></head><body><main><h1>Lecture documentaire DEV</h1><section id="out"></section></main></body></html>';
const checks=`(()=>{
 const root=document.getElementById('out'), D=document.documentElement;
 const first='D04-synthetic-readback', second='D04-neighbor-test';
 const pin='ce5cd449229cfce6b68440746b1ef39cd0d4a3607ee536a1eb0cf14210da60c7';
 let serial=0, callbacks={}, cancelled=[], rows=[];
 const panel=createDeliveryPresenter(root,{
    schedule:cb=>{ callbacks[++serial]=cb;return serial; },
    cancel:id=>cancelled.push(id)
 });
 const expected=(id,ep,attempt=1)=>({request_id:id,attempt,delivery_sha256:pin,min_stop_epoch:ep});
 const frame=(id,ep,extra={})=>({...expected(id,ep),stopped:false,stop_epoch:ep,count:7,...extra});
 function check(name,state,shown,operation=true){
    const text=root.textContent, count=!!root.querySelector('[data-delivery-count]'), literal=!!root.querySelector('[data-literal-counts]'),layout=D.clientWidth;
    const pass=operation&&root.getAttribute('data-presentation')===state&&count===shown&&literal===(state==='literal-absence')&&
      (shown||(!text.includes(first)&&!text.includes(second)&&!text.includes('Références relues'))) &&
      (literal?text.includes('3 pièces · 3 recherches · 0 occurrence.')&&!count:!text.includes('0 occurrence.'))&&D.scrollWidth===layout;
    rows.push({name,state,count,literal,layout,scroll:D.scrollWidth,pass:Boolean(pass)});
 }
 check('initial state','checking',false);
 let a=panel.begin(expected(first,1));
 check('first bound result','verified',true,panel.accept(a,frame(first,1)));
 const firstTimer=serial;
 let b=panel.begin(expected(second,1));
 check('new request clears immediately','checking',false,cancelled.includes(firstTimer));
 check('late first result ignored','checking',false,!panel.accept(a,frame(first,1)));
 check('new bound result','verified',true,panel.accept(b,frame(second,1)));
 callbacks[firstTimer]();
 check('old timer cannot clear newer result','verified',true);
 check('STOP clears the visible result','stopped',false,panel.stop(2));
 check('late success cannot restore after STOP','stopped',false,!panel.accept(b,frame(second,1)));
 check('same epoch cannot resume','stopped',false,!panel.resume(2));
 check('newer explicit restart remains unverified','checking',false,panel.resume(3));
 let wrong=panel.begin(expected(first,3));
 check('wrong receipt hash rejected','unconfirmed',false,!panel.accept(wrong,frame(first,3,{delivery_sha256:'0'.repeat(64)})));
 a=panel.begin(expected(first,3));
 check('verified for pagehide test','verified',true,panel.accept(a,frame(first,3)));
 window.dispatchEvent(new Event('pagehide'));
 check('pagehide clears on navigation to background','hidden',false);
 check('late response after pagehide ignored','hidden',false,!panel.accept(a,frame(first,3)));
 b=panel.begin(expected(second,3));
 check('verified for lost connection test','verified',true,panel.accept(b,frame(second,3)));
 window.dispatchEvent(new Event('offline'));
 check('offline clears old content','offline',false);
 a=panel.begin(expected(first,3));
 check('verified for presentation expiry','verified',true,panel.accept(a,frame(first,3)));
 callbacks[serial]();
 check('presentation expiry clears result','checking',false);
 a=panel.begin(expected(first,3));
 check('higher STOP epoch on expected request wins','stopped',false,!panel.accept(a,frame(first,4,{stopped:true})));
 const nPin='326a0bc70d18f40e76a158d8c159e6f47dc6df9f40975e13d3ae9886b20ae287';
 const negativeExpected=(ep)=>({kind:'literal_absence',request_id:first,attempt:1,min_stop_epoch:ep,report_sha256:nPin});
 const negativeFrame=(ep,other={})=>({...negativeExpected(ep),stopped:false,stop_epoch:ep,paths:3,queries:3,
   matched_lines:0,no_retry:true,mission_executed:false,review_status:'DEV_REQUESTED_LITERALS_ABSENT',...other});
 check('later epoch restarts without receipt','checking',false,panel.resume(5));
 let n=panel.begin(negativeExpected(5));
 check('ordinary delivery cannot be displayed as absence','unconfirmed',false,!panel.accept(n,frame(first,5)));
 n=panel.begin(negativeExpected(5));
 check('nonzero counts cannot be labeled absence','unconfirmed',false,!panel.accept(n,negativeFrame(5,{matched_lines:1})));
 n=panel.begin(negativeExpected(5));
 check('missing no-retry claim cannot be labeled absence','unconfirmed',false,!panel.accept(n,negativeFrame(5,{no_retry:undefined})));
 n=panel.begin(negativeExpected(5));
 check('negative proof must have the expected hash','unconfirmed',false,!panel.accept(n,negativeFrame(5,{report_sha256:'e'.repeat(64)})));
 n=panel.begin(negativeExpected(5));
 check('covered zero is not ordinary delivery','literal-absence',false,panel.accept(n,negativeFrame(5)));
 let refreshed=panel.begin(negativeExpected(5));
 check('refresh clears the visible zero','checking',false);
 check('late older zero ignored','checking',false,!panel.accept(n,negativeFrame(5)));
 check('newly verified zero is visible','literal-absence',false,panel.accept(refreshed,negativeFrame(5)));
 check('STOP clears every negative detail','stopped',false,panel.stop(6));
 check('negative output remains withheld after STOP','stopped',false,!panel.accept(refreshed,negativeFrame(5)));
 panel.dispose();
 check('disposed presenter retains no documents','stopped',false,panel.begin(expected(second,5))===null);
 return JSON.stringify({rows,mobileLayout:D.clientWidth,aria:root.getAttribute('aria-live')});
})()`;
function spin(){ $.NSRunLoop.currentRunLoop.runUntilDate($.NSDate.dateWithTimeIntervalSinceNow(0.03)); }
function fromData(d){return ObjC.unwrap($.NSString.alloc.initWithDataEncoding(d,$.NSUTF8StringEncoding));}
function verifyBlob(data) {
 if(typeof data.source!=='string'||data.source.length>16384||data.git_blob!==COMPONENT_PIN)
   throw Error('Missing component fingerprint');
 const t=$.NSTask.alloc.init, input=$.NSPipe.pipe, out=$.NSPipe.pipe;
 t.launchPath='/usr/bin/git';t.arguments=['hash-object','--stdin'];t.standardInput=input;t.standardOutput=out;
 t.launch;input.fileHandleForWriting.writeData($(data.source).dataUsingEncoding($.NSUTF8StringEncoding));
 input.fileHandleForWriting.closeFile;
 const id=fromData(out.fileHandleForReading.readDataToEndOfFile).trim();t.waitUntilExit;
 if(t.terminationStatus!==0||id!==data.git_blob)throw Error('Component identity mismatch');
}
function run(argv){
 if(argv.length>1||(argv.length===1&&argv[0]!=='zoom-200'))throw Error('Unexpected argument');
 const zoom=argv.length?2:1, input=JSON.parse(fromData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile));
 verifyBlob(input);
 $.NSApplication.sharedApplication.setActivationPolicy(2);
 const pool=$.WKProcessPool.alloc.init, cases=[];
 for(const [w,h] of [[320,568],[393,852],[430,932]]){
   const cfg=$.WKWebViewConfiguration.alloc.init;cfg.processPool=pool;
   cfg.websiteDataStore=$.WKWebsiteDataStore.nonPersistentDataStore;
   if(cfg.websiteDataStore.persistent)throw Error('Persistent session refused');
   const view=$.WKWebView.alloc.initWithFrameConfiguration($.NSMakeRect(0,0,w,h),cfg);
   if(zoom!==1)view.pageZoom=zoom;
   view.loadHTMLStringBaseURL(H,$.NSURL.URLWithString('about:blank'));
   const until=Date.now()+6500;
   while(Date.now()<until){spin();if(!view.loading&&ObjC.unwrap(view.title)==='M05 DEV')break;}
   let val='',err='';
   view.evaluateJavaScriptCompletionHandler(input.source+'\n'+checks,function(o,e){if(o)val=ObjC.unwrap(o);if(e)try{err=ObjC.unwrap(e.localizedDescription);}catch(ignore){}});
   const end=Date.now()+3500;
   while(Date.now()<end&&!val&&!err)spin();
   if(!val)throw Error(err||'No presenter result');
   const d=JSON.parse(val);
   const arm=`(()=>{
     const root=document.getElementById('out');
     const p=createDeliveryPresenter(root,{visibleMs:120});
     const tuple={request_id:'D04-synthetic-readback',attempt:1,delivery_sha256:'a'.repeat(64),min_stop_epoch:2};
     const token=p.begin(tuple);
     const accepted=p.accept(token,{...tuple,stopped:false,stop_epoch:2,count:7});
     return JSON.stringify({accepted,visible:!!root.querySelector('[data-delivery-count]')});
   })()`;
   let armed='',graded='';
   view.evaluateJavaScriptCompletionHandler(input.source+'\n'+arm,function(o){if(o)armed=ObjC.unwrap(o);});
   const armEnd=Date.now()+1500;
   while(Date.now()<armEnd&&!armed)spin();
   const armedData=armed?JSON.parse(armed):{};
   const expireEnd=Date.now()+2600;
   while(Date.now()<expireEnd){
     let g='';
     view.evaluateJavaScriptCompletionHandler("JSON.stringify({state:document.getElementById('out').getAttribute('data-presentation'),visible:!!document.querySelector('[data-delivery-count]')})",function(o){if(o)g=ObjC.unwrap(o);});
     const sample=Date.now()+100;
     while(Date.now()<sample&&!g)spin();
     if(g&&JSON.parse(g).state==='checking'){graded=g;break;}
     spin();
   }
   cases.push({width:w,zoom,...d,actualTimeout:!!(armedData.accepted&&armedData.visible&&graded&&!JSON.parse(graded).visible)});
 }
 if(cases.some(c=>!c.actualTimeout||c.rows.length!==31||c.rows.some(r=>!r.pass)||c.aria!=='polite'||Math.abs(c.mobileLayout-c.width/zoom)>0.5))
   throw Error('FAIL '+JSON.stringify(cases));
 return JSON.stringify(cases,null,2);
}
