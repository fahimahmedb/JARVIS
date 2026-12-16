import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts'
const base = JSON.parse(readFileSync(new URL('./fixture.json', import.meta.url), 'utf8'))
const clone = value => structuredClone(value)
const status = value => ({summary:summarizeProjection(value).kind,raw:canDiscloseProjection(value)})
test('positive control: exact M04 fixture remains reportable and detail-disclosable', () => {
  assert.deepEqual(status(base), {summary:'reported',raw:true})
})
test('rejects excerpt window shorter than the producer 60-character prefix', () => {
  const d=clone(base), m=d.searches[0].matches[0]
  m.excerpt=m.excerpt.slice(1); m.excerpt_start_column+=1; m.end_byte-=1
  assert.deepEqual(status(d), {summary:'unknown',raw:false})
})
test('rejects truncated=false when excerpt starts after column 1', () => {
  const d=clone(base); d.searches[0].matches[0].excerpt_truncated=false
  assert.deepEqual(status(d), {summary:'unknown',raw:false})
})
test('rejects truncated=true on a short excerpt beginning at column 1', () => {
  const d=clone(base); d.searches[1].matches[0].excerpt_truncated=true
  assert.deepEqual(status(d), {summary:'unknown',raw:false})
})
test('rejects matching line count that is impossible in UTF-8 source bytes', () => {
  const d=clone(base)
  const matches=[0,1,2].map(i=>({line:5480+i,column:1,excerpt_start_column:1,excerpt:'é',excerpt_truncated:false,start_byte:6000+3*i,end_byte:6002+3*i,pages:[0]}))
  d.searches=[{query:'é',matching_lines:5482,shown:3,omitted:5479,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches}]
  assert.deepEqual(status(d), {summary:'unknown',raw:false})
})
test('accepts exact UTF-8 line-count feasibility boundary', () => {
  const d=clone(base)
  const matches=[0,1,2].map(i=>({line:5479+i,column:1,excerpt_start_column:1,excerpt:'é',excerpt_truncated:false,start_byte:5478+3*i,end_byte:5480+3*i,pages:[0]}))
  d.searches=[{query:'é',matching_lines:5481,shown:3,omitted:5478,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches}]
  assert.deepEqual(status(d), {summary:'reported',raw:true})
})
test('rejects two-line gap with insufficient intervening bytes', () => {
  const d=clone(base), match=(line,start)=>({line,column:1,excerpt_start_column:1,excerpt:'X',excerpt_truncated:false,start_byte:start,end_byte:start+1,pages:[0]})
  d.searches=[{query:'X',matching_lines:2,shown:2,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[match(2,100),match(4,101)]}]
  assert.deepEqual(status(d), {summary:'unknown',raw:false})
})
test('rejects impossible first-line byte offset for a column-1 excerpt', () => {
  const d=clone(base), m=d.searches[0].matches[0]; d.searches[0].query='X'
  m.line=1; m.column=1; m.excerpt_start_column=1; m.excerpt='X'; m.excerpt_truncated=false
  m.start_byte=1; m.end_byte=2; m.pages=[0]; d.searches[0].matching_lines=1; d.searches[0].shown=1; d.searches[0].omitted=0
  assert.deepEqual(status(d), {summary:'unknown',raw:false})
})
test('rejects next line too far after a complete previous line', () => {
  const d=clone(base), match=(line,start)=>({line,column:1,excerpt_start_column:1,excerpt:'X',excerpt_truncated:false,start_byte:start,end_byte:start+1,pages:[0]})
  d.searches=[{query:'X',matching_lines:2,shown:2,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[match(1,0),match(2,200)]}]
  assert.deepEqual(status(d), {summary:'unknown',raw:false})
})
test('accepts exact byte boundary between consecutive complete lines', () => {
  const d=clone(base), match=(line,start)=>({line,column:1,excerpt_start_column:1,excerpt:'X',excerpt_truncated:false,start_byte:start,end_byte:start+1,pages:[0]})
  d.searches=[{query:'X',matching_lines:2,shown:2,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[match(1,0),match(2,2)]}]
  assert.deepEqual(status(d), {summary:'reported',raw:true})
})
function sameLineProjection(textA,textB=textA) {
  const make=(column,excerpt)=>({line:1,column,excerpt_start_column:1,excerpt,excerpt_truncated:false,start_byte:0,end_byte:100,pages:[0]})
  return {...base,source_bytes:100,segment_count:1,searches:[
    {query:'AAA',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(30,textA)]},
    {query:'BBB',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(40,textB)]}
  ]}
}
test('positive control: overlapping same-line queries agree on complete excerpt bytes', () => {
  const line='x'.repeat(29)+'AAA'+'y'.repeat(7)+'BBB'+'z'.repeat(58)
  assert.deepEqual(status(sameLineProjection(line)), {summary:'reported',raw:true})
})
test('rejects contradictory complete excerpts for two queries on the same line', () => {
  const a='x'.repeat(29)+'AAA'+'y'.repeat(68), b='z'.repeat(39)+'BBB'+'w'.repeat(58)
  assert.equal(a.length,100); assert.equal(b.length,100)
  assert.deepEqual(status(sameLineProjection(a,b)), {summary:'unknown',raw:false})
})

