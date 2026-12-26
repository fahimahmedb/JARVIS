"""Wave 1 tool broker: URL canonicalizer and SSRF guard for admitted tool calls (DEV).

One envelope holds one admitted policy document plus one bounded batch of
candidate tool calls. The broker canonicalizes every target URL, checks scheme,
authority, port and host against the policy and against a hard-coded SSRF
blocklist, and verifies the declared resolution evidence before any call may be
passed on to a real tool.

Verdicts are deterministic dictionaries, never prose:
  GRANT   every check passes and fresh resolution evidence proves a public
          address for the host,
  UNKNOWN that resolution evidence is absent or stale (the broker never resolves
          a name, so absence of evidence is never a grant),
  REFUSE  anything else: malformed input, unsafe authority, blocked address,
          stale or mismatched SHA pin, project scope mismatch, missing field.

Fail closed everywhere: a structural defect refuses the whole envelope, a
per-call defect refuses that call and drags the envelope verdict to REFUSE.

No model generation, no network call, no filesystem effect: every input is a
declared in-memory object, the clock is an explicit ``now_epoch`` field, and
nothing is read or written. On purpose this is only the wave 1 authority guard:
targets hidden in a path or a query stay the caller's responsibility (see
LIMITS).

Scope: isolated DEV candidate component (candidate_next/m04), consumer R07/M02,
independent check M06. No production, no native qualification, no external
effect. Exit codes: 0 GRANT, 3 UNKNOWN, 2 REFUSE or undecodable input.
"""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import re
import sys
import urllib.parse

REQUEST = "JARVIS-M04-V28-W1-TOOL-BROKER-REQUEST/1"
POLICY = "JARVIS-M04-V28-W1-TOOL-BROKER-POLICY/1"
OUTPUT = "JARVIS-M04-V28-W1-TOOL-BROKER-DECISION/1"
GRANT = "GRANT"
UNKNOWN = "UNKNOWN"
REFUSE = "REFUSE"
RANK = {GRANT: 0, UNKNOWN: 1, REFUSE: 2}
TOOLS = {"F06", "F07", "F15"}
SCHEMES = {"http", "https"}
DEFAULT_PORTS = {"http": 80, "https": 443}
MAX_CALLS = 8
MAX_URL = 2048
MAX_EVIDENCE = 16
MAX_ENVELOPE = 262144
MAX_HOSTS = 64
MAX_SUFFIXES = 32
MAX_CIDRS = 64
MAX_PORTS = 16
MAX_PROJECTS = 8
MAX_TOOLS = 8
MAX_AGE = 604800
HEX64 = re.compile(r"[0-9a-f]{64}")
NAME_ID = re.compile(r"[a-z][a-z0-9-]{0,31}")
CALL_ID = re.compile(r"[a-z][a-z0-9_-]{0,31}")
LABEL_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
NUMERIC_LABEL = re.compile(r"(?:0[xX][0-9a-fA-F]+|[0-9]+)")

# Hard-coded SSRF blocklist: a policy may only add to it, never remove entries.
ALWAYS_BLOCKED_NAMES = {"localhost", "ip6-localhost", "ip6-loopback"}
ALWAYS_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".onion", ".home.arpa")
BLOCKED_CIDRS = (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16",
    "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.168.0.0/16",
    "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/4",
    "240.0.0.0/4", "255.255.255.255/32",
    "::/128", "::1/128", "::ffff:0:0/96", "64:ff9b::/96", "100::/64",
    "2001:db8::/32", "fc00::/7", "fe80::/10", "ff00::/8",
)
BLOCKED_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in BLOCKED_CIDRS)

