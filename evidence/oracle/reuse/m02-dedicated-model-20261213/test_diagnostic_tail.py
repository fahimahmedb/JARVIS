import contextlib, io, json, pathlib, sys, threading, types, unittest
from unittest.mock import patch
from pathlib import Path
TAIL=Path(__file__).with_name('diagnostic_tail.py').read_text()
MARKER='PASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY'

def exercise(case):
    calls=[]; callbacks=[]; actual_transport=[]; log=io.StringIO()
    class Client:
        def send(self,req): actual_transport.append(req)
    class AsyncClient:
        async def send(self,req): actual_transport.append(req)
    httpx=types.SimpleNamespace(Client=Client,AsyncClient=AsyncClient)
    def request(method='POST',path='/v1/chat/completions'):
        return types.SimpleNamespace(method=method,url=types.SimpleNamespace(scheme='http',host='127.0.0.1',port=8081,path=path))
    def send(method='POST',path='/v1/chat/completions'):
        Client().send(request(method,path))
    def expected_thread():
        t=threading.Thread(target=send);t.start();t.join()
    class AIAgent:
        def __init__(self,**kw):
            self._config_context_length=65536;self._ollama_num_ctx=65536
            self.context_compressor=types.SimpleNamespace(context_length=65536)
            self.valid_tool_names={'lookup_receipt'}
            if case=='effective': self._ollama_num_ctx=0
            if case=='compressor': self.context_compressor.context_length=32768
            if case=='tool_scope': self.valid_tool_names.add('unexpected')
            if case=='get':
                try:send('GET','/v1/props')
                except RuntimeError:pass
        def run_conversation(self,*a,**kw):
            if case=='main': send()
            if case=='no_post': return {'completed':False}
            if case=='wrong_post': send(path='/unexpected')
            if case=='handler': calls.append('unexpected')
            if case=='callback': callbacks.append('unexpected')
            if case=='unexpected_thread':
                def bad():raise ValueError('unexpected')
                t=threading.Thread(target=bad);t.start();t.join()
            if case=='drift':
                expected_thread();Client.send=lambda *a:None;return {'completed':False}
            if case=='swallowed':
                try:send()
                except BaseException:pass
                return {'completed':False}
            expected_thread()
            if case=='duplicate':expected_thread()
            return {'completed':case=='false_success'}
    agent=types.ModuleType('agent');agent.__path__=[]
    agent.model_metadata_http=types.SimpleNamespace(offline=contextlib.nullcontext,is_offline=lambda:case!='offline')
    cli=types.ModuleType('hermes_cli');cli.__path__=[]
    cfg=types.ModuleType('hermes_cli.config')
    cfg.load_config_readonly=lambda:{'model':{'context_length':65536,'ollama_num_ctx':True if case=='bool_config' else '65536' if case=='str_config' else 65536}}
    run=types.ModuleType('run_agent');run.AIAgent=AIAgent
    tools=types.ModuleType('tools');tools.__path__=[]
    reg=types.ModuleType('tools.registry');reg.registry=types.SimpleNamespace(register=lambda *a,**kw:None)
    def need(ok,msg):
        if not ok:raise RuntimeError(msg)
    ns=dict(httpx=httpx,root=Path('/synthetic'),json=json,sys=sys,Path=Path,need=need,tool={},handler=lambda a:None,callback=lambda *a:None,calls=calls,callbacks=callbacks)
    hook=threading.excepthook; oldpath=sys.path[:]; error=None
    try:
        with patch.dict(sys.modules,{'agent':agent,'hermes_cli':cli,'hermes_cli.config':cfg,'run_agent':run,'tools':tools,'tools.registry':reg}),contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
            try:exec(compile(TAIL,'diagnostic_tail.py','exec'),ns)
            except BaseException as e:error=type(e).__name__+': '+str(e)
    finally:threading.excepthook=hook;sys.path[:]=oldpath
    return error,log.getvalue(),actual_transport

class TestTail(unittest.TestCase):
    def test_scenarios(self):
        cases={'main':None,'thread':None,'get':'DIAG_SCOPE','no_post':'DIAG_SCOPE','wrong_post':'DIAGNOSTIC_NO_HTTP_TRANSPORT','handler':'DIAG_SCOPE','callback':'DIAG_SCOPE','unexpected_thread':'DIAG_SCOPE','false_success':'DIAG_THREAD_TERMINATION','duplicate':'DIAG_SCOPE','swallowed':'DIAG_TERMINAL_COUNT','bool_config':'DIAG_CONFIG_CONTEXT','str_config':'DIAG_CONFIG_CONTEXT','effective':'DIAG_EFFECTIVE_CONTEXT','compressor':'DIAG_EFFECTIVE_CONTEXT','offline':'DIAG_METADATA_OFFLINE','tool_scope':'DIAG_TOOL_SCOPE','drift':'DIAG_GUARD_DRIFT'}
        for case,want in cases.items():
            with self.subTest(case=case):
                error,log,transport=exercise(case)
                self.assertEqual(transport,[])
                if want is None:
                    self.assertIsNone(error);self.assertEqual(log.splitlines().count(MARKER),1)
                else:
                    self.assertIn(want,error);self.assertNotIn(MARKER,log)
                print(case,'PASS',error or 'expected denial attested')
        print('SCENARIOS',len(cases))
if __name__=='__main__':unittest.main(verbosity=2)
