"""Cross-module acceptance for the M02 + M03 contract handoff (V27 M02 DEV).

Dimensions covering the SFD acceptance exactly:

* Nominal  -- both qualified contracts wired through the conversation router:
              the real M02 routing matrix decides the route and the real M03
              egress/root-boundary contract gates the destination, with a
              deterministic committed handoff;
* Boundary  -- full role x function x operation matrix, field length limits,
              ledger index boundaries, resolver edge cases;
* Negative  -- contract bypass attempts (forged claimed route, routed decision
              outside the qualified matrix, injected interface-invalid or
              unavailable contracts) are refused, never silently skipped;
* Failure   -- every failure path asserts the failing stage, the stable reason
              tokens, the preserved cross-module reason passthrough, and that
              the ledger snapshot is byte-identical after the rollback;
* Rollback  -- commit / rollback_last / re-handling determinism, mixed batches
              keeping exactly the nominal handoffs in order.

DEV_CANDIDATE_ONLY: local fixture tests, not product or model qualification.
Zero skips by design.
"""

import importlib.util
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import v27_integrate_m02_m03_contracts as integ  # noqa: E402
import v27_f01_f02_routing_gap_closure as m02_ref  # noqa: E402

_REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
_M03_PATH = _REPO_ROOT / "candidate_next" / "m03" / "v27_f23_egress_root_boundary.py"


def _load_m03_reference():
    """Load the real M03 contract read-only for independent comparisons."""
    if not _M03_PATH.is_file():
        raise AssertionError(f"M03 contract missing at {_M03_PATH}")
    spec = importlib.util.spec_from_file_location("m03_boundary_reference", _M03_PATH)
    if spec is None or spec.loader is None:
        raise AssertionError("cannot build spec for the M03 contract")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


m03_ref = _load_m03_reference()

HOST = "93.184.216.34"
HOSTNAME = "docs.example.com"
URL = f"https://{HOST}/doc"
ROOT = "/srv/jarvis"
ALLOWED_HOSTS = (HOST, HOSTNAME)


def make_router(**overrides):
    kwargs = {"allowed_hosts": ALLOWED_HOSTS, "root": ROOT}
    kwargs.update(overrides)
    return integ.ConversationHandoffRouter(**kwargs)


def request(**overrides):
    base = {
        "role": "M02",
        "function_ref": "F01",
        "operation": "mandate",
        "destination": URL,
    }
    base.update(overrides)
    return base


class SpyM03:
    """Real M03 contract with construction/call counters (wiring proof)."""

    def __init__(self, real):
        self._real = real
        self.policies = 0
        self.checks = 0
        self.Decision = real.Decision
        self.is_within_root = real.is_within_root

    def EgressPolicy(self, allowed_hosts=(), allowed_schemes=("https",)):  # noqa: N802
        self.policies += 1
        real_policy = self._real.EgressPolicy(
            allowed_hosts=allowed_hosts, allowed_schemes=allowed_schemes
        )
        spy = self

        class _Proxy:
            def check_url(self, url, resolver=None):
                spy.checks += 1
                return real_policy.check_url(url, resolver=resolver)

        return _Proxy()


class SpyM02:
    """Real M02 router with a call counter (no call is ever bypassed)."""

    SCHEMA = m02_ref.SCHEMA
    STATUS_ROUTED = m02_ref.STATUS_ROUTED
    STATUS_FALLBACK = m02_ref.STATUS_FALLBACK

    def __init__(self):
        self.calls = 0

    def route_payload(self, payload):
        self.calls += 1
        return m02_ref.route_payload(payload)

    def select_route(self, *args):
        return m02_ref.select_route(*args)

    def matrix_snapshot(self):
        return m02_ref.matrix_snapshot()


class _FakeDecision:
    def __init__(self, route, status, handler="evil_handler", reasons=()):
        self.routed = status == "ROUTED"
        self.status = status
        self.route = route
        self.handler = handler
        self.reasons = reasons


class StubM02Bypass:
    """A contract-shaped stub claiming a route outside the qualified matrix."""

    SCHEMA = m02_ref.SCHEMA
    STATUS_ROUTED = "ROUTED"
    STATUS_FALLBACK = "FALLBACK"

    def __init__(self, claimed_route):
        self._claimed_route = claimed_route

    def route_payload(self, payload):
        return _FakeDecision(self._claimed_route, "ROUTED")

    def select_route(self, *args):
        return _FakeDecision(self._claimed_route, "ROUTED")

    def matrix_snapshot(self):
        return m02_ref.matrix_snapshot()


class RefusingList(list):
    """Ledger substitute whose append always fails (commit failure path)."""

    def append(self, item):
        raise RuntimeError("ledger append refused")


