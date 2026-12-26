"""Tests for the M01 role manifest provenance resolver (PRODUCT:F01).

Dimensions:

* D1 nominal      -- a role inheriting a common profile plus an explicit
  project override traces each effective field to its scope and revision;
  contract + source are stable; chain order is root -> leaf.
* D2 nominal      -- profile ``text`` is consumed but never copied: the marker
  and no ``text`` key ever reach a produced view.
* D3 boundary     -- reordered descriptor lists / reordered field maps give
  byte-identical views, identical ``contract_sha256`` and identical source;
  exact duplicate descriptors collapse; single-profile and multi-level chains;
  granted rights union; registered-identity string form.
* D4 negative     -- ambiguous parent versions, missing parent/profile,
  cycles (incl. self-parent), unknown provenance/kind/source/revision,
  cross-project revision, stale override, derivation without parent,
  withdrawn permission/withdrawn right, unknown identity/right.
* D5 adversarial  -- documented refusal precedence holds and is stable under
  descriptor reordering; every declared cause is reachable; refused views
  expose status/cause/detail and carry no contract.
* D6 boundary     -- PARK with no descriptors; historical read labelled;
  zero skipped tests.

Local tests only: no external action, no product qualification claim.
"""
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import role_manifest_provenance as rmp  # noqa: E402

_MANDATE = "eb238126e9fdde829ab1505cd92a5f729becc0b5802abb109489d0a3760e4305"
_IDENTITY = {"project": "P1", "role": "m01-operator", "mandate_sha": _MANDATE}
_TEXT_MARKER = "PROFILE_BODY_MARKER_9f3a1c"
_KNOWN_REVISIONS = ["prof-rev-0001", "ovr-rev-0001"]
_KNOWN_SOURCES = ["profile_library", "project_override"]


def _profile(**over):
    descriptor = {
        "name": "common-operator",
        "kind": "profile",
        "project": "P1",
        "revision": "prof-rev-0001",
        "source": "profile_library",
        "mandate_sha": _MANDATE,
        "fields": {"clearance": "standard", "queue": "shared"},
        "rights": ["read"],
        "text": _TEXT_MARKER,
    }
    descriptor.update(over)
    return descriptor


def _override(**over):
    descriptor = {
        "name": "m01-operator",
        "kind": "override",
        "project": "P1",
        "revision": "ovr-rev-0001",
        "source": "project_override",
        "mandate_sha": _MANDATE,
        "parent": "common-operator",
        "fields": {"queue": "dedicated", "escalation": "owner"},
        "rights": ["read", "write"],
    }
    descriptor.update(over)
    return descriptor


def _request(*descriptors, **over):
    request = {
        "identity": dict(_IDENTITY),
        "entry": "m01-operator",
        "descriptors": list(descriptors),
        "known_revisions": list(_KNOWN_REVISIONS),
        "known_sources": list(_KNOWN_SOURCES),
    }
    request.update(over)
    return request


