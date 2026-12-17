'use strict';

function verifyHistorical(log) {
  function need(v, name) { if (!v) throw Error('EVIDENCE_MISMATCH_' + name); }
  const lines = log.trimEnd().split('\n');
  const records = [];
  function one(prefix) {
    const indices = lines.map((s, i) => s.startsWith(prefix) ? i : -1).filter(i => i >= 0);
    need(indices.length === 1, 'COUNT_' + prefix.trim());
    return {i:indices[0], text:lines[indices[0]]};
  }
  function json(text,name) {
    try { return JSON.parse(text); } catch { throw Error('EVIDENCE_MISMATCH_JSON_' + name); }
  }
  function pair(prefix, rx) {
    const all = lines.flatMap((s, i) => s.startsWith(prefix) ? [{i, match:rx.exec(s)}] : []);
    need(all.length === 2 && all.every(({match},i)=>match?.[1]===String(i+1)), 'PAIR_' + prefix);
    return all;
  }
  function pass(cond, text) { need(cond,text); records.push(text); }
  const req = pair('DEV_WIRE_REQUEST', /^DEV_WIRE_REQUEST ([12]) messages (\d+) bytes (\d+)$/);
  const responses = pair('DEV_WIRE_RESPONSE', /^DEV_WIRE_RESPONSE ([12]) (\d+) ([0-9.]+) (\{.*\})$/);
  const rendered = pair('DIAG_RENDERED native-', /^DIAG_RENDERED native-([12]) tokens (\d+) sha256 ([a-f0-9]{64}) .*$/);
  const shape = lines.filter(x=>x.startsWith('DEV_WIRE_SHAPE ')).map(x=>json(x.slice('DEV_WIRE_SHAPE '.length),'shape'));
  const [http1,http2] = responses.map(({match})=>json(match[4],'wire'));
  const [j1,j2] = [http1,http2].map(x=>{need(x.choices?.length===1,'CHOICES');return x.choices[0]});
  const fixture = one('DEV_FIXTURE_SHA256 ').text.split(' ')[1];
  need(/^[a-f0-9]{64}$/.test(fixture),'FIXTURE_FORMAT');
  const handler=one('DEV_NATIVE_HANDLER '), callback=one('DEV_NATIVE_CALLBACK '), final=one('DEV_NATIVE_RESULT ');
  const verdict=json(final.text.slice('DEV_NATIVE_RESULT '.length),'result');
  const marker=one('PASS_DEV_HERMES_QWEN_NATIVE_TOOL_LOOP_ONLY');
  const hermesExit=one('DEV_HERMES_PROCESS_EXIT '), modelExit=one('OWN_MODEL_PROCESS_EXIT ');
  const unitExit=one('TRANSIENT_SYSTEMD_RUN_EXIT '), routeExit=one('M02_MODEL_ROUTE_EXIT ');
  const cleanup=one('PASS_OWN_TRANSIENT_CLEANUP');
  const call=j1.message?.tool_calls?.[0];
  const body=x=>json(x.slice(x.lastIndexOf(' {')+1),'receipt');
  pass(responses.every(x=>x.match[2]==='200') && req.map(x=>x.match[2]).join(',')==='2,4'
    && req.every((x,i)=>x.i<responses[i].i),'two_ordered_actual_http_success_records');
  pass(req[0].i<responses[0].i&&responses[0].i<handler.i&&handler.i<callback.i
    &&callback.i<rendered[1].i&&rendered[1].i<req[1].i&&responses[1].i<final.i&&final.i<marker.i,
    'observed_callback_between_exact_requests');
  pass(shape.length===2 && shape.every(p=>p.model===http1.model && p.stream===false
    && p.tool_names?.length===1 && p.tool_names[0]===call?.function?.name)
    && http1.model===http2.model && http1.id!==http2.id && http1.system_fingerprint===http2.system_fingerprint
    && Number.isSafeInteger(http1.created) && Number.isSafeInteger(http2.created) && http1.created<http2.created,
    'same_model_fingerprint_distinct_responses');
  pass(j1.finish_reason==='tool_calls'&&j1.message.tool_calls?.length===1
    && call.type==='function'&& typeof call.id==='string' && call.id.length>0
    && json(call.function.arguments,'call').lot==='LOT-A'
    && callback.text.split(' ')[1]===call.id
    && callback.text.split(' ')[2]===call.function.name
    && handler.text.includes("{'lot': 'LOT-A'}") && callback.text.includes("{'lot': 'LOT-A'}"),
    'tool_call_identity_matches_callback');
  pass([handler,callback].every(x=>body(x.text).status==='TESTS_PASS'&&body(x.text).sha===fixture)
    && rendered[1].match[0].includes('ESTS_PASS') && rendered[1].match[0].includes('</tool_response>'),
    'handler_receipt_and_second_render');
  pass(j2.finish_reason==='stop'&&!j2.message.tool_calls?.length
    && j2.message.content==='PASS:'+fixture && verdict.completed===true&&verdict.api_calls===2
    &&verdict.final_response===j2.message.content,'response_binds_same_fixture_result');
  pass([http1,http2].every((r,i)=>{
    const u=r.usage;
    return u.prompt_tokens===Number(rendered[i].match[2]) && u.total_tokens===u.prompt_tokens+u.completion_tokens
      && r.timings.prompt_n+r.timings.cache_n===u.prompt_tokens && r.timings.predicted_n===u.completion_tokens;
  }), 'render_usage_and_server_counters_cohere');
  pass([hermesExit,modelExit,unitExit,routeExit].every(q=>q.text.endsWith(' 0'))
    && marker.i<hermesExit.i && hermesExit.i<modelExit.i && modelExit.i<unitExit.i
    && unitExit.i<cleanup.i&&cleanup.i<routeExit.i,'terminal_exit_and_recorded_cleanup');
  return {
    result:'PASS_HISTORICAL_NATIVE_LOOP_ONLY',
    date_utc:new Date(http1.created*1000).toISOString(),
    response_times_sec:responses.map(x=>Number(x.match[3])),
    counted_messages:req.map(x=>Number(x.match[2])),
    counted_assistant_tool_calls:j1.message.tool_calls.length,
    recorded_cleanup:true,
    checks:records,
    current_qualification:'NOT_ESTABLISHED',
    complete_second_request_body:'NOT_ARCHIVED_IN_LOG'
  };
}

