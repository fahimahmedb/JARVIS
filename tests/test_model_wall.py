import json
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from jarvis.core import Refusal
from jarvis.model import LocalBackend

class WallClockTests(unittest.TestCase):
    def test_fragmented_response_cannot_extend_deadline(self):
        entered=threading.Event()
        result=json.dumps({"model":"fake-model","choices":[{"finish_reason":"stop","message":{"content":json.dumps({"decision":"SELECT","task_id":"a"*64})}}]}).encode()
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Length",str(len(result)))
                self.end_headers()
                entered.set()
                try:
                    for byte in result:
                        self.wfile.write(bytes([byte]));self.wfile.flush();time.sleep(.07)
                except (BrokenPipeError,ConnectionResetError):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        thread=threading.Thread(target=server.serve_forever,kwargs={"poll_interval":.02},daemon=True);thread.start()
        try:
            backend=LocalBackend("fake-model",server.server_port,timeout=.3,wall_timeout=2)
            start=time.monotonic()
            with self.assertRaisesRegex(Refusal,"MODEL_WALL_TIMEOUT"):
                backend.propose([{"task_id":"a"*64,"label":"synthetic"}])
            self.assertTrue(entered.is_set(),"HTTP request must actually reach the fixture")
            self.assertLess(time.monotonic()-start,4)
        finally:
            server.shutdown();server.server_close();thread.join(2)
if __name__=="__main__":unittest.main()
