"""Typed read-only tools for a trusted synthetic pilot caller."""
from __future__ import annotations
import ast
import time
from dataclasses import dataclass
from .core import Store, Refusal, SAFE_NAME, canonical, digest, observe
from .memory import GitMemory, DocumentGrant, HEX40, HEX64
from .pilot import Workspace, synthetic_id
TOOL_NAMES=frozenset({"git.manifest","git.source","python.syntax","task.verify","project.status"})
DOCUMENT_TOOL="git.document"
# Explicit opt-in; legacy TOOL_NAMES grants do not gain document access.
SUPPORTED_TOOLS=TOOL_NAMES | {DOCUMENT_TOOL}
ROLES=frozenset({"coordinateur","ba","architecte","builder","qa","researcher","assistant","reviewer"})

@dataclass(frozen=True)
class Grant:
    role:str
    projects:frozenset[str]
    tools:frozenset[str]
    def __post_init__(self):
        if self.role not in ROLES or not isinstance(self.projects,frozenset) or not self.projects or not all(synthetic_id(x) for x in self.projects) or not isinstance(self.tools,frozenset) or not self.tools<=SUPPORTED_TOOLS:
            raise Refusal("INVALID_TOOL_GRANT")

class ToolBroker:
    def __init__(self,workspace:Workspace,grant:Grant,*,document_grants=()):
        self.workspace=workspace
        self.grant=grant
        if (type(document_grants) is not tuple
                or any(type(g) is not DocumentGrant or g.project not in grant.projects for g in document_grants)
                or len({g.project for g in document_grants})!=len(document_grants)
                or bool(document_grants)!=(DOCUMENT_TOOL in grant.tools)):
            raise Refusal("INVALID_DOCUMENT_GRANT_BINDING")
        self._document_grants=document_grants

    def _assert_document_running(self, project):
        # Synthetic Store only; future native runtime must supply its own effective STOP guard.
        with Store(self.workspace.db,self.workspace.cache) as store:
            state=store.status()
        p=next((x for x in state["projects"] if x["id"]==project),None)
        if p is None:
            raise Refusal("DOCUMENT_PROJECT_STATE_UNKNOWN")
        if state["global_stop"] or p["stopped"]:
            raise Refusal("DOCUMENT_PROJECT_STOPPED")

    def _document_page(self, project, repo, args):
        grant=next((g for g in self._document_grants if g.project==project),None)
        index=args["index"]
        if grant is None or args["commit"]!=grant.commit or type(index) is not int or index<0:
            raise Refusal("DOCUMENT_SCOPE_OR_INDEX_MISMATCH")
        self._assert_document_running(project)
        doc=GitMemory(self.workspace.repos,repo,project).read_document(grant,args["path"])
        count=len(doc.segments)
        if count==0 and index==0:
            start,end,content=0,0,""
        elif index<count:
            seg=doc.segments[index]
            start,end,content=seg.start,seg.end,seg.text
        else:
            raise Refusal("DOCUMENT_SCOPE_OR_INDEX_MISMATCH")
        self._assert_document_running(project)
        return {"commit":doc.commit,"path":doc.path,"source_blob":doc.blob,
                "source_sha256":doc.sha256,"source_bytes":doc.size,
                "segment_count":count,"index":index,"start":start,"end":end,
                "segment_sha256":digest(content.encode("utf-8")),"text":content}
    def invoke(self,request):
        if not isinstance(request,dict) or set(request)!={"tool","project","args"}:
            raise Refusal("INVALID_TOOL_REQUEST")
        tool,project,args=request["tool"],request["project"],request["args"]
        if not isinstance(tool,str) or tool not in SUPPORTED_TOOLS or tool not in self.grant.tools or not isinstance(project,str) or project not in self.grant.projects:
            raise Refusal("TOOL_OR_PROJECT_NOT_GRANTED")
        if not isinstance(args,dict):
            raise Refusal("INVALID_TOOL_ARGS")
        catalog={p["project"]:p["repo"] for p in self.workspace.catalog()}
        if project not in catalog:
            raise Refusal("PROJECT_NOT_ADMITTED")
        expected={"git.manifest":set(),"git.source":{"name","commit"},"python.syntax":{"name","commit"},"task.verify":{"task_id"},"project.status":set(),DOCUMENT_TOOL:{"path","commit","index"}}[tool]
        if set(args)!=expected:
            raise Refusal("INVALID_TOOL_ARGS")
        if tool==DOCUMENT_TOOL:
            result=self._document_page(project,catalog[project],args)
        elif tool.startswith("git.") or tool=="python.syntax":
            snap=GitMemory(self.workspace.repos,catalog[project],project).snapshot()
            base={"commit":snap.commit,"manifest_blob":snap.manifest_blob}
            if tool=="git.manifest":
                result={**base,"tasks":[{"contract":s.spec,"source_blob":s.blob} for s in snap.tasks]}
            else:
                name,commit=args["name"],args["commit"]
                if not isinstance(name,str) or not SAFE_NAME.fullmatch(name) or not isinstance(commit,str) or not HEX40.fullmatch(commit) or commit!=snap.commit:
                    raise Refusal("SOURCE_SCOPE_OR_HEAD_MISMATCH")
                source=next((s for s in snap.tasks if s.spec["name"]==name),None)
                if source is None or len(source.data)>16384:
                    raise Refusal("SOURCE_NOT_DECLARED_OR_TOO_LARGE")
                try: content=source.data.decode("utf-8")
                except UnicodeError as exc: raise Refusal("SOURCE_NOT_UTF8") from exc
                result={**base,"source_blob":source.blob,"source_sha256":digest(source.data),"source_name":name}
                if tool=="git.source":
                    result["text"]=content
                else:
                    if not name.endswith(".py"):
                        raise Refusal("PYTHON_SOURCE_REQUIRED")
                    try:
                        ast.parse(content,filename=name,mode="exec")
                        result["syntax"]="VALID"
                    except (SyntaxError,ValueError,RecursionError) as exc:
                        result.update(syntax="INVALID",line=getattr(exc,"lineno",None))
        else:
            with Store(self.workspace.db,self.workspace.cache) as store:
                snapshot=store.status()
                tasks=[t for t in snapshot["tasks"] if t["project"]==project]
                if tool=="project.status":
                    result={"global_stop":snapshot["global_stop"],"tasks":tasks,
                            "receipts":[r for r in snapshot["receipts"] if r["task_id"] in {t["id"] for t in tasks}]}
                else:
                    ident=args["task_id"]
                    if not isinstance(ident,str) or not HEX64.fullmatch(ident):
                        raise Refusal("INVALID_TASK_ID")
                    task=next((t for t in tasks if t["id"]==ident),None)
                    if task is None:
                        raise Refusal("TASK_NOT_IN_GRANTED_PROJECT")
                    observed=observe(store.fixtures,task["op"],task["input"])
                    result={"task_id":ident,"task_status":task["status"],"origin":store.provenance(ident),
                            "observation":observed,"verification":"MATCH" if observed["source_sha256"]==task["source_sha"] and canonical(observed["result"])==task["expected"] else "MISMATCH"}
        return {"tool":tool,"project":project,"role":self.grant.role,
                "request_sha256":digest(canonical(request).encode()),"result_sha256":digest(canonical(result).encode()),
                "observed_at":time.time(),"result":result}