class ContractWiringTests(unittest.TestCase):
    def test_m02_contract_file_exists_and_qualifies(self):
        self.assertTrue(integ.M02_CONTRACT_PATH.is_file())
        router = make_router()
        self.assertIsNotNone(router.m02)
        self.assertEqual(router.m02.SCHEMA, m02_ref.SCHEMA)
        self.assertEqual(router.m02.SCHEMA, integ.M02_EXPECTED_SCHEMA)
        status = router.integration_status()
        self.assertTrue(status["m02_available"])
        self.assertIsNone(status["m02_error"])

    def test_m03_contract_file_exists_and_qualifies(self):
        self.assertTrue(integ.M03_CONTRACT_PATH.is_file())
        router = make_router()
        self.assertIsNotNone(router.m03)
        self.assertTrue(callable(router.m03.EgressPolicy))
        self.assertTrue(callable(router.m03.is_within_root))
        self.assertIsNotNone(router.policy)
        status = router.integration_status()
        self.assertTrue(status["m03_available"])
        self.assertIsNone(status["m03_error"])

    def test_contracts_loaded_from_exact_repository_paths(self):
        router = make_router()
        self.assertEqual(router.m02.__file__, str(integ.M02_CONTRACT_PATH))
        self.assertEqual(router.m03.__file__, str(integ.M03_CONTRACT_PATH))
        self.assertIn("candidate_next/m02/", router.m02.__file__)
        self.assertIn("candidate_next/m03/", router.m03.__file__)

    def test_contracts_are_shared_instances_across_routers(self):
        first = make_router()
        second = make_router()
        self.assertIs(first.m02, second.m02)
        self.assertIs(first.m03, second.m03)

    def test_integration_status_is_json_serializable(self):
        status = make_router().integration_status()
        self.assertEqual(status["schema"], integ.SCHEMA)
        self.assertEqual(status["qualified_routes"], len(m02_ref.matrix_snapshot()))
        self.assertEqual(json.loads(json.dumps(status)), status)

    def test_integration_targets_and_product_refs_are_exact(self):
        self.assertEqual(
            integ.INTEGRATION_TARGETS,
            ("deploy/conversation/chat.py", "deploy/conversation/router.py"),
        )
        self.assertEqual(
            integ.PRODUCT_REFS, ("PRODUCT:F01", "PRODUCT:F02", "PRODUCT:INT01")
        )
        chat = _REPO_ROOT / "deploy" / "conversation" / "chat.py"
        self.assertTrue(chat.is_file())

    def test_missing_m02_contract_fails_closed(self):
        router = make_router(m02_contract=None)
        self.assertIsNone(router.m02)
        self.assertEqual(
            router.integration_status()["m02_error"], integ.M02_CONTRACT_UNAVAILABLE
        )
        result = router.handle(request())
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_M02_ROUTER)
        self.assertEqual(result.reasons, (integ.M02_CONTRACT_UNAVAILABLE,))
        self.assertEqual(router.snapshot(), ())

    def test_missing_m03_contract_fails_closed(self):
        router = make_router(m03_contract=None)
        self.assertIsNone(router.m03)
        result = router.handle(request())
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_M03_CONTRACT)
        self.assertEqual(result.reasons, (integ.M03_CONTRACT_UNAVAILABLE,))
        expected = m02_ref.select_route("M02", "F01", "mandate")
        self.assertEqual(result.route, expected.route)
        self.assertEqual(result.ledger_size, 0)
        self.assertEqual(router.snapshot(), ())

    def test_m02_interface_mismatch_fails_closed(self):
        router = make_router(m02_contract=object())
        self.assertEqual(
            router.integration_status()["m02_error"],
            integ.M02_CONTRACT_INTERFACE_INVALID,
        )
        result = router.handle(request())
        self.assertEqual(result.stage, integ.STAGE_M02_ROUTER)
        self.assertEqual(result.reasons, (integ.M02_CONTRACT_INTERFACE_INVALID,))
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)

    def test_m02_schema_mismatch_fails_closed(self):
        stub = type(
            "Stub",
            (),
            {
                "SCHEMA": "NOT-THE-QUALIFIED-SCHEMA",
                "route_payload": m02_ref.route_payload,
                "select_route": m02_ref.select_route,
                "matrix_snapshot": m02_ref.matrix_snapshot,
                "STATUS_ROUTED": m02_ref.STATUS_ROUTED,
            },
        )()
        router = make_router(m02_contract=stub)
        self.assertEqual(
            router.integration_status()["m02_error"],
            integ.M02_CONTRACT_INTERFACE_INVALID,
        )
        result = router.handle(request())
        self.assertEqual(result.reasons, (integ.M02_CONTRACT_INTERFACE_INVALID,))
        self.assertEqual(router.snapshot(), ())

    def test_m02_empty_matrix_fails_closed(self):
        stub = StubM02Bypass("conversation.m02.f01.role_context")

        def empty_matrix():
            return ()

        stub.matrix_snapshot = empty_matrix
        router = make_router(m02_contract=stub)
        result = router.handle(request())
        self.assertEqual(result.reasons, (integ.M02_CONTRACT_INTERFACE_INVALID,))
        self.assertEqual(router.snapshot(), ())

    def test_m03_interface_mismatch_fails_closed(self):
        router = make_router(m03_contract=object())
        self.assertEqual(
            router.integration_status()["m03_error"],
            integ.M03_CONTRACT_INTERFACE_INVALID,
        )
        result = router.handle(request())
        self.assertEqual(result.stage, integ.STAGE_M03_CONTRACT)
        self.assertEqual(result.reasons, (integ.M03_CONTRACT_INTERFACE_INVALID,))
        self.assertEqual(router.snapshot(), ())

    def test_m03_invalid_policy_configuration_fails_closed(self):
        router = make_router(allowed_hosts=("169.254.169.254",))
        self.assertEqual(
            router.integration_status()["m03_error"], integ.M03_POLICY_INVALID
        )
        result = router.handle(request())
        self.assertEqual(result.stage, integ.STAGE_M03_CONTRACT)
        self.assertEqual(result.reasons, (integ.M03_POLICY_INVALID,))
        self.assertEqual(router.snapshot(), ())

    def test_contract_file_absence_raises_contract_unavailable(self):
        missing = pathlib.Path("/nonexistent/never/there.py")
        with self.assertRaises(integ.ContractUnavailable) as ctx:
            integ._load_contract(missing, "jarvis_absent_contract_probe",
                                 integ.M02_CONTRACT_UNAVAILABLE)
        self.assertEqual(ctx.exception.reason, integ.M02_CONTRACT_UNAVAILABLE)
        self.assertEqual(str(ctx.exception.path), str(missing))


