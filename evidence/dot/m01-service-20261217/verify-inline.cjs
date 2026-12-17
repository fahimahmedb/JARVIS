'use strict';

function direct(page) {
 const controls={};for(const [,id] of page.matchAll(/ id="([a-zA-Z]+)"/g)){controls[id]={value:"",handlers:{},focus(){this.focused=true},select(){this.selected=this.value},addEventListener(key,cb){this.handlers[key]=cb;}}}
 controls.mode.value=page.match(/<option value="([^"]+)"/)[1];
 const run=(target,event,value)=>{const x=controls[target];x.value=value;x.handlers[event]({target:x})};
 const doc={getElementById:id=>controls[id]};new Function('document',page.split('<script>')[1].split('</script>')[0])(doc);
 if(controls.work.textContent!=="Reprise non démontrée"||controls.link.textContent!=="Lecture constatée"||controls.card.hidden) throw Error("load");
 let exercises=1;
 for(const [,key] of page.matchAll(/<option value="([^"]+)"/g)){
  if(key==="manual")continue;
  run("mode","change",key);run("share","click","");
  const final=controls.handoff.value;
  if(controls.handoffBox.hidden||controls.handoff.selected!==final||!final.includes(controls.work.textContent))throw Error(key+": handoff");
  run("step","input","1");
  if(controls.handoff.value!==final)throw Error(key+": rewind changed handoff");
  exercises+=2;
 }
 run("mode","change","manual");
 if(!controls.handoffBox.hidden||controls.handoff.value!=="")throw Error("manual must start clean");
 run("source","input","M01/1 D1 P1 O1\n2026-12-01T22:10Z READY D1 P1 S1\n2026-12-01T22:11Z READ D1 P1 S1\n2026-12-01T22:12Z UNCERTAIN O1");
 if(controls.card.hidden||controls.work.textContent!=="Conclusion suspendue")throw Error("manual state");
 run("step","input","1");if (!controls.finalState.textContent.includes("effet incertain"))throw Error("latched when paused");
 run("share","click","");
 if(!controls.handoff.value.includes("Tâche : Conclusion suspendue"))throw Error("final hold not relayed");
 run("source","input","NOT-A-TRACE");
 if(!controls.card.hidden||!controls.handoffBox.hidden||controls.handoff.value!==""||controls.problem.textContent.includes("NOT-A-TRACE"))throw Error("invalid");
 return {passed:exercises+4};
}

const path = require('node:path').join(__dirname, 'relecture.html');
const result = direct(require('node:fs').readFileSync(path, 'utf8'));
if (result.passed !== 17) throw Error('DOM_WITNESS_COUNT');
console.log(JSON.stringify(result));
