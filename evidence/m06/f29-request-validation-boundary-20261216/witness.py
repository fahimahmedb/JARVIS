import ast
import hashlib
import re
from pathlib import Path
from dataclasses import dataclass

class Refusal(RuntimeError):
    pass

SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}\Z")
HEX40 = re.compile(r"[0-9a-f]{40}\Z")
MAX_BYTES = 1024 * 1024
DOCUMENT_SEGMENT_BYTES = 16384
MAX_DOCUMENT_SEGMENTS = (MAX_BYTES + DOCUMENT_SEGMENT_BYTES - 4) // (DOCUMENT_SEGMENT_BYTES - 3)

# Exact source fragment copied from jarvis/memory.py at main e4dda32fc9d2bedbcde99f43990dbcecc2aca6ec.
def _document_path(path):
    return (isinstance(path, str) and 0 < len(path) <= 512
            and all(SAFE_NAME.fullmatch(part) for part in path.split("/")))

@dataclass(frozen=True)
class DocumentGrant:
    project: str
    commit: str
    sources: tuple[tuple[str, str], ...]

    def __post_init__(self):
        if (not isinstance(self.project, str) or not SAFE_NAME.fullmatch(self.project)
                or not isinstance(self.commit, str) or not HEX40.fullmatch(self.commit)
                or type(self.sources) is not tuple or not 1 <= len(self.sources) <= 20):
            raise Refusal("INVALID_DOCUMENT_GRANT")
        seen = set()
        for item in self.sources:
            if (type(item) is not tuple or len(item) != 2 or not _document_path(item[0])
                    or not isinstance(item[1], str) or not HEX40.fullmatch(item[1])
                    or item[0] in seen):
                raise Refusal("INVALID_DOCUMENT_GRANT")
            seen.add(item[0])

# Exact source fragment copied from jarvis/memory.py at main e4dda32fc9d2bedbcde99f43990dbcecc2aca6ec.
def valid_document_query(query):
    return (isinstance(query,str) and 1 <= len(query) <= 128
            and not any(ord(c)<32 or ord(c)==127 for c in query)
            and not any(0xd800<=ord(c)<=0xdfff for c in query))

# Exact source fragment copied from jarvis/hermes_document.py at main e4dda32fc9d2bedbcde99f43990dbcecc2aca6ec.
def _request(grant, args):
    if (type(grant) is not DocumentGrant or type(args) is not dict
            or set(args) not in ({"path","commit","index"},{"path","commit","find"},
                                 {"path","commit","find_many"})):
        raise Refusal("DOCUMENT_REQUEST_INVALID")
    path=args["path"]
    if not isinstance(path,str) or path not in dict(grant.sources) or args["commit"]!=grant.commit:
        raise Refusal("DOCUMENT_REQUEST_SCOPE")
    if "find" in args:
        if not valid_document_query(args["find"]):
            raise Refusal("DOCUMENT_REQUEST_INVALID")
    elif "find_many" in args:
        q=args["find_many"]
        if (type(q) is not list or not 1<=len(q)<=4 or any(not valid_document_query(x) for x in q)
                or len(set(q))!=len(q)):
            raise Refusal("DOCUMENT_REQUEST_INVALID")
    elif type(args["index"]) is not int or not 0<=args["index"]<MAX_DOCUMENT_SEGMENTS:
        raise Refusal("DOCUMENT_REQUEST_INVALID")
    return path


def verify_pinned_fragments():
    source = Path(__file__).read_text()
    tree = ast.parse(source)
    expected = {
        "_request": "bd804aadb908c667e30101c451e49111d366baba33f5b7a1b7287279a0307100",
        "valid_document_query": "bcb20d6ef1a8839731f623dc57ebd4ace65913923fef22ee240e202bec2fa4a7",
        "_document_path": "d52c6e76158ff93fb5ff29b8aa2be58473f7c0c289b86ccb92a747aa6260b1f9",
        "DocumentGrant": "96ac59943dab9ac1d7c0a8e8cb68dc170f39e1b4efc39d4a44e57e78cb93e51c",
    }
    for name, wanted in expected.items():
        node = next(n for n in tree.body if getattr(n, "name", None) == name)
        fragment = ast.get_source_segment(source, node) + "\n"
        actual = hashlib.sha256(fragment.encode()).hexdigest()
        assert actual == wanted, (name, actual, wanted)
    return expected


def expect_ok(name, args, grant):
    got = _request(grant, args)
    assert got == "fixture.md", (name, got)


def expect_refusal(name, args, grant, expected=None):
    try:
        _request(grant, args)
    except Refusal as exc:
        if expected is not None:
            assert str(exc) == expected, (name, str(exc), expected)
        return str(exc)
    raise AssertionError(f"{name}: unexpectedly accepted")


