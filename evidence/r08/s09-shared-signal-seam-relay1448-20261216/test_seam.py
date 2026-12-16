from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import sqlite3
import tempfile
from copy import deepcopy
from hashlib import sha256
from source import Read,Outcome,premortem,impact
from m03_risk_handoff import project_risks
from guard import checked_delayed as old
from candidate import checked_delayed as new

root=Path(__file__).resolve().parent
flags=dict(as_of=5,frozen=True,independent=True)
defs={k:(k,'S' if k!='C' else 'T','consequence','mitigate',3,k!='B') for k in ('A','B','C')}
outcomes={k:Outcome(k!='C',4 if k!='C' else None,5,False,False,0) for k in defs}
with tempfile.TemporaryDirectory(dir=root) as tmp:
    p=Path(tmp)/'fixture.sqlite'
    con=sqlite3.connect(p)
    con.executescript((root/'schema.sql').read_text())
    con.executemany('INSERT INTO tasks(id,title,status,created_at,project_id,tenant) VALUES(?,?,?,?,?,?)',[(k,k,s,0,'fixture','fixture') for k,s in [('A','done'),('B','ready'),('C','todo')]])
    con.execute('INSERT INTO task_links(parent_id,child_id) VALUES(?,?)',('A','B'))
    con.commit();con.close()
    before=p.read_bytes()
    con=sqlite3.connect(p.as_uri()+'?mode=ro',uri=True)
    con.execute('PRAGMA query_only=ON');con.execute('BEGIN')
    def produce(now,observed,running=True):
        return project_risks(con,project_id='fixture',tenant='fixture',scope_attested=True,snapshot_current=True,changed=(),impact_fn=impact,risks=defs,observed=observed,now=now,risk_attested=True,running=running,premortem_fn=premortem)
    observations=({'S':False},{'S':True,'T':True},{'T':False})
    reads=tuple(Read(i,f'snapshot-{i}',produce(i,o)) for i,o in enumerate(observations,1))
    for r,o in zip(reads,observations):
        report=r.report
        assert report['status']=='DEV_GRAPH_ONLY' and report['risk_status']=='DEV_RISK_ADVICE_ONLY'
        assert report['graph']=={'A':(),'B':('A',),'C':()} and report['graph_complete_within_scope'] is True
        assert report['execution_authorized'] is False
        for k,row in report['risk_by_id'].items():
            assert row['signal_observed'] is o.get(defs[k][1])
            assert row['impact_status']=='SCOPED_GRAPH_ONLY' and row['execution_authorized'] is False
    assert [reads[1].report['risk_by_id'][k]['status'] for k in defs]==['ALERT','REVIEW','ALERT']
    print('producer calls=3/3; scoped graph, shared signals, different statuses, missing None, no authority PASS')
    args=(reads,defs,outcomes);saved=deepcopy(args)
    result=new(*args,**flags)
    assert result==old(*args,**flags) and result['status']=='DESCRIPTIVE'
    counts=result['diagnostics']['counts'];assert counts['missed_risk']==0 and counts['false_alarm']==1
    assert args==saved
    print('genuine parity PASS; missed_risk=0 false_alarm=1 inputs unchanged')
    partial=(reads,defs,{k:v for k,v in outcomes.items() if k!='C'})
    assert new(*partial,**flags)==old(*partial,**flags) and new(*partial,**flags)['status']=='CENSORED'
    print('censoring parity PASS')
    bad=deepcopy(reads);bad[1].report['risk_by_id']['B'].update(signal_observed=False,status='WATCH')
    saved_bad=deepcopy(bad)
    bad_old=old(bad,defs,outcomes,**flags);bad_new=new(bad,defs,outcomes,**flags)
    assert bad_old['status']=='DESCRIPTIVE' and bad_old['diagnostics']['counts']['missed_risk']==1
    assert bad_new==dict(status='UNKNOWN',execution_authorized=False,promotion=False) and bad==saved_bad
    print('contradiction in copied report: prior DESCRIPTIVE missed_risk=1; candidate UNKNOWN no metrics PASS')
    stop=Read(4,'snapshot-stop',produce(4,{},False));assert stop.report['status']=='STOP'
    assert new(bad+(stop,),defs,outcomes,**flags)==old(bad+(stop,),defs,outcomes,**flags)
    assert new(bad+(stop,),defs,outcomes,**flags)['status']=='STOP'
    print('producer STOP precedence PASS')
    assert con.in_transaction and con.execute('PRAGMA query_only').fetchone()==(1,)
    con.close();assert p.read_bytes()==before
    print('read-only transaction and byte-identical database PASS sha256='+sha256(before).hexdigest())
print('Python',sys.version.split()[0],'SQLite',sqlite3.sqlite_version)
print('PASS_SCOPE_R08_S09_SHARED_SIGNAL_SEAM_DEV')
