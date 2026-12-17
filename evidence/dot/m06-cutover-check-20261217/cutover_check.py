#!/usr/bin/env python3
"""Read-only, offline verification of JARVIS PR #126 at the two pinned trees.
Default: read connector snapshot JSON on stdin (or JSON pieces followed by EOF-DOT).
Reproduction: python3 -ISB cutover_check.py --repo /path/to/existing-copy
No simulated dispatch, live Dott/Oracle action, code import, or writes.
"""
import argparse
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
import urllib.parse
from collections import Counter, defaultdict

BASE = 'f4c015a33d55eaba33e0dae5d721d2738740f29a'
HEAD = '282082a2888d10457f11be44f089ce669499c860'
ROOTS = ('80e23bcac7b82b0347f4ced78dd09a283c449cd6',
         '15792911483b550cda7666131acb96018effe611')
PROFILES = {
    'M01':'m01-plateforme-fiabilite.md', 'M02':'m02-cerveau-operationnel.md',
    'M03':'m03-autonomie-direction.md', 'M04':'m04-missions-recherche.md',
    'M05':'m05-integration-iphone.md', 'M06':'m06-expertise-restauration-performance.md',
}
LEGACY = {
    'Ingénieur transverse':('M01','ingenieur-transverse.md'),
    'Intégrateur fonctionnel (R07)':('M05','r07-integration-fonctionnelle.md'),
    'Expérimentateur intellectuel (R08)':('M04','r08-experimentation-intellectuelle.md'),
    'Ingénieur performance système (R09)':('M06','r09-performance-systeme.md'),
}
CANON = ['AGENTS.md','MANDAT.md','ROADMAP.md','ETAT.md','roles/README.md']
ARCHIVE = ['roles/'+filename for _,filename in LEGACY.values()]
ACTIVE = ['roles/'+filename for filename in PROFILES.values()]
MODIFIED = set(CANON+ARCHIVE)
OLD_DOCS = MODIFIED
NEW_DOCS = MODIFIED | set(ACTIVE) | {'docs/oracle/m02/01_CADRAGE.md'}

class Unverified(ValueError):
    pass

def need(ok, label):
    if not ok:
        raise Unverified(label)

def oid(kind, raw):
    return hashlib.sha1(f'{kind} {len(raw)}\0'.encode() + raw).hexdigest()

def validate_tree(rows, expected_root):
    items = {}
    children = defaultdict(list)
    for path,mode,kind,sha in rows:
        directory,name = posixpath.split(path)
        need(path not in items and bool(path) and not path.startswith('/') and
             not any(bit in ('','..','.') for bit in path.split('/')) and
             '\0' not in path, 'tree-path')
        need((mode,kind) in {('040000','tree'),('100644','blob'),('100755','blob'),
                            ('120000','blob'),('160000','commit')} and re.fullmatch('[a-f0-9]{40}',sha),
             'tree-object')
        items[path] = mode,kind,sha
        children[directory].append((name,mode,kind,sha))
    dirs = {'':expected_root, **{p:h for p,(_,t,h) in items.items() if t == 'tree'}}
    need(children.keys() <= dirs.keys(), 'tree-orphan')
    for path,sha in dirs.items():
        data = bytearray()
        for name,mode,kind,h in sorted(children[path],key=lambda x:x[0].encode()+b'/'*(x[2]=='tree')):
            data.extend(f'{mode.lstrip("0")} {name}\0'.encode() + bytes.fromhex(h))
        need(oid('tree',data)==sha,'tree-hash')
    return items, len(dirs)

def validate_docs(docs, inventory, expected):
    need(docs.keys()==expected,'document-selection')
    for p,s in docs.items():
        need(inventory[p]==('100644','blob',oid('blob',s.encode('utf-8'))),'document-hash')

def file_delta(a,b):
    leaves = lambda x:{p:v for p,v in x.items() if v[1]!='tree'}
    x,y = leaves(a),leaves(b)
    added,deleted=set(y)-set(x),set(x)-set(y)
    modified={p for p in set(x)&set(y) if x[p]!=y[p]}
    need(not deleted and added==set(ACTIVE) and modified==MODIFIED,'unexpected-delta')
    need(all(y[p][:2]==('100644','blob') for p in added | modified),'new-mode')
    return dict(added=sorted(added),modified=sorted(modified),deleted=[])

