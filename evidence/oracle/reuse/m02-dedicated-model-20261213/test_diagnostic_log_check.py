import unittest
from diagnostic_log_check import diagnostic_log_ok
BASE='DIAG_EFFECTIVE_CONTEXT [65536,65536,65536]\nDIAG_HTTP_DENIED ["POST","http","127.0.0.1",8081,"/v1/chat/completions"]\nDIAG_FIRST_POST_DENIED_NO_TRANSPORT_THREAD\nPASS_SCOPE_M02_EXPLICIT_CONTEXT_DENIAL_DIAGNOSTIC_ONLY\n'
class LogTests(unittest.TestCase):
    def test_log(self):
        variants={'valid':(BASE,True),'main':(BASE.replace('_THREAD','_MAIN'),True),'late_get':(BASE+'DIAG_HTTP_DENIED ["GET","http","127.0.0.1",8081,"/version"]\n',False),'late_post':(BASE+BASE.splitlines()[1]+'\n',False),'missing_terminal':(BASE.replace('DIAG_FIRST_POST_DENIED_NO_TRANSPORT_THREAD\n',''),False),'double_terminal':(BASE+'DIAG_FIRST_POST_DENIED_NO_TRANSPORT_MAIN\n',False),'false_marker':(BASE.replace('DIAG_EFFECTIVE_CONTEXT [65536,65536,65536]\n',''),False),'float_context':(BASE.replace('65536,65536,65536','65536.0,65536,65536'),False),'bad_context':(BASE.replace('65536,65536,65536','65536,0,65536'),False),'handler':(BASE+'DEV_NATIVE_HANDLER 1\n',False),'callback':(BASE+'DEV_NATIVE_CALLBACK 1\n',False),'late_thread':(BASE+'Exception in thread Worker:\n',False),'malformed':(BASE+'DIAG_HTTP_DENIED {\n',False),'traceback':(BASE+'Traceback (most recent call last):\n',False),'duplicate_marker':(BASE+BASE.splitlines()[-1]+'\n',False)}
        for name,(log,want) in variants.items():
            with self.subTest(case=name):self.assertIs(diagnostic_log_ok(log),want);print(name,'PASS')
        print('SCENARIOS',len(variants))
if __name__=='__main__':unittest.main(verbosity=2)
