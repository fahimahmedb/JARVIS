"""Build a reversible standalone patch against the pinned Astra II strategy.
Reuses the III R09/M03 substrate as the fallback. No runtime imports added.
"""
import difflib
from pathlib import Path
import sys
import types

sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
import opportunity as prior


def build(condition="len(eligible) >= 8"):
    original, src = prior.build(True,True)
    lo = src.index("    # This additional digest")
    hi = src.index("    result = dict(scope=identity",lo)
    digest=src[lo:hi]
    src=prior.change(src,digest,"")
    anchor="    # All serial orders of the same subset"
    branch = (digest + f"    if {condition}:\n"
              "        return _sliced(bit, eligible, done, conflicts, bonus, need, due, start,\n"
              "                       budget - reserve, identity)\n")
    src=prior.change(src,anchor,branch+anchor)
    helpers=(lab.ROOT/"astra4/planes.py").read_text()
    return original,src+"\n\n"+helpers[helpers.index("def _columns"):]


def variant(mode="hybrid"):
    if mode=="original":
        return prior.variant(False,False)
    if mode=="ranked":
        return prior.variant(True,True)
    condition={"always":"True","hybrid":"len(eligible) >= 8"}[mode]
    name="planes_"+mode
    if name not in sys.modules:
        package=types.ModuleType(name)
        package.__path__=[]
        sys.modules[name]=package
        package.strategy=lab.module(name+".strategy",build(condition)[1].encode())
        package.board=lab.module(name+".board",lab.verify((prior.ROOT/"board.py").read_bytes(),
                                                         prior.BOARD))
    return sys.modules[name]


def patch():
    path="research/astra-intelligence/phase2/astra2/strategy.py"
    a,b=build()
    diff=difflib.unified_diff(a.splitlines(True),b.splitlines(True),"a/"+path,"b/"+path)
    return "".join("\n" if line==" \n" else line for line in diff)


if __name__=="__main__":
    sys.stdout.write(patch())
