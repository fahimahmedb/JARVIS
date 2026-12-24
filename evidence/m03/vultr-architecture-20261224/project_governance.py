"""Read-only explicit observations of a versioned project, no scheduler or grants.

Caller binds an existing conversation admission, Git commit and native scope.
All results are advisory, all budgets/capabilities/lineage declared rather than
observed unless source identity explicitly recorded. No model or network.
"""
from __future__ import annotations
import hashlib,json,re
from astra_team import Bid, choose, eligible
from astra_strategy import impact
from portfolio_advice import declared, _pairs, _bad_constant
from local_feed_parser import parse_feed

ABI='JARVIS-M03-PROJECT-GOVERNANCE-1'
MODES={'plan versionné':'PLAN','rôles versionnés':'ROLES','veille git':'WATCH','veille rss':'FEED'}
MAX_BODY=18000

def need(ok):
    if not ok:raise ValueError('unsupported project observation')

def parse(question):
    if not isinstance(question,str):return None
    mat=re.match(r'^\s*(plan versionné|rôles versionnés|veille git|veille rss)[ \t]*:',question,re.IGNORECASE)
    if not mat:return None
    kind=MODES[mat[1].casefold()];path=question[mat.end():].strip()
    need(bool(path) and '\n' not in path and '\r' not in path)
    if kind in ('PLAN','ROLES'):need(path.endswith('.json'))
    if kind=='FEED':need(path.lower().endswith(('.xml','.rss','.atom','.json')))
    return kind,path

def dig(value):return hashlib.sha256(value.encode('utf-8')).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def strict(raw):return json.loads(raw,object_pairs_hook=_pairs,parse_constant=_bad_constant)
def tags(x):
    return type(x) is str and bool(re.fullmatch('[A-Za-z0-9._-]{1,63}',x))

def role_projection(raw):
    d=strict(raw)
    required={'version','work','bids','envelope','reserve','handoff','capacities','reviewer','lineage'}
    need(type(d) is dict and required<=set(d)<=required|{'capacity_scenario'})
    need(tags(d['version']) and type(d['work']) is dict and 1<=len(d['work'])<=6
         and type(d['bids']) is dict and d['work'].keys()==d['bids'].keys()
         and type(d['capacities']) is dict and 1<=len(d['capacities'])<=12
         and all(tags(x) for x in d['capacities']) and type(d['lineage']) is dict
         and len(d['lineage'])<=13 and all(tags(x) for x in d['lineage']))
    work={}; bids={};lineage={}
    for key,v in d['work'].items():
        need(tags(key) and type(v) is list and len(v)==2 and tags(v[0]) and type(v[1]) is list and len(v[1])<=6 and all(tags(a) for a in v[1]))
        work[key]=(v[0],tuple(v[1]));opts=d['bids'][key];need(type(opts) is list and 1<=len(opts)<=4)
        built=[]
        for b in opts:
            need(type(b) is dict and set(b)=={'producer','method','quality_floor','cost','qualified'} and tags(b['producer']) and tags(b['method']) and type(b['cost']) is list)
            built.append(Bid(b['producer'],b['method'],b['quality_floor'],tuple(b['cost']),b['qualified']))
        bids[key]=tuple(built)
    for x,roots in d['lineage'].items():
        need(type(roots) is list and 1<=len(roots)<=8 and len(set(roots))==len(roots) and all(tags(o) for o in roots));lineage[x]=frozenset(roots)
    reviewer=d['reviewer'];need(type(reviewer) is list and len(reviewer)==3 and tags(reviewer[0]) and tags(reviewer[1]) and type(reviewer[2]) is list)
    need(all(type(d[k]) is list and len(d[k])==3 for k in ('envelope','reserve','handoff')))
    result=choose(work,bids,envelope=tuple(d['envelope']),reserve=tuple(d['reserve']),handoff=tuple(d['handoff']),capacities=d['capacities'],reviewer=(reviewer[0],reviewer[1],tuple(reviewer[2])),lineage=lineage,evidence=None,running=True,current=True)
    # No held-out evidence supplied or inferred. Even roles labelled qualified
    # in the plan are inputs, not authority to execute or promote a team.
    need(result.get('execution_authorized') is False and result.get('status')!='CONSIDER_TEAM')
    candidates=None
    if 'capacity_scenario' in d:
        sc=d['capacity_scenario'];need(type(sc) is dict and set(sc)=={'hosts','now','ram','storage','inference'} and type(sc['hosts']) is dict and 1<=len(sc['hosts'])<=8)
        hosts={}
        for name,value in sc['hosts'].items():
            need(tags(name) and (value is None or type(value) is list and len(value)==6 and type(value[0]) is bool and type(value[4]) is bool and type(value[5]) is bool))
            hosts[name]=None if value is None else tuple(value)
        candidates=eligible(hosts,now=sc['now'],ram=sc['ram'],storage=sc['storage'],inference=sc['inference'])
    return dict(result,version=d['version'],scope='DECLARED_ROLE_SCENARIO_NOT_NATIVE_GRANTS',input_sha256=dig(raw),held_out_support=False,qualification_observed=False,resource_authority_observed=False,conditional_hosts=candidates)


