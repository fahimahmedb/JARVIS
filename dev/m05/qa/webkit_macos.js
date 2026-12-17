// M05 | synthetic offline fixtures | macOS WebKit only, not Safari iOS.
// From a checkout containing the pinned objects: osascript -l JavaScript dev/m05/qa/webkit_macos.js
// No installation, file writes, browser-profile access or external requests.
// stdin-json reads the four snapshots and verifies their original Git blob IDs.
// generated-json exercises fresh render outputs with a content check and explicit offline policy.
// m03-delivery-json applies the same checks to one M03 readback view.
// m03-delivery-zoom-json checks the same view at 200% zoom.
// m03-status-json (and m03-status-zoom-json at 200%) checks waiting, interruption, STOP and stale transitions.
// m01-copy-json (and m01-copy-zoom-json) checks the pinned ordinary-copy receipt projection.
// m04-l06-json (and m04-l06-zoom-json) checks the redacted historical response.
// m01-presence-json (and m01-presence-zoom-json) separates historical worker presence from task delivery.
// m03-literal-json exercises the exact negative view followed by a withheld view in the same page controller.
// m04-brief-json checks typed documentary results, source limits and case separation.
// m04-publication-json and m04-readback-publication-json test a verified brief replaced by actual null publication.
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
const measureDOM = "(()=>{const D=document.documentElement;const blocks=[...document.querySelectorAll('details')];const h1=document.querySelector('h1')?.textContent;const status=document.querySelector('main')?.getAttribute('data-state')||null;const proof=!!document.querySelector('dd code')||document.body.textContent.includes('Ce qui a été compté');const copyRows=[...document.querySelectorAll('article')].map(a=>[a.querySelector('h2')?.textContent,...[...a.querySelectorAll(':scope > dl dd')].map(e=>e.textContent)]);const privateLeak=['R01','R02','R03','note_de_relecture','revision_note','ligne_LF'].some(t=>D.innerHTML.includes(t));const noActivation=(document.querySelector('article>p')?.textContent||'').includes('Non. Les pièces ne prouvent pas');const observation=document.querySelector('main')?.getAttribute('data-observation')||null;const briefProfile=document.querySelector('main')?.getAttribute('data-brief-profile')||null;const briefStates=[...document.querySelectorAll('[data-brief-status]')].map(e=>e.getAttribute('data-brief-status'));const briefCount=document.querySelector('[data-brief-status=COMPTAGE_HISTORIQUE]>p')?.textContent||null;const noCurrent=document.body.textContent.includes('Ce brief ne vérifie pas ce qui fonctionne aujourd’hui');const oldBrief=['documents et','références','test archivé','tests ciblés','ne prouvent pas','source non fournie'].some(t=>document.body.textContent.toLowerCase().includes(t));const literalValues=[...document.querySelectorAll('[data-literal-counts] dd')].map(e=>e.textContent);const withheldLeaks=['Pièces couvertes','Recherches couvertes','Occurrences','D04_LITERAL_ABSENCE','bf307ac4'].some(t=>document.body.textContent.includes(t));const local=document.querySelector('[data-local]')?.getAttribute('data-local')||null;const bounded=observation?['pas un état en direct','Reprise d’une tâche','Remise sur iPhone'].every(t=>document.body.textContent.includes(t))&&[...document.querySelectorAll('dd')].filter(e=>e.textContent==='Non démontrée').length===2:false;const before=D.scrollWidth;const states=blocks.map(d=>{const s=d.querySelector(':scope > summary');if(!s)return null;const isClosed=!d.open;const r=s.getBoundingClientRect();const keyboard=s.tabIndex; s.click();const opened=d.open;const sw=D.scrollWidth;const shown=[...d.children].filter(e=>e!==s).some(e=>e.getBoundingClientRect().height>0);s.click();return [isClosed,opened,!d.open,shown,Math.round(r.height),Math.round(r.width),sw,keyboard] });return JSON.stringify({h1,status,proof,copyRows,privateLeak,noActivation,observation,local,bounded,literalValues,withheldLeaks,briefProfile,briefStates,briefCount,noCurrent,oldBrief,viewport:innerWidth,layoutWidth:D.clientWidth,before,toggles:states.length,cycle:states.every(s=>s&&s.slice(0,4).every(Boolean)),minH:states.length?Math.min(...states.map(s=>s[4])):null,minW:states.length?Math.min(...states.map(s=>s[5])):null,openSW:Math.max(before,...states.filter(Boolean).map(s=>s[6])),allFocus:states.every(s=>s&&s[7]>=0)})})()";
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
function run(argv){
  $.NSApplication.sharedApplication.setActivationPolicy(2); // No visible window or Dock item.
  if(argv.length>1 || (argv.length && !['stdin-json','generated-json','m03-delivery-json','m03-delivery-zoom-json','m03-status-json','m03-status-zoom-json','m01-copy-json','m01-copy-zoom-json','m04-l06-json','m04-l06-zoom-json','m01-presence-json','m01-presence-zoom-json','m03-literal-json','m03-literal-zoom-json','m04-brief-json','m04-brief-zoom-json','m04-publication-json','m04-publication-zoom-json','m04-readback-publication-json','m04-readback-publication-zoom-json'].includes(argv[0]))) throw Error('Unexpected argument.');
  const states=['m03-status-json','m03-status-zoom-json'].includes(argv[0]);
  const copies=['m01-copy-json','m01-copy-zoom-json'].includes(argv[0]);
  const presence=['m01-presence-json','m01-presence-zoom-json'].includes(argv[0]);
  const literalMode=['m03-literal-json','m03-literal-zoom-json'].includes(argv[0]);
  const briefMode=['m04-brief-json','m04-brief-zoom-json'].includes(argv[0]);
  const readbackPubMode=['m04-readback-publication-json','m04-readback-publication-zoom-json'].includes(argv[0]);
  const publicationMode=readbackPubMode||['m04-publication-json','m04-publication-zoom-json'].includes(argv[0]);
  const l06=['m04-l06-json','m04-l06-zoom-json'].includes(argv[0]);
  const handoff=['m03-delivery-json','m03-delivery-zoom-json'].includes(argv[0]);
  const zoom=['m03-delivery-zoom-json','m03-status-zoom-json','m01-copy-zoom-json','m04-l06-zoom-json','m01-presence-zoom-json','m03-literal-zoom-json','m04-brief-zoom-json','m04-publication-zoom-json','m04-readback-publication-zoom-json'].includes(argv[0])?2:1;
  const generated=handoff||states||copies||l06||presence||literalMode||briefMode||publicationMode||argv[0]==='generated-json';
  const delivery={heading:'Remise documentaire relue',count:1,status:null,proof:true};
  const check=(heading,status)=>({heading,count:0,status,proof:false});
  const cases=states?{
    remise:delivery, attente:check('Aucun résultat disponible','READ_REGISTERED_NO_RESULT'),
    stop:check('Lecture suspendue','STOPPED'), perime:check('État trop ancien','STALE'),
    interruption:check('Lecture interrompue','INTERRUPTED_NO_RESULT'),
    preuve_refusee:check('Remise à vérifier','RECEIPT_REQUIRED'),
    demande_inconnue:check('Résultat non confirmé','UNCONFIRMED'),
    non_admise:check('Demande pas encore admise','NOT_ADMITTED'),
  }:handoff?{remise:delivery}:copies?{copies:{heading:'Recherches sur deux documents JARVIS',count:2}}:l06?{l06:{heading:'Ce que prouve la revue du lot 06',count:2}}:presence?{
    before_receipt:{heading:'Processus observé avant le résultat',count:1,local:'0'},
    after_receipt:{heading:'Processus observé après un résultat local',count:1,local:'1'},
    after_stop:{heading:'Arrêt observé après STOP',count:1,local:null},
    unknown:{heading:'Signal de présence non confirmé',count:1,local:null},
  }:literalMode?{absence:{heading:'Aucune occurrence dans les recherches couvertes',count:1},withheld:{heading:'Lecture suspendue',count:0}}:readbackPubMode?{
    readback:{heading:'Brief d’une remise de test',count:1,states:['COMPTAGE_HISTORIQUE','SOURCE_NON_FOURNIE','SOURCE_NON_FOURNIE','SOURCE_NON_FOURNIE','ACTUALITE_NON_VERIFIEE'],n:7},
    unavailable:{heading:'Brief non disponible pour cette demande',count:0,states:[],n:null},
  }:briefMode||publicationMode?{
    l06:{heading:'Brief du lot 06',count:1,states:['COMPTAGE_HISTORIQUE','PREVU','TEST_ARCHIVE','NON_ETABLI','ACTUALITE_NON_VERIFIEE'],n:18},
    ...(publicationMode?{unavailable:{heading:'Brief non disponible pour cette demande',count:0,states:[],n:null}}:
    {readback:{heading:'Brief d’une remise de test',count:1,states:['COMPTAGE_HISTORIQUE','SOURCE_NON_FOURNIE','SOURCE_NON_FOURNIE','SOURCE_NON_FOURNIE','ACTUALITE_NON_VERIFIEE'],n:7}}),
  }:spec;
  const input=argv.length?JSON.parse(fromData($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile)):{};
  const fixtures=generated?input.fixtures:input;
  if(generated) {
    if(input.schema!=='M05-GENERATED-WEBKIT/1' || !fixtures || Object.keys(fixtures).sort().join()!==Object.keys(cases).sort().join())
      throw Error(states?'Eight status fixtures required.':handoff?'One readback fixture required.':copies?'One ordinary-copy fixture required.':l06?'One L06 answer fixture required.':presence?'Four historical worker fixtures required.':literalMode?'Two literal outcome fixtures required.':briefMode?'Two different brief cases required.':publicationMode?'Two publication outcomes required.':'Four generated fixtures required.');
    for(const [name,fixture] of Object.entries(fixtures)){
      const h=fixture?.html, oid=fixture?.git_blob;
      const policy=`<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">`;
      if(typeof h!=='string' || typeof oid!=='string' || !/^[0-9a-f]{40}$/.test(oid) || h.length>65536 ||
         !h.startsWith('<!doctype html>') || !h.endsWith('</html>') || h.split(policy).length!==2 ||
         !h.includes((copies||l06||presence||literalMode||briefMode||publicationMode)?'ESSAI DE DÉVELOPPEMENT HORS LIGNE':'ESSAI SYNTHÉTIQUE HORS LIGNE') ||
         /<(?:script|iframe|frame|object|embed|form|input|img|audio|video|link|base|a)(?:\s|>)/i.test(h) ||
         /<(?!\!)[^>]*\s(?:src|href|srcset|action|poster|on[a-z0-9]+)\s*=/i.test(h) ||
         git(['hash-object','--stdin'],h).trim()!==oid)
        throw Error('Generated fixture rejected: '+name);
    }
  }
  const pool=$.WKProcessPool.alloc.init, rows=[], displayViews={};
  for(const name of Object.keys(cases).concat(['overflow_control'])){
    const item=cases[name], h=item?(generated?fixtures[name].html:argv.length?input[name]:git(['cat-file','blob',item.blob])):control;
    if(item && !generated && (typeof h!=='string' || git(['hash-object','--stdin'],h).trim()!==item.blob))throw Error('Fixture mismatch: '+name);
    for(const [w,ht] of (generated?[[320,568],...sizes]:sizes)){
      const view=(states||literalMode||publicationMode)?(displayViews[w]||(displayViews[w]=makeView(w,ht,pool,zoom))):makeView(w,ht,pool,zoom);
      // Ensure each negative status replaces a view that DID contain a prior receipt.
      if(states&&item&&name!=='remise'){
        const previous=measure(fixtures.remise.html,view,delivery.heading);
        if(!previous.proof)throw Error('Missing previous visible receipt');
      }
      const r=measure(h,view,item?item.heading:'Control');
      const viewport=zoom===1?r.viewport===w&&r.layoutWidth===w:Math.abs(r.layoutWidth-w/zoom)<=0.5;
      const pass=viewport&&(item? r.h1===item.heading&&r.before===r.layoutWidth&&r.openSW===r.layoutWidth&&r.toggles===item.count&&r.cycle&&(item.count===0||(r.minH>=44&&r.minW>=44&&r.allFocus))&&(!states||(r.status===item.status&&r.proof===item.proof))&&(!(briefMode||publicationMode)||(r.briefProfile===name&&r.briefStates.join()===item.states.join()&&!r.privateLeak&&(item.n===null?r.briefCount===null&&!r.oldBrief:r.briefCount==='La lecture manuelle a relevé 7 documents et '+item.n+' références.'&&r.noCurrent)))&&(!literalMode||(r.observation===name&&(name==='absence'?r.literalValues.join()==='3,3,0':r.literalValues.length===0&&!r.withheldLeaks)))&&(!presence||(r.observation===name&&r.local===item.local&&r.bounded&&!r.proof))&&(!l06||(!r.privateLeak&&r.noActivation))&&(!copies||JSON.stringify(r.copyRows)===JSON.stringify([['ROADMAP.md','4 lignes correspondantes','3 lignes correspondantes'],['MANDAT.md','0 ligne correspondante','2 lignes correspondantes']])) : r.before>r.layoutWidth&&r.openSW>r.layoutWidth);
      rows.push({name,width:w,result:r,pass:Boolean(pass)});
    }
  }
  if(rows.some(row=>!row.pass)) throw Error('FAIL '+JSON.stringify(rows));
  return JSON.stringify(rows,null,2);
}