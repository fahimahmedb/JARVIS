import os,tempfile,json,hashlib,sys
from pathlib import Path
from m03_r2c_diagnostic import diagnostic_projection, diagnostic_http_route
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'worker.log'
    p.write_text('Traceback\n  File "/private/secret/session_worker_reservation.py", line 29, in verify_worker_identity\nAuthorityRefusal: invalid_worker_frame\npassword=DO_NOT_OUTPUT\n  File "/private/secret/not_allowed.py", line 99, in nope\n')
    a=diagnostic_projection(p)
    assert a=={'available':True,'frames':[['session_worker_reservation.py',29]],'reasons':['invalid_worker_frame']},a
    assert 'DO_NOT_OUTPUT' not in json.dumps(a) and 'private' not in json.dumps(a)
    print('PASS known frames and reasons only')
    q=Path(d)/'symlink';q.symlink_to(p);assert not diagnostic_projection(q)['available'];print('PASS symlink refused')
    q=Path(d)/'fifo';os.mkfifo(q);assert not diagnostic_projection(q)['available'];print('PASS fifo refused without waiting')
    q=Path(d)/'hardlink';os.link(p,q);assert not diagnostic_projection(p)['available'];q.unlink();print('PASS hardlink refused')
    assert not diagnostic_projection(Path(d)/'missing')['available'];print('PASS absent log')
    p.write_text('TypeError\n'+'X'*40000+'\nModuleNotFoundError\n');a=diagnostic_projection(p);assert a['reasons']==['ModuleNotFoundError'];print('PASS tail bounded')
    p.write_text(''.join(f'File "/x/managed_worker.py", line {i}, in x\n' for i in range(1,31)));assert diagnostic_projection(p)['frames']==[['managed_worker.py',i] for i in range(15,31)];print('PASS max 16 frames')
    p.write_text('invalid_worker_frame_fake\n');assert diagnostic_projection(p)['reasons']==[];print('PASS no substring false positive')
    assert diagnostic_http_route('/v1/models')=='/v1/models' and diagnostic_http_route('/v1/models?token=hidden')=='other' and diagnostic_http_route('/unknown/secret')=='other';print('PASS fixed HTTP route labels')
print('PASS 9/9 diagnostic projection synthetic only',sys.version.split()[0], 'pid',os.getpid())
print('DIAG_SHA256',hashlib.sha256(Path(__file__).with_name('m03_r2c_diagnostic.py').read_bytes()).hexdigest())