def lines(s):
    return s.splitlines(keepends=True)

def same_except_one(base,head,n):
    b,a=lines(base),lines(head)
    need(len(a)==len(b) and a[n]!=b[n] and a[:n]==b[:n] and a[n+1:]==b[n+1:],'preserved-text')

def section(s,title):
    parts=s.split('\n## '+title+'\n')
    need(len(parts)==2,'canonical-section')
    return parts[1].split('\n## ',1)[0].strip()

def row_count(s):
    return len(re.findall(r'^\|\s*\w',s,re.M))-1

def heading_anchors(markdown):
    out,c,fence={},Counter(),False
    for line in markdown.splitlines():
        # Scope: ATX headings in the pinned files; local links are not wiki links.
        if line.startswith(('~~~',chr(96)*3)):
            fence=not fence
            continue
        if fence:continue
        m=re.match(r'^#{1,6}\s+(.*?)\s*#*\s*$',line)
        if not m:continue
        t=m[1].lower().strip()
        slug=''.join(c for c in t if c.isalnum() or c in '-_ ').replace(' ','-')
        n=c[slug]; c[slug]+=1
        out[slug+(f'-{n}' if n else '')]=m[1]
    return out

def links(docs, inventory):
    n=0
    anchors=[]
    for src in CANON+ARCHIVE+ACTIVE:
        if src=='ETAT.md': # Entire historic body not a new-link test.
            continue
        for match in re.finditer(r'\]\(([^)]+)\)',docs[src]):
            uri=urllib.parse.urlsplit(match[1])
            if uri.netloc or uri.scheme:continue
            target=posixpath.normpath(posixpath.join(posixpath.dirname(src),urllib.parse.unquote(uri.path))) if uri.path else src
            need(inventory.get(target,('',''))[:2]==('100644','blob'),'local-link')
            n+=1
            if uri.fragment:
                anchor=urllib.parse.unquote(uri.fragment)
                need(target in docs and anchor in heading_anchors(docs[target]),'anchor-link')
                anchors.append([src,target,anchor])
    return n, anchors

