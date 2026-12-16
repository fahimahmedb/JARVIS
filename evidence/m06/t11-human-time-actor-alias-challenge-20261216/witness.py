import ast
import base64
import gzip
import hashlib
import json
from pathlib import Path

B64 = """H4sIAAAAAAAC/71ZbXPaSBL+KxP2g2FX1gnj+IVEV0VsvKHWARcmSaWMSyXQgLUWI1YjbLMp//d7ekYSkgAbb90drsLSvPT069Pdw8/Kox8LLqU5X1aalaH6+2I12KBeZ+ftb2wczuZu5MZhtD8OhVzM5rEfCjbxn+JFxA0mQhZxN2B3i5kr2Iy7EsMzLmJT0xoKfzYPo5jdufIu8EfZu1zK7Hkh/DjmMh6KSRTO2NyNaSlLZq/wmsyMw/kyHfY4n9P7UAzFde9r/6zNbLa3t+fxCVj6a+FHvAqWPZ8YNohLGQp7WFmIiM8jLsGjOwr4sFJrDgXDx59Amphle5Jh+kSuLzn75gYL3o6iMKpqajU6eyjoROFCH25QfUqpRRwDgsXLOccg8yXzRcxc4TGLfbTZE33VrV9/PV3RCNwRf5GCjKOUAgu4oFFQOXh/pEZHYYjdJhb582otxxtUJ2KfR9VQGU+mB2gLtYIAMoeR50MGLlkY+VAN99idP73j0b4v90cc5onYaMniO87GbhDwyGTdkEwR+GM/Zo8ci2OZGV3zr42gBEiPJjE8f6w1USf2SZBsVotT0wQE07OCP8VVP14JYD6QJSSErNWKZ61MpmgL+mocrEbpVLCfW0cfrfj7mppW7D4oRuPFPOBqkNjAmE0kUxol007CCFb1BXuoFanTxL3BHmguFQDSzMD/amHyWCuYXsLPuZdj9n71uBPVxKVdsaw+snc2VqfMP7F/22ypmTbwACp/w20eQbFWU8OPecqZwjM26Q/RlvrY1I9HQTiqem7slhw4iXxT3rn16mRYoXXsJ2lULX4eDq1hxeRiHHq8WvtNDZp3/Mnzp8AEEseVkiPi0zN0tGc7ajai+rDu1iejU68+mdRHltuonx4fNQ7qDZd7J42Jd9w4bIz5yfsGOec8gr2qw8pVp+v0/hhWjG2EjUmwkHf2IFpwcMGf+LhKeOgHPFlqDCsu4s3dT0Nsnz+NeTSPAaegO6zQHiCMMQV5N5BJWP7CBu3rAet1L380KaSALW7EGdycRwLWWTJ3Ed+FEYJQLgUWxP6YSU7IJA1tURYtcOCMwzO9KY8MIsoffA+8cxZO2DgIx/csjhYyNlJY9hKUpn0G4hxU5lE4DyVmxneumHIWhzTkLRCg8xChvTSH4qw1aP/e63fa1/ZPWA/wMPHFVIknF3MePfgSPqLe4SY+7Je+ZrCyGogiPtavz4Dts95V24YloMI/MR5Gy/261pt44EE458mr5iV5SRSB5/p7y0oUSijmEgW5R//9B54q7AMLH3gUuPM5uKZIBccwBSkpFFxvUuofhwuFeyFUaBLNDjx7zvFFwJ3QVjp3PU+a7AyuEPCYADHmU4JNyWbQNxuRKTUwwpTQEZ65Z+pAgcKQOZyEuepqr8Fgcf9vZJVVPlIQs1qisIbMrxAUbEse56ff2Stb5bOXjsMuxNWDo6Wj5LF/PusBiveVZhD3K6JZ6DcLsKI4y7ZkjAW+jJtF+Fs7PT2QP5BicVhGprQzPUYtzI7QoIz9hCB66p3dKG3derBKAiS7IWM3ig2Y11ZE1o6uKnlUZlAbanSm4kftzPgh7E9nQC0/vs4TfbCY5q2PtiL0EZs+2iXb7yRHakYTbgDXchdBrFk1bm5rJhwelKvVTM4UvOMwdgPb2mL5jOgGu6NsevDDhXRIa1bRmtkxRCRJXCv/KImlWPjNnrlPVYv27NOTppA/o1bKpIXzaUt+QIlYrJzolDRB6UKWV6PwsVQAXehaFlE98yVBGaEgf4InE2CkyP6BCfhJxKaRK2KJPKpgJhSFkgduQyGpznhHaHmuEOtCfbeAeQp1kY2x4gZIhvoVBejtO1shodIjZkiDRGKVddeDmRCANBYvJLLf1+4f3d73rnPW+3LV6rc+dS47gx84lNLPgrh0dELx/+aefQGD8ERTPPCnPqpgIMEHHKvwWz0vxL0IH0UBIdxoZuTZS8qNIjBoycYRSmgUig7MEyT4f0uRQbmUaTGxLCnbPIdLLFbrHDIC93LLy6igubwBN7cQ/aLVuXTO+p1B56x1mdoh/YzJdmLBCxxWX2GRglPp6A18ZnvWwzcjMk7yRW5LURsed73AF9yZ8bi0qBxAiXlSJaT27/WdTjd1gsv26+pQBYFdykkJu1kKAC+GctCb/fptsbrUBQUYJXTajcfPX7+0us6g82UH9nReJ2dDFYmUTu2HdGeFUsnj48Cl4iatGVSNm1Qv7DwkHeYpoodlZ1df1SrNfiK3ik0AwJRKfEZt4hQYwBXpp6Q+QidMtUFKLQ0fLWOiOKCEP0HCd1T4kvL2E43OF05WvGBUnZ5Oug8hSifQcjRqIiVR5Y2FicahC0qVqRf9a+KiDvUoKJGtBTkK6g60tgp6IQiqu0dfCOrU+jx2CZUVXFAFQrvMAlYW8QSdf4Ilnese3AqFKtAkhUI7ayhT+WvkC+kLHhA7N7fGeiw8qCJP2ulSI4Wc5L+Rwk7y/2UA08AOUarQrLGqLY183WkfHFqlhkTLStircdcoWsyuW0bOVDYRz4em6gc2CJdaRs+vw4vm29iOJcmCdcqCj7mUbrQs+oZdN7Z4jW1t4i8L6GId37xBBY7IbPdhY8s4smq35dK+sOTIMuoHatF6eVNsAQrbsMeon2jixcaguOzEKthv2zn5VqK5ennO/CK5osry0y/svMkaRxZDpX3RZIcn6qnVZHAQJhl3I4DJb+zwgN48HrhLaosywsxmR7S5GDY6xTfJB+uWZeQFAVmjQcqs6QpALzpcX3R4oheJooCtZMtJcQeOgR4PyQBonSEr0E9Kuq+rptdo5gBfZ67MsgapgyacRCwn4o9hdO9oUJNOFs+SB5N8qpksgsDOFPkBUksUmXZaS9F0Lh/QblP36u2/Fm5Q1csVJKq4J9RLNAZ1Gfuksn3oyLBSHelhKGUfWtHDrXQYA/tHavHzToemUtGpN4qOoc7Op7BfWDvp1JL2L5qgrAMZhpDUYKq66bTVS1ts3YUrXwcmzxcxtdrxXS41hDMyhmen15RaWR/Scc3QbTnP3hQd+9a+uX1B1NQOCc3aRqHz4qY3H71P1855+7L1o33u9Nvfe326BdlkLVjl6+Wlc9HvdQcd5X8b1TusfOlc99tXvf4AFHOrX+GwcL9S8FRVioupA4DkTjiS1EcoqPSlkySHNW+lOqHgrXjP6XlVftmlUi2n2G4Yd0RVe0uhZSjoZbP/bd2YMFzcWOYWsVnm+CXP2MEt1o+n6KN42lyNPZeNsJ7DHNUEOXQCF9KlJu9tVlgrjuzT0zVLFeoku16knVu3qYJX3rTaMQ1XcKX08YLesBZUk1KkoK1Sk7EFf/K+o2nlfL2s201lADDFcVHqbEzqb3X3vPPYP++bN7f6zpjat9U10fM25W6pOYiYVT7rxfaoZJA1rWfJZ3tmyKcAjf8bsO3/aek8lRLinm+Fh/ymFZQkW4yy2FtQ+3Pn/LzdddrXYK816KA477Y639oO+RyKht+/tvrn7fPMAXMibsfa5H7Uoc5KX/44dAfqzAD0PjBTj0nH9dajHW4md/IuWniTLzuR29bqzrXlhSq0uKNhGafwDoz029867e+5wZfAcf3+Vep7ZPquoSCgxI4ilLrBU6ukKaWhtM9EqHqO7jOzaN41SC+05dMLoI134L3BZyXTa9ffO+cB3d7pfL3lxqjsGon/OHTtreSV7oTHy3+agl8udfJV7iF1Cyh1a//LRLcDxxtTTPEq9h9XALmNqiBZk2dT96tJDAUabscR5I8O/f7lODO0+I5DMos8aFz9GHzudcGSXEoTgU6hZErUvHG1dmORK3zvDLrt62vn02XvU+7HMPrZveo4Ex8A4NTMCB2wM1rG6j5yHUyy3oPYqOKcUSj9eGkfYL5iVJBBZmjoAjMIp5Vm8ssb2/lHO6GlYA2z3jDfszzHzD04PD44GR/WT/mxdWxNjsbWgXV8cHw6OW2cjqzx5LhxXH8/OhqKnWsaVk3VaaKvMnfeV2OmabLwPjnqlW5r0ymvbNEHrFfv7Ofe+V6TUQ5hKokwlUUYUI3tXaxmDumbOis908pmaEg1V5h4ZoWan91gHRaf792yTVW+mkeUZmK/ghmbxH5lS0mvO/QGmw7ZYVvpoDckxk0HvmF76eA3F4ebjn8zkZV3ba0yWFJgwOHIefYK5dLec84LXk2Vm1h+ddNKT0Ox/1/5DEXfFexYpTv1A5hlWlZd0gG9P4Bdz/8B+LT3MCMlAAA="""