LIMITS = [
    "NO_NETWORK: nothing is resolved, fetched or invoked; every input is a declared in-memory object and now_epoch is supplied by the caller.",
    "EVIDENCE_IS_DECLARED: an address without fresh receipt-backed resolution evidence yields UNKNOWN, never GRANT.",
    "FAIL_CLOSED: malformed input, a stale or mismatched SHA pin, a project scope mismatch or a missing field refuses the whole envelope.",
    "AUTHORITY_ONLY: scheme, authority, port and declared addresses are checked; a target hidden in a path or a query stays the caller's responsibility.",
    "NO_SIDE_EFFECT: the broker reads nothing and writes nothing; outputs are deterministic dictionaries and canonical JSON.",
]


class Refusal(Exception):
    """Fail closed with a stable reason code; no verdict is silently weakened."""


def need(truth, code="BROKER_INPUT"):
    if not truth:
        raise Refusal(code)
    return True


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def digest_str(value):
    return digest(value.encode("utf-8"))


def digest_value(value):
    return digest_str(canonical(value))


def safe_digest(value):
    try:
        return digest_value(value)
    except (TypeError, ValueError, RecursionError):
        return UNKNOWN


def manifest_digest(policy):
    """Digest of the policy payload, excluding the self-referencing manifest."""
    payload = {key: value for key, value in policy.items() if key != "manifest_sha256"}
    return digest_value(payload)


def clean(value, low, high, code):
    need(type(value) is str and low <= len(value) <= high and value == value.strip()
         and not any(ord(char) < 32 or ord(char) == 127 for char in value), code)
    return value


def mission_id(value, code):
    need(type(value) is str and NAME_ID.fullmatch(value) is not None, code)
    return value


def hex_id(value, code):
    need(type(value) is str and HEX64.fullmatch(value) is not None, code)
    return value


def integer(value, low, high, code):
    need(type(value) is int and type(value) is not bool and low <= value <= high, code)
    return value


def distinct(values, code):
    need(len(set(values)) == len(values), code)
    return values


# ---------------------------------------------------------------------------
# URL canonicalization (stdlib urllib.parse only, no resolution)
# ---------------------------------------------------------------------------


def valid_name(host):
    labels = host.split(".")
    return all(LABEL_RE.fullmatch(label) for label in labels)


def numeric_literal(host):
    """True when the host is shaped like an IPv4/integer literal candidate."""
    labels = host.split(".")
    return all(NUMERIC_LABEL.fullmatch(label) for label in labels)


def parse_address(literal):
    """Strict literal parse: non-canonical textual forms are refused, not fixed."""
    try:
        address = ipaddress.ip_address(literal)
    except ValueError:
        raise Refusal("URL_HOST_LITERAL_NON_CANONICAL")
    need(str(address) == literal, "URL_HOST_LITERAL_NON_CANONICAL")
    return address


def classify_host(host):
    """Return (kind, address|None) for a canonical host, or refuse."""
    if ":" in host:
        address = parse_address(host)
        need(type(address) is ipaddress.IPv6Address, "URL_HOST_INVALID")
        return ("IPV6", address)
    if numeric_literal(host):
        address = parse_address(host)
        need(type(address) is ipaddress.IPv4Address, "URL_HOST_LITERAL_NON_CANONICAL")
        return ("IPV4", address)
    if host.endswith(".") and host != ".":
        raise Refusal("URL_HOST_TRAILING_DOT")
    need(host != "" and len(host) <= 253 and valid_name(host), "URL_HOST_INVALID")
    return ("NAME", None)