class NominalHandoffTests(unittest.TestCase):
    def test_nominal_handoff_commits_deterministically(self):
        router = make_router()
        result = router.handle(request())
        self.assertTrue(result.committed_ok)
        self.assertEqual(result.status, integ.STATUS_COMMITTED)
        self.assertEqual(result.stage, integ.STAGE_COMPLETE)
        self.assertEqual(result.reasons, ())
        self.assertEqual(result.route, "conversation.m02.f01.role_context")
        self.assertEqual(result.role, "M02")
        self.assertEqual(result.function_ref, "F01")
        self.assertEqual(result.operation, "mandate")
        self.assertEqual(result.handler, "role_context_handler")
        self.assertEqual(result.destination, URL)
        self.assertEqual(result.host, HOST)
        self.assertTrue(result.committed)
        self.assertEqual(result.ledger_size, 1)
        self.assertTrue(result.handoff_id.startswith("HO-"))
        self.assertEqual(len(result.handoff_id), 19)
        self.assertEqual(result.m02_reasons, ())
        self.assertEqual(result.m03_reasons, ())

    def test_route_is_exactly_the_real_m02_router_output(self):
        router = make_router()
        payload = {"role": "M02", "function_ref": "F01", "operation": "mandate"}
        expected = m02_ref.route_payload(payload)
        self.assertTrue(expected.routed)
        result = router.handle(request())
        self.assertEqual(result.route, expected.route)
        self.assertEqual(result.handler, expected.handler)
        self.assertEqual(
            result.route, router.m02.route_payload(payload).route
        )

    def test_host_is_exactly_the_real_m03_policy_decision(self):
        router = make_router()
        direct = m03_ref.EgressPolicy(allowed_hosts=ALLOWED_HOSTS).check_url(URL)
        self.assertTrue(direct.allowed)
        result = router.handle(request())
        self.assertEqual(result.host, direct.host)
        self.assertEqual(result.m03_reasons, tuple(direct.reasons))

    def test_full_role_function_operation_matrix_commits(self):
        router = make_router()
        expected_routes = []
        for role in m02_ref.ROLES:
            for function_ref, operations in (
                (m02_ref.F01, m02_ref.F01_OPERATIONS),
                (m02_ref.F02, m02_ref.F02_OPERATIONS),
            ):
                for operation in operations:
                    result = router.handle(
                        request(
                            role=role,
                            function_ref=function_ref,
                            operation=operation,
                        )
                    )
                    expected = m02_ref.select_route(role, function_ref, operation)
                    self.assertTrue(result.committed_ok, (role, operation))
                    self.assertEqual(result.route, expected.route)
                    self.assertEqual(result.role, role)
                    expected_routes.append(expected.route)
        committed_routes = [entry.route for entry in router.snapshot()]
        self.assertEqual(committed_routes, expected_routes)
        self.assertEqual(len(committed_routes), len(m02_ref.ROLES) * 9)
        self.assertEqual(len(set(committed_routes)), len(m02_ref.ROLES) * 2)

    def test_hostname_destination_commits_with_caller_resolver(self):
        router = make_router(resolver=lambda host: [HOST])
        result = router.handle(request(destination=f"https://{HOSTNAME}/x"))
        self.assertTrue(result.committed_ok)
        self.assertEqual(result.host, HOSTNAME)

    def test_approved_model_is_metadata_only(self):
        router = make_router()
        result = router.handle(request(requested_model="qwen3.8-flash-next:free"))
        self.assertTrue(result.committed_ok)
        self.assertFalse(result.model_invoked)
        self.assertEqual(result.model_policy, integ.MODEL_POLICY)
        self.assertFalse(result.external_effect)
        self.assertFalse(result.executable)

    def test_handoff_id_is_deterministic_across_routers(self):
        first = make_router().handle(request())
        second = make_router().handle(request())
        self.assertEqual(first.handoff_id, second.handoff_id)

    def test_handoff_id_depends_on_ledger_position(self):
        router = make_router()
        first = router.handle(request())
        second = router.handle(request(destination=f"https://{HOST}/other"))
        self.assertNotEqual(first.handoff_id, second.handoff_id)
        self.assertEqual((first.handoff_id, second.handoff_id),
                         tuple(e.handoff_id for e in router.snapshot()))

    def test_record_is_json_serializable_and_stable(self):
        router = make_router()
        record = router.handle(request()).record()
        self.assertEqual(record["status"], integ.STATUS_COMMITTED)
        self.assertEqual(record["reasons"], [])
        self.assertEqual(json.loads(json.dumps(record)), record)
        second_record = make_router().handle(request()).record()
        self.assertEqual(
            json.dumps(record, sort_keys=True),
            json.dumps(second_record, sort_keys=True),
        )

    def test_result_is_frozen(self):
        result = make_router().handle(request())
        with self.assertRaises(AttributeError):
            result.status = integ.STATUS_ROLLED_BACK
        with self.assertRaises(AttributeError):
            result.reasons = ()

    def test_input_request_is_not_mutated(self):
        router = make_router()
        payload = request(path="/srv/jarvis/deploy/chat.py")
        before = dict(payload)
        router.handle(payload)
        self.assertEqual(payload, before)

    def test_committed_ledger_entry_matches_result(self):
        router = make_router()
        result = router.handle(request())
        snapshot = router.snapshot()
        self.assertIsInstance(snapshot, tuple)
        self.assertEqual(len(snapshot), 1)
        entry = snapshot[0]
        self.assertIsInstance(entry, integ.CommittedHandoff)
        self.assertEqual(entry.handoff_id, result.handoff_id)
        self.assertEqual(entry.index, 0)
        self.assertEqual(entry.route, result.route)
        self.assertEqual(entry.destination, result.destination)
        self.assertEqual(entry.host, result.host)
        self.assertEqual(entry.role, "M02")
        with self.assertRaises(AttributeError):
            entry.route = "changed"

    def test_committed_alias_returns_snapshot(self):
        router = make_router()
        router.handle(request())
        self.assertEqual(router.committed(), router.snapshot())