function disjointProjection(secondStart) {
  const make=(column,first,excerpt,start)=>({line:1,column,excerpt_start_column:first,excerpt,excerpt_truncated:true,start_byte:start,end_byte:start+240,pages:[0]})
  const firstText='a'.repeat(60)+'AAA'+'b'.repeat(177), secondText='c'.repeat(60)+'BBB'+'d'.repeat(177)
  return {...base,source_bytes:900,segment_count:1,searches:[
    {query:'AAA',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(100,40,firstText,100)]},
    {query:'BBB',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(400,340,secondText,secondStart)]}
  ]}
}
test('rejects disjoint same-line excerpts whose byte gap is shorter than the column gap',()=>assert.deepEqual(status(disjointProjection(339)),{summary:'unknown',raw:false}))
test('rejects disjoint same-line excerpts whose byte gap exceeds four bytes per hidden column',()=>assert.deepEqual(status(disjointProjection(600)),{summary:'unknown',raw:false}))
test('accepts disjoint same-line excerpts at an exact byte-gap boundary',()=>assert.deepEqual(status(disjointProjection(400)),{summary:'reported',raw:true}))
function crossLineProjection(secondLine,secondStart) {
  const make=(line,query,start)=>({line,column:1,excerpt_start_column:1,excerpt:query,excerpt_truncated:false,start_byte:start,end_byte:start+1,pages:[0]})
  return {...base,searches:[
    {query:'X',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(2,'X',100)]},
    {query:'Y',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(secondLine,'Y',secondStart)]}
  ]}
}
test('rejects cross-query line gap with insufficient intervening bytes',()=>assert.deepEqual(status(crossLineProjection(4,101)),{summary:'unknown',raw:false}))
test('accepts cross-query line gap at the minimum byte boundary',()=>assert.deepEqual(status(crossLineProjection(4,103)),{summary:'reported',raw:true}))
function crossAdjacentProjection(secondStart) {
  const make=(line,query,start)=>({line,column:1,excerpt_start_column:1,excerpt:query,excerpt_truncated:false,start_byte:start,end_byte:start+1,pages:[0]})
  return {...base,searches:[
    {query:'X',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(1,'X',0)]},
    {query:'Y',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(2,'Y',secondStart)]}
  ]}
}
test('rejects cross-query adjacent complete line beyond the producer upper byte bound',()=>assert.deepEqual(status(crossAdjacentProjection(200)),{summary:'unknown',raw:false}))
test('accepts cross-query adjacent complete line at the exact upper byte bound',()=>assert.deepEqual(status(crossAdjacentProjection(2)),{summary:'reported',raw:true}))
const r07 = JSON.parse(readFileSync(new URL('./r07-projection.json', import.meta.url), 'utf8'))
test('positive control: exact R07 M04-to-M05 projection remains reportable',()=>assert.deepEqual(status(r07),{summary:'reported',raw:true}))

