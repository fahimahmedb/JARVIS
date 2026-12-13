import contextlib, sqlite3, tempfile, shutil, hashlib, pathlib
from pathlib import Path
import m06_f24_snapshot_dev as cap
ROOT=Path(__file__).parent
assert hashlib.sha256((ROOT/'candidate_subset.py').read_bytes()).hexdigest()=='52df7a28d51bbbcd077fac095dccb456485890c005731aafe9cd4e074f2acd6a'
assert hashlib.sha256((ROOT/'atomic_subset.py').read_bytes()).hexdigest()=='09c3b68978542cf572357183fd4bcb996fed75661a94bd46b547daed1cc6c79e'
assert hashlib.sha256((ROOT/'backup_sqlite_subset.py').read_bytes()).hexdigest()=='29c3b9b79d4b1c819594c131bab36efcfec51506003b282da3f0ec2d16d32461'
from backup_sqlite_subset import _safe_copy_db
print('LOCAL_SCOPE: verified native capture/atomic and backup_sqlite excerpts; native SQLite copy reused for fresh restore, not full Hermes restore or Oracle')
scope=cap.make_scope((ROOT/'candidate_subset.py').read_bytes(),(ROOT/'atomic_subset.py').read_bytes())
DBS=('projects.db','kanban/boards/a/board.db','kanban/boards/b/board.db')
def copy(src,dst):
    return _safe_copy_db(src,dst)
scope['_snapshot_db']=copy
scope['is_zeroed_sqlite_file']=lambda p: False
def rows(rel,n): return [(p,f'task-{p}-{n}',f'proof-{p}-{n}') for p in (('A','B') if rel==DBS[0] else ('A',) if rel==DBS[1] else ('B',))]
def write(conns,n):
    for rel,c in conns.items():
        with c:
            c.execute('DELETE FROM epoch');c.execute('INSERT INTO epoch VALUES (?)',(n,));c.execute('DELETE FROM item');c.executemany('INSERT INTO item VALUES (?,?,?)',rows(rel,n))
def state(p):
    with contextlib.closing(sqlite3.connect(p.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)) as c:
        return c.execute('PRAGMA integrity_check').fetchall(),c.execute('PRAGMA user_version').fetchone()[0],c.execute('SELECT generation FROM epoch').fetchall(),c.execute('SELECT * FROM item ORDER BY project').fetchall()
def check(root,n):
    return all(state(root/rel)==([('ok',)],1,[(n,)],rows(rel,n)) for rel in DBS)
def checked(home,label,n):
    pub=scope['publish_private_tree']
    def guard(stage,final):
        if not check(stage,n): shutil.rmtree(stage);raise ValueError('incoherent stage')
        return pub(stage,final)
    scope['publish_private_tree']=guard
    try: return scope['create_quick_snapshot'](label=label,hermes_home=home,strict=True,required_files=set(DBS),keep=1)
    except ValueError: return None
    finally: scope['publish_private_tree']=pub
for case in ('wal_roundtrip','torn_native','torn_guarded','schema_mismatch','failed_db_copy','corrupt_transfer','wrong_expected_epoch','existing_target'):
    with tempfile.TemporaryDirectory(prefix='m06-local-') as tmp, contextlib.ExitStack() as stack:
        root=Path(tmp);home=root/'home';home.mkdir();conns={}
        for rel in DBS:
            p=home/rel;p.parent.mkdir(parents=True,exist_ok=True);c=sqlite3.connect(p);stack.callback(c.close);conns[rel]=c
            assert c.execute('PRAGMA journal_mode=WAL').fetchone()[0]=='wal';c.execute('PRAGMA wal_autocheckpoint=0');c.execute('CREATE TABLE epoch(generation INTEGER NOT NULL)');c.execute('CREATE TABLE item(project TEXT PRIMARY KEY,task TEXT,proof TEXT)');c.execute('PRAGMA user_version=1');c.commit();c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        write(conns,1)
        assert all(Path(str(home/rel)+'-wal').stat().st_size>32 for rel in DBS)
        assert state(home/DBS[0])[2]==[]
        first=checked(home,'baseline',1);assert first;saved=home/'state-snapshots'/first;hashes=cap.inventory(saved);assert check(saved,1)
        if case in ('torn_native','torn_guarded','schema_mismatch','failed_db_copy'):
            write(conns,2)
            if case=='schema_mismatch': conns[DBS[1]].execute('PRAGMA user_version=2')
            count=[0]
            def interpose(src,dst):
                count[0]+=1
                if case=='failed_db_copy' and src==home/DBS[1]:return False
                out=copy(src,dst)
                if case.startswith('torn') and count[0]==1:write(conns,3)
                return out
            scope['_snapshot_db']=interpose
            try:
                if case=='torn_native':
                    sid=scope['create_quick_snapshot'](label='torn',hermes_home=home,strict=True,required_files=set(DBS),keep=1);assert sid and not saved.exists();ss=home/'state-snapshots'/sid;states=[state(ss/rel) for rel in DBS];assert all(x[0]==[('ok',)] for x in states);assert {x[2][0][0] for x in states}=={2,3};print('TORN_NATIVE_GENERATIONS',[x[2][0][0] for x in states])
                else:
                    assert checked(home,'rejected',2) is None;assert list((home/'state-snapshots').iterdir())==[saved];assert cap.inventory(saved)==hashes;assert check(saved,1)
            finally:scope['_snapshot_db']=copy
        else:
            transfer=root/'transfer';shutil.copytree(saved,transfer);target=root/'quarantine'
            if case=='corrupt_transfer':p=transfer/DBS[1];d=p.read_bytes();p.write_bytes(bytes([d[0]^1])+d[1:])
            if case=='existing_target':target.mkdir();(target/'marker').write_text('unchanged')
            allowed=not target.exists() and cap.inventory(transfer)==hashes and check(transfer,2 if case=='wrong_expected_epoch' else 1)
            assert allowed==(case=='wal_roundtrip')
            if allowed:
                target.mkdir()
                for rel in DBS:dst=target/rel;dst.parent.mkdir(parents=True,exist_ok=True);copy(transfer/rel,dst)
                assert check(target,1)
            elif case=='existing_target':assert (target/'marker').read_text()=='unchanged'
            else:assert not target.exists()
        print('LOCAL_CASE',case,'PASS',flush=True)
print('LOCAL_NATIVE_COPY_CASES=8/8')
with tempfile.TemporaryDirectory(prefix='m06-db-errors-') as tmp:
    root=Path(tmp);src=root/'broken.db';src.write_bytes(b'not a database'*128);dst=root/'copy.db';before=src.read_bytes();assert not _safe_copy_db(src,dst,timeout_seconds=0.2);assert not dst.exists() and src.read_bytes()==before;print('LOCAL_NATIVE_COPY_CORRUPT_REFUSED PASS')
    src=root/'locked.db';dst=root/'locked-copy.db'
    with contextlib.closing(sqlite3.connect(src)) as c:
        assert c.execute('PRAGMA journal_mode=DELETE').fetchone()[0]=='delete';c.execute('CREATE TABLE sample(x)');c.execute('INSERT INTO sample VALUES (1)');c.commit();c.execute('BEGIN EXCLUSIVE');assert not _safe_copy_db(src,dst,timeout_seconds=0.2);assert not dst.exists();c.rollback();assert c.execute('SELECT x FROM sample').fetchall()==[(1,)];print('LOCAL_NATIVE_COPY_LOCK_REFUSED PASS')
print('LOCAL_NATIVE_SQLITE_TOTAL=10/10')