def _keys(value):
    if isinstance(value, dict):
        for key, item in value.items():
            yield key
            yield from _keys(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _keys(item)


class TestNominalTrace(unittest.TestCase):
    """D1 -- scope and revision of every effective field, from metadata only."""

    def test_inherited_field_traces_common_profile(self):
        view = rmp.resolve(_request(_profile(), _override()))
        self.assertEqual(view["status"], rmp.STATUS_OK)
        self.assertIsNone(view["cause"])
        self.assertEqual(
            view["fields"]["clearance"],
            {
                "scope": "common_profile",
                "descriptor": "common-operator",
                "revision": "prof-rev-0001",
                "source": "profile_library",
                "history": "current",
            },
        )

    def test_overridden_field_traces_project_override(self):
        view = rmp.resolve(_request(_profile(), _override()))
        queue = view["fields"]["queue"]
        self.assertEqual(queue["scope"], "project_override")
        self.assertEqual(queue["revision"], "ovr-rev-0001")
        self.assertEqual(queue["descriptor"], "m01-operator")
        self.assertEqual(queue["source"], "project_override")
        # leaf (project override) supersedes the inherited profile value
        self.assertEqual(
            view["fields"]["escalation"]["scope"], "project_override"
        )
        self.assertEqual(
            view["contract"]["fields"],
            {"clearance": "standard", "queue": "dedicated", "escalation": "owner"},
        )

    def test_chain_is_root_to_leaf(self):
        view = rmp.resolve(_request(_profile(), _override()))
        self.assertEqual(view["chain"], ["common-operator", "m01-operator"])
        self.assertEqual(view["contract"]["source"], "project_override")
        self.assertEqual(view["rights"], ["read", "write"])
        self.assertEqual(view["sources"], ["profile_library", "project_override"])
        self.assertEqual(view["read_label"], "current")
        self.assertEqual(view["schema"], rmp.SCHEMA)

    def test_same_metadata_same_contract_and_source(self):
        first = rmp.resolve(_request(_profile(), _override()))
        second = rmp.resolve(_request(_profile(), _override()))
        self.assertEqual(first["contract"], second["contract"])
        self.assertEqual(first["contract_sha256"], second["contract_sha256"])
        self.assertEqual(
            first["contract_sha256"], rmp.digest(rmp.canonical(
                {
                    "schema": rmp.SCHEMA,
                    "identity": first["identity"],
                    "fields": first["contract"]["fields"],
                    "source": first["contract"]["source"],
                }
            ).encode("utf-8"))
        )
        self.assertEqual(len(first["contract_sha256"]), 64)

    def test_profile_text_never_copied(self):
        view = rmp.resolve(_request(_profile(), _override()))
        blob = rmp.view_json(view)
        self.assertNotIn(_TEXT_MARKER, blob)
        self.assertNotIn("text", set(_keys(view)))


class TestStability(unittest.TestCase):
    """D3 -- output is stable despite reordered descriptors."""

    def test_reordered_descriptor_list_is_byte_identical(self):
        forward = rmp.resolve(_request(_profile(), _override()))
        reverse = rmp.resolve(_request(_override(), _profile()))
        self.assertEqual(json.dumps(forward), json.dumps(reverse))
        self.assertEqual(rmp.view_json(forward), rmp.view_json(reverse))
        self.assertEqual(
            forward["contract_sha256"], reverse["contract_sha256"]
        )
        self.assertEqual(forward["contract"], reverse["contract"])

    def test_reordered_field_maps_keep_the_same_contract(self):
        left = _profile(fields={"queue": "shared", "clearance": "standard"})
        right = _profile(fields={"clearance": "standard", "queue": "shared"})
        forward = rmp.resolve(_request(left, _override()))
        reverse = rmp.resolve(_request(right, _override()))
        self.assertEqual(rmp.view_json(forward), rmp.view_json(reverse))
        self.assertEqual(
            forward["contract_sha256"], reverse["contract_sha256"]
        )

    def test_reordered_allow_lists_keep_the_same_output(self):
        forward = rmp.resolve(_request(_profile(), _override()))
        reverse = rmp.resolve(
            _request(
                _profile(),
                _override(),
                known_sources=list(reversed(_KNOWN_SOURCES)),
                known_revisions=list(reversed(_KNOWN_REVISIONS)),
            )
        )
        self.assertEqual(rmp.view_json(forward), rmp.view_json(reverse))


class TestBoundary(unittest.TestCase):
    """D3/D6 -- chains, duplicates, allow-lists and rights at their edges."""

    def test_single_profile_entry_resolves_without_override(self):
        view = rmp.resolve(_request(_profile(), entry="common-operator"))
        self.assertEqual(view["status"], rmp.STATUS_OK)
        self.assertEqual(view["chain"], ["common-operator"])
        self.assertEqual(view["contract"]["source"], "profile_library")
        for row in view["fields"].values():
            self.assertEqual(row["scope"], "common_profile")
        self.assertEqual(view["contract"]["fields"]["queue"], "shared")

    def test_exact_duplicate_descriptors_collapse(self):
        view = rmp.resolve(
            _request(_profile(), dict(_profile()), _override(), dict(_override()))
        )
        self.assertEqual(view["status"], rmp.STATUS_OK)
        self.assertEqual(view["chain"], ["common-operator", "m01-operator"])

    def test_multi_level_profile_chain(self):
        base = _profile(name="base-profile", revision="prof-rev-0000",
                        source="profile_library",
                        fields={"clearance": "restricted"})
        middle = _profile(name="common-operator", parent="base-profile",
                          revision="prof-rev-0001", fields={"queue": "shared"})
        view = rmp.resolve(
            _request(
                base,
                middle,
                _override(),
                known_revisions=[
                    "prof-rev-0000",
                    "prof-rev-0001",
                    "ovr-rev-0001",
                ],
            )
        )
        self.assertEqual(
            view["chain"],
            ["base-profile", "common-operator", "m01-operator"],
        )
        self.assertEqual(
            view["fields"]["clearance"]["descriptor"], "base-profile"
        )

    def test_override_without_fields_keeps_profile_values(self):
        view = rmp.resolve(_request(_profile(), _override(fields={})))
        self.assertEqual(view["status"], rmp.STATUS_OK)
        self.assertEqual(
            view["contract"]["fields"],
            {"clearance": "standard", "queue": "shared"},
        )
        # provenance of untouched fields still traces to the profile
        self.assertEqual(
            view["fields"]["queue"]["scope"], "common_profile"
        )
        # the leaf still defines the contract source
        self.assertEqual(view["contract"]["source"], "project_override")

    def test_required_rights_fully_granted_pass(self):
        view = rmp.resolve(
            _request(_profile(), _override(), required_rights=["write", "read"])
        )
        self.assertEqual(view["status"], rmp.STATUS_OK)

    def test_registered_identity_string_form_passes(self):
        view = rmp.resolve(
            _request(
                _profile(),
                _override(),
                registered_identities=["P1:other-role", "P1:m01-operator"],
            )
        )
        self.assertEqual(view["status"], rmp.STATUS_OK)

    def test_canonical_revision_must_be_a_string(self):
        view = rmp.resolve(_request(_profile(), _override(), canonical_revision=7))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_PROVENANCE)