def main():
    source_hashes = verify_pinned_fragments()
    commit = "b" * 40
    blob = "c" * 40
    grant = DocumentGrant("fixture-project", commit, (("fixture.md", blob),))
    base = {"path": "fixture.md", "commit": commit}

    accepted = [
        ("index_zero", {**base, "index": 0}),
        ("index_last", {**base, "index": MAX_DOCUMENT_SEGMENTS - 1}),
        ("find_minimum", {**base, "find": "x"}),
        ("find_maximum", {**base, "find": "x" * 128}),
        ("find_many_one", {**base, "find_many": ["x"]}),
        ("find_many_four", {**base, "find_many": ["a", "b", "c", "d"]}),
        ("case_sensitive_distinct", {**base, "find_many": ["alpha", "Alpha"]}),
    ]
    for name, args in accepted:
        expect_ok(name, args, grant)

    refused = [
        ("extra_argument", {**base, "index": 0, "extra": 1}, "DOCUMENT_REQUEST_INVALID"),
        ("missing_selector", base, "DOCUMENT_REQUEST_INVALID"),
        ("multiple_selectors", {**base, "index": 0, "find": "x"}, "DOCUMENT_REQUEST_INVALID"),
        ("path_not_granted", {**base, "path": "other.md", "index": 0}, "DOCUMENT_REQUEST_SCOPE"),
        ("commit_mismatch", {**base, "commit": "d" * 40, "index": 0}, "DOCUMENT_REQUEST_SCOPE"),
        ("path_wrong_type", {**base, "path": 7, "index": 0}, "DOCUMENT_REQUEST_SCOPE"),
        ("commit_wrong_type", {**base, "commit": [commit], "index": 0}, "DOCUMENT_REQUEST_SCOPE"),
        ("index_bool", {**base, "index": True}, "DOCUMENT_REQUEST_INVALID"),
        ("index_negative", {**base, "index": -1}, "DOCUMENT_REQUEST_INVALID"),
        ("index_float", {**base, "index": 1.0}, "DOCUMENT_REQUEST_INVALID"),
        ("index_string", {**base, "index": "1"}, "DOCUMENT_REQUEST_INVALID"),
        ("index_upper_bound", {**base, "index": MAX_DOCUMENT_SEGMENTS}, "DOCUMENT_REQUEST_INVALID"),
        ("find_empty", {**base, "find": ""}, "DOCUMENT_REQUEST_INVALID"),
        ("find_too_long", {**base, "find": "x" * 129}, "DOCUMENT_REQUEST_INVALID"),
        ("find_control", {**base, "find": "a\x01b"}, "DOCUMENT_REQUEST_INVALID"),
        ("find_surrogate", {**base, "find": "\ud800"}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_not_list", {**base, "find_many": "alpha"}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_empty", {**base, "find_many": []}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_five", {**base, "find_many": ["a", "b", "c", "d", "e"]}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_duplicate", {**base, "find_many": ["alpha", "alpha"]}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_non_string", {**base, "find_many": ["alpha", 7]}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_unhashable", {**base, "find_many": ["alpha", {"q": "beta"}]}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_empty_query", {**base, "find_many": [""]}, "DOCUMENT_REQUEST_INVALID"),
        ("find_many_oversized_query", {**base, "find_many": ["x" * 129]}, "DOCUMENT_REQUEST_INVALID"),
        ("non_dict_args", [("path", "fixture.md")], "DOCUMENT_REQUEST_INVALID"),
    ]
    outcomes = []
    for name, args, expected in refused:
        outcomes.append((name, expect_refusal(name, args, grant, expected)))

    # The same syntactic aliases are not normalized by the handler; they remain distinct literals.
    assert _request(grant, {**base, "find_many": ["OWNER", "owner"]}) == "fixture.md"

    print(f"RUNTIME=CPython-source-slice")
    for name, value in source_hashes.items():
        print(f"SOURCE_FRAGMENT_SHA256={name}:{value}")
    print(f"MAX_DOCUMENT_SEGMENTS={MAX_DOCUMENT_SEGMENTS}")
    print(f"ACCEPTED={len(accepted)}/{len(accepted)}")
    print(f"REFUSED={len(refused)}/{len(refused)}")
    for name, error in outcomes:
        print(f"REFUSAL={name}:{error}")
    print("CASE_SENSITIVE_QUERY_IDENTITY=PASS")
    print("RESULT=PASS_SCOPE_M06_F29_REQUEST_VALIDATION_BOUNDARY")
    print("LIMIT=EXACT_REQUEST_FUNCTION_SOURCE_SLICE_ONLY_NO_NATIVE_REGISTRY_OR_TRANSPORT")

if __name__ == "__main__":
    main()