def canonicalize_url(raw):
    """Canonical, deterministic form of a target URL, or Refusal.

    Lower-cases the scheme and host, strips one fragment, keeps the query, drops
    an explicit default port and maps an empty path to "/". Nothing is silently
    repaired: credentials, percent-encoded hosts, non-canonical IP literals and
    trailing dots are refused instead of being normalized away.
    """
    need(type(raw) is str, "URL_NOT_TEXT")
    need(raw != "", "URL_EMPTY")
    need(len(raw) <= MAX_URL, "URL_TOO_LONG")
    need(raw == raw.strip(), "URL_UNTRIMMED")
    need(not any(ord(char) < 32 or ord(char) == 127 for char in raw), "URL_CONTROL_CHARACTER")
    need(not any(char in raw for char in ('"', "'", "<", ">", "\\")), "URL_UNSAFE_CHARACTER")
    try:
        parts = urllib.parse.urlsplit(raw)
    except ValueError:
        raise Refusal("URL_UNPARSEABLE")
    need(parts.scheme != "", "URL_SCHEME_MISSING")
    need(parts.scheme in SCHEMES, "URL_SCHEME_NOT_PERMITTED")
    netloc = parts.netloc
    need(netloc != "", "URL_HOST_MISSING")
    need(not netloc.endswith(":"), "URL_PORT_INVALID")
    need("@" not in netloc, "URL_USERINFO_REFUSED")
    need("%" not in netloc, "URL_HOST_PERCENT_ENCODED")
    try:
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise Refusal("URL_PORT_INVALID")
    need(type(host) is str and host != "", "URL_HOST_MISSING")
    kind, address = classify_host(host)
    default_port = DEFAULT_PORTS[parts.scheme]
    effective_port = default_port if port is None else port
    need(1 <= effective_port <= 65535, "URL_PORT_INVALID")
    path = parts.path if parts.path else "/"
    query = parts.query
    host_display = "[%s]" % host if kind == "IPV6" else host
    port_part = "" if port is None or port == default_port else ":%d" % effective_port
    canonical_url = "%s://%s%s%s" % (parts.scheme, host_display, port_part, path)
    if query:
        canonical_url += "?" + query
    return {
        "scheme": parts.scheme,
        "host": host,
        "host_kind": kind,
        "address": str(address) if address is not None else UNKNOWN,
        "port": effective_port,
        "explicit_default_port_dropped": port is not None and port == default_port,
        "path": path,
        "query": query,
        "fragment_dropped": parts.fragment != "",
        "canonical_url": canonical_url,
        "url_sha256": digest_str(canonical_url),
    }


# ---------------------------------------------------------------------------
# Policy and request parsing (strict shape, fail closed)
# ---------------------------------------------------------------------------


