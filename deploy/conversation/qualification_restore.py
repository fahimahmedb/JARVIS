"""Rehearse a PRIVATE cold copy in a NEW empty location. No service, grant, update or inference.
The operator must exclude any other writer (including CLIs) for the duration.
Inputs and output can contain private documents; never publish them.
"""
from __future__ import annotations
import argparse, contextlib, fcntl, hashlib, json, os, shutil, sqlite3, tempfile, time
from pathlib import Path
from unittest.mock import patch
from release_checks import require,hash_file

def filemap(root):
    out={}
    for path in root.rglob('*'):
        require(not path.is_symlink(),'unexpected link in private copy inputs')
        if not path.is_dir():
            require(path.is_file(),'unsupported file in private copy')
            out[path.relative_to(root).as_posix()]=hash_file(path)
    return out

def dbro(p):
    require(p.is_file() and not p.is_symlink(),'database missing')
    return sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True)
def rehearse(source_home, output_home):
    import chat
    src=Path(source_home).resolve(strict=True); out=Path(output_home).absolute()
    require(not out.exists() and not out.is_symlink() and out.parent.is_dir() and not out.resolve().is_relative_to(src),'private NEW location outside source required')
    resources=('control.db','hermes/state.db','p0_store.db')
    for n in ('p0_fixtures','hermes'):
        require((src/n).is_dir() and not (src/n).is_symlink(),'required directory absent: '+n)
    for n in (*resources,'projects.json'):
        require((src/n).is_file() and not (src/n).is_symlink(),'required input absent: '+n)
    require(not any((src/'hermes').glob('*.db-journal')),'unfinished Hermes transaction')
    t=time.monotonic(); oldmask=os.umask(0o077)
    try:
        # Work only in a private disposable directory. Failed copies are never left addressable.
        with tempfile.TemporaryDirectory(prefix='.jarvis-restore-',dir=out.parent) as tmp, contextlib.ExitStack() as stack:
            stage=Path(tmp)/'copy';stage.mkdir(mode=0o700);(stage/'hermes').mkdir()
            (stage/'STOP').touch(mode=0o600)
            if (src/'instance').exists():
                lock=stack.enter_context((src/'instance').open('rb'));fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            c=stack.enter_context(contextlib.closing(dbro(src/'control.db')))
            require(not c.execute("SELECT 1 FROM turns WHERE status IN ('queued','running') LIMIT 1").fetchone(),'queued/running work; do not cancel or replay')
            require(not c.execute("SELECT 1 FROM trials WHERE status IN ('queued','building','testing','staging') LIMIT 1").fetchone(),'trial in progress')
            # Reject unknown durable input, instead of treating it as unimportant. Known transient
            # files, transport trust, and credentials are deliberately not restored.
            allowed={'control.db','p0_store.db','hermes','p0_fixtures','projects.json','skills.git','STOP','instance','chat.sock','tailscale_owner'}
            allowed.update(n+s for n in ('control.db','p0_store.db') for s in ('-wal','-shm'))
            require({p.name for p in src.iterdir()}<=allowed,'unclassified data in source profile')
            native=src/'hermes'
            aux={'state.db.fts_rebuild.lock','state.db.quarantine.lock','cache'}
            require({p.name for p in native.iterdir()}<={'state.db','state.db-wal','state.db-shm'}|aux,'unclassified Hermes state')
            for n in aux-{'cache'}:
                path=native/n
                require(not path.is_symlink() and (not path.exists() or path.is_file()),'unexpected Hermes lock')
            cache=native/'cache'
            require(not cache.is_symlink() and (not cache.exists() or (cache.is_dir() and
                    all(x.name=='schema_columns.json' and x.is_file() and not x.is_symlink() for x in cache.iterdir()))),'unclassified Hermes cache')
            with contextlib.closing(dbro(src/'p0_store.db')) as pending:
                require(not pending.execute("SELECT 1 FROM tasks WHERE status IN ('PENDING','LEASED') LIMIT 1").fetchone(),'unresolved active P0 work; preserve original profile')
            for n in resources:
                with contextlib.closing(dbro(src/n)) as s,contextlib.closing(sqlite3.connect(stage/n)) as d:
                    s.backup(d);require(d.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'bad database')
            registry=(src/'projects.json').read_bytes();projects=json.loads(registry)
            require(type(projects) is dict and projects and all(isinstance(k,str) and isinstance(v,str) for k,v in projects.items()),'explicit project registry missing')
            (stage/'projects.json').write_bytes(registry)
            for n in ('p0_fixtures','skills.git'):
                if not (src/n).exists():continue
                require(not (src/n).is_symlink(),'linked profile input')
                before=filemap(src/n);shutil.copytree(src/n,stage/n)
                require(filemap(src/n)==before==filemap(stage/n),'private files changed during copy')
            with contextlib.closing(sqlite3.connect(stage/'control.db')) as d:
                d.row_factory=sqlite3.Row;d.execute('PRAGMA secure_delete=ON')
                for table in ('clients','tickets','project_reads','releases'):d.execute('DELETE FROM '+table)
                d.execute('UPDATE lessons SET active=0');d.execute('UPDATE policy SET enabled=0,until=0')
                d.commit();d.execute('VACUUM')
                rows=d.execute("SELECT * FROM turns WHERE status='done' ORDER BY n").fetchall()
                require(rows,'no completed records to prove')
                # Verify every archived identity on the copy, without restoring any reader rights.
                with patch.object(chat,'HOME',stage),chat.open_persistence(chat.profile_scope(home=stage/'hermes'),eager=True) as store,patch.object(chat,'STORE',store,create=True):
                    for row in rows:
                        receipt=json.loads(row['receipt']); msgs={x['message_uid']:x for x in chat.history(row['cid'])}
                        u=msgs.get('u'+row['tid']);a=msgs.get('a'+row['tid'])
                        require(u and a and receipt['conversation']==row['cid'] and receipt['request']==row['tid'] and u['content']==row['question'] and chat.sha(u['content'])==receipt['question_sha256'] and chat.sha(a['content'])==receipt['answer_sha256'],'native receipt mismatch')
                        chat.verify_turn_continuity(row,receipt,u,a)
                for table in ('clients','tickets','project_reads','releases'):
                    require(not d.execute('SELECT 1 FROM '+table+' LIMIT 1').fetchone(),'authority remained in copy')
                require(not (stage/'tailscale_owner').exists() and (stage/'STOP').is_file(),'transport trust or STOP mismatch')
            with contextlib.closing(sqlite3.connect(stage/'p0_store.db')) as d:
                d.execute('UPDATE control SET stopped=1');d.commit()
            require(not out.exists(),'output appeared during copy');stage.rename(out)
            return {'state':'COLD_COPY_VERIFIED_NOT_ACTIVATED','archived_turns':len(rows),'projects':len(projects),'stores':3,'restored_grants':0,'stop':True,'seconds':round(time.monotonic()-t,3)}
    finally:os.umask(oldmask)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source_home',type=Path);p.add_argument('new_output_home',type=Path);a=p.parse_args()
    print(json.dumps(rehearse(a.source_home,a.new_output_home),sort_keys=True))
