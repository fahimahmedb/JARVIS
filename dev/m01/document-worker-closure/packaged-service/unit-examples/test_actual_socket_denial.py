"""Observe systemd's EAFNOSUPPORT mechanism on this child alone. Never binds/connects."""
import ctypes as c, errno, importlib.util, json, socket
from pathlib import Path

p=Path(__file__).resolve().parent/"fixture_runtime_gate.py"
s=importlib.util.spec_from_file_location("m01_gate",p)
m=importlib.util.module_from_spec(s)
s.loader.exec_module(m)

def observed(family,kind):
    try:
        with socket.socket(family,kind):
            return 0
    except OSError as e:
        return e.errno

unix_before=observed(socket.AF_UNIX,socket.SOCK_STREAM)
lib=c.CDLL("libseccomp.so.2")

class Comparison(c.Structure):
    _fields_=[("index",c.c_uint),("op",c.c_int),("a",c.c_uint64),("b",c.c_uint64)]

lib.seccomp_init.argtypes=[c.c_uint32]; lib.seccomp_init.restype=c.c_void_p
lib.seccomp_syscall_resolve_name.argtypes=[c.c_char_p]; lib.seccomp_syscall_resolve_name.restype=c.c_int
lib.seccomp_rule_add_array.argtypes=[c.c_void_p,c.c_uint32,c.c_int,c.c_uint,c.POINTER(Comparison)]
lib.seccomp_rule_add_array.restype=c.c_int
lib.seccomp_load.argtypes=[c.c_void_p]; lib.seccomp_load.restype=c.c_int
lib.seccomp_release.argtypes=[c.c_void_p]; lib.seccomp_release.restype=None
ctx=lib.seccomp_init(0x7fff0000); assert ctx
call=lib.seccomp_syscall_resolve_name(b"socket"); assert call>=0
for f in (socket.AF_INET,socket.AF_INET6):
    # SCMP_CMP_EQ=4, deny by returning EAFNOSUPPORT. Leaves other calls unchanged.
    cmp=Comparison(0,4,f,0)
    assert lib.seccomp_rule_add_array(ctx,0x00050000|errno.EAFNOSUPPORT,call,1,c.byref(cmp))==0
applied=lib.seccomp_load(ctx)
lib.seccomp_release(ctx)
if applied:
    print(json.dumps(dict(local_filter_installed=False,kernel_test="UNAVAILABLE",load_result=applied,
                          service_or_connect=False),sort_keys=True))
    raise SystemExit(0)

ip=[observed(f,k) for f in (socket.AF_INET,socket.AF_INET6) for k in (socket.SOCK_STREAM,socket.SOCK_DGRAM)]
assert ip==[errno.EAFNOSUPPORT]*4
unix_after=observed(socket.AF_UNIX,socket.SOCK_STREAM)
assert unix_after==unix_before
assert m.no_ip() is True
print(json.dumps(dict(local_filter_installed=True,ip_creation_attempts=4,ip_errno=ip,gate_passed=True,
    unix_control_result_unchanged=True,bind=False,connect=False,service_started=False,oracle=False),sort_keys=True))
