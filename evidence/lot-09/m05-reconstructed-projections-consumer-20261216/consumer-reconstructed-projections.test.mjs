import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { summarizeProjection, canDiscloseProjection } from './m05-consultation-summary.ts';
const read = f => readFileSync(new URL(f, import.meta.url));
const sha = (algorithm, bytes) => createHash(algorithm).update(bytes).digest('hex');
const blob = bytes => sha('sha1', Buffer.concat([Buffer.from(`blob ${bytes.length}\0`), bytes]));
const pinned = (name, expected) => {const bytes=read(name); assert.equal(blob(bytes),expected); return bytes;};
pinned('./m05-consultation-summary.ts','3731b4306767f8c4592f65c8c0a6f54d77aedb56');
const u=JSON.parse(pinned('./producer-unicode.log','789910ad8a44fd0980ae56eec90bce2d001ba92d'));
const a=JSON.parse(pinned('./producer-ascii.log','dde1bcae4b5abaf7a5ec9200c16aa15f1ddadc36'));
const make=(log,count,queries)=>({commit:'a'.repeat(40),path:'fixture.md',source_blob:log.source_blob,
  source_sha256:log.source_sha256,source_bytes:log.source_bytes,segment_count:count,
  controller_coverage:'COMPLETE_VERIFIED',model_coverage:'EXCERPTS_ONLY',
  search_semantics:'CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE',searches:queries.map(q=>({query:q.query,
  matching_lines:q.matching_lines,shown:q.shown,omitted:q.omitted,selection:'LAST_MATCHING_LINES_IN_FILE_ORDER',matches:q.first_hit?[q.first_hit]:[]}))});
const unicode=make(u,u.segment_lengths.length,[{query:'éQUERY',matching_lines:1,shown:1,omitted:0,first_hit:u.hit}]);
const ascii=make(a,a.segment_count,a.queries);
const unicodeSource=Buffer.from('0123456789\n'+'a'.repeat(16372)+'éQUERY\n');
const asciiSource=Buffer.from('0123456789\n'+'x'.repeat(16341)+'z'.repeat(59)+' BLOCK_LATE\nFINAL PASS_FIXTURE\n');
function corroborate(p,source){
  assert.equal(source.length,p.source_bytes); assert.equal(blob(source),p.source_blob);
  assert.equal(sha('sha256',source),p.source_sha256);
  for(const q of p.searches){
    const lines=source.toString('utf8').split('\n');
    assert.equal(lines.filter(l=>l.includes(q.query)).length,q.matching_lines);
    for(const m of q.matches){
      assert.equal(source.subarray(m.start_byte,m.end_byte).toString('utf8'),m.excerpt);
      assert.equal(Array.from(lines[m.line-1]).slice(0,m.column-1).join('').length, m.column-1);
      assert.equal(lines[m.line-1].indexOf(q.query)+1,m.column);
    }
  }
}
function accept(p){const s=summarizeProjection(p);assert.equal(s.kind,'reported');assert.equal(canDiscloseProjection(p),true);assert.equal(s.businessVerdict,'UNKNOWN');assert.equal(s.modelReceipt,'UNKNOWN');assert.equal(s.ownerReading,'UNKNOWN');}
function reject(p){assert.equal(summarizeProjection(p).kind,'unknown');assert.equal(canDiscloseProjection(p),false);}
test('UTF-8 producer log: corroborated source identity, shifted cut, consumer accepts',()=>{
  corroborate(unicode,unicodeSource); assert.deepEqual(u.segment_lengths,[16383,8]);
  assert.equal(unicodeSource[16383],0xc3);assert.equal(unicodeSource[16384],0xa9);
  assert.equal(unicodeSource.subarray(16383,16385).toString('utf8'),'é');accept(unicode);
});
test('ASCII producer log: corroborated source identity and all three queries',()=>{corroborate(ascii,asciiSource);accept(ascii);});
test('UTF-8 excerpt with byte count confused with codepoint count is rejected',()=>{const p=structuredClone(unicode);p.searches[0].matches[0].end_byte--;reject(p);});
test('UTF-8 excerpt incorrectly attributed to a single page is rejected',()=>{const p=structuredClone(unicode);p.searches[0].matches[0].pages=[1];reject(p);});
test('legacy single-find shape is rejected, not promoted to a multi-query result',()=>{const p=structuredClone(ascii);p.search=p.searches[0];delete p.searches;reject(p);});