class RequestValidationTests(unittest.TestCase):
    def assert_request_failure(self, router, payload, reasons, detail=()):
        result = router.handle(payload)
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_REQUEST)
        self.assertEqual(result.reasons, reasons)
        self.assertEqual(result.detail, tuple(detail))
        self.assertFalse(result.committed)
        self.assertIsNone(result.handoff_id)
        self.assertEqual(router.snapshot(), ())

    def test_non_mapping_payloads_are_rejected(self):
        router = make_router()
        for payload in (None, [], "M02", 5, 3.5, True, ("M02",)):
            self.assert_request_failure(router, payload, (integ.INVALID_PAYLOAD,))

    def test_missing_required_fields_are_rejected(self):
        router = make_router()
        self.assert_request_failure(router, {}, (integ.MISSING_FIELD,),
                                     ("destination", "function_ref", "operation", "role"))
        self.assert_request_failure(
            router,
            {"role": "M02", "function_ref": "F01"},
            (integ.MISSING_FIELD,),
            ("destination", "operation"),
        )

    def test_unknown_fields_are_rejected(self):
        router = make_router()
        self.assert_request_failure(
            router, request(extra="x"), (integ.UNKNOWN_FIELD,), ("extra",)
        )

    def test_non_string_keys_are_rejected(self):
        router = make_router()
        payload = request()
        payload[1] = "x"
        self.assert_request_failure(router, payload, (integ.UNKNOWN_FIELD,))

    def test_missing_and_unknown_report_in_fixed_order(self):
        router = make_router()
        payload = {"role": "M02", "extra": "x"}
        self.assert_request_failure(
            router, payload, (integ.MISSING_FIELD, integ.UNKNOWN_FIELD),
            ("destination", "function_ref", "operation", "extra"),
        )

    def test_invalid_destination_values_are_rejected(self):
        router = make_router()
        self.assert_request_failure(
            router, request(destination=""), (integ.FIELD_INVALID,), ("destination",)
        )
        self.assert_request_failure(
            router,
            request(destination="https://" + "a" * 2048),
            (integ.FIELD_INVALID,),
            ("destination",),
        )
        self.assert_request_failure(
            router, request(destination=42), (integ.FIELD_INVALID,), ("destination",)
        )

    def test_invalid_optional_fields_are_rejected(self):
        router = make_router()
        self.assert_request_failure(
            router, request(path="p" * 1025), (integ.FIELD_INVALID,), ("path",)
        )
        self.assert_request_failure(
            router,
            request(claimed_route="c" * 257),
            (integ.FIELD_INVALID,),
            ("claimed_route",),
        )
        self.assert_request_failure(
            router, request(path=["/srv"]), (integ.FIELD_INVALID,), ("path",)
        )

    def test_multiple_invalid_fields_report_in_fixed_order(self):
        router = make_router()
        self.assert_request_failure(
            router,
            request(destination="", path="p" * 1025, claimed_route=7),
            (integ.FIELD_INVALID,),
            ("destination", "path", "claimed_route"),
        )