def parse_policy(policy):
    need(type(policy) is dict, "POLICY_SHAPE_INVALID")
    required = {"schema", "projects", "revision", "issued_at_epoch", "max_age_seconds",
                "schemes", "tools", "allowed_hosts", "blocked_host_suffixes",
                "blocked_cidrs", "allowed_ports", "allow_ip_literals", "manifest_sha256"}
    need(set(policy).issuperset(required), "POLICY_FIELDS_MISSING")
    need(set(policy) == required, "POLICY_FIELDS_UNEXPECTED")
    need(policy["schema"] == POLICY, "POLICY_SHAPE_INVALID")
    projects = policy["projects"]
    need(type(projects) is list and 1 <= len(projects) <= MAX_PROJECTS, "POLICY_SHAPE_INVALID")
    for project in projects:
        mission_id(project, "POLICY_SHAPE_INVALID")
    distinct(projects, "POLICY_SHAPE_INVALID")
    integer(policy["revision"], 1, 10 ** 9, "POLICY_SHAPE_INVALID")
    integer(policy["issued_at_epoch"], 0, 10 ** 12, "POLICY_SHAPE_INVALID")
    integer(policy["max_age_seconds"], 1, MAX_AGE, "POLICY_SHAPE_INVALID")
    schemes = policy["schemes"]
    need(type(schemes) is list and 1 <= len(schemes) <= 2, "POLICY_SHAPE_INVALID")
    need(all(scheme in SCHEMES for scheme in schemes), "POLICY_SHAPE_INVALID")
    distinct(schemes, "POLICY_SHAPE_INVALID")
    tools = policy["tools"]
    need(type(tools) is list and 1 <= len(tools) <= MAX_TOOLS, "POLICY_SHAPE_INVALID")
    need(all(tool in TOOLS for tool in tools), "POLICY_SHAPE_INVALID")
    distinct(tools, "POLICY_SHAPE_INVALID")
    hosts = policy["allowed_hosts"]
    need(type(hosts) is list and 1 <= len(hosts) <= MAX_HOSTS, "POLICY_ALLOWLIST_EMPTY")
    for pattern in hosts:
        need(type(pattern) is str and pattern == pattern.lower(), "POLICY_SHAPE_INVALID")
        base = pattern[2:] if pattern.startswith("*.") else pattern
        need(base != "" and valid_name(base), "POLICY_SHAPE_INVALID")
    distinct(hosts, "POLICY_SHAPE_INVALID")
    suffixes = policy["blocked_host_suffixes"]
    need(type(suffixes) is list and len(suffixes) <= MAX_SUFFIXES, "POLICY_SHAPE_INVALID")
    for suffix in suffixes:
        need(type(suffix) is str and suffix.startswith(".") and suffix == suffix.lower()
             and valid_name(suffix[1:]), "POLICY_SHAPE_INVALID")
    distinct(suffixes, "POLICY_SHAPE_INVALID")
    cidrs = policy["blocked_cidrs"]
    need(type(cidrs) is list and len(cidrs) <= MAX_CIDRS, "POLICY_SHAPE_INVALID")
    for cidr in cidrs:
        need(type(cidr) is str, "POLICY_SHAPE_INVALID")
        try:
            ipaddress.ip_network(cidr, strict=True)
        except ValueError:
            raise Refusal("POLICY_SHAPE_INVALID")
    distinct(cidrs, "POLICY_SHAPE_INVALID")
    ports = policy["allowed_ports"]
    need(type(ports) is list and 1 <= len(ports) <= MAX_PORTS, "POLICY_SHAPE_INVALID")
    for port in ports:
        integer(port, 1, 65535, "POLICY_SHAPE_INVALID")
    distinct(ports, "POLICY_SHAPE_INVALID")
    need(type(policy["allow_ip_literals"]) is bool, "POLICY_SHAPE_INVALID")
    hex_id(policy["manifest_sha256"], "POLICY_SHAPE_INVALID")
    need(manifest_digest(policy) == policy["manifest_sha256"], "POLICY_DIGEST_MISMATCH")
    return policy


def parse_evidence(evidence):
    """Return (state, addresses, receipt_sha256) with state OK/ABSENT/STALE."""
    if evidence is None:
        return ("ABSENT", [], UNKNOWN)
    need(type(evidence) is dict, "EVIDENCE_FIELDS_MISSING")
    required = {"addresses", "receipt_sha256", "observed_at_epoch"}
    need(set(evidence).issuperset(required), "EVIDENCE_FIELDS_MISSING")
    need(set(evidence) == required, "EVIDENCE_FIELDS_UNEXPECTED")
    addresses = evidence["addresses"]
    need(type(addresses) is list and len(addresses) <= MAX_EVIDENCE,
         "RESOLUTION_EVIDENCE_INVALID")
    receipt = hex_id(evidence["receipt_sha256"], "RESOLUTION_EVIDENCE_INVALID")
    integer(evidence["observed_at_epoch"], 0, 10 ** 12, "RESOLUTION_EVIDENCE_INVALID")
    if not addresses:
        return ("ABSENT", [], receipt)
    parsed = []
    for literal in addresses:
        need(type(literal) is str and literal != "", "RESOLUTION_EVIDENCE_INVALID")
        need(str(literal) == literal.strip(), "RESOLUTION_EVIDENCE_INVALID")
        try:
            address = ipaddress.ip_address(literal)
        except ValueError:
            raise Refusal("RESOLUTION_EVIDENCE_INVALID")
        need(str(address) == literal, "RESOLUTION_EVIDENCE_INVALID")
        parsed.append(address)
    distinct(addresses, "RESOLUTION_EVIDENCE_INVALID")
    return ("OK", parsed, receipt)


