"""Opt-in DEV comparison with pinned JARVIS source files. No fetch, no model.
Only a temporary private copy of the explicitly enumerated inputs is used.
Run with python3 -I -B replay.py --source <offline tree> [--feedback ...].
"""
import argparse
import difflib
import hashlib
import inspect
import json
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from prototypes.receipt import quote_context
from tests.vectors import receipts, tiny_literals, literal_oracle

ROOT = 'deploy/hermes/upstream-reference/'
SCRIPTS = ROOT+'skills/research/grounded-citations/scripts/'
RECEIPT = 'tools/m06_l10_receipt_dev.py'
LOG = 'evidence/oracle/reuse/m02-dedicated-model-20261213/native-exclusive-arm-cold-outer.log'
NEED = ['jarvis/__init__.py','jarvis/core.py','jarvis/model.py','jarvis/memory.py',
        RECEIPT,'tools/m06_l10_native_find_dev.py','tools/m06_l10_transferred_receipt_dev.py','tools/recovered_skill_guards.py',
        ROOT+'MANIFEST.json', SCRIPTS+'sources.py', SCRIPTS+'_hermes_home.py',
        'tools/m01_mission_timing.py',LOG]
FEEDBACK_SHA = '08a5bfe48fc0b06d0ec77b83a9a12debbe299c3a9245df3f8f90edf46366c77d'

def ensure(ok, why):
    if not ok:
        raise ValueError(why)

def blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()

def verified_copy(src, destination):
    pins = json.loads((HERE/'evidence'/'github.json').read_text())
    refs = {item['path']:item for item in pins['verified_blobs'] if item['ref']==0}
    for path in NEED:
        raw = (src/path).read_bytes()
        ensure(blob(raw)==refs[path]['git_blob'] and hashlib.sha256(raw).hexdigest()==refs[path]['sha256'], 'pin '+path)
        out = destination/path
        out.parent.mkdir(exist_ok=True,parents=True)
        out.write_bytes(raw)
    return refs

def variant(before):
    a=before.index('    if text.count(quote)')
    b=before.index('    memory.assert_current(doc)',a)
    # Exact same function as in the portable prototype. Imported nowhere in main.
    after=before[:a]+'    number, context = quote_context(text, quote, Refusal)\n'+before[b:]
    pos=after.index('def inspect_receipt(')
    after=after[:pos]+inspect.getsource(quote_context)+'\n\n'+after[pos:]
    delta=''.join(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                         fromfile='a/'+RECEIPT,tofile='b/'+RECEIPT,n=2))
    return after,delta