def document_contract(base,head,inventory):
    o,a=base['AGENTS.md'],head['AGENTS.md']
    r=head['roles/README.md']
    old=re.findall(r'^\*\*Rotation Dott : 10 rôles exactement\.\*\* ([^.]+)\.',o,re.M)
    need(len(old)==1 and old[0].split(', ')==list(PROFILES)+list(LEGACY),'old-roster')
    need('Rotation Dott : 10' not in a,'active-legacy')
    rs=re.findall(r'^\| (M\d\d) \| \[[^]\n]+\]\(([^)\n]+)\) \| ([^|\n]+) \|$',r,re.M)
    need(row_count(r)==6 and [(x,y) for x,y,z in rs]==list(PROFILES.items()),'new-roster')
    need(all(head['roles/'+f].startswith('# '+role+' — ') for role,f in PROFILES.items()),'profile-header')
    mod=section(a,'Rôles permanents et exécution parallèle sur GitHub — décision du 17 décembre 2026')
    need(row_count(mod)==6 and re.findall(r'^\| (M\d\d) \|',mod,re.M)==list(PROFILES),'agents-roster')
    pmap=list(PROFILES)
    routing=section(a,'Dott et Accélérateur — documentation de bascule, pas activation')
    steps=dict((int(i),t) for i,t in re.findall(r'^([1-4])\. (.+)$',routing,re.M))
    need(list(steps)==[1,2,3,4] and len(re.findall(r'^[1-4]\. ',routing,re.M))==4,'step-number')
    anchors={
        1:('UNKNOWN','réconcilier ses effets','effectivement exclue'),
        2:('Après autorisation opérationnelle explicite','hors effet','→'.join(pmap+[pmap[0]]),
           'alias historiques non lançables','pas de double envoi','fil réservé','réception incertaine',
           'STOP','Si un titulaire travaille, ne pas le relancer'),
        3:('un seul remplacement admissible','bloquer ce seul geste sans rejeu','60 secondes de disponibilité stable',
           'réponse complète et brouillon vide','identité revalidée','Ne pas relayer pour contourner quota'),
        4:('première tournée distincte observée après admission','absence de preuve = UNKNOWN',
           'Un rollback documentaire sans autorisation d’exécution'.replace('’',"'"),'ne réactive aucun ancien fil'),
    }
    for i,frags in anchors.items():
        need(all(fragment in steps[i] for fragment in frags),f'cutover-step-{i}')
    need('n’est ni une réception, ni un déclenchement, ni une activation de Dott'.replace('’',"'") in routing,'no-activation')
    need('pas un déclencheur d’exécution ou un reçu indépendant du modèle employé'.replace('’',"'") in mod
         and 'Un lot = un écrivain' in mod,'work-proof')
    heading='Décisions techniques préservées'
    guard=section(a,heading)
    must=('Aucun STOP levé ; C2 reste STOP/NON_EXECUTED sans levée effective et admission',
          'N4/N5 restent bloqués','Aucune modification du PARK administratif','M02 puis M03')
    need(all(x in guard for x in must),'product-gates')
    for hdr in ['Arbitrage OWNER — accélération DEV, 14 décembre 2026',
                'Clarification OWNER — convergence opérationnelle et intellectuelle en parallèle (14 décembre 2026)',
                'Décision OWNER — ressources dédiées et distribuées (13 décembre 2026, 17:14 CET)']:
        need(section(a,hdr)==section(o,hdr),'protected-section')
    need('PARK sans sources exactes revues et intégrées dans main et consommation réelle dans une mission admissible'
         in head[ACTIVE[-1]],'r09-park')
    for path,n in [('ETAT.md',1),('MANDAT.md',6),('ROADMAP.md',1)]:
        same_except_one(base[path],head[path],n)
    for name,(role,f) in LEGACY.items():
        oldtext,newtext=lines(base['roles/'+f]),lines(head['roles/'+f])
        need(newtext[:2]+newtext[4:]==oldtext,'archive-body')
        need('Référence historique, pas de rôle actif distinct' in newtext[2] and
             f'[{role}]({PROFILES[role]})' in newtext[2] and newtext[3]=='\n','archive-target')
        short = name if name.startswith('Ingénieur transverse') else name[-4:-1]
        pe=next(z for x,y,z in rs if x==role)
        need(pe==role+' + '+short and f'[{short}]({f})' in r,'alias-owner')
        short='Transverse' if short=='Ingénieur transverse' else short
        need(f'{short}→{role}' in lines(head['ETAT.md'])[1],'status-crosswalk')
    need({x:z for x,y,z in rs if x in ('M02','M03')}=={'M02':'M02 seul','M03':'M03 seul'},'dedicated')
    need('ne déclare ni activation Dott, ni réception ou exécution des six agents' in lines(head['ETAT.md'])[1],
         'no-fake-attestation')
    need(len(re.findall(r'^\| L\d\d \|',head['ROADMAP.md'],re.M))==13 and
         re.findall(r'^- INT\d\d ',head['MANDAT.md'],re.M)==[f'- INT{i:02} ' for i in range(1,8)],'product-roster')
    return links(head,inventory)

