"""Execute only the exact old/new wrapper tails against explicit local doubles.
No host subprocess or real /proc/systemd access; local temporary receipt/log files only.
"""
import contextlib, hashlib, io, json, os, shutil, stat, sys, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
ROOT=Path(sys.argv[1])
PINS={'old_tail.py':(2544,'c187340c5045f1eded0939d5032fb8bdb52b13c4e74d753afcef372f11392817'),
      'new_tail.py':(3888,'e73b545d7ad1e6ee736019b31e0e66f842c2ba58a72efca0c62137ad20ebd82f')}
CODE={}
for name,(n,sha) in PINS.items():
    raw=(ROOT/name).read_bytes()
    assert (len(raw),hashlib.sha256(raw).hexdigest())==(n,sha)
    CODE[name]=compile(raw,name,'exec')
    print('PIN',name,n,sha,flush=True)
UNIT='jarvis-m03-admission-local-test.service'
DEAD='LoadState=not-found\nActiveState=inactive\nSubState=dead\n'
ACTIVE='LoadState=loaded\nActiveState=active\nSubState=running\n'
RECEIPT='M03_ADMISSION_RECEIPT '
FINAL='PASS_SCOPE_M03_R4_WRAPPER_TERMINAL_DEV_ONLY'

def exercise(name, *, mem=(5000000,), units=('',), disk=(25000000000,), states=((0,DEAD),),
             child=0, immediate=False, mode='nominal', receipt_mode=None, fail_cleanup=False):
    # Real scratch and actual receipt bytes; fstat UID is a declared double.
    parent=Path(tempfile.mkdtemp(prefix='r4-wrapper-fixture-',dir=ROOT))
    temp=parent/'owned';temp.mkdir();scratch=temp/'scratch';scratch.mkdir()
    epoch={'fixture':'sealed'};epoch_file=temp/'epoch.json';epoch_file.write_text(json.dumps(epoch))
    (scratch/'receipt.json').write_text(json.dumps({'closure_mode':receipt_mode or mode,'fixture':True}))
    events=[];clock=[0.0];polls=iter([child] if immediate else [None,child]);last_poll=[child]
    def series(seq):
        it=iter(seq);last=[None]
        def get():
            last[0]=next(it,last[0]);v=last[0]
            if isinstance(v,Exception):raise v
            return v
        return get
    getmem,getunits,getdisk,getstate=map(series,(mem,units,disk,states))
    def path_double(path):
        assert path=='/proc/meminfo'
        return NS(read_text=lambda:'MemAvailable: '+str(getmem())+' kB\n')
    def check(cmd):
        assert cmd==['/usr/bin/systemctl','list-units','--type=service','--state=activating,running','--no-legend','jarvis-m0*.service','--no-pager']
        return getunits()
    def poll():
        last_poll[0]=next(polls,last_poll[0]);return last_poll[0]
    def popen(args,**kw):
        assert args==['fixture-only']
        kw['stdout'].write('PASS_SCOPE_CHILD_FIXTURE_ONLY\n');kw['stdout'].flush()
        events.append('child-start-double')
        return NS(poll=poll,wait=lambda timeout:child)
    def run(cmd,**kw):
        assert cmd[:1]==['/usr/bin/systemctl'] and cmd[2]==UNIT
        if cmd[1]=='stop':events.append('own-stop-double');return NS(returncode=0,stdout='')
        assert cmd==['/usr/bin/systemctl','show',UNIT,'-p','LoadState','-p','ActiveState','-p','SubState']
        events.append('unit-show-double');r,s=getstate();return NS(returncode=r,stdout=s)
    def fstat(fd):
        s=os.fstat(fd);return NS(st_uid=994,st_mode=s.st_mode,st_nlink=s.st_nlink,st_size=s.st_size)
    def rmtree(p):
        assert p==temp
        if fail_cleanup:raise OSError('fixture cleanup refused')
        shutil.rmtree(p)
    def sleep(seconds):clock[0]+=seconds
    g=dict(P=path_double,check=check,unit=UNIT,base=parent,temp=temp,scratch=scratch,
           args=['fixture-only'],MODE=mode,subprocess=NS(Popen=popen,run=run,DEVNULL=-3,STDOUT=-2),
           time=NS(monotonic=lambda:clock[0],sleep=sleep),
           shutil=NS(disk_usage=lambda p:NS(free=getdisk()),rmtree=rmtree),
           controller_epoch=lambda:epoch,sealed_epoch=epoch,epoch_file=epoch_file,
           json=json,stat=stat,os=NS(open=os.open,fdopen=os.fdopen,fstat=fstat,O_RDONLY=os.O_RDONLY,
                O_NOFOLLOW=os.O_NOFOLLOW,O_NONBLOCK=os.O_NONBLOCK,path=os.path),sys=sys)
    out=io.StringIO();error=None
    try:
        with contextlib.redirect_stdout(out):
            try:exec(CODE[name],g)
            except SystemExit as exc:rc=exc.code
            except Exception as exc:rc=1;error=type(exc).__name__+': '+str(exc)
        return NS(rc=rc,text=out.getvalue(),error=error,cleaned=not temp.exists(),events=events)
    finally:shutil.rmtree(parent)