def project_graph(data):
    # The original Astra input schema still validates duration/value/etc. This
    # projection stores node identities and declared edges for revision comparison.
    need(type(data) is dict and type(data.get('tasks')) is dict and 1<=len(data['tasks'])<=14 and type(data.get('version')) is str)
    graph={};nodes={};done=[]
    for key,task in data['tasks'].items():
        need(type(key) is str and re.fullmatch('[A-Z][A-Z0-9_]{0,15}',key) and type(task) is dict and set(task)=={'duration','value','depends','available','feasible','done'} and type(task['depends']) is list and type(task['done']) is bool)
        graph[key]=tuple(task['depends']);nodes[key]=dig(canon(task))
        if task['done']:done.append(key)
    impact(graph,())
    scope=dig(canon({k:v for k,v in data.items() if k not in ('tasks','version')}))
    return dict(version=data['version'],graph={k:list(v) for k,v in graph.items()},nodes=nodes,declared_done=sorted(done),constraints_sha256=scope)


def graph_delta(current,prior):
    base=prior['objective_graph'];old,new=base['nodes'],current['nodes']
    removed=set(old)-new.keys();added=set(new)-old.keys();modified={k for k in old.keys()&new.keys() if old[k]!=new[k]}
    old_graph={k:tuple(v) for k,v in base['graph'].items()};new_graph={k:tuple(v) for k,v in current['graph'].items()}
    changed=set(impact(old_graph,removed|modified)['recheck'])&new.keys()
    changed.update(impact(new_graph,added|modified)['recheck'])
    return dict(basis=prior,removed=sorted(removed),added=sorted(added),modified=sorted(modified),recheck=sorted(changed),
                preserve_structure=sorted(new.keys()-changed),declared_done_recheck=sorted(set(current['declared_done'])&changed),
                version_changed=base['version']!=current['version'],constraints_changed=base['constraints_sha256']!=current['constraints_sha256'],execution_authorized=False)


def feed_entries(raw):
    body=raw.strip(); need(body and len(body.encode())<=MAX_BODY and not re.search(r'<!\s*(?:DOCTYPE|ENTITY)',body,re.I))
    if body.startswith('{'):
        data=strict(body);need(type(data) is dict and type(data.get('items')) is list and len(data['items'])<=100)
    else:
        # Upstream parse_xml accepts arbitrary non-feed XML roots; reject them
        # before treating any empty set as an observation of no articles.
        from xml.etree.ElementTree import fromstring
        root=fromstring(body);need(root.tag.rsplit('}',1)[-1].lower() in {'rss','rdf','feed'})
    feed=parse_feed(body.encode());entries=feed.get('entries');need(type(entries) is list and len(entries)<=100)
    # Exact normalized entry content hash, no URL opened; duplicate and reordered
    # items do not create a new logical delta. Changes to normalized content do.
    return sorted({dig(canon(x)) for x in entries})