class M02FailurePathTests(unittest.TestCase):
    def assert_m02_fallback(self, router, payload, expected_reasons):
        before = router.snapshot()
        result = router.handle(payload)
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_M02_ROUTER)
        self.assertEqual(result.reasons, (integ.M02_ROUTE_FALLBACK,))
        self.assertEqual(result.m02_reasons, expected_reasons)
        self.assertEqual(result.m03_reasons, ())
        self.assertEqual(result.handoff_id, None)
        self.assertEqual(router.snapshot(), before)
        return result

    def test_unknown_role_falls_back_with_router_reason(self):
        for bad_role in ("M07", "m02", "OWNER", ""):
            self.assert_m02_fallback(
                make_router(),
                request(role=bad_role),
                (m02_ref.INVALID_ROLE,),
            )

    def test_unknown_function_falls_back(self):
        self.assert_m02_fallback(
            make_router(), request(function_ref="F09"),
            (m02_ref.INVALID_FUNCTION,),
        )

    def test_unknown_operation_falls_back(self):
        self.assert_m02_fallback(
            make_router(), request(operation="launch"),
            (m02_ref.INVALID_OPERATION,),
        )

    def test_cross_function_operation_falls_back(self):
        self.assert_m02_fallback(
            make_router(), request(function_ref="F01", operation="enqueue"),
            (m02_ref.OPERATION_FUNCTION_MISMATCH,),
        )

    def test_unapproved_model_falls_back(self):
        self.assert_m02_fallback(
            make_router(), request(requested_model="gpt-4o"),
            (m02_ref.UNAPPROVED_MODEL,),
        )

    def test_non_string_model_falls_back(self):
        self.assert_m02_fallback(
            make_router(), request(requested_model=42),
            (m02_ref.UNAPPROVED_MODEL,),
        )

    def test_fallback_matches_direct_router_decision(self):
        payload = request(role="BAD")
        direct = m02_ref.route_payload(
            {"role": "BAD", "function_ref": "F01", "operation": "mandate"}
        )
        result = make_router().handle(payload)
        self.assertEqual(result.m02_reasons, tuple(direct.reasons))
        self.assertEqual(result.m02_reasons, (m02_ref.INVALID_ROLE,))
        self.assertEqual(result.stage, integ.STAGE_M02_ROUTER)

    def test_forged_claimed_route_is_a_contract_bypass(self):
        router = make_router()
        forged = request(claimed_route="conversation.m01.f01.role_context")
        result = router.handle(forged)
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_M02_ROUTER)
        self.assertEqual(result.reasons, (integ.M02_CONTRACT_BYPASSED,))
        self.assertEqual(result.route, "conversation.m02.f01.role_context")
        self.assertEqual(router.snapshot(), ())

    def test_matching_claimed_route_commits(self):
        router = make_router()
        route = m02_ref.select_route("M02", "F01", "mandate").route
        result = router.handle(request(claimed_route=route))
        self.assertTrue(result.committed_ok)
        self.assertEqual(router.snapshot()[0].route, route)

    def test_fallback_takes_precedence_over_forged_claim(self):
        router = make_router()
        result = router.handle(
            request(role="BAD", claimed_route="conversation.m01.f01.role_context")
        )
        self.assertEqual(result.reasons, (integ.M02_ROUTE_FALLBACK,))
        self.assertEqual(result.m02_reasons, (m02_ref.INVALID_ROLE,))

    def test_routed_decision_outside_qualified_matrix_is_a_bypass(self):
        router = make_router(m02_contract=StubM02Bypass("conversation.evil.f01"))
        result = router.handle(request())
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_M02_ROUTER)
        self.assertEqual(result.reasons, (integ.M02_CONTRACT_BYPASSED,))
        self.assertEqual(router.snapshot(), ())

    def test_m03_contract_is_never_consulted_on_m02_failure(self):
        spy_m03 = SpyM03(m03_ref)
        router = make_router(m03_contract=spy_m03)
        router.handle(request(role="BAD"))
        self.assertEqual(spy_m03.checks, 0)

    def test_request_stage_neither_contract_is_consulted(self):
        spy_m02, spy_m03 = SpyM02(), SpyM03(m03_ref)
        router = make_router(m02_contract=spy_m02, m03_contract=spy_m03)
        router.handle({"role": "M02"})
        self.assertEqual(spy_m02.calls, 0)
        self.assertEqual(spy_m03.checks, 0)

    def test_stage_ordering_with_spy_contracts(self):
        spy_m02, spy_m03 = SpyM02(), SpyM03(m03_ref)
        router = make_router(m02_contract=spy_m02, m03_contract=spy_m03)
        router.handle({"role": "M02"})
        self.assertEqual((spy_m02.calls, spy_m03.checks), (0, 0))
        router.handle(request(role="BAD"))
        self.assertEqual((spy_m02.calls, spy_m03.checks), (1, 0))
        router.handle(request(destination="http://1.2.3.4/"))
        self.assertEqual((spy_m02.calls, spy_m03.checks), (2, 1))
        result = router.handle(request())
        self.assertEqual((spy_m02.calls, spy_m03.checks), (3, 2))
        self.assertTrue(result.committed_ok)
        self.assertEqual(len(router.snapshot()), 1)