def success(label,**kw):
    r=exercise('new_tail.py',**kw)
    assert r.rc==0 and r.error is None and r.cleaned
    assert r.text.count(FINAL)==1 and r.text.count(RECEIPT)==1
    assert r.text.index('PASS_OWN_TRANSIENT_CLEANUP')<r.text.index(RECEIPT)<r.text.index(FINAL)<r.text.index('M03_WRAPPER_EXIT 0')
    assert 'BLOCK_' not in r.text and 'own-stop-double' not in r.events
    print('PASS',label,flush=True)

def blocked(label, *, require=None, cleaned=None, **kw):
    r=exercise('new_tail.py',**kw)
    assert type(r.rc) is int and r.rc!=0 and FINAL not in r.text and RECEIPT not in r.text,(label,r)
    if require:assert require in r.text or require in (r.error or ''),(label,r)
    if cleaned is not None:assert r.cleaned is cleaned,(label,r)
    print('PASS',label,'rc='+str(r.rc),flush=True)

print('PRIMARY_M03_WRAPPER_TERMINAL',os.getpid(),sys.version.split()[0],flush=True)
r=exercise('old_tail.py',mem=(4000000,5000000))
assert r.rc==0 and 'BLOCK_RESOURCE_OR_CONCURRENT' in r.text and RECEIPT in r.text and r.cleaned
print('RED_OLD_RESOURCE_VETO_LOST_CHILD_ZERO',flush=True)
r=exercise('old_tail.py',immediate=True,states=((0,'LoadState=loaded\nActiveState=failed\nSubState=failed\n'),))
assert r.rc==0 and RECEIPT in r.text and not r.cleaned
print('RED_OLD_CLEANUP_UNPROVEN_CHILD_ZERO',flush=True)
success('nominal_terminal_order')
success('stop_mode_terminal_order',mode='stop',immediate=True)
blocked('sticky_resource_veto_even_after_recovery',mem=(4000000,5000000),require='BLOCK_RESOURCE_OR_CONCURRENT',cleaned=True)
blocked('post_exit_memory_no_poll',immediate=True,mem=(4000000,),require='BLOCK_RESOURCE_OR_CONCURRENT_POST_EXIT',cleaned=True)
blocked('post_exit_disk_reserve',immediate=True,disk=(24156209420,),require='BLOCK_RESOURCE_OR_CONCURRENT_POST_EXIT',cleaned=True)
blocked('foreign_unit_containing_own_name',units=('foreign-'+UNIT+' loaded active running',),require='BLOCK_RESOURCE_OR_CONCURRENT',cleaned=True)
blocked('cleanup_failed_state',states=((0,'LoadState=loaded\nActiveState=failed\nSubState=failed\n'),),require='BLOCK_OWN_TRANSIENT_CLEANUP',cleaned=False)
blocked('cleanup_show_nonzero_even_with_dead_text',states=((1,DEAD),),require='BLOCK_OWN_TRANSIENT_CLEANUP',cleaned=False)
blocked('cleanup_ambiguous_duplicate_state',states=((0,DEAD+'ActiveState=active\n'),),require='BLOCK_OWN_TRANSIENT_CLEANUP',cleaned=False)
blocked('forced_stop_after_child_zero',states=((0,ACTIVE),(0,DEAD)),require='BLOCK_OWN_TRANSIENT_CLEANUP',cleaned=True)
blocked('receipt_mode_mismatch',receipt_mode='stop',require='INVALID_FIXTURE_RECEIPT_MODE',cleaned=True)
blocked('receipt_child_nonzero',child=9,cleaned=True)
blocked('post_exit_observation_missing',immediate=True,mem=(RuntimeError('missing sample'),),require='missing sample',cleaned=True)
blocked('cleanup_removal_error',fail_cleanup=True,require='fixture cleanup refused',cleaned=False)
assert not list(ROOT.glob('r4-wrapper-fixture-*'))
print('PASS_SCOPE_M03_WRAPPER_TERMINAL_PHASE_VETO_DOUBLES_ONLY 14/14; RED 2/2; OWN_FIXTURES_REMOVED',flush=True)
