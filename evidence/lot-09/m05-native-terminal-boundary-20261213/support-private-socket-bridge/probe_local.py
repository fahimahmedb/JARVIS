"""M05 optional local transport witness. No Oracle, systemd manager, namespace or Tailscale.
Only two loopback sockets, a synthetic HTTP backend and the installed proxyd executable.
This proves byte forwarding, not native gateway auth or deployment isolation.
"""
import hashlib
import http.client
import http.server
import os
import pathlib
import socket
import subprocess
import sys
import threading

PROXY = pathlib.Path('/usr/lib/systemd/systemd-socket-proxyd')
HOST = 'fixture.invalid'
TOKEN = 'synthetic-only'

class Backend(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get('Host'),
                                     self.headers.get('Authorization'),
                                     self.headers.get('X-Forwarded-Proto')))
        if self.path != '/api/status' or self.headers.get('Authorization') != 'Bearer ' + TOKEN:
            self.send_response(401)
            self.send_header('Content-Length', '0')
            self.end_headers()
            return
        value = self.server.identity
        self.send_response(200)
        self.send_header('Content-Length', str(len(value)))
        self.end_headers()
        self.wfile.write(value)

class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def start_backend(port, identity):
    s = Server(('127.0.0.1', port), Backend)
    s.identity = identity
    s.requests = []
    th = threading.Thread(target=s.serve_forever, kwargs={'poll_interval': .02}, daemon=True)
    th.start()
    return s, th


def stop_backend(s, th):
    s.shutdown()
    s.server_close()
    th.join(2)
    assert not th.is_alive()


def get(port, auth=False):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        h = {'Host': HOST, 'X-Forwarded-Proto': 'https'}
        if auth:
            h['Authorization'] = 'Bearer ' + TOKEN
        c.request('GET', '/api/status', headers=h)
        res = c.getresponse()
        return res.status, res.read()
    finally:
        c.close()


def main():
    assert PROXY.is_file()
    print('PRIMARY', os.getpid(), sys.version.split()[0], 'PROXY_SHA256',
          hashlib.sha256(PROXY.read_bytes()).hexdigest(), flush=True)
    print(subprocess.check_output([str(PROXY), '--version'], text=True).splitlines()[0], flush=True)
    backend, t = start_backend(0, b'SYNTHETIC_GENERATION_A')
    port = backend.server_port
    front = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    front.bind(('127.0.0.1', 0))
    front.listen(8)
    front_port = front.getsockname()[1]
    fd = front.fileno()
    # Emulate only the documented LISTEN_PID/LISTEN_FDS handoff. No manager or namespace.
    shim = ('import os,sys; f=int(sys.argv[1]); '
            'os.dup2(f,3,inheritable=True) if f!=3 else os.set_inheritable(3,True); '
            'os.close(f) if f!=3 else None; '
            'os.environ["LISTEN_PID"]=str(os.getpid()); os.environ["LISTEN_FDS"]="1"; '
            'os.execv(sys.argv[2],sys.argv[2:])')
    proc = None
    old_stopped = False
    replacement = None
    try:
        proc = subprocess.Popen([sys.executable, '-I', '-B', '-c', shim, str(fd),
                                 str(PROXY), '--connections-max=8', f'127.0.0.1:{port}'],
                                pass_fds=(fd,), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                env={'PATH': '/usr/bin:/bin', 'LANG': 'C'})
        front.close()
        assert get(front_port) == (401, b'')
        print('PASS_SYNTHETIC_BACKEND_AUTH_REFUSAL_FORWARDED', flush=True)
        assert get(front_port, auth=True) == (200, b'SYNTHETIC_GENERATION_A')
        assert backend.requests[-1] == ('/api/status', HOST, 'Bearer ' + TOKEN, 'https')
        print('PASS_HTTP_BYTES_AND_HEADERS_FORWARDED', flush=True)
        stop_backend(backend, t)
        old_stopped = True
        try:
            get(front_port, auth=True)
        except (OSError, http.client.HTTPException) as exc:
            print('PASS_BACKEND_ABSENT_NO_RESPONSE', type(exc).__name__, flush=True)
        else:
            raise AssertionError('unexpected successful response with backend absent')
        assert proc.poll() is None
        # Counterexample: a raw forwarder is not an identity seal. A new process
        # at the same endpoint is reachable unless generation/lifecycle is fenced.
        replacement = start_backend(port, b'SYNTHETIC_GENERATION_B')
        assert get(front_port, auth=True) == (200, b'SYNTHETIC_GENERATION_B')
        print('OBSERVED_WRONG_GENERATION_REACHABLE_IF_PORT_REUSED', flush=True)
    finally:
        front.close()
        if proc is not None:
            proc.terminate()
            try:
                _, err = proc.communicate(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
                _, err = proc.communicate(timeout=3)
            print('PROXY_TERMINAL', proc.returncode, 'stderr_bytes', len(err), flush=True)
        if replacement is not None:
            stop_backend(*replacement)
        if not old_stopped:
            stop_backend(backend, t)
    with socket.socket() as test:
        test.settimeout(1)
        assert test.connect_ex(('127.0.0.1', front_port)) != 0
    print('PASS_FRONT_LISTENER_CLOSED', flush=True)
    print('PASS_SCOPE_M05_LOCAL_SOCKET_TRANSPORT_ONLY', flush=True)

if __name__ == '__main__':
    main()