class M03FailurePathTests(unittest.TestCase):
    def assert_egress_denied(self, destination, expected_reasons, **overrides):
        router = make_router(**overrides)
        before = router.snapshot()
        result = router.handle(request(destination=destination))
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_M03_CONTRACT)
        self.assertEqual(result.reasons, (integ.M03_EGRESS_DENIED,))
        self.assertEqual(result.m03_reasons, expected_reasons)
        self.assertEqual(result.route, "conversation.m02.f01.role_context")
        self.assertIsNone(result.handoff_id)
        self.assertEqual(router.snapshot(), before)
        return router, result

    def test_http_scheme_is_denied(self):
        router, result = self.assert_egress_denied(
            "http://93.184.216.34/x", ("URL_SCHEME_UNSUPPORTED",)
        )
        self.assertEqual(result.host, HOST)

    def test_metadata_endpoint_is_denied(self):
        self.assert_egress_denied(
            "https://169.254.169.254/latest/meta-data/", ("METADATA_ENDPOINT",)
        )

    def test_loopback_is_denied(self):
        self.assert_egress_denied("https://127.0.0.1/", ("LOOPBACK_FORBIDDEN",))

    def test_non_allowlisted_host_is_denied(self):
        self.assert_egress_denied("https://1.2.3.4/", ("HOST_NOT_ALLOWLISTED",))

    def test_encoded_ip_is_denied(self):
        self.assert_egress_denied("https://0x7f000001/", ("ENCODED_IP_FORBIDDEN",))
        self.assert_egress_denied("https://0177.0.0.1/", ("ENCODED_IP_FORBIDDEN",))

    def test_credentials_in_url_are_denied(self):
        self.assert_egress_denied(
            "https://user:pass@93.184.216.34/", ("URL_CREDENTIALS_FORBIDDEN",)
        )

    def test_backslash_url_is_denied(self):
        self.assert_egress_denied("https://93.184.216.34\\x", ("URL_INVALID",))

    def test_malformed_port_is_denied(self):
        self.assert_egress_denied("https://93.184.216.34:99999/", ("URL_INVALID",))

    def test_hostname_without_resolver_is_denied(self):
        self.assert_egress_denied(
            "https://docs.example.com/doc", ("RESOLVER_MISSING",)
        )

    def test_hostname_resolving_to_empty_is_denied(self):
        self.assert_egress_denied(
            "https://docs.example.com/doc", ("RESOLUTION_EMPTY",),
            resolver=lambda host: [],
        )

    def test_hostname_resolver_failure_is_denied(self):
        def exploding(host):
            raise RuntimeError("resolver exploded")

        self.assert_egress_denied(
            "https://docs.example.com/doc", ("RESOLUTION_FAILED",),
            resolver=exploding,
        )

    def test_hostname_resolving_to_metadata_is_denied(self):
        self.assert_egress_denied(
            "https://docs.example.com/doc", ("RESOLVED_ADDRESS_BLOCKED",),
            resolver=lambda host: ["169.254.169.254"],
        )

    def test_hostname_resolving_to_loopback_is_denied(self):
        self.assert_egress_denied(
            "https://docs.example.com/doc", ("RESOLVED_ADDRESS_BLOCKED",),
            resolver=lambda host: ["127.0.0.1"],
        )

    def test_path_outside_root_is_denied(self):
        router = make_router()
        result = router.handle(request(path="/etc/passwd"))
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_M03_CONTRACT)
        self.assertEqual(result.reasons, (integ.M03_ROOT_BOUNDARY_DENIED,))
        self.assertEqual(result.m03_reasons, ())
        self.assertEqual(router.snapshot(), ())

    def test_path_sibling_of_root_is_denied(self):
        router = make_router()
        result = router.handle(request(path="/srv/jarvisx/f"))
        self.assertEqual(result.reasons, (integ.M03_ROOT_BOUNDARY_DENIED,))

    def test_relative_path_is_denied(self):
        router = make_router()
        result = router.handle(request(path="deploy/chat.py"))
        self.assertEqual(result.reasons, (integ.M03_ROOT_BOUNDARY_DENIED,))

    def test_unconfigured_root_is_denied_fail_closed(self):
        router = make_router(root=None)
        result = router.handle(request(path="/srv/jarvis/deploy/chat.py"))
        self.assertEqual(result.stage, integ.STAGE_M03_CONTRACT)
        self.assertEqual(result.reasons, (integ.M03_ROOT_UNCONFIGURED,))
        self.assertEqual(router.snapshot(), ())

    def test_paths_within_root_commit(self):
        router = make_router()
        for path in (ROOT, f"{ROOT}/deploy/chat.py"):
            result = router.handle(request(path=path))
            self.assertTrue(result.committed_ok, path)
        self.assertEqual(len(router.snapshot()), 2)

    def test_egress_denial_reasons_match_direct_policy_evaluation(self):
        policy = m03_ref.EgressPolicy(allowed_hosts=ALLOWED_HOSTS)
        for destination in (
            URL,
            "http://93.184.216.34/x",
            "https://169.254.169.254/latest/meta-data/",
            "https://1.2.3.4/",
            "https://docs.example.com/doc",
        ):
            direct = policy.check_url(destination)
            result = make_router().handle(request(destination=destination))
            self.assertEqual(result.m03_reasons, tuple(direct.reasons))
            self.assertEqual(result.host, direct.host)
            self.assertEqual(result.committed_ok, direct.allowed)


