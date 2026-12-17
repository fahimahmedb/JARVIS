"""M04: recognize a closed document profile, not instructions or arbitrary prose.

The exact native loader has already verified the full source and its scope.
This only routes documented statements into the existing evidence cards.
"""
from __future__ import annotations

import re

from dev.m04.l06_tool_advice import TOOLS as REVIEWED_REQUIREMENTS

PROFILE="SYNTHETIC_L06_DOCUMENT_FORMATS_V1"
HEADINGS={"PLAN":"# Spécification L06","DELIVERY":"# Dossier de livraison L06","TEST":"# Journal de recette"}
TABLE=("| Outil | Exigence |","| --- | --- |")
PASS_FAIL={"PASSED":"PASS","FAILED":"FAIL"}


def records(path, raw):
    from dev.m04.bound_tool_advice import ROLES, need
    if path not in ROLES:
        return []
    ref,kind=ROLES[path]
    lines=raw.decode("utf-8").split("\n")
    if not lines or lines[0]!=HEADINGS[kind]:
        # A mention, a pasted example or an unrecognized format isn't evidence.
        return []
    if kind=="PLAN":
        need(tuple(lines[1:3])==TABLE)
        i=3
    elif kind=="TEST":
        match=re.fullmatch(r"Run: ([a-z0-9_]{1,48})",lines[1] if len(lines)>1 else "")
        need(match is not None)
        execution=match[1]
        i=2
    else:
        i=1
    expected_names={name.replace(".","_"):name for name in REVIEWED_REQUIREMENTS}
    out=[]
    while i<len(lines) and lines[i]:
        line=lines[i]
        need(len(line)<=768 and len(out)<10)
        if kind=="PLAN":
            match=re.fullmatch(r"\| `([a-z.]+)` \| (.+) \|",line)
            need(match is not None and match[1] in REVIEWED_REQUIREMENTS
                 and match[2]==REVIEWED_REQUIREMENTS[match[1]][0])
            row=dict(stage="PLAN",tool=match[1],value="SPECIFIE")
        elif kind=="DELIVERY":
            match=re.fullmatch(r"- `([a-z.]+)` : déclaré livré dans le lot\.",line)
            need(match is not None and match[1] in REVIEWED_REQUIREMENTS)
            row=dict(stage="DELIVERY",tool=match[1],value="DECLARATION_DU_LOT")
        else:
            match=re.fullmatch(r"tests/test_l06_doc\.py::test_([a-z_]+) (PASSED|FAILED)",line)
            need(match is not None and match[1] in expected_names)
            row=dict(stage="TEST",tool=expected_names[match[1]],value=PASS_FAIL[match[2]],execution=execution)
        out.append((row,dict(source=ref,ligne=i+1)))
        i+=1
    # A blank line closes the fixed block. Examples elsewhere are not routed.
    need(i<len(lines))
    return out