def evidence_fresh(state, evidence, policy, now):
    """An old or future-dated resolution evidence is not usable evidence."""
    if state != "OK":
        return state
    age = now - evidence["observed_at_epoch"]
    if age < 0:
        return "STALE"
    return "OK" if age <= policy["max_age_seconds"] else "STALE"


def parse_request(request):
    need(type(request) is dict, "REQUEST_SHAPE_INVALID")
    required = {"schema", "project", "calls", "pin", "now_epoch"}
    need(set(request).issuperset(required), "REQUEST_FIELDS_MISSING")
    need(set(request) == required, "REQUEST_FIELDS_UNEXPECTED")
    need(request["schema"] == REQUEST, "REQUEST_SHAPE_INVALID")
    mission_id(request["project"], "REQUEST_SHAPE_INVALID")
    integer(request["now_epoch"], 0, 10 ** 12, "REQUEST_SHAPE_INVALID")
    pin = request["pin"]
    need(type(pin) is dict, "PIN_FIELDS_MISSING")
    need(set(pin).issuperset({"sha256", "revision", "observed_at_epoch"}), "PIN_FIELDS_MISSING")
    need(set(pin) == {"sha256", "revision", "observed_at_epoch"}, "PIN_FIELDS_UNEXPECTED")
    hex_id(pin["sha256"], "REQUEST_SHAPE_INVALID")
    integer(pin["revision"], 1, 10 ** 9, "REQUEST_SHAPE_INVALID")
    integer(pin["observed_at_epoch"], 0, 10 ** 12, "REQUEST_SHAPE_INVALID")
    calls = request["calls"]
    need(type(calls) is list and len(calls) >= 1, "REQUEST_CALLS_EMPTY")
    need(len(calls) <= MAX_CALLS, "REQUEST_TOO_MANY_CALLS")
    seen = set()
    for call in calls:
        need(type(call) is dict, "CALL_SHAPE_INVALID")
        need(set(call).issuperset({"id", "tool", "url", "resolution_evidence"}),
             "CALL_FIELDS_MISSING")
        need(set(call) == {"id", "tool", "url", "resolution_evidence"},
             "CALL_FIELDS_UNEXPECTED")
        need(type(call["id"]) is str and CALL_ID.fullmatch(call["id"]) is not None,
             "CALL_SHAPE_INVALID")
        need(call["id"] not in seen, "CALL_ID_NOT_DISTINCT")
        seen.add(call["id"])
        need(type(call["tool"]) is str, "CALL_SHAPE_INVALID")
        need(type(call["url"]) is str, "URL_NOT_TEXT")
    return request


def parse_envelope(envelope):
    """Strict envelope parse used by callers that want an exception, not a verdict."""
    need(type(envelope) is dict and set(envelope) == {"request", "policy"}, "INPUT_MALFORMED")
    return parse_request(envelope["request"]), parse_policy(envelope["policy"])


# ---------------------------------------------------------------------------
# SSRF guard
# ---------------------------------------------------------------------------


def host_permitted(host, allowed):
    for pattern in allowed:
        if pattern.startswith("*."):
            suffix = pattern[1:]
            if host.endswith(suffix) and len(host) > len(suffix):
                return True
        elif host == pattern:
            return True
    return False


def blocked_networks(policy):
    networks = list(BLOCKED_NETWORKS)
    for cidr in policy["blocked_cidrs"]:
        networks.append(ipaddress.ip_network(cidr, strict=True))
    return networks