class TestRefusalStructure(unittest.TestCase):
    """D4 -- unknown or unusable structure, identity and chain topology."""

    def test_unknown_profile_missing_parent(self):
        view = rmp.resolve(_request(_profile(), _override(parent="ghost-profile")))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_PROFILE)
        self.assertIn("ghost-profile", view["detail"])

    def test_ambiguous_parent_versions_refused(self):
        older = _profile(revision="prof-rev-0002")
        view = rmp.resolve(_request(_profile(), older, _override()))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.AMBIGUOUS_PARENT)

    def test_cycle_refused(self):
        first = _profile(name="profile-a", parent="profile-b")
        second = _profile(name="profile-b", parent="profile-a")
        view = rmp.resolve(_request(first, second, entry="profile-a"))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.CYCLE)

    def test_self_parent_refused(self):
        self_loop = _profile(name="profile-a", parent="profile-a")
        view = rmp.resolve(_request(self_loop, entry="profile-a"))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.CYCLE)

    def test_unknown_provenance_missing_revision(self):
        broken = _override()
        del broken["revision"]
        view = rmp.resolve(_request(_profile(), broken))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_PROVENANCE)
        self.assertIn("revision", view["detail"])

    def test_unknown_provenance_non_mapping_descriptor(self):
        view = rmp.resolve(_request(_profile(), "not-a-mapping"))
        self.assertEqual(view["cause"], rmp.UNKNOWN_PROVENANCE)

    def test_unknown_kind_refused(self):
        view = rmp.resolve(_request(_profile(), _override(kind="delegate")))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_KIND)

    def test_missing_identity_refused(self):
        view = rmp.resolve({"entry": "m01-operator", "descriptors": [_profile()]})
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_IDENTITY)

    def test_unregistered_identity_refused(self):
        view = rmp.resolve(
            _request(
                _profile(),
                _override(),
                registered_identities=[{"project": "P1", "role": "observer"}],
            )
        )
        self.assertEqual(view["cause"], rmp.UNKNOWN_IDENTITY)

    def test_registered_identity_with_other_mandate_refused(self):
        view = rmp.resolve(
            _request(
                _profile(),
                _override(),
                registered_identities=[
                    {
                        "project": "P1",
                        "role": "m01-operator",
                        "mandate_sha": "other-mandate",
                    }
                ],
            )
        )
        self.assertEqual(view["cause"], rmp.UNKNOWN_IDENTITY)

    def test_request_not_a_mapping_refused(self):
        view = rmp.resolve(None)
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_PROVENANCE)

    def test_refused_view_exposes_cause_without_contract(self):
        view = rmp.resolve(_request(_profile(), _override(parent="ghost")))
        self.assertEqual(view["schema"], rmp.SCHEMA)
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertTrue(view["cause"])
        self.assertTrue(view["detail"])
        self.assertIsNone(view["contract"])
        self.assertIsNone(view["contract_sha256"])
        self.assertEqual(view["chain"], [])
        self.assertEqual(view["fields"], {})
        self.assertEqual(view["identity"]["project"], "P1")


