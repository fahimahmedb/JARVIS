import builtins, contextvars, hashlib, json, os, sys, types
from typing import Any, Optional
from unittest.mock import patch

EXCERPT = '''def _gate_or_stage(store: MemoryStore, summary: str, detail: str, payload: dict[str, Any]) -> Optional[str]:
    """JSON tool-result string when the write must NOT proceed (blocked or staged
    for approval), None to proceed. Fails open if the gate module can't load."""
    try:
        from approval import write_approval as wa
    except Exception:
        return None
    decision = wa.evaluate_gate(wa.MEMORY, inline_summary=summary, inline_detail=detail)
    if decision.allow:
        return None
    if decision.blocked:
        FAILURE_CLASS.set("gate_refused")
        return tool_error(decision.message, success=False)
    if (unmatched := _pin_matched_entries(store, payload)) is not None:
        return unmatched
    FAILURE_CLASS.set("staged")
    record = wa.stage_write(wa.MEMORY, payload, summary=f"{summary}: {detail[:120]}", origin=wa.current_origin())
    return json.dumps({"success": True, "staged": True, "pending_id": record["id"], "message": decision.message},
                      ensure_ascii=False)
'''
b = EXCERPT.encode()
blob = hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
assert blob == 'f3784a4d76d1e51f0afdd0f4e8d6f130db9819fc'
print(f'python={sys.version.split()[0]} pid={os.getpid()} excerpt_blob={blob} bytes={len(b)}')
FAILURE_CLASS = contextvars.ContextVar('failure', default='none')
class MemoryStore: pass
calls=[]
def tool_error(message, success): return json.dumps({'success':success,'error':message})
def _pin_matched_entries(store,payload): return None
exec(compile(EXCERPT,'<native excerpt>','exec'),globals())
wa=types.SimpleNamespace(MEMORY='memory',current_origin=lambda:'fixture',stage_write=lambda *a,**k: calls.append('stage') or {'id':'fixture'})
original_import=builtins.__import__
def probe(mode):
    calls.clear()
    def importer(name,*a,**k):
        if name=='approval':
            if mode=='missing': raise ModuleNotFoundError('fixture missing approval')
            if mode=='broken': raise RuntimeError('fixture import failure')
            return types.SimpleNamespace(write_approval=wa)
        return original_import(name,*a,**k)
    def evaluate(*a,**k):
        calls.append('evaluate')
        return types.SimpleNamespace(allow=mode=='allow',blocked=mode=='deny',message='fixture decision')
    wa.evaluate_gate=evaluate
    with patch('builtins.__import__',side_effect=importer):
        result=_gate_or_stage(MemoryStore(),'fixture','synthetic',{'action':'add','content':'fixture'})
    return result,list(calls)
for mode in ('missing','broken','allow','deny','stage'):
    result,c=probe(mode)
    if mode in ('missing','broken'): assert result is None and c==[]
    elif mode=='allow': assert result is None and c==['evaluate']
    elif mode=='deny': assert json.loads(result)['success'] is False and c==['evaluate']
    else: assert json.loads(result)['staged'] is True and c==['evaluate','stage']
    print(f'{mode}: result={result!r} calls={c} PASS_OBSERVATION')
print('PASS_SCOPE_F16_GATE_EXCERPT_5_OF_5; no native store writes; no runtime admission')
