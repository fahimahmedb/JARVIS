"""Independent DEV review of the exact M04 transport class. No gh, network or real token."""
import hashlib,json,os,re,selectors,stat,subprocess,sys,tempfile,threading,time,unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

ROOT=Path(__file__).resolve().parent
raw=(ROOT/'subject.txt').read_bytes()
assert hashlib.sha256(raw).hexdigest()=='668a94646ddaea0e485e4ffb4ffcab1cf3e72c09e211d927ea354c36c637a14a'
# These small dependencies are explicit fixtures; strict_json reproduced from
# jarvis/model.py 7bb5dae15b35432b3efdf552f57cdeb5cb0722b4.
class Refusal(RuntimeError): pass
REPO=re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z')
def _repo_valid(repo):
    return isinstance(repo,str) and REPO.fullmatch(repo) and repo.split('/')[1] not in {'.','..'}
def unique_pairs(items):
    result={}
    for k,v in items:
        if k in result:
            raise Refusal('DUPLICATE_JSON_KEY')
        result[k]=v
    return result

def strict_json(value):
    try:
        return json.loads(value,object_pairs_hook=unique_pairs,parse_constant=lambda x: (_ for _ in ()).throw(Refusal('NONFINITE_JSON')))
    except (ValueError,TypeError,UnicodeError,RecursionError) as exc:
        raise Refusal('INVALID_JSON') from exc
MAX_RESPONSE_BYTES=2*1024*1024
ENDPOINT='repos/fixture/local/git/ref/heads/main'

class Review(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='m04-review-fixture-'); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name).resolve(); self.home=self.root/'home'; self.home.mkdir(mode=0o700); (self.home/'gh').mkdir(mode=0o700)
        self.spawned=[]; self.lock=threading.Lock(); self.release=threading.Event()
        self.marker=self.root/'release'; self.child_started=self.root/'started'
        self.mode=self.root/'mode'; self.mode.write_text('nominal')
        self.exe=self.root/'fixture_get'; self.exe.write_text(f'#!{sys.executable}\n'+'''import os,time
from pathlib import Path
root=Path(__file__).parent
mode=(root/'mode').read_text()
(root/'started').touch()
if mode=='wait':
    until=time.monotonic()+10
    while not (root/'release').exists() and time.monotonic()<until:time.sleep(.005)
if mode=='slow':time.sleep(3)
print('{"fixture":true}',flush=True)
'''); self.exe.chmod(0o700)
        self.addCleanup(self.reap)
        self.ns=dict(globals())
        from types import SimpleNamespace
        sub=SimpleNamespace(**vars(subprocess)); sub.Popen=self.track
        self.ns['subprocess']=sub
        exec(compile(raw,'pinned_M04_GhReadOnlyGet','exec'),self.ns)
    def track(self,*args,**kw):
        p=subprocess.Popen(*args,**kw)
        with self.lock:self.spawned.append(p)
        return p
    def reap(self):
        for p in self.spawned:
            if p.poll() is None:p.kill();p.wait(timeout=3)
            if p.stdout is not None:p.stdout.close()
    def get(self,gate,**kw):
        opts=dict(max_calls=2,wall_seconds=12,timeout=4,is_running=gate);opts.update(kw)
        return self.ns['GhReadOnlyGet']('fixture/local',str(self.exe),str(self.home),'synthetic-only',**opts)
    def result(self,obj):
        try:return obj(ENDPOINT)
        except Refusal as e:return str(e)
    def await_marker(self):
        end=time.monotonic()+3
        while not self.child_started.exists() and time.monotonic()<end:time.sleep(.005)
        self.assertTrue(self.child_started.exists())
    def assert_reaped(self,n):
        self.assertEqual(len(self.spawned),n)
        self.assertTrue(all(p.poll() is not None and p.stdout.closed for p in self.spawned))
    def test_one_reservation_two_simultaneous_callers(self):
        self.mode.write_text('wait'); transport=self.get(lambda:True,max_calls=1)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(self.result,transport)
            try:
                self.await_marker();second=pool.submit(self.result,transport)
                self.assertEqual(second.result(timeout=3),'GH_CALL_BUDGET_EXHAUSTED')
            finally:self.marker.touch()
            self.assertEqual(first.result(timeout=5),{'fixture':True})
        self.assertEqual(transport._remaining,0);self.assert_reaped(1)
        print('CONCURRENT_BUDGET one_spawn_one_refusal',flush=True)
    def test_sticky_revocation_overtakes_stale_true_final_callback(self):
        parsed=threading.Event();final_entered=threading.Event();final_release=threading.Event()
        first_id=[None]
        def parser(raw):
            val=strict_json(raw);parsed.set();return val
        self.ns['strict_json']=parser
        def gate():
            if threading.get_ident()==first_id[0]:
                if parsed.is_set():
                    final_entered.set();assert final_release.wait(4)
                return True
            return False
        transport=self.get(gate)
        def first():first_id[0]=threading.get_ident();return self.result(transport)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=pool.submit(first)
            try:
                self.assertTrue(final_entered.wait(5))
                self.assertEqual(pool.submit(self.result,transport).result(timeout=3),'GH_CONTROLLER_REVOKED')
            finally:final_release.set()
            self.assertEqual(f.result(timeout=5),'GH_CONTROLLER_REVOKED')
        self.assertEqual(self.result(transport),'GH_CONTROLLER_REVOKED');self.assertEqual(transport._remaining,1);self.assert_reaped(1)
        print('STALE_TRUE_FINAL no_delivery sticky_stop',flush=True)
    def test_inflight_callback_exception_stops_other_call(self):
        self.mode.write_text('wait');first_id=[None]
        def gate():
            if threading.get_ident()==first_id[0]:return True
            raise OSError('synthetic unavailable authority')
        transport=self.get(gate)
        def first():first_id[0]=threading.get_ident();return self.result(transport)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f=pool.submit(first)
            try:
                self.await_marker()
                self.assertEqual(pool.submit(self.result,transport).result(timeout=3),'GH_CONTROLLER_REVOKED')
                self.assertEqual(f.result(timeout=3),'GH_CONTROLLER_REVOKED')
            finally:self.marker.touch()
        self.assert_reaped(1);self.assertEqual(transport._remaining,1)
        print('INFLIGHT_STOP one_child_reaped no_delivery',flush=True)
    def test_per_get_timeout_keeps_remaining_call_not_revoked(self):
        self.mode.write_text('slow');transport=self.get(lambda:True,timeout=.8,wall_seconds=12)
        self.assertEqual(self.result(transport),'GH_GET_TIMEOUT');self.assertEqual(transport._remaining,1)
        self.assertFalse(transport._revoked.is_set());self.assert_reaped(1)
        self.mode.write_text('nominal')
        self.assertEqual(self.result(transport),{'fixture':True});self.assertEqual(transport._remaining,0);self.assert_reaped(2)
        print('GET_TIMEOUT charged_then_distinct_success',flush=True)

if __name__=='__main__':
    print('PID',os.getpid(),'PYTHON',sys.version.split()[0],'SUBJECT_SHA256',hashlib.sha256(raw).hexdigest(),flush=True)
    unittest.main(verbosity=2)
