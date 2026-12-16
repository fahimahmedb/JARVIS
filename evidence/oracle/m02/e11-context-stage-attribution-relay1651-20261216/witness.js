function witness(){
const wanted=["A","B","C","D","E"], exact="v2:p";
const rows=[
{id:"A",retrieved:[],presented:[],correct:true,citation:null,oracle:exact},
{id:"B",retrieved:[exact],presented:[],correct:false,citation:null,oracle:exact},
{id:"C",retrieved:[exact],presented:[exact],correct:false,citation:null,oracle:exact},
{id:"D",retrieved:[exact],presented:[exact],correct:true,citation:exact,oracle:exact},
{id:"E",retrieved:["v1:p"],presented:["v1:p"],correct:true,citation:"v1:p",oracle:exact}
];
function classify(r){
 if(r.oracle===null||r.retrieved===null||r.presented===null||r.correct===null)return "UNKNOWN";
 if(!r.retrieved.includes(r.oracle))return "retrieval";
 if(!r.presented.includes(r.oracle))return "presentation";
 if(!r.correct||r.citation!==r.oracle)return "answer";
 return "strict";
}
function summary(rs){
 if(rs.length!==wanted.length||new Set(rs.map(r=>r.id)).size!==wanted.length||rs.some(r=>!wanted.includes(r.id)))return null;
 const counts={retrieval:0,presentation:0,answer:0,strict:0,UNKNOWN:0};
 for(const r of rs)counts[classify(r)]++;
 return {retrieved:rs.filter(r=>r.oracle!==null&&r.retrieved?.includes(r.oracle)).length,presented:rs.filter(r=>r.oracle!==null&&r.presented?.includes(r.oracle)).length,raw:rs.filter(r=>r.correct===true).length,counts};
}
const front=["A","B","C","D"].map((id,i)=>({id,source:exact,content:"same-evidence",length:40,result:"PPPF"[i]})),middle=front.map((r,i)=>({...r,result:"PFFP"[i]}));
function compare(a,b){
 if(a.length!==b.length||new Set(a.map(r=>r.id)).size!==a.length||new Set(b.map(r=>r.id)).size!==b.length)return null;
 const m=new Map(b.map(r=>[r.id,r]));
 if(a.some(r=>!m.has(r.id)||!["P","F"].includes(r.result)||!["P","F"].includes(m.get(r.id).result)||["source","content","length"].some(k=>r[k]!==m.get(r.id)[k])))return null;
 const p=a.filter(r=>r.result==="P").length,q=b.filter(r=>r.result==="P").length;
 return {p,q,n:a.length,delta:(q-p)/a.length,loss:a.filter(r=>r.result==="P"&&m.get(r.id).result==="F").length,repair:a.filter(r=>r.result==="F"&&m.get(r.id).result==="P").length};
}
const s=summary(rows),c=compare(front,middle),mutate=(key,val)=>middle.map((r,i)=>i===0?{...r,[key]:val}:r);
const cases=[
["stage_counts",s.retrieved===3&&s.presented===2&&s.raw===3&&s.counts.strict===1&&s.counts.retrieval===2&&s.counts.presentation===1&&s.counts.answer===1],
["unsupported_correct",classify(rows[0])==="retrieval"],
["stale_same_text",classify(rows[4])==="retrieval"],
["presentation_unknown",classify({...rows[3],presented:null})==="UNKNOWN"],
["oracle_unknown",classify({...rows[3],oracle:null})==="UNKNOWN"],
["permutation",JSON.stringify(summary([...rows].reverse()))===JSON.stringify(s)],
["duplicate",summary([...rows.slice(0,4),rows[0]])===null],
["position_contrast",c.p===3&&c.q===2&&c.delta===-0.25&&c.loss===2&&c.repair===1],
["source_mismatch",compare(front,mutate("source","v1:p"))===null],
["content_mismatch",compare(front,mutate("content","other-evidence"))===null],
["budget_mismatch",compare(front,mutate("length",41))===null],
["pair_mismatch",compare(front,mutate("id","Z"))===null],
["pair_permutation",JSON.stringify(compare(front,[...middle].reverse()))===JSON.stringify(c)]
];
return {cases:cases.map(([id,pass])=>({id,pass})),passed:cases.filter(x=>x[1]).length,total:cases.length,rows,summary:s,front,middle,contrast:c};
}
