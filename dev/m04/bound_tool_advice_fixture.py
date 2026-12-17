"""An explicitly different, evidence-bearing L06 DEV fixture, never the real plan."""
from dev.m04.bound_tool_advice import CHALLENGE,DELIVERY,LOG,PREFIX,SFD,TOOLS
from dev.m04.l06_representative_fixture import TERMS
from dev.m04.run_dossier import material,PATHS,SIZES,_prepare
from jarvis.core import canonical,digest

OTHER_TOOLS={
    "manifest_failed":("git.manifest","FAIL"),
    "syntax_missing":("python.syntax",None),
    "verify_failed":("task.verify","FAIL"),
    "project_conflict":("project.status","CONTRADICTION"),
    "project_conflict_and_verify_failed":("project.status","CONTRADICTION"),
    "manifest_same_execution_disagrees":("git.manifest","IDENTITY_CONTRADICTION"),
}


def make(root, *, mode="nominal"):
    if mode not in ("nominal","contradiction","copy","missing","missing_one_requirement",
                     "missing_with_duplicate","missing_with_malformed_card",
                     "one_archived_failure","one_archived_test_missing",*OTHER_TOOLS):
        raise ValueError("fixture mode")
    raw=material()
    sections={
        SFD:[dict(stage="PLAN",tool=t,value="SPECIFIE") for t in TOOLS],
        DELIVERY:[dict(stage="DELIVERY",tool=t,value="DECLARATION_DU_LOT") for t in TOOLS],
        LOG:[dict(stage="TEST",tool=t,value="PASS",execution="journal_fixture") for t in TOOLS],
    }
    if mode in ("contradiction","copy"):
        sections[CHALLENGE]=[dict(stage="TEST",tool="git.source",
            value="FAIL" if mode=="contradiction" else "PASS",
            execution="reprise_autre" if mode=="contradiction" else "journal_fixture")]
    if mode=="missing":
        del sections[SFD]
    if mode in ("missing_one_requirement","missing_with_duplicate","missing_with_malformed_card"):
        # Full same-size SFD, only one admitted semantic marker is absent.
        sections[SFD]=[r for r in sections[SFD] if r["tool"]!="git.source"]
    if mode=="missing_with_duplicate":
        sections[DELIVERY][-1]=sections[DELIVERY][-2].copy()
    if mode=="missing_with_malformed_card":
        sections[SFD][-1]["value"]="INVALID_CARD"
    if mode=="one_archived_failure":
        next(x for x in sections[LOG] if x["tool"]=="git.source")["value"]="FAIL"
    if mode=="one_archived_test_missing":
        sections[LOG]=[x for x in sections[LOG] if x["tool"]!="git.source"]
    if mode in OTHER_TOOLS:
        tool,change=OTHER_TOOLS[mode]
        if change in ("CONTRADICTION","IDENTITY_CONTRADICTION"):
            execution="journal_fixture" if change=="IDENTITY_CONTRADICTION" else "retest_other_tool"
            sections[CHALLENGE]=[dict(stage="TEST",tool=tool,value="FAIL",execution=execution)]
        elif change=="FAIL":
            next(x for x in sections[LOG] if x["tool"]==tool)["value"]="FAIL"
        else:
            sections[LOG]=[x for x in sections[LOG] if x["tool"]!=tool]
        if mode=="project_conflict_and_verify_failed":
            next(x for x in sections[LOG] if x["tool"]=="task.verify")["value"]="FAIL"
    for path,rows in sections.items():
        new=b"".join(PREFIX+canonical(r).encode()+b"\n" for r in rows)
        if path==CHALLENGE:
            # Keep the same single requested literal as the original synthetic
            # ETAT marker; the decision must change without changing counters.
            new+=b"L06 texte fictif sans autorite.\n"
        size=SIZES[PATHS.index(path)]
        if len(new)>size:
            raise ValueError("fixture marker exceeds planned size")
        raw[path]=new+b" "*(size-len(new))
    repo,commit,rows=_prepare(root,raw)
    request=dict(owner="fixture-owner",recipient="fixture-recipient",repository="fixture/l06-advice",commit=commit,
                 task_id=digest(canonical([mode,commit]).encode()),
                 files=[dict(path=x["path"],blob_oid=x["blob_oid"],sha256=x["sha256"],terms=list(terms))
                        for x,terms in zip(rows,TERMS,strict=True)])
    return repo,request,tuple(map(len,raw.values()))