def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()

def git_blob(data: bytes) -> str:
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()

archive_text = B64.encode()
assert sha256(archive_text) == "546fe7ceee83f6e07e8ca1fee87ad7921391e6f2f6e3492ed7934777776ea281"
compressed = base64.b64decode(B64)
assert sha256(compressed) == "674dbb53ae35704a6d7caab57e9795dbf89476035c26a9b4a84dd2f72361a462"
archive = json.loads(gzip.decompress(compressed))
original = archive["witness.py"]
assert git_blob(original.encode()) == "a24728c419e7070f6c0207279f939b0cf73715b6"

original_tree = ast.parse(original)
source_node = next(n for n in original_tree.body if isinstance(n, ast.Assign)
                   and any(isinstance(t, ast.Name) and t.id == "SOURCE" for t in n.targets))
source = ast.literal_eval(source_node.value)
assert git_blob(source.encode()) == "41a1fb9d1ff1b0a319763213aed83fd7343ce853"
source_tree = ast.parse(source)

categories_node = next(n for n in original_tree.body if isinstance(n, ast.Assign)
                       and any(isinstance(t, ast.Name) and t.id == "CATEGORIES" for t in n.targets))
categories = ast.literal_eval(categories_node.value)

wanted = {"require", "label", "frontier"}
source_functions = [n for n in source_tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in wanted]
assert {n.name for n in source_functions} == wanted
person_node = next(n for n in original_tree.body if isinstance(n, ast.FunctionDef) and n.name == "person_seconds")
module = ast.Module(body=source_functions + [person_node], type_ignores=[])
ast.fix_missing_locations(module)
ns = {"CATEGORIES": categories}
exec(compile(module, "pinned-t11-metric-functions.py", "exec"), ns)

