"""Reproduction of local R2b verdict test, exact helper extracted without native imports."""
import ast, hashlib, os, sqlite3, sys
from pathlib import Path
src=Path(__file__).with_name("native_authenticated_admission_fixture_r2.py").read_text()
node=next(n for n in ast.parse(src).body if isinstance(n,ast.FunctionDef) and n.name=="diagnostic_verdict")
source=ast.get_source_segment(src,node)+"\n"
assert hashlib.sha256(source.encode()).hexdigest()=="e552eb2bb1b7382c6ccaa51eccea1679c4095d971c8ed5cd06a8aaeca6a6ffca"
exec(compile(source,'<candidate>','exec'))
print('PYTHON',sys.version.split()[0], 'SQLITE',sqlite3.sqlite_version,'PID',os.getpid(),'FUNCTION_SHA256',hashlib.sha256(source.encode()).hexdigest())
conn=sqlite3.connect(':memory:'); conn.executescript('CREATE TABLE tasks(status TEXT,current_run_id INTEGER,claim_lock TEXT,claim_expires INTEGER,worker_pid INTEGER); CREATE TABLE task_runs(status TEXT,ended_at INTEGER,claim_expires INTEGER);')
nominal_task=('done',None,None,None,None);nominal_run=('done',1,None)
valid={'done','ready','blocked','triage','review','running'}
def run(name,strict=True,task=nominal_task,run=nominal_run,exit=0,reached=True,requests=1,expected=(True,True,True)):
 with conn:
  conn.execute('DELETE FROM tasks');conn.execute('DELETE FROM task_runs')
  if task is not None:conn.execute('INSERT INTO tasks VALUES (?,?,?,?,?)',task)
  if run is not None:conn.execute('INSERT INTO task_runs VALUES (?,?,?)',run)
 rows=(conn.execute('SELECT * FROM tasks').fetchone(),conn.execute('SELECT * FROM task_runs').fetchone())
 v=diagnostic_verdict(strict,*rows,valid,exit,reached,requests)
 assert tuple(v.values())==(*expected,False),(name,v)
 print(name, v)
run('nominal');run('epoch_unknown',strict=False,expected=(False,True,True));run('still_running_no_peer',task=('running',1,'claim',10,2),run=('running',None,10),exit=1,reached=False,requests=0,expected=(True,False,False));run('no_peer_only',reached=False,requests=0,expected=(True,True,False));run('nonzero_exit_only',exit=1,expected=(True,True,False));run('terminal_missing_run',run=None,expected=(True,False,True));run('run_end_malformed',run=('done','bad',None),expected=(True,False,True));run('run_claim_live',run=('done',1,10),expected=(True,False,True));run('task_claim_live',task=('done',None,'claim',None,None),expected=(True,False,True));run('unknown_status',task=('unknown',None,None,None,None),expected=(True,False,True));run('ready_after_crash',task=('ready',None,None,None,None),run=('crashed',1,None));run('boolean_request_count',requests=True,expected=(True,True,False));print('PASS_SCOPE_M03_R2B_VERDICT_PREDICATE_SQLITE_LOCAL 12/12; no native runtime')