def tests(old,new,a,b,rows):
    neg = []
    def invalid(name,reason,step):
        try:step()
        except Unverified as e:
            need(str(e)==reason,'unexpected-rejection-'+name+':'+str(e))
            neg.append([name,reason])
        else:raise Unverified('not-rejected-'+name)
    def mutate(name,key,search,repl,reason):
        docs=new|{key:new[key].replace(search,repl,1)}
        need(docs[key]!=new[key],'unactuated-'+name)
        invalid(name,reason,lambda:document_contract(old,docs,b))
    invalid('ancienne-rotation','active-legacy',lambda:document_contract(old,new|{'AGENTS.md':old['AGENTS.md']},b))
    mutate('doublon','roles/README.md','| M06 |','| M05 |','new-roster')
    mutate('alias-archive','roles/r07-integration-fonctionnelle.md','[M05](','[M04](','archive-target')
    mutate('ordre-cycle','AGENTS.md','M05→M06→M01','M06→M05→M01','cutover-step-2')
    mutate('rejeu','AGENTS.md','bloquer ce seul geste sans rejeu','retenter ce geste','cutover-step-3')
    mutate('stop','AGENTS.md','Aucun STOP levé ; C2 reste STOP/NON_EXECUTED','C2 repris','product-gates')
    mutate('qualification','roles/m06-expertise-restauration-performance.md','PARK sans sources exactes','PASS sans sources exactes','r09-park')
    mutate('forged-activation','ETAT.md','ne déclare ni activation Dott, ni réception ou exécution des six agents',
           'déclare activation Dott','no-fake-attestation')
    mutate('lien','roles/README.md','../ROADMAP.md','../ABSENT.md','local-link')
    mutate('ancre','roles/README.md','dott-et-accélérateur--documentation-de-bascule-pas-activation',
           'absent','anchor-link')
    mutate('critère-historique','ROADMAP.md','## Extension de fonctionnalités réutilisables',
           '## Critères remplacés','preserved-text')
    invalid('ancien-mandat-altéré','archive-body',lambda:document_contract(
        old,new|{ARCHIVE[-1]:new[ARCHIVE[-1]]+'\n'},b))
    invalid('code-produit-modifié','unexpected-delta',lambda:file_delta(
        a,b|{'jarvis/core.py':('100644','blob','0'*40)}))
    i=next(i for i,row in enumerate(rows) if row[0]=='tools/check_governance.py')
    bad=rows[:i]+rows[i+1:]
    invalid('entrée-arbre-omise','tree-hash',lambda:validate_tree(bad,ROOTS[1]))
    invalid('document-altéré','document-hash',lambda:validate_docs(
        new|{'AGENTS.md':new['AGENTS.md']+'\n'},b,NEW_DOCS))
    return neg

def cli_snapshot(repo, commit, names):
    def git(*args):
        env=os.environ.copy()
        env.update(GIT_NO_LAZY_FETCH='1',GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0')
        return subprocess.check_output(['git','--no-replace-objects','-c','protocol.allow=never',
                                        '-C',repo,*args],env=env,timeout=15)
    files=[]
    for z in git('ls-tree','-rtz','--full-tree',commit).split(b'\0'):
        if not z:continue
        info,p=z.decode().split('\t',1)
        files.append([p,*info.split(' ')])
    docs={p:git('cat-file','blob',commit+':'+p).decode() for p in names}
    return {'inventory':files,'docs':docs}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--repo',help='local Git copy; never fetches blobs')
    parser.add_argument('--transport',choices=('json','lines'),default='json')
    args=parser.parse_args()
    if args.repo:
        snapshots={k:cli_snapshot(args.repo,v,docs) for k,v,docs in
                   [('base',BASE,OLD_DOCS),('head',HEAD,NEW_DOCS)]}
    elif args.transport=='lines':
        print('READY',flush=True)
        pieces=[]
        for line in sys.stdin:
            if line=='EOF-DOT\n':break
            pieces.append(line[:-1])
        else: raise Unverified('transport-eof')
        snapshots=json.loads(''.join(pieces))
    else:snapshots=json.load(sys.stdin)
    a,atrees=validate_tree(snapshots['base']['inventory'],ROOTS[0])
    b,btrees=validate_tree(snapshots['head']['inventory'],ROOTS[1])
    old,new=snapshots['base']['docs'],snapshots['head']['docs']
    validate_docs(old,a,OLD_DOCS)
    validate_docs(new,b,NEW_DOCS)
    diff=file_delta(a,b)
    count,fragments=document_contract(old,new,b)
    negative=tests(old,new,a,b,snapshots['head']['inventory'])
    report={'scope':'STRUCTURAL_ONLY','base_commit':BASE,'head_commit':HEAD,'root_trees':ROOTS,
            'tree_objects_rehashed':[atrees,btrees],'inventory_entries':[len(a),len(b)],
            'blobs_read_and_rehashed':[len(old),len(new)],'delta':diff,
            'active_profiles':list(PROFILES),'historical_mapping':{x:y[0] for x,y in LEGACY.items()},
            'relative_links':count,'anchors':fragments,'negative_controls':negative,
            'runtime_dispatch':'NOT_TESTED','R09':'PARK','C2':'STOP/NON_EXECUTED'}
    print(json.dumps(report,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