function mismatchedCompleteProjection() {
  const first='x'.repeat(29)+'AAA'+'y'.repeat(68)
  const second=first+'z'.repeat(20)
  const make=(column,excerpt)=>({line:1,column,excerpt_start_column:1,excerpt,excerpt_truncated:false,start_byte:0,end_byte:excerpt.length,pages:[0]})
  return {...base,source_bytes:200,segment_count:1,searches:[
    {query:'AAA',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(30,first)]},
    {query:'y',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[make(33,second)]}
  ]}
}
test('rejects two supposedly complete excerpts of different lengths for the same line',()=>{
  assert.deepEqual(status(mismatchedCompleteProjection()),{summary:'unknown',raw:false})
})

function shortTruncatedProjection(contained) {
  const first=contained?'x'.repeat(60)+'AAA'+'y'.repeat(17)+'BBB'+'z'.repeat(17):'x'.repeat(60)+'AAA'+'y'.repeat(37)
  const second=contained?first.slice(20):'y'.repeat(20)+'x'.repeat(40)+'BBB'+'z'.repeat(17)
  const firstMatch={line:1,column:100,excerpt_start_column:40,excerpt:first,excerpt_truncated:true,start_byte:39,end_byte:39+first.length,pages:[0]}
  const secondMatch=contained
    ? {line:1,column:120,excerpt_start_column:60,excerpt:second,excerpt_truncated:true,start_byte:59,end_byte:59+second.length,pages:[0]}
    : {line:1,column:180,excerpt_start_column:120,excerpt:second,excerpt_truncated:true,start_byte:119,end_byte:119+second.length,pages:[0]}
  return {...base,source_bytes:200,segment_count:1,searches:[
    {query:'AAA',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[firstMatch]},
    {query:'BBB',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[secondMatch]}
  ]}
}
test('rejects short truncated excerpt whose known line end excludes another excerpt',()=>{
  assert.deepEqual(status(shortTruncatedProjection(false)),{summary:'unknown',raw:false})
})
test('accepts contained short truncated excerpts with a common known line end',()=>{
  assert.deepEqual(status(shortTruncatedProjection(true)),{summary:'reported',raw:true})
})