def guard_authority(parts, policy):
    """Scheme, host and port verdicts for one canonical target."""
    reasons = []
    if parts["scheme"] not in policy["schemes"]:
        reasons.append("SCHEME_NOT_PERMITTED")
    host, kind = parts["host"], parts["host_kind"]
    if kind == "NAME":
        if host in ALWAYS_BLOCKED_NAMES:
            reasons.append("HOST_ALWAYS_BLOCKED")
        elif any(host.endswith(suffix) for suffix in ALWAYS_BLOCKED_SUFFIXES):
            reasons.append("HOST_ALWAYS_BLOCKED")
        elif any(host.endswith(suffix) for suffix in policy["blocked_host_suffixes"]):
            reasons.append("HOST_BLOCKED_SUFFIX")
        elif not host_permitted(host, policy["allowed_hosts"]):
            reasons.append("HOST_NOT_ALLOWED")
    else:
        if not policy["allow_ip_literals"]:
            reasons.append("HOST_LITERAL_NOT_ALLOWED")
        address = ipaddress.ip_address(parts["address"])
        if any(address in network for network in blocked_networks(policy)):
            reasons.append("HOST_LITERAL_BLOCKED")
    if parts["port"] not in policy["allowed_ports"]:
        reasons.append("PORT_NOT_ALLOWED")
    return sorted(set(reasons))


def guard_evidence(state, addresses, policy):
    """Verdict helpers for the caller-declared resolution evidence."""
    if state == "ABSENT":
        return (UNKNOWN, ["RESOLUTION_EVIDENCE_ABSENT"])
    if state == "STALE":
        return (UNKNOWN, ["RESOLUTION_EVIDENCE_STALE"])
    reasons = []
    for address in addresses:
        if any(address in network for network in blocked_networks(policy)):
            reasons.append("RESOLUTION_EVIDENCE_BLOCKED")
    if reasons:
        return (REFUSE, sorted(set(reasons)))
    return (GRANT, [])


def decide_call(call, policy, now):
    """Per-call verdict: REFUSE on any defect, UNKNOWN without usable evidence."""
    try:
        tool = call["tool"]
        need(tool in TOOLS, "TOOL_NOT_ADMITTED")
        need(tool in policy["tools"], "TOOL_NOT_PERMITTED")
        parts = canonicalize_url(call["url"])
        reasons = guard_authority(parts, policy)
        state, addresses, receipt = parse_evidence(call["resolution_evidence"])
        state = evidence_fresh(state, call["resolution_evidence"], policy, now)
        evidence_state, evidence_reasons = guard_evidence(state, addresses, policy)
    except Refusal as refusal:
        return {
            "id": call.get("id", UNKNOWN), "tool": call.get("tool", UNKNOWN),
            "decision": REFUSE, "reasons": sorted(set([str(refusal)])),
            "canonical": None, "url_sha256": UNKNOWN,
            "evidence": {"state": UNKNOWN, "addresses": [],
                         "receipt_sha256": UNKNOWN},
        }
    verdict = REFUSE if reasons else evidence_state
    return {
        "id": call["id"], "tool": tool, "decision": verdict,
        "reasons": sorted(set(reasons + evidence_reasons)),
        "canonical": None if verdict == REFUSE and reasons else parts,
        "url_sha256": parts["url_sha256"],
        "evidence": {"state": state, "addresses": [str(address) for address in addresses],
                     "receipt_sha256": receipt},
    }


def worst(*decisions):
    verdict = GRANT
    for decision in decisions:
        if RANK[decision] > RANK[verdict]:
            verdict = decision
    return verdict


def refused_doc(code, provenance=None, project=UNKNOWN):
    return {
        "schema": OUTPUT, "decision": REFUSE, "project": project,
        "reasons": [code], "calls": [],
        "provenance": provenance if provenance is not None else unknown_provenance(),
        "limits": list(LIMITS),
    }


def unknown_provenance():
    return {"envelope_sha256": UNKNOWN, "request_sha256": UNKNOWN,
            "policy_sha256": UNKNOWN, "policy_manifest_sha256": UNKNOWN,
            "policy_revision": UNKNOWN,
            "pin": {"sha256": UNKNOWN, "revision": UNKNOWN,
                    "observed_at_epoch": UNKNOWN}}