class RollbackTests(unittest.TestCase):
    def test_every_failure_stage_restores_the_ledger_snapshot(self):
        router = make_router()
        self.assertTrue(router.handle(request()).committed_ok)
        snapshot = router.snapshot()
        failing_payloads = (
            {"role": "M02"},
            request(role="BAD"),
            request(destination="https://169.254.169.254/"),
            request(path="/etc/passwd"),
        )
        for payload in failing_payloads:
            result = router.handle(payload)
            self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
            self.assertEqual(router.snapshot(), snapshot)
            self.assertEqual(len(router.snapshot()), 1)

    def test_rollback_last_undoes_the_most_recent_commit(self):
        router = make_router()
        router.handle(request())
        first = router.handle(request(destination=f"https://{HOST}/two"))
        self.assertEqual(len(router.snapshot()), 2)
        removed = router.rollback_last()
        self.assertEqual(removed.handoff_id, first.handoff_id)
        self.assertEqual(removed.index, 1)
        self.assertEqual(len(router.snapshot()), 1)
        self.assertEqual(router.snapshot()[0].handoff_id != first.handoff_id, True)

    def test_rollback_last_returns_popped_entry_and_none_when_empty(self):
        router = make_router()
        self.assertIsNone(router.rollback_last())
        result = router.handle(request())
        popped = router.rollback_last()
        self.assertEqual(popped.handoff_id, result.handoff_id)
        self.assertEqual(router.snapshot(), ())
        self.assertIsNone(router.rollback_last())

    def test_rehandling_after_rollback_reproduces_the_same_handoff_id(self):
        router = make_router()
        first = router.handle(request())
        router.rollback_last()
        again = router.handle(request())
        self.assertEqual(first.handoff_id, again.handoff_id)
        self.assertEqual(first.record(), again.record())

    def test_failing_handoff_after_explicit_rollback_stays_rolled_back(self):
        router = make_router()
        router.handle(request())
        router.rollback_last()
        result = router.handle(request(destination="http://1.2.3.4/"))
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(router.snapshot(), ())

    def test_mixed_batch_commits_exactly_the_nominal_handoffs_in_order(self):
        router = make_router()
        nominal = [
            request(),
            request(role="M03", function_ref="F02", operation="enqueue"),
            request(destination=f"https://{HOST}/three"),
        ]
        failures = [
            {"role": "M02"},
            request(role="NOPE"),
            request(destination="https://169.254.169.254/"),
            request(path="/etc/passwd"),
            request(function_ref="F09"),
        ]
        batch = [nominal[0], failures[0], nominal[1], failures[1], nominal[2],
                 failures[2], failures[3], failures[4]]
        for payload in batch:
            router.handle(payload)
        committed_entries = router.snapshot()
        self.assertEqual(len(committed_entries), len(nominal))
        fresh = make_router()
        expected_ids = [fresh.handle(p).handoff_id for p in nominal]
        self.assertEqual(
            [entry.handoff_id for entry in committed_entries], expected_ids
        )
        self.assertEqual(
            [entry.index for entry in committed_entries], [0, 1, 2]
        )

    def test_commit_failure_rolls_back_and_reports_commit_stage(self):
        router = make_router()
        router._ledger = RefusingList()
        result = router.handle(request())
        self.assertEqual(result.status, integ.STATUS_ROLLED_BACK)
        self.assertEqual(result.stage, integ.STAGE_COMMIT)
        self.assertEqual(result.reasons, (integ.COMMIT_FAILED,))
        self.assertEqual(result.ledger_size, 0)
        self.assertEqual(router.snapshot(), ())

    def test_snapshot_is_immutable_tuple(self):
        router = make_router()
        router.handle(request())
        snapshot = router.snapshot()
        self.assertIsInstance(snapshot, tuple)
        with self.assertRaises(AttributeError):
            snapshot.append(snapshot[0])


