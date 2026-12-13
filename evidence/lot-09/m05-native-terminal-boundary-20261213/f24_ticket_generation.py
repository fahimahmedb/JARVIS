import hashlib, importlib.util, json, os, subprocess, sys
from pathlib import Path
PIN='e7b1098c7308d431aa03309c071700dcdd9cd3b2'

def load(path):
    raw=Path(path).read_bytes()
    assert hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()==PIN
    spec=importlib.util.spec_from_file_location('fixture_ws_tickets',path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    return mod

def refused(mod, fn, value):
    try: fn(value)
    except mod.TicketInvalid: return True
    return False

mod=load(sys.argv[1])
if len(sys.argv)>2:
    old=json.load(sys.stdin)
    assert refused(mod,mod.consume_ticket,old['ticket'])
    assert refused(mod,mod.consume_internal_credential,old['internal'])
    new_internal=mod.internal_ws_credential()
    assert new_internal!=old['internal']
    assert refused(mod,mod.consume_internal_credential,old['internal'])
    assert mod.consume_internal_credential(new_internal)['user_id']==mod.INTERNAL_USER_ID
    new_ticket=mod.mint_ticket(user_id='fixture-new',provider='fixture')
    assert mod.consume_ticket(new_ticket)['user_id']=='fixture-new'
    assert refused(mod,mod.consume_ticket,new_ticket)
    print('fresh_exec old_ticket=REFUSED old_internal_before_after=REFUSED new_ticket=ACCEPTED replay=REFUSED new_internal=ACCEPTED')
    sys.exit(0)

old={'ticket':mod.mint_ticket(user_id='fixture-old',provider='fixture'),'internal':mod.internal_ws_credential()}
p=subprocess.run([sys.executable,'-I','-B',__file__,sys.argv[1],'fresh'],input=json.dumps(old),text=True,capture_output=True,timeout=10)
assert p.returncode==0,'fresh child failed; output withheld'
assert p.stdout.strip()=='fresh_exec old_ticket=REFUSED old_internal_before_after=REFUSED new_ticket=ACCEPTED replay=REFUSED new_internal=ACCEPTED'
print(p.stdout.strip())
# A distinct PID alone is not a cold exec: fork inherits the module registry.
pid=os.fork()
if pid==0:
    try:
        assert mod.consume_ticket(old['ticket'])['user_id']=='fixture-old'
        assert mod.consume_internal_credential(old['internal'])['user_id']==mod.INTERNAL_USER_ID
        os._exit(0)
    except BaseException: os._exit(1)
_,status=os.waitpid(pid,0)
assert os.waitstatus_to_exitcode(status)==0
print('fork_without_exec child_old_ticket=ACCEPTED child_old_internal=ACCEPTED child_exit=0')
assert mod.consume_ticket(old['ticket'])['user_id']=='fixture-old'
assert refused(mod,mod.consume_ticket,old['ticket'])
assert mod.consume_internal_credential(old['internal'])['user_id']==mod.INTERNAL_USER_ID
print('original_parent old_ticket=ACCEPTED despite_child_consumption replay=REFUSED old_internal=ACCEPTED')
print(f'PASS_SCOPE_M05_F24_NATIVE_TICKET_PROCESS_GENERATION_ONLY pin={PIN} pid={os.getpid()} python={sys.version.split()[0]}')