def basis_for(receipt, cid, tid, project, commit, receipt_sha):
    view=receipt['project_governance'];src=view['source'];data=view['data']
    need(view['schema']==ABI and view['mode'] in ('PLAN','WATCH','FEED') and view['status']!='UNAVAILABLE' and view['execution_authorized'] is False
         and src['project']==project and src['commit']==commit and receipt['conversation']==cid and receipt['request']==tid)
    answer=dict(cid=cid,tid=tid,commit=commit,receipt_sha256=receipt_sha,project=project,mode=view['mode'],path=view['path'],blob_sha256=src['blob_sha256'],entry_digests=data.get('entry_digests',[]))
    if view['mode']=='PLAN':
        need(type(data.get('objective_graph')) is dict);answer['objective_graph']=data['objective_graph']
    return answer

def observe(kind,path,src,basis):
    """Consume only full original bounded Git text and an optional checked prior native receipt."""
    view=dict(schema=ABI,mode=kind,path=path,scope='VERSIONED_GIT_OBSERVATION_NOT_EXECUTION_AUTHORITY',execution_authorized=False,model_calls=0,
              source={k:src[k] for k in ('project','commit','path','blob_oid','blob_sha256','slice_sha256')},data={})
    body=src['text']; need(type(body) is str and len(body.encode())<=MAX_BODY and src['start_line']==1 and src['end_line']==src['total_lines'])
    if kind=='PLAN':
        # Exactly the existing bounded Astra /plan schema, but source anchored
        # to Git. The resulting data remain estimates and declared completion.
        text,info=declared('/plan '+body)
        graph=None;delta=None
        # When even the input schema is unknown, do not manufacture a graph.
        if "version" in info['planning']:
            data=strict(body);graph=project_graph(data)
            if basis is not None:
                need((basis['project'],basis['mode'],basis['path'])==(src['project'],kind,path))
                delta=graph_delta(graph,basis)
                reconciling=set(delta['declared_done_recheck'])
                if reconciling:
                    # Changed, previously completed declarations are not sunk
                    # facts. Reuse Astra's existing uncertainty path; unrelated
                    # nodes remain eligible for this *advisory* calculation.
                    amended=dict(data,uncertain=sorted(set(data.get('uncertain',[]))|reconciling))
                    # Keep the original declared input hash separately from the
                    # effective input used by the bounded solver.
                    text,info=declared('/plan '+canon(amended))
        info=dict(info,declared_input_sha256=dig('/plan '+body),objective_graph=graph,graph_delta=delta)
        view.update(status=info['planning']['status'],data=info)
        return text+' [1]',view
    if kind=='ROLES':
        result=role_projection(body);view.update(status=result['status'],data=result)
        return ('Scénario de rôles versionné [1] : '+result['status']+'. Capacités et filiation déclarées, aucune habilitation ni indépendance observée; aucun travail délégué.'),view
    need(kind in ('WATCH','FEED'))
    entries=feed_entries(body) if kind=='FEED' else []
    data=dict(entry_digests=entries,entries_count=len(entries),basis=None,new_entries_count=None,removed_entries_count=None,changed=None)
    if basis is None:
        status='BASELINE_ONLY'
    else:
        need(basis['project']==src['project'] and basis['path']==path and basis['mode']==kind)
        data['basis']=basis
        if kind=='FEED':
            previous=set(basis['entry_digests']);fresh=set(entries)
            data.update(new_entries_count=len(fresh-previous),removed_entries_count=len(previous-fresh),changed=fresh!=previous)
        else:data['changed']=src['blob_sha256']!=basis['blob_sha256']
        status='CHANGED' if data['changed'] else 'UNCHANGED'
    view.update(status=status,data=data)
    return ('Observation de la source Git [1] : '+status+'. '+('Aucun reçu de référence concordant dans le fil. ' if basis is None else '')+'Aucune URL visitée, aucun abonnement ni alerte créé, aucun appel IA.'),view