def assess(envelope):
    """Deterministic decision document for one envelope; never raises."""
    provenance = unknown_provenance()
    project = UNKNOWN
    try:
        need(type(envelope) is dict, "INPUT_MALFORMED")
        provenance["envelope_sha256"] = safe_digest(envelope)
        need(set(envelope) == {"request", "policy"}, "INPUT_MALFORMED")
        request, policy = envelope["request"], envelope["policy"]
        if type(request) is dict:
            provenance["request_sha256"] = safe_digest(request)
            project = request.get("project", UNKNOWN) if type(request.get("project")) is str \
                else UNKNOWN
        if type(policy) is dict:
            provenance["policy_sha256"] = safe_digest(policy)
        request = parse_request(request)
        policy = parse_policy(policy)
    except Refusal as refusal:
        return refused_doc(str(refusal), provenance, project)
    provenance["policy_manifest_sha256"] = policy["manifest_sha256"]
    provenance["policy_revision"] = policy["revision"]
    provenance["pin"] = {"sha256": request["pin"]["sha256"],
                         "revision": request["pin"]["revision"],
                         "observed_at_epoch": request["pin"]["observed_at_epoch"]}
    envelope_reasons = []
    if request["project"] not in policy["projects"]:
        envelope_reasons.append("PROJECT_SCOPE_MISMATCH")
    pin = request["pin"]
    now = request["now_epoch"]
    if pin["revision"] != policy["revision"]:
        envelope_reasons.append("PIN_REVISION_MISMATCH")
    if pin["sha256"] != policy["manifest_sha256"]:
        envelope_reasons.append("PIN_DIGEST_MISMATCH")
    if pin["observed_at_epoch"] > now:
        envelope_reasons.append("PIN_FROM_FUTURE")
    elif now - pin["observed_at_epoch"] > policy["max_age_seconds"]:
        envelope_reasons.append("STALE_SHA_PIN")
    if envelope_reasons:
        calls = [{"id": call["id"], "tool": call["tool"], "decision": REFUSE,
                  "reasons": sorted(set(envelope_reasons)), "canonical": None,
                  "url_sha256": UNKNOWN,
                  "evidence": {"state": UNKNOWN, "addresses": [],
                               "receipt_sha256": UNKNOWN}}
                 for call in request["calls"]]
        return {"schema": OUTPUT, "decision": REFUSE, "project": request["project"],
                "reasons": sorted(set(envelope_reasons)), "calls": calls,
                "provenance": provenance, "limits": list(LIMITS)}
    calls = [decide_call(call, policy, now) for call in request["calls"]]
    return {"schema": OUTPUT,
            "decision": worst(*[call["decision"] for call in calls]),
            "project": request["project"], "reasons": [], "calls": calls,
            "provenance": provenance, "limits": list(LIMITS)}


def main(argv=None, *, source=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.parse_args(argv)
    raw = b""
    try:
        raw = (sys.stdin.buffer if source is None else source).read(MAX_ENVELOPE + 1)
        need(type(raw) is bytes and 0 < len(raw) <= MAX_ENVELOPE, "INPUT_TOO_LARGE")
        envelope = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError, TypeError, RecursionError, OSError, Refusal) as exc:
        code = str(exc) if isinstance(exc, Refusal) else "INPUT_UNDECODABLE"
        provenance = unknown_provenance()
        provenance["envelope_sha256"] = digest(raw) if isinstance(raw, bytes) and raw \
            else UNKNOWN
        document = refused_doc(code, provenance)
        print(canonical(document))
        return 2
    document = assess(envelope)
    print(canonical(document))
    return 0 if document["decision"] == GRANT else (
        3 if document["decision"] == UNKNOWN else 2)


if __name__ == "__main__":
    raise SystemExit(main())