function omittedSubstringProjection(shortCount) {
  const matches=[0,1,2].map(i=>({line:2+i,column:1,excerpt_start_column:1,excerpt:'ABC',excerpt_truncated:false,start_byte:2+4*i,end_byte:5+4*i,pages:[0]}))
  return {...base,source_bytes:200,segment_count:1,searches:[
    {query:'A',matching_lines:shortCount,shown:3,omitted:shortCount-3,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches},
    {query:'ABC',matching_lines:4,shown:3,omitted:1,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:structuredClone(matches)}
  ]}
}
test('rejects substring query with fewer matching lines than its longer literal',()=>{
  const d=clone(base)
  d.searches=[
    {query:'A',matching_lines:0,shown:0,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[]},
    {query:'ABC',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[{line:2,column:1,excerpt_start_column:1,excerpt:'ABC',excerpt_truncated:false,start_byte:2,end_byte:5,pages:[0]}]}
  ]
  assert.deepEqual(status(d),{summary:'unknown',raw:false})
})
test('rejects substring query whose visible long-literal line is omitted from its result',()=>{
  const d=clone(base)
  d.searches=[
    {query:'A',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[{line:1,column:1,excerpt_start_column:1,excerpt:'A',excerpt_truncated:false,start_byte:0,end_byte:1,pages:[0]}]},
    {query:'ABC',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[{line:2,column:1,excerpt_start_column:1,excerpt:'ABC',excerpt_truncated:false,start_byte:2,end_byte:5,pages:[0]}]}
  ]
  assert.deepEqual(status(d),{summary:'unknown',raw:false})
})
test('accepts substring query when its extra visible line is counted',()=>{
  const matches=[
    {line:1,column:1,excerpt_start_column:1,excerpt:'A',excerpt_truncated:false,start_byte:0,end_byte:1,pages:[0]},
    {line:2,column:1,excerpt_start_column:1,excerpt:'ABC',excerpt_truncated:false,start_byte:2,end_byte:5,pages:[0]}
  ]
  const d=clone(base)
  d.searches=[
    {query:'A',matching_lines:2,shown:2,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches},
    {query:'ABC',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[structuredClone(matches[1])]}
  ]
  assert.deepEqual(status(d),{summary:'reported',raw:true})
})
function visibleRunProjection(shortCount,shortMatches) {
  const longMatch={line:2,column:5,excerpt_start_column:1,excerpt:'XYZ ABC',excerpt_truncated:false,start_byte:1,end_byte:8,pages:[0]}
  return {...base,source_bytes:200,segment_count:1,searches:[
    {query:'ABC',matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[longMatch]},
    {query:'XYZ',matching_lines:shortCount,shown:shortMatches.length,omitted:shortCount-shortMatches.length,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:shortMatches}
  ]}
}
test('rejects visible unrelated query on a line omitted from that query result',()=>{
  assert.deepEqual(status(visibleRunProjection(0,[])),{summary:'unknown',raw:false})
})
test('accepts visible unrelated query when its line is within the omitted prefix',()=>{
  const matches=[2,3,4].map((line,i)=>({line,column:1,excerpt_start_column:1,excerpt:'XYZ',excerpt_truncated:false,start_byte:8+4*i,end_byte:11+4*i,pages:[0]}))
  const d=visibleRunProjection(4,matches)
  d.searches[0].matches[0].line=1; d.searches[0].matches[0].column=5; d.searches[0].matches[0].start_byte=0; d.searches[0].matches[0].end_byte=7
  assert.deepEqual(status(d),{summary:'reported',raw:true})
})
test('rejects substring query count that omits an unseen long-query line',()=>{
  assert.deepEqual(status(omittedSubstringProjection(3)),{summary:'unknown',raw:false})
})
test('accepts substring query count at the omitted-line lower bound',()=>{
  assert.deepEqual(status(omittedSubstringProjection(4)),{summary:'reported',raw:true})
})

function pageCutProjection({sourceBytes=32768,segmentCount=2,start,end,text,pages}) {
  const query=text.startsWith('aa')?'aa':text.startsWith('abcd')?'abcd':'ABC'
  return {...base,source_bytes:sourceBytes,segment_count:segmentCount,searches:[
    {query,matching_lines:1,shown:1,omitted:0,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:[{line:2,column:1,excerpt_start_column:1,excerpt:text,excerpt_truncated:false,start_byte:start,end_byte:end,pages}]}
  ]}
}
test('rejects page-1 hit before the only feasible segment cut',()=>{
  assert.deepEqual(status(pageCutProjection({start:16381,end:16384,text:'ABC',pages:[1]})),{summary:'unknown',raw:false})
})
test('accepts page-1 hit exactly at the only feasible segment cut',()=>{
  assert.deepEqual(status(pageCutProjection({start:16384,end:16387,text:'ABC',pages:[1]})),{summary:'reported',raw:true})
})
test('rejects cross-page excerpt with no UTF-8 character boundary at the required cut',()=>{
  assert.deepEqual(status(pageCutProjection({start:16380,end:16389,text:'aa😀bbb',pages:[0,1]})),{summary:'unknown',raw:false})
})
test('accepts cross-page excerpt with a UTF-8 boundary at the required cut',()=>{
  assert.deepEqual(status(pageCutProjection({start:16380,end:16391,text:'abcd😀efg',pages:[0,1]})),{summary:'reported',raw:true})
})