def valid_archive(view,kind,path,project,commit,sources):
    """Structural receipt check only; no source/model fetch and no solve/readback rerun."""
    try:
        need(type(view) is dict and view['schema']==ABI and (view['mode'],view['path'])==(kind,path) and view['execution_authorized'] is False and type(view['model_calls']) is int and view['model_calls']==0)
        need(view['scope']=='VERSIONED_GIT_OBSERVATION_NOT_EXECUTION_AUTHORITY')
        if view['status']=='UNAVAILABLE':need(view.get('source') is None and view.get('data')=={} and not sources);return True
        need(len(sources)==1 and isinstance(view['source'],dict))
        src=view['source'];native=sources[0]
        need((src['project'],src['commit'],src['path'])==(project,commit,path) and all(src[k]==native[k] for k in ('commit','path','blob_oid','blob_sha256','slice_sha256')))
        need(type(view['data']) is dict)
        if kind=='PLAN':
            d=view['data'];need(d['execution_authorized'] is False and d['planning']['status']==view['status'] and re.fullmatch('[0-9a-f]{64}',d['declared_input_sha256']))
            if d['graph_delta'] is not None:
                delta=d['graph_delta'];need(type(delta) is dict and delta['execution_authorized'] is False and type(delta['basis']) is dict and delta['basis']['project']==project and delta['basis']['mode']==kind and delta['basis']['path']==path)
                # Structural verification only; the original solver and graph
                # comparison are not run again on a readback.
                graph=d['objective_graph'];need(type(graph) is dict and type(graph['nodes']) is dict)
                active=set(graph['nodes']);recheck=set(delta['recheck']);kept=set(delta['preserve_structure'])
                need(not recheck&kept and recheck|kept==active and set(delta['declared_done_recheck'])==recheck&set(graph['declared_done']))
        elif kind=='ROLES':need(view['data']['execution_authorized'] is False and view['data']['held_out_support'] is False and view['data']['qualification_observed'] is False and view['data']['resource_authority_observed'] is False and view['data']['status']==view['status']!='CONSIDER_TEAM')
        else:
            d=view['data'];need(view['status'] in {'BASELINE_ONLY','CHANGED','UNCHANGED'} and isinstance(d['entry_digests'],list) and len(d['entry_digests'])<=100 and len(set(d['entry_digests']))==len(d['entry_digests']) and all(type(x) is str and re.fullmatch('[0-9a-f]{64}',x) for x in d['entry_digests']))
            need(d['entries_count']==len(d['entry_digests']) and (kind=='FEED' or not d['entry_digests']))
            base=d['basis']
            if view['status']=='BASELINE_ONLY':
                need(base is None and d['changed'] is None and d['new_entries_count'] is d['removed_entries_count'] is None)
            else:
                need(type(base) is dict and (base['project'],base['mode'],base['path'])==(project,kind,path))
                need(all(type(base[k]) is str and re.fullmatch('[0-9a-f]{'+str(n)+'}',base[k]) for k,n in (('cid',32),('tid',32),('commit',40),('receipt_sha256',64),('blob_sha256',64))))
                if kind=='FEED':
                    prev=base['entry_digests'];need(type(prev) is list and len(prev)<=100 and len(prev)==len(set(prev)) and all(type(x) is str and re.fullmatch('[0-9a-f]{64}',x) for x in prev))
                    old_entries,new_entries=set(prev),set(d['entry_digests']);changed=old_entries!=new_entries
                    need((d['new_entries_count'],d['removed_entries_count'])==(len(new_entries-old_entries),len(old_entries-new_entries)))
                else:
                    need(base['entry_digests']==[] and d['new_entries_count'] is d['removed_entries_count'] is None);changed=src['blob_sha256']!=base['blob_sha256']
                need(d['changed'] is changed and view['status']==('CHANGED' if changed else 'UNCHANGED'))
        return True
    except (ValueError,TypeError,KeyError,AttributeError):return False