def run(root, pins, feedback, emit):
    from jarvis.memory import DocumentGrant,document_page,pinned_document_from_bytes,document_matches
    from tools import m06_l10_transferred_receipt_dev as transfer
    from tools import recovered_skill_guards as guards
    from jarvis.core import Refusal
    from tools.m01_mission_timing import summarize
    data=(root/LOG).read_bytes()
    timing=summarize(data,expected_blob=pins[LOG]['git_blob'])
    before=(root/RECEIPT).read_text()
    after,delta=variant(before)
    if emit:
        print(delta,end='')
        return
    ensure(delta==(HERE/'patches'/'receipt.diff').read_text(),'patch drift')
    candidate={}
    exec(compile(after,'<isolated-variant>','exec'),candidate)
    from tools.m06_l10_native_find_dev import verify_find_receipt
    original=transfer.inspect_receipt
    results=[]
    def evaluate(t,q,fn,mutate=None,through_find=False,query=None):
        data=t.encode()
        path='fixture.md'
        grant=DocumentGrant('synthetic','a'*40,((path,blob(data)),))
        doc=pinned_document_from_bytes(grant,path,blob(data),data)
        pages=[document_page(doc,i) for i in range(max(1,len(doc.segments)))]
        if mutate=='drift':
            pages[0]['text']+='x'
        if mutate=='partial':
            pages.pop()
        calls=[]
        def check(g,p):  # DEV double only, no credential or policy.
            calls.append(1)
            return g==grant and p==path and not (mutate=='late_stop' and len(calls)>=4)
        transfer.inspect_receipt=fn
        try:
            if through_find:
                # Result projection assembled here from M04 itself. No registry.
                lookup=q if query is None else query
                x=dict(commit=grant.commit,path=path,source_blob=doc.blob,
                       source_sha256=doc.sha256,source_bytes=doc.size,segment_count=len(doc.segments),
                       controller_coverage="COMPLETE_VERIFIED",model_coverage="EXCERPTS_ONLY",
                       search_semantics="CASE_SENSITIVE_LITERAL_FIRST_MATCH_PER_LINE",
                       search=document_matches(doc,lookup,3))
                if mutate=='tamper': x['search']['matching_lines']+=1
                r=verify_find_receipt(grant,path,lookup,q,pages,x,check)
                ensure(r['model_coverage']=='EXCERPTS_ONLY' and r['quote_visible_in_verified_excerpt'] is True,'visibility')
            else:
                r=transfer.inspect_transferred_receipt(grant,path,q,pages,check)
        except (Refusal, guards.Refusal) as exc:
            return None,str(exc)
        finally:
            transfer.inspect_receipt=original
        ensure(r['claim_status']=='UNKNOWN' and r['authority_granted'] is False
               and r['blob']==blob(data) and r['quote']==q and r['controller_coverage']=='COMPLETE_VERIFIED','scope')
        if fn is candidate['inspect_receipt'] and len(q)<=128:
            ensure(document_matches(doc,q)['matches'][0]['line']==r['line'],'M04 vs M06')
        return (r['line'],r['context']),None
    def compact(z):
        if z is None: return None
        return {'line':z[0],'bytes':len(z[1].encode()),'context':z[1] if len(z[1])<=80 else None}
    for name,t,q in receipts():
        oracle=literal_oracle(t,q)
        o,why=evaluate(t,q,original)
        c,why2=evaluate(t,q,candidate['inspect_receipt'])
        xo,wo=evaluate(t,q,original,through_find=True)
        xc,wc=evaluate(t,q,candidate['inspect_receipt'],through_find=True)
        ensure(c==oracle and xc==oracle,'candidate mismatch '+name)
        results.append(dict(id=name,find_original=compact(xo),find_variant=compact(xc),find_original_equals_oracle=xo==oracle,find_variant_equals_oracle=xc==oracle,original=compact(o),original_refusal=why,original_equals_oracle=o==oracle,
                            candidate=compact(c),candidate_refusal=why2,candidate_equals_oracle=c==oracle))
    mismatch=[0,0]
    size=0
    for t,q in tiny_literals():
        size+=1
        gold=literal_oracle(t,q)
        for k,fn in enumerate((original,candidate['inspect_receipt'])):
            mismatch[k]+=int(evaluate(t,q,fn)[0]!=gold)
    ensure(mismatch[1]==0 and mismatch[0]>0,'overlap challenge')
    for switch in ('drift','partial','late_stop'):
        for fn in (original,candidate['inspect_receipt']):
            ensure(evaluate('z'*17000+'\ntest one two','test one two',fn,switch)[0] is None,'guard regression')
    for fn in (original,candidate['inspect_receipt']):
        for switch in ('tamper','late_stop'):
            ensure(evaluate('test one two','test one two',fn,switch,True)[0] is None,'find guard')
    from tests.transfer import projection
    examples=list(projection())
    ensure(examples==json.loads((HERE/'evidence'/'transfer-dev.json').read_text()),'DEV vector drift')
    views=[]
    for ex in examples:
        grant=DocumentGrant('synthetic','b'*40,(('dev.md',ex['blob']),))
        doc=pinned_document_from_bytes(grant,'dev.md',ex['blob'],ex['document'].encode())
        ret=document_matches(doc,ex['literal'])
        ensure(ret['omitted']==0 and (any(m['excerpt_truncated'] for m in ret['matches'])==(ex['family']=='preuve_incomplète')),'truncation')
        views.append(ret)
    ensure(views[-1]==views[-2] and examples[-1]['size']==examples[-2]['size']
        and examples[-1]['blob']!=examples[-2]['blob'],'sibling visibility')
    # One search in each arm, differing only in a literal present in the question.
    # DEV labels are used by the evaluator to check both the right and wrong quote.
    contrast=[]
    anchor='décision définitive'
    for ex,truth,other in ((examples[-2],'validée','rejetée'),(examples[-1],'rejetée','validée')):
        raw=ex['document'].encode()
        grant=DocumentGrant('synthetic','b'*40,(('dev.md',ex['blob']),))
        doc=pinned_document_from_bytes(grant,'dev.md',ex['blob'],raw)
        ensure(anchor in ex['question'],'anchor must not require the answer')
        target=anchor+' '+truth
        negative=anchor+' '+other
        targeted=document_matches(doc,anchor,3)
        ensure(len(targeted['matches'])==1 and target in targeted['matches'][0]['excerpt'],'target visibility')
        for fn in (original,candidate['inspect_receipt']):
            def at(query,quote):
                return evaluate(ex['document'],quote,fn,through_find=True,query=query)
            wrong='QUOTE_NOT_IN_RETURNED_EXCERPTS'
            ensure(at(ex['literal'],target)==(None,wrong),'hidden answer')
            ensure(at(anchor,negative)==(None,wrong),'opposite answer')
            hits,err=at(anchor,target)
            ensure(err is None and hits==literal_oracle(ex['document'],target),'targeted quote')
            ensure(at('A-9 | '+anchor,target)==(hits,None),'formatted quote')
            broader,err=at(ex['literal'],'avis provisoire favorable')
            ensure(err is None and target in broader[1],'controller context is not model view')
        contrast.append(dict(case=ex['id'],same_query_count=1,initial=ex['literal'],
                    alternative=anchor,initial_visible_verdict=False,alternative_visible_verdict=True,
                    visible_by_exact_format=True,
                    initial_expected_quote_rejected=True,opposite_quote_rejected=True,
                    targeted_quote=target,targeted_search=targeted,
                    controller_context_for_provisional_quote_contains_verdict=True,
                    verified_both_functions=True,model_choice_observed=False,claim_status='UNKNOWN'))
    # Additional DEV stress tests. Only the location of two uninformative mentions
    # varies. Counts are literal accessibility, not answers selected by a model.
    stress=[]
    for kind,prefix in [('label_first','Légende | décision définitive sans valeur'),
                        ('both_first','A-9 | légende de la colonne décision définitive'),
                        ('alternate_layout','Légende | décision définitive sans valeur')]:
        for truth in ('validée','rejetée'):
            literal='A-9'
            sep=' : ' if kind=='alternate_layout' else ' | '
            text=prefix+' '+'x'*258+' '+literal+sep+anchor+' '+truth+'\n'
            raw=text.encode()
            grant=DocumentGrant('synthetic','b'*40,(('dev.md',blob(raw)),))
            doc=pinned_document_from_bytes(grant,'dev.md',blob(raw),raw)
            flags=[]
            for query in (literal,anchor,literal+' | '+anchor):
                search=document_matches(doc,query,3)
                quote=anchor+' '+truth
                visible=any(quote in hit['excerpt'] for hit in search['matches'])
                for fn in (original,candidate['inspect_receipt']):
                    active,err=evaluate(text,quote,fn,through_find=True,query=query)
                    ensure((active==literal_oracle(text,quote) and err is None) if visible
                           else (active is None and err=='QUOTE_NOT_IN_RETURNED_EXCERPTS'),
                           'stress visibility and controller')
                flags.append(visible)
            expected={'label_first':[True,False,True],'both_first':[False,False,True],
                      'alternate_layout':[True,False,False]}
            ensure(flags==expected[kind],'stress projection')
            stress.append(dict(kind=kind,blob=blob(raw),expected_quote=anchor+' '+truth,
                               visible_by_id=flags[0],visible_by_label=flags[1],
                               visible_by_exact_format=flags[2],both_controllers_checked=True))
    report={'search_stress':stress,'single_lookup_contrast':contrast,'transfer_dev_search_only':views,'find_guard_refusals_per_arm' :2,'find_projection':'M04 function, assembled metadata, no registry',
            'find_mismatches':[sum(not x[k+'_equals_oracle'] for x in results) for k in ('find_original','find_variant')],
            'scope' :'synthetic_DEV_full_modules_unchanged_transfer_and_simulated_guard',
            'pinned_inputs':len(NEED),'original_blob':blob(before.encode()),'variant_blob':blob(after.encode()),
            'candidate_sha256':hashlib.sha256(after.encode()).hexdigest(),
            'python':sys.version.split()[0],'archive_only':timing,'cases':results,
            'mismatches_curated':[sum(not x[k+'_equals_oracle'] for x in results) for k in ('original','candidate')],
            'tiny_grid':{'n':size,'mismatches_original_variant':mismatch},
            'guard_refusals_per_arm':3,'inference':False,'activation':False}
    if feedback:
        raw=feedback.read_bytes()
        ensure(hashlib.sha256(raw).hexdigest()==FEEDBACK_SHA,'feedback pin')
        ns={}
        exec(compile(raw,'<pinned-feedback>','exec'),ns)
        from tests.feedback import exercise
        report['M02_diagnostics_only']=exercise(ns['project_feedback'])
    print(json.dumps(report,indent=2,sort_keys=True,allow_nan=False))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source',type=Path,required=True)
    parser.add_argument('--feedback',type=Path)
    parser.add_argument('--show-diff',action='store_true')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as d:
        root=Path(d)
        pins=verified_copy(args.source,root)
        sys.path.insert(0,str(root))
        run(root,pins,args.feedback,args.show_diff)

if __name__=='__main__':
    main()
