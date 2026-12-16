import assert from 'node:assert/strict'
import { createHash } from 'node:crypto'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const mode=process.argv[2]; assert.ok(['baseline','candidate'].includes(mode))
const B=16384, N=33000
const h=(algorithm,v)=>createHash(algorithm).update(v).digest('hex')
// Independent reference segmentation: consume whole code points until next does not fit.
function reference(text) {
 const segments=[]; let start=0, size=0
 for(const c of text){const n=Buffer.byteLength(c); if(size+n>B){segments.push([start,start+size]);start+=size;size=0} size+=n}
 if(size)segments.push([start,start+size]);return segments
}
function projection(text,queries){
 const bytes=Buffer.from(text), segments=reference(text);let start=0; const lines=text.split('\n').map((line,i)=>{const a={line,i:i+1,start};start+=Buffer.byteLength(line)+1;return a})
 return {commit:'a'.repeat(40),path:'synthetic.txt',source_blob:h('sha1',Buffer.concat([Buffer.from(`blob ${bytes.length}\0`),bytes])),source_sha256:h('sha256',bytes),source_bytes:bytes.length,segment_count:segments.length,controller_coverage:'COMPLETE_VERIFIED',model_coverage:'EXCERPTS_ONLY',search_semantics:'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',searches:queries.map(query=>{const hits=lines.filter(x=>x.line.includes(query));return {query,matching_lines:hits.length,shown:Math.min(3,hits.length),omitted:Math.max(0,hits.length-3),selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:hits.slice(-3).map(x=>{assert.equal(x.line.indexOf(query),0);assert.ok(Array.from(x.line).length<=240);const end=x.start+Buffer.byteLength(x.line);return {line:x.i,column:1,excerpt_start_column:1,excerpt:x.line,excerpt_truncated:false,start_byte:x.start,end_byte:end,pages:segments.flatMap(([a,b],i)=>a<end&&b>x.start?[i]:[])}})}})}
}
function make(first,second,start1,start2){const n1=Buffer.byteLength(first),n2=Buffer.byteLength(second);return 'x'.repeat(start1-1)+'\n'+first+'\n'+'x'.repeat(start2-start1-n1-2)+'\n'+second+'\n'+'x'.repeat(N-start2-n2-1)}
function observed(d){return [summarizeProjection(d).kind,canDiscloseProjection(d)]}
const OK=['reported',true], NO=['unknown',false]
let count=0
function check(label,d,want){const got=observed(d);assert.deepEqual(got,want,label);console.log(`${label}: ${JSON.stringify(got)}`);count++}
const good=projection(make('A😀','BZ',16380,32764),['A','B']);assert.equal(good.source_bytes,N);assert.deepEqual(good.searches.map(s=>s.matches[0].pages),[[0,1],[1,2]]);assert.deepEqual(reference(make('A😀','BZ',16380,32764)).map(x=>x[1]),[16381,32765,33000]);
// At the first cut the only interior codepoint boundary is 16381; at the second it is 32768.
const impossible=structuredClone(good);const m=impossible.searches[1].matches[0];m.start_byte+=3;m.end_byte+=3;assert.equal(m.start_byte+1-16381,16387);assert.ok(m.start_byte+1-16381>B)
for(const reverse of [false,true]){const order=d=>{const p=structuredClone(d);if(reverse)p.searches.reverse();return p};check(`valid adjacent ${reverse}`,order(good),OK);check(`inconsistent adjacent ${reverse}`,order(impossible),mode==='baseline'?OK:NO)}
for(const [i,s] of impossible.searches.entries())check(`isolated boundary ${i+1}`,{...impossible,searches:[s]},OK)
// A second independent contradiction: individually feasible cuts, but an undersized nonfinal segment.
const lower=projection(make('A😀','Bé',16380,32763),['A','B']);assert.deepEqual(reference(make('A😀','Bé',16380,32763)).map(s=>s[1]),[16381,32764,N]);
check('valid lower control',lower,OK);const short=structuredClone(lower);const a=short.searches[0].matches[0];a.excerpt='AZ';a.start_byte=16383;a.end_byte=16385;assert.equal(32764-16384,16380);
check('inconsistent undersized segment',short,mode==='baseline'?OK:NO);for(const [i,s] of short.searches.entries())check(`isolated lower boundary ${i+1}`,{...short,searches:[s]},OK)
// No assumptions about hidden page data: verify genuine UTF-8 generated controls.
for(const right1 of ['é','€','😀','Z'])for(const right2 of ['é','€','😀','Z']){
 const n1=Buffer.byteLength(right1),n2=Buffer.byteLength(right2), c1=B-n1+1,c2=c1+B-n2+1;
 const t=make('A'+right1,'B'+right2,c1-1,c2-1);const d=projection(t,['A','B']);assert.deepEqual(reference(t).map(s=>s[1]),[c1,c2,N]);check(`genuine UTF8 ${n1}/${n2}`,d,OK)
}
for(const n of [0,1,16384,16385,32768,49152,1048576]){const d=projection('x'.repeat(n),['A']);check(`unobserved boundaries ${n}`,d,OK)}
console.log(`PASS ${count} checks ${mode}`)
