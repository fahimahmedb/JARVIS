"""M04: what a direct tool call proves, using the existing synthetic broker.

Not a recorder for the document service, model, or a real project. No raw
document, source, argument, project identifier, or runtime result is exported.
"""
from dataclasses import dataclass, field
from unittest.mock import patch

from jarvis.core import Store, canonical, digest
from jarvis.tools import Grant, ToolBroker
from tests.test_tools import ToolTests


@dataclass(frozen=True)
class FixtureToolObservation:
    """Local ephemeral observation, not an attestation or an access right."""

    tool: str
    status: str
    request_sha256: str = field(repr=False)


def dispatch(broker, request, *, permitted):
    """Direct predeclared test call, not a way to interpret a stored report."""
    assert type(broker) is ToolBroker
    if permitted() is not True:
        return None
    result = broker.invoke(request)
    if permitted() is not True:
        return None
    assert result["tool"] == request["tool"] and result["project"] == request["project"]
    assert result["request_sha256"] == digest(canonical(request).encode())
    assert result["result_sha256"] == digest(canonical(result["result"]).encode())
    body = result["result"]
    if result["tool"] == "python.syntax":
        status = body["syntax"]
        assert status in {"VALID", "INVALID"}
        assert body["commit"] == request["args"]["commit"]
    elif result["tool"] == "task.verify":
        status = body["verification"]
        assert status in {"MATCH", "MISMATCH"} and body["task_id"] == request["args"]["task_id"]
    elif result["tool"] == "git.source":
        assert body["commit"] == request["args"]["commit"]
        status = "SOURCE_RETURNED"
    elif result["tool"] == "git.manifest":
        assert body["tasks"]
        status = "MANIFEST_RETURNED"
    else:
        assert result["tool"] == "project.status" and "global_stop" in body
        status = "STATUS_RETURNED"
    return FixtureToolObservation(request["tool"], status, result["request_sha256"])


def describe(expected_request, observation):
    tool = expected_request["tool"]
    match = (type(observation) is FixtureToolObservation and observation.tool == tool
             and observation.request_sha256 == digest(canonical(expected_request).encode()))
    return {
        "outil": tool,
        "usage_en_banc": "EXECUTION_OBSERVEE" if match else "NON_ETABLI",
        "resultat_en_banc": observation.status if match else None,
        "usage_sur_demande_reelle": "NON_ETABLI",
        "disponibilite_actuelle": "NON_VERIFIEE",
    }


def scenario(fixture):
    with Store(fixture.w.db, fixture.w.cache) as view:
        original = view.status()
        specimen = next(t for t in original["tasks"] if t["project"] == fixture.a)
    before_bytes = fixture.w.db.read_bytes()
    native = fixture.broker
    assert type(native) is ToolBroker
    revision = fixture.head()
    cases = (
        ("git.manifest", {}, "MANIFEST_RETURNED"),
        ("git.source", {"name": "valid.py", "commit": revision}, "SOURCE_RETURNED"),
        ("python.syntax", {"name": "valid.py", "commit": revision}, "VALID"),
        ("python.syntax", {"name": "invalid.py", "commit": revision}, "INVALID"),
        ("task.verify", {"task_id": specimen["id"]}, "MATCH"),
        ("project.status", {}, "STATUS_RETURNED"),
    )
    observations = []
    actual = []
    real_invoke = ToolBroker.invoke

    def count(owner, request):
        actual.append(request["tool"])
        return real_invoke(owner, request)

    with patch.object(ToolBroker, "invoke", count):
        for tool, args, expected in cases:
            request = {"tool": tool, "args": args, "project": fixture.a}
            witness = dispatch(native, request, permitted=lambda: True)
            assert witness.status == expected and witness.tool == tool
            facts = describe(request, witness)
            assert facts["usage_en_banc"] == "EXECUTION_OBSERVEE"
            observations.append(facts)
        git = {"tool": "git.source", "args": {"name": "valid.py", "commit": revision}, "project": fixture.a}
        assert dispatch(native, git, permitted=lambda: False) is None
        revoked = iter((True, False))
        assert dispatch(native, git, permitted=lambda: next(revoked)) is None
        other = ToolBroker(fixture.w, Grant("qa", frozenset({fixture.b}), frozenset({"git.source"})))
        other_head = fixture.git(fixture.root / "repos" / fixture.b, "rev-parse", "HEAD")
        foreign_call = {**git, "project": fixture.b, "args": {"name": "valid.py", "commit": other_head}}
        foreign = dispatch(other, foreign_call, permitted=lambda: True)
        assert describe(foreign_call, foreign)["usage_en_banc"] == "EXECUTION_OBSERVEE"
    assert actual == [c[0] for c in cases] + ["git.source", "git.source"]
    with Store(fixture.w.db, fixture.w.cache) as view:
        assert view.status() == original
    assert fixture.w.db.read_bytes() == before_bytes
    assert not fixture.git(fixture.root / "repos" / fixture.a, "status", "--porcelain")
    archived = {"tool": "git.source", "status": "SOURCE_RETURNED", "request_sha256": digest(canonical(git).encode())}
    wrong_tool = witness  # true project.status call is not a git.source call
    uncredited = {
        "archived_description": describe(git, archived),
        "actual_other_tool": describe(git, wrong_tool),
        "same_tool_on_another_test_subject": describe(git, foreign),
        "not_called": describe(git, None),
        "right_revoked_before_release": describe(git, None),
    }
    assert all(f["usage_en_banc"] == "NON_ETABLI" and f["resultat_en_banc"] is None
               for f in uncredited.values())
    assert all(row["usage_sur_demande_reelle"] == "NON_ETABLI" for row in observations)
    return {
        "perimetre": "BROKER_SYNTHETIQUE_DEV_SEULEMENT",
        "appels_effectifs": observations,
        "non_credits": uncredited,
        "additional_effective_calls": 2,
        "sqlite_et_checkout_intacts": True,
        "appel_modele": False,
        "parcours_documentaire_natif": False,
        "dossier_reel": False,
        "effet_partage": False,
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run this regression with assertions enabled")
    fixture = ToolTests()
    fixture.setUp()
    try:
        report = scenario(fixture)
    finally:
        fixture.tearDown()
    print(canonical(report))