function challenge(source, parser) {
 const controls=[
  ['other_callback_id',s=>s.replace(/(DEV_NATIVE_CALLBACK )\S+/, '$1altered')],
  ['different_runtime',s=>s.replace(/^(DEV_WIRE_RESPONSE 2 .*?"system_fingerprint": )"[^"]+"/m,'$1"other-runtime"')],
  ['wrong_receipt',s=>s.replace(/^(DEV_NATIVE_HANDLER .*?"sha":")[a-f0-9]{64}/m,'$1'+'0'.repeat(64))],
  ['missing_model_reply',s=>s.replace(/^DEV_WIRE_RESPONSE 2 .*?\n/m,'')],
  ['nonterminal_app',s=>s.replace('DEV_HERMES_PROCESS_EXIT 0','DEV_HERMES_PROCESS_EXIT 2')],
  ['no_cleanup',s=>s.replace('PASS_OWN_TRANSIENT_CLEANUP','UNKNOWN_CLEANUP')],
  ['same_message_count',s=>s.replace('DEV_WIRE_REQUEST 2 messages 4','DEV_WIRE_REQUEST 2 messages 2')],
  ['synthetic_result_not_equal',s=>s.replace(/^(DEV_WIRE_RESPONSE 2 .*?"content": "PASS:)[a-f0-9]{64}/m,'$1'+'0'.repeat(64))],
  ['render_conflict',s=>s.replace('DIAG_RENDERED native-2 tokens 954','DIAG_RENDERED native-2 tokens 953')]
 ];
 return controls.map(([name,mutate])=>{
   const modified=mutate(source);
   if(modified===source)throw Error('UNEXERCISED_CHALLENGE_'+name);
   let rejected=null;
   try{parser(modified)}catch(err){rejected=err.message}
   if(!rejected?.startsWith('EVIDENCE_MISMATCH_'))throw Error('NOT_REJECTED_'+name);
   return {name,rejected:true};
 });
}

const {readFileSync,statSync}=require('node:fs');
const {createHash}=require('node:crypto');
const path=process.argv[2];
if (!path || process.argv.length!==3) throw Error('usage: node verify-historical.cjs NATIVE_ARCHIVED_LOG');
if(statSync(path).size>65536)throw Error('UNEXPECTED_INPUT_SIZE');
const bytes=readFileSync(path);
const gitBlob=createHash('sha1').update('blob '+bytes.length+'\0').update(bytes).digest('hex');
if(gitBlob!=='876704a4fc8f733312dc3bd224f52d2f6146b3d4')throw Error('ARCHIVE_BLOB_MISMATCH');
const text=bytes.toString('utf8');
console.log(JSON.stringify({commit:'d00c6e9b414171df5ad04dff1cd30f4418b2e358',path:'evidence/oracle/reuse/m02-dedicated-model-20261213/native-exclusive-arm-cold-outer.log',blob:gitBlob,...verifyHistorical(text),challenges:challenge(text,verifyHistorical)},null,2));