class TestRefusalContent(unittest.TestCase):
    """D4 -- unknown source/revision/identity/right and cross-scope reads."""

    def test_unknown_source_refused(self):
        view = rmp.resolve(_request(_profile(), _override(source="stray_origin")))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_SOURCE)
        self.assertIn("stray_origin", view["detail"])

    def test_empty_source_refused(self):
        view = rmp.resolve(_request(_profile(), _override(source="")))
        self.assertEqual(view["cause"], rmp.UNKNOWN_SOURCE)

    def test_unknown_revision_refused(self):
        view = rmp.resolve(_request(_profile(), _override(revision="ghost-rev")))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_REVISION)

    def test_cross_project_revision_refused(self):
        view = rmp.resolve(_request(_profile(), _override(project="P2")))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.CROSS_PROJECT_REVISION)
        self.assertIn("P2", view["detail"])

    def test_cross_project_profile_refused(self):
        view = rmp.resolve(_request(_profile(project="P2"), _override()))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.CROSS_PROJECT_REVISION)

    def test_stale_override_after_mandate_change_refused(self):
        view = rmp.resolve(_request(_profile(), _override(mandate_sha="old-mandate")))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.STALE_OVERRIDE)
        self.assertIn("old-mandate", view["detail"])

    def test_withdrawn_descriptor_refused(self):
        view = rmp.resolve(_request(_profile(), _override(withdrawn=True)))
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.WITHDRAWN_PERMISSION)

    def test_withdrawn_right_granted_by_leaf_refused(self):
        # the withdrawal lives on the profile, the clash on the leaf override
        view = rmp.resolve(
            _request(_profile(withdrawn_rights=["write"]), _override())
        )
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.WITHDRAWN_PERMISSION)
        self.assertIn("write", view["detail"])

    def test_withdrawn_right_not_granted_is_tolerated(self):
        view = rmp.resolve(
            _request(_profile(withdrawn_rights=["admin"]), _override())
        )
        self.assertEqual(view["status"], rmp.STATUS_OK)

    def test_unknown_required_right_refused(self):
        view = rmp.resolve(
            _request(_profile(), _override(), required_rights=["read", "deploy"])
        )
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.UNKNOWN_RIGHT)
        self.assertIn("deploy", view["detail"])

    def test_derivation_without_parent_refused(self):
        view = rmp.resolve(
            _request(_profile(), _override(parent=None), entry="m01-operator")
        )
        self.assertEqual(view["status"], rmp.STATUS_BLOCK)
        self.assertEqual(view["cause"], rmp.DERIVATION_REFUSED)