def intervals(alias_split: bool):
    out = {name: [] for name in categories}
    for i, name in enumerate(sorted(categories)):
        actor = "OWNER" if not alias_split or i < 3 else "owner"
        out[name].append((actor, 0, 120))
    return out

canonical_seconds = ns["person_seconds"](intervals(False), 1500)
alias_split_seconds = ns["person_seconds"](intervals(True), 1500)
assert canonical_seconds == 120
assert alias_split_seconds == 240

true_frontier = ns["frontier"]({"D": (10, -100, -120, 0), "A": (10, -100, -120, 0)})
observed_frontier = ns["frontier"]({"D": (10, -100, -120, 0), "A": (10, -100, -alias_split_seconds, 0)})
assert true_frontier == ["A", "D"]
assert observed_frontier == ["D"]

print("PIN_ARCHIVE_TEXT_SHA256=" + sha256(archive_text))
print("PIN_ARCHIVE_GZIP_SHA256=" + sha256(compressed))
print("PIN_ORIGINAL_WITNESS_GIT_BLOB=" + git_blob(original.encode()))
print("PIN_FRONTIER_SOURCE_GIT_BLOB=" + git_blob(source.encode()))
print("PERSON_SECONDS_CANONICAL_ACTOR=" + str(canonical_seconds))
print("PERSON_SECONDS_ALIAS_SPLIT=" + str(alias_split_seconds))
print("TRUE_FRONTIER=" + repr(true_frontier))
print("OBSERVED_FRONTIER_WITH_ALIAS_SPLIT=" + repr(observed_frontier))
print("FINDING_ALIAS_IDENTITY_IS_NOT_CANONICALIZED")
print("RESULT=PASS_SCOPE_M06_T11_HUMAN_TIME_ACTOR_ALIAS_COUNTEREXAMPLE")
print("LIMIT=SYNTHETIC_SOURCE_SLICE_ONLY_NO_REAL_ACTOR_IDENTITY_OR_HUMAN_TIME")