class CrossModuleRegressionTests(unittest.TestCase):
    def test_full_matrix_routes_match_the_qualified_router(self):
        router = make_router()
        count = 0
        for role in m02_ref.ROLES:
            for function_ref, operations in (
                (m02_ref.F01, m02_ref.F01_OPERATIONS),
                (m02_ref.F02, m02_ref.F02_OPERATIONS),
            ):
                for operation in operations:
                    result = router.handle(
                        request(role=role,
                                function_ref=function_ref,
                                operation=operation)
                    )
                    expected = m02_ref.select_route(role, function_ref, operation)
                    self.assertEqual(result.route, expected.route)
                    self.assertEqual(result.handler, expected.handler)
                    count += 1
        self.assertEqual(count, 90)
        self.assertEqual(len(router.snapshot()), 90)

    def test_matrix_routes_are_unique_after_integration(self):
        router = make_router()
        for role in m02_ref.ROLES:
            for function_ref in (m02_ref.F01, m02_ref.F02):
                router.handle(request(role=role, function_ref=function_ref,
                                      operation=("mandate" if function_ref == "F01"
                                                 else "enqueue")))
        routes = [entry.route for entry in router.snapshot()]
        self.assertEqual(len(routes), 20)
        self.assertEqual(len(set(routes)), 20)

    def test_m03_reasons_never_diverge_from_the_qualified_policy(self):
        policy = m03_ref.EgressPolicy(allowed_hosts=ALLOWED_HOSTS)
        destinations = (
            "http://93.184.216.34/x",
            "https://169.254.169.254/",
            "https://127.0.0.1/",
            "https://user:pass@93.184.216.34/",
            "https://0x7f000001/",
            "https://docs.example.com/x",
        )
        router = make_router()
        for destination in destinations:
            direct = policy.check_url(destination)
            result = router.handle(request(destination=destination))
            self.assertEqual(result.stage, integ.STAGE_M03_CONTRACT)
            self.assertEqual(result.reasons, (integ.M03_EGRESS_DENIED,))
            self.assertEqual(result.m03_reasons, tuple(direct.reasons))
        self.assertEqual(router.snapshot(), ())

    def test_module_source_is_free_of_network_shell_and_clock_usage(self):
        source = pathlib.Path(integ.__file__).read_text(encoding="utf-8")
        forbidden = (
            "import socket",
            "import urllib",
            "import http.client",
            "import requests",
            "subprocess",
            "import telnetlib",
            "import time",
            "import random",
            "from random",
            "datetime",
            "os.urandom",
            "time.time",
        )
        for token in forbidden:
            self.assertNotIn(token, source)

    def test_declared_bounds_and_schema_are_stable(self):
        self.assertEqual(integ.SCHEMA, "JARVIS-V27-M02-M03-CONTRACT-HANDOFF/1")
        self.assertEqual(integ.MAX_FIELD_LENGTH, 64)
        self.assertEqual(integ.MAX_ROUTE_LENGTH, 256)
        self.assertEqual(integ.MAX_URL_LENGTH, 2048)
        self.assertEqual(integ.MAX_PATH_LENGTH, 1024)
        self.assertLess(integ.MAX_PATH_LENGTH, integ.MAX_URL_LENGTH)

    def test_repeated_identical_failures_are_deterministic(self):
        router = make_router()
        payload = request(destination="https://1.2.3.4/")
        first = router.handle(payload).record()
        second = router.handle(payload).record()
        self.assertEqual(first, second)
        self.assertEqual(router.snapshot(), ())

    def test_every_result_carries_no_execution_flags(self):
        router = make_router()
        results = (
            router.handle(request()),
            router.handle(request(role="BAD")),
            router.handle(request(destination="https://1.2.3.4/")),
            router.handle({"role": "M02"}),
        )
        for result in results:
            self.assertFalse(result.model_invoked)
            self.assertFalse(result.external_effect)
            self.assertFalse(result.executable)
            self.assertEqual(result.model_policy, integ.MODEL_POLICY)
            self.assertFalse(result.committed ^ (result.status == integ.STATUS_COMMITTED))


if __name__ == "__main__":
    unittest.main()