class TestRefusalPrecedence(unittest.TestCase):
    """D5 -- documented judging order, stable under descriptor reordering."""

    def test_every_declared_cause_is_reachable(self):
        scenarios = [
            (rmp.resolve(None), rmp.UNKNOWN_PROVENANCE),
            (rmp.resolve({"entry": "x"}), rmp.UNKNOWN_IDENTITY),
            (
                rmp.resolve(
                    _request(
                        _profile(),
                        _override(),
                        registered_identities=[
                            {"project": "P9", "role": "m01-operator"}
                        ],
                    )
                ),
                rmp.UNKNOWN_IDENTITY,
            ),
            (
                rmp.resolve(_request(_profile(), _override(parent="ghost"))),
                rmp.UNKNOWN_PROFILE,
            ),
            (
                rmp.resolve(
                    _request(_profile(), _profile(revision="prof-rev-0002"),
                             _override())
                ),
                rmp.AMBIGUOUS_PARENT,
            ),
            (
                rmp.resolve(
                    _request(
                        _profile(parent="profile-b"),
                        _profile(name="profile-b", parent="common-operator"),
                        entry="common-operator",
                    )
                ),
                rmp.CYCLE,
            ),
            (
                rmp.resolve(_request(_profile(), _override(kind="delegate"))),
                rmp.UNKNOWN_KIND,
            ),
            (
                rmp.resolve(_request(_profile(), _override(source="stray"))),
                rmp.UNKNOWN_SOURCE,
            ),
            (
                rmp.resolve(_request(_profile(), _override(revision="ghost"))),
                rmp.UNKNOWN_REVISION,
            ),
            (
                rmp.resolve(_request(_profile(project="P2"), _override())),
                rmp.CROSS_PROJECT_REVISION,
            ),
            (
                rmp.resolve(
                    _request(_profile(), _override(mandate_sha="stale"))
                ),
                rmp.STALE_OVERRIDE,
            ),
            (
                rmp.resolve(_request(_profile(), _override(parent=None))),
                rmp.DERIVATION_REFUSED,
            ),
            (
                rmp.resolve(_request(_profile(), _override(withdrawn=True))),
                rmp.WITHDRAWN_PERMISSION,
            ),
            (
                rmp.resolve(
                    _request(_profile(), _override(), required_rights=["deploy"])
                ),
                rmp.UNKNOWN_RIGHT,
            ),
        ]
        scenarios.append(
            (rmp.resolve(_request()), rmp.PARK_CAUSE_NO_DESCRIPTORS)
        )
        causes = {view["cause"] for view, _ in scenarios}
        for view, expected in scenarios:
            expected_status = (
                rmp.STATUS_PARK
                if expected == rmp.PARK_CAUSE_NO_DESCRIPTORS
                else rmp.STATUS_BLOCK
            )
            self.assertEqual(view["status"], expected_status, view)
            self.assertEqual(view["cause"], expected, view)
            self.assertTrue(view["detail"])
        self.assertEqual(causes, set(rmp.REFUSAL_PRECEDENCE))

    def test_precedence_declares_unique_causes(self):
        self.assertEqual(
            len(set(rmp.REFUSAL_PRECEDENCE)), len(rmp.REFUSAL_PRECEDENCE)
        )
        # the PARK rule is part of the documented judging order (rule 3) and
        # is the only cause reported with status PARK
        self.assertIn(rmp.PARK_CAUSE_NO_DESCRIPTORS, rmp.REFUSAL_PRECEDENCE)
        self.assertEqual(
            rmp.resolve(_request())["status"], rmp.STATUS_PARK
        )
        self.assertNotIn(rmp.STATUS_OK, rmp.REFUSAL_PRECEDENCE)

    def test_source_wins_over_stale_override(self):
        request = _request(
            _profile(), _override(source="stray", mandate_sha="stale")
        )
        self.assertEqual(rmp.resolve(request)["cause"], rmp.UNKNOWN_SOURCE)

    def test_cross_project_wins_over_stale_override(self):
        request = _request(
            _profile(), _override(project="P2", mandate_sha="stale")
        )
        self.assertEqual(
            rmp.resolve(request)["cause"], rmp.CROSS_PROJECT_REVISION
        )

    def test_withdrawn_wins_over_missing_required_right(self):
        request = _request(
            _profile(),
            _override(withdrawn=True),
            required_rights=["deploy"],
        )
        self.assertEqual(
            rmp.resolve(request)["cause"], rmp.WITHDRAWN_PERMISSION
        )

    def test_failure_cause_is_stable_under_descriptor_reorder(self):
        cases = [
            (
                [_profile(project="P2"), _override(revision="ghost")],
                rmp.CROSS_PROJECT_REVISION,
            ),
            (
                [_profile(), _override(source="stray", mandate_sha="stale")],
                rmp.UNKNOWN_SOURCE,
            ),
            (
                [_profile(withdrawn_rights=["write"]), _override()],
                rmp.WITHDRAWN_PERMISSION,
            ),
            (
                [_profile(), _override()],
                None,  # nominal control: still OK after reordering
            ),
        ]
        for descriptors, expected in cases:
            for order in ((0, 1), (1, 0)):
                view = rmp.resolve(_request(*[descriptors[i] for i in order]))
                if expected is None:
                    self.assertEqual(view["status"], rmp.STATUS_OK, view)
                    continue
                self.assertEqual(view["status"], rmp.STATUS_BLOCK, view)
                self.assertEqual(view["cause"], expected, view)
        # identical broken input, different orders -> identical detail
        first = rmp.resolve(_request(_profile(project="P2"), _override()))
        second = rmp.resolve(_request(_override(), _profile(project="P2")))
        self.assertEqual(first["detail"], second["detail"])


