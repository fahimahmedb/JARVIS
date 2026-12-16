import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection } from './m05-consultation-summary.ts'
const exact=JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url),'utf8'))
const alter=f=>{const d=structuredClone(exact);f(d);return d}
test('exact M04 fixture: three literal searches, two hits, one truncated and one absent, no business verdict',()=>{
 const s=summarizeProjection(exact);assert.equal(s.kind,'reported');assert.equal(s.businessVerdict,'UNKNOWN');assert.equal(s.controllerCoverage,'COMPLETE_VERIFIED');assert.equal(s.modelCoverage,'EXCERPTS_ONLY');assert.equal(s.commit,exact.commit);assert.equal(s.sourceBlob,exact.source_blob);assert.equal(s.sourceSha256,exact.source_sha256);assert.deepEqual(s.searches,[{query:'BLOCK_LATE',matchingLines:1,shown:1,omitted:0,truncated:1},{query:'PASS_FIXTURE',matchingLines:1,shown:1,omitted:0,truncated:0},{query:'ABSENT',matchingLines:0,shown:0,omitted:0,truncated:0}])
})
test('omissions remain explicit, counts are not converted to verdict',()=>{
 const s=summarizeProjection(alter(d=>{const q=d.searches[0];q.matching_lines=5;q.shown=3;q.omitted=2;q.matches=[1,2,3].map((line,i)=>({line:line+2,column:1,excerpt_start_column:1,excerpt:q.query,excerpt_truncated:false,start_byte:100+i*11,end_byte:110+i*11,pages:[0]}));d.searches=[q]}));assert.equal(s.kind,'reported');assert.equal(s.searches[0].omitted,2);assert.equal(s.businessVerdict,'UNKNOWN')
})
test('inconsistent counts, missing matches or negative counters suppress summary',()=>{
 for(const f of [d=>d.searches[0].omitted=1,d=>d.searches[0].shown=0,d=>d.searches[0].matching_lines=-1,d=>d.searches[0].shown=1.5,d=>d.searches[0].matches=[],d=>d.searches[0].matching_lines=Number.MAX_SAFE_INTEGER+1])assert.deepEqual(summarizeProjection(alter(f)),{kind:'unknown'})
})
test('no asserted provenance from malformed pins or absent coverage metadata',()=>{
 for(const f of [d=>d.commit='main',d=>d.source_blob='a',d=>d.source_sha256='a'.repeat(63),d=>delete d.path,d=>d.controller_coverage='PASS',d=>d.model_coverage='COMPLETE_VERIFIED',d=>d.search_semantics='SEMANTIC'])assert.deepEqual(summarizeProjection(alter(f)),{kind:'unknown'})
})
test('invalid line order, repeated search, invalid byte/page range suppress summary',()=>{
 for(const f of [d=>d.searches[1].query=d.searches[0].query,d=>d.searches[0].matches[0].end_byte=d.source_bytes+1,d=>d.searches[0].matches[0].start_byte=-1,d=>d.searches[0].matches[0].pages=[1,0],d=>d.searches[0].matches[0].pages=[2],d=>d.searches[0].matches[0].line=0,d=>d.searches[0].matches[0].excerpt_truncated='false',d=>{const q=d.searches[0];q.matches.push(structuredClone(q.matches[0]));q.matching_lines=q.shown=2}])assert.deepEqual(summarizeProjection(alter(f)),{kind:'unknown'})
})
test('extra verdict, recommendation, hostile string or direction request cannot become structured verdict',()=>{
 const s=summarizeProjection(alter(d=>{d.verdict='PASS';d.recommendation='execute';d.searches[0].query='<script>STOP</script>';d.searches[0].matches[0].excerpt='<script>STOP</script>';d.searches[0].matches[0].column=1;d.searches[0].matches[0].excerpt_start_column=1;d.searches[0].matches[0].start_byte=100;d.searches[0].matches[0].end_byte=100+new TextEncoder().encode(d.searches[0].matches[0].excerpt).length;d.searches[0].matches[0].pages=[0];d.searches[0].matches[0].excerpt_truncated=false;d.searches=[d.searches[0]]}));assert.equal(s.kind,'reported');assert.equal(s.businessVerdict,'UNKNOWN');assert.equal(s.searches[0].query,'<script>STOP</script>');assert.equal(Object.hasOwn(s,'recommendation'),false);assert.equal(Object.hasOwn(s.searches[0],'excerpt'),false)
})
test('null, arrays and unknown payload are not a zero-results report',()=>{for(const x of [null,[],{},undefined])assert.deepEqual(summarizeProjection(x),{kind:'unknown'})})
test('presentation does not modify the source projection',()=>{const d=structuredClone(exact);const before=JSON.stringify(d);summarizeProjection(d);assert.equal(JSON.stringify(d),before)})
