"""Synthetic L06-sized request for the already authenticated M03 queue API."""
from jarvis.core import canonical,digest
from .run_dossier import material,PATHS,SIZES,_prepare

# Historical plan dimensions and search literals, never real file bytes.
TERMS=(
    ("qualification","outils"),("L06","qualification"),("L06","qualification"),("qualification","outils"),
    ("L06A","L06B","ToolBroker","task.verify"),("L06A","L06B","qualification L11"),
    ("test_grants_and_schema","test_syntax_does_not_execute","Ran 5 tests","OK"),
)


def make_request(root, *, owner="fixture-owner", recipient="fixture-recipient", repository="fixture/l06", sizes=SIZES):
    original=material()
    values={}
    for path, target in zip(PATHS,sizes,strict=True):
        if target==len(original[path]):
            values[path]=original[path]
        else:
            # Newly GENERATED complete boundary-case document, not a truncated existing piece.
            line=b"Fixture for the boundary; L06 qualification.\n"
            assert target>=len(line)
            values[path]=line+b" "*(target-len(line))
    repo,commit,rows=_prepare(root,values)
    request=dict(owner=owner,repository=repository,commit=commit,task_id="b"*64,recipient=recipient,
                 files=[dict(path=x["path"],blob_oid=x["blob_oid"],sha256=x["sha256"],terms=list(terms))
                        for x,terms in zip(rows,TERMS,strict=True)])
    return repo,request,values


def fixture_lease(request):
    return dict(task_id=request["task_id"],generation=1,attempt_count=1,
                request_sha256=digest(canonical(request).encode()),lease_id="local-fixture-lease")


def oracle_counts(request, values):
    out=dict(documents=len(values),queries=0,matched_terms=0,distinct_matched_lines=0,total_occurrences=0)
    for entry in request["files"]:
        lines=values[entry["path"]].split(b"\n")
        terms=[x.encode() for x in entry["terms"]]
        out["queries"]+=len(terms)
        out["matched_terms"]+=sum(any(t in ln for ln in lines) for t in terms)
        out["distinct_matched_lines"]+=sum(any(t in ln for t in terms) for ln in lines)
        out["total_occurrences"]+=sum(ln.count(t) for ln in lines for t in terms)
    return out