class TestParkAndHistory(unittest.TestCase):
    """D6 -- PARK without metadata; historical reads allowed but labelled."""

    def test_park_when_no_descriptors(self):
        view = rmp.resolve(_request())
        self.assertEqual(view["status"], rmp.STATUS_PARK)
        self.assertEqual(view["cause"], rmp.PARK_CAUSE_NO_DESCRIPTORS)
        self.assertIsNone(view["contract"])
        self.assertEqual(view["chain"], [])

    def test_historical_read_is_labelled(self):
        view = rmp.resolve(
            _request(_profile(), _override(), canonical_revision="prof-rev-0001")
        )
        self.assertEqual(view["status"], rmp.STATUS_OK)
        self.assertEqual(view["read_label"], "historical")
        self.assertEqual(view["fields"]["clearance"]["history"], "current")
        self.assertEqual(view["fields"]["queue"]["history"], "historical")
        self.assertEqual(view["fields"]["escalation"]["history"], "historical")

    def test_read_is_current_without_canonical_revision(self):
        view = rmp.resolve(_request(_profile(), _override()))
        self.assertEqual(view["read_label"], "current")
        for row in view["fields"].values():
            self.assertEqual(row["history"], "current")

    def test_read_label_tracks_non_canonical_chain_revisions(self):
        view = rmp.resolve(
            _request(_profile(), _override(), canonical_revision="ovr-rev-0001")
        )
        self.assertEqual(view["read_label"], "historical")  # profile is older
        profile_only = rmp.resolve(
            _request(_profile(), entry="common-operator",
                     canonical_revision="prof-rev-0001")
        )
        self.assertEqual(profile_only["read_label"], "current")


if __name__ == "__main__":
    unittest.main()
