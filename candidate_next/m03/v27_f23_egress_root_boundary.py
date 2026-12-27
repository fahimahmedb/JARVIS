"""F23 egress and project-root boundary policy engine.

Pure stdlib, deterministic policy evaluation over caller-supplied inputs.
No sockets, no subprocess, no production mutations, no secrets. This module
decides; the deployment layer enforces. Acceptance anchors (PRODUCT:F23):

1. Metadata endpoints and project-root escapes are denied, including symlink
   and URL-injection cases.
2. Result media and cross-client continuity must not disclose personal or
   professional data to disallowed destinations.
3. Adversarial URL, path or symlink input fails closed.
4. A policy socket alone is never accepted as a sandbox: missing independent
   OS proof blocks qualification and the gap is recorded.

Stable reason tokens (also asserted by tests):
  URL_INVALID, URL_SCHEME_UNSUPPORTED, URL_CREDENTIALS_FORBIDDEN,
  URL_PORT_INVALID, HOST_INVALID, ENCODED_IP_FORBIDDEN, METADATA_ENDPOINT,
  LINK_LOCAL_FORBIDDEN, ADDRESS_BLOCKED, LOOPBACK_FORBIDDEN,
  HOST_NOT_ALLOWLISTED, RESOLVER_MISSING, RESOLUTION_FAILED,
  RESOLUTION_EMPTY, RESOLVED_ADDRESS_BLOCKED, REDIRECT_CHAIN_DENIED,
  PATH_INVALID, PATH_OUTSIDE_ROOT, SYMLINK_ESCAPE, PATH_MISSING,
  DESTINATION_NOT_TRUSTED, PERSONAL_LEAK, PROFESSIONAL_LEAK,
  UNCLASSIFIED_DISCLOSURE, CLASSIFICATION_UNKNOWN,
  ABSOLUTE_PATH_DISCLOSURE, MEDIA_OUTSIDE_ROOT,
  POLICY_SOCKET_MISSING, OS_PROOF_MISSING, OS_PROOF_NOT_INDEPENDENT,
  OS_CONTROL_UNRECOGNIZED, METADATA_ALLOWLIST_FORBIDDEN, ROOT_INVALID
"""
from __future__ import annotations

import ipaddress
import os
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

# --------------------------------------------------------------------------
# Egress policy
# --------------------------------------------------------------------------

DEFAULT_ALLOWED_SCHEMES = ("https",)

# Cloud instance-metadata hostnames. Checked before any allowlist, and
# forbidden in allowlists at construction time.
METADATA_HOSTNAMES = frozenset({
    "metadata",
    "metadata.google.internal",
    "metadata.goog",
    "metadata.oraclecloud.internal",
    "metadata.aliyuncs.com",
})

_BLOCKED_V4 = (
    ipaddress.ip_network("169.254.0.0/16"),    # link-local, cloud IMDS
    ipaddress.ip_network("100.100.100.200/32"),  # Alibaba IMDS
    ipaddress.ip_network("0.0.0.0/8"),          # "this host"
    ipaddress.ip_network("127.0.0.0/8"),        # loopback TCP is not JARVIS egress
)
_BLOCKED_V6 = (
    ipaddress.ip_network("fe80::/10"),           # link-local v6
    ipaddress.ip_network("fd00:ec2::254/128"),   # EC2 IPv6 IMDS
    ipaddress.ip_network("::1/128"),             # loopback v6
    ipaddress.ip_network("::/128"),              # unspecified
)
_METADATA_V4 = (ipaddress.ip_address("169.254.169.254"),
                ipaddress.ip_address("169.254.170.2"))
_METADATA_V6 = (ipaddress.ip_address("fd00:ec2::254"),)

_HEX_INT = re.compile(r"^0[xX][0-9a-fA-F]+$")
_DEC_INT = re.compile(r"^[0-9]+$")
_LEADING_ZERO_OCTET = re.compile(r"^(?:[0-9]+\.)*0[0-9]+(?:\.[0-9]+)*$")


def _normalize_host(host):
    """Lowercase, strip one trailing dot. Returns '' for empty input."""
    if not isinstance(host, str):
        return ""
    host = host.strip().lower()
    if host.endswith("."):
        host = host[:-1]
    return host


def _looks_like_encoded_ip(host):
    """Decimal, hex or leading-zero octal IP forms: never canonical, denied."""
    if _DEC_INT.match(host) or _HEX_INT.match(host):
        return True
    # dotted form where at least one octet has a leading zero: 0251.1.1.1
    if "." in host and _LEADING_ZERO_OCTET.match(host):
        for octet in host.split("."):
            if octet.isdigit() and len(octet) > 1 and octet[0] == "0":
                return True
    return False


def _evaluate_address(ip):
    """Return a deny reason token for a blocked address, else None."""
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    if ip in _METADATA_V4 or ip in _METADATA_V6:
        return "METADATA_ENDPOINT"
    if ip.version == 4:
        if any(ip in net for net in _BLOCKED_V4):
            if ip in _METADATA_V4:
                return "METADATA_ENDPOINT"
            if ip in _BLOCKED_V4[0]:
                return "LINK_LOCAL_FORBIDDEN"
            if ip in _BLOCKED_V4[3]:
                return "LOOPBACK_FORBIDDEN"
            return "ADDRESS_BLOCKED"
    else:
        if any(ip in net for net in _BLOCKED_V6):
            if ip in _METADATA_V6:
                return "METADATA_ENDPOINT"
            if ip in _BLOCKED_V6[0]:
                return "LINK_LOCAL_FORBIDDEN"
            if ip in _BLOCKED_V6[2]:
                return "LOOPBACK_FORBIDDEN"
            return "ADDRESS_BLOCKED"
    return None


@dataclass(frozen=True)
class Decision:
    """Allow/deny result with stable reason tokens; never partial."""

    allowed: bool
    reasons: tuple = ()
    host: str = ""
    hop: int = -1


class EgressPolicy:
    """Allowlist-first, block-always egress policy. Fail-closed everywhere.

    Metadata endpoints and blocked ranges can never be allowlisted; hostname
    targets are only allowed when the caller supplies a resolver and every
    resolved address passes the blocked-address evaluation (DNS-rebinding and
    redirect-based SSRF both re-checked per hop).
    """

    def __init__(self, allowed_hosts=(), allowed_schemes=DEFAULT_ALLOWED_SCHEMES):
        self.allowed_schemes = tuple(
            s.strip().lower() for s in allowed_schemes if s and s.strip()
        )
        hosts = set()
        for entry in allowed_hosts:
            host = _normalize_host(entry)
            if not host:
                raise ValueError("HOST_INVALID")
            if host in METADATA_HOSTNAMES:
                raise ValueError("METADATA_ALLOWLIST_FORBIDDEN")
            if _looks_like_encoded_ip(host):
                raise ValueError("METADATA_ALLOWLIST_FORBIDDEN")
            try:
                ip = ipaddress.ip_address(host)
            except ValueError:
                ip = None
            if ip is not None and _evaluate_address(ip) is not None:
                raise ValueError("METADATA_ALLOWLIST_FORBIDDEN")
            hosts.add(host)
        self.allowed_hosts = frozenset(hosts)

    def check_url(self, url, resolver=None):
        """Evaluate one absolute URL. resolver(host) -> iterable of IP strings.

        A non-literal host with no resolver is denied: unverified names are
        never trusted. Every applicable deny reason is collected, so a
        metadata probe is recorded as METADATA_ENDPOINT even when its scheme
        is also unsupported.
        """
        if not isinstance(url, str) or not url:
            return Decision(False, ("URL_INVALID",))
        if any(ord(c) < 0x20 or ord(c) == 0x7F for c in url):
            return Decision(False, ("URL_INVALID",))
        if "\\" in url:
            # Backslash is a path separator to some clients: injection vector.
            return Decision(False, ("URL_INVALID",))
        try:
            parts = urlsplit(url)
            scheme = (parts.scheme or "").lower()
            port = parts.port  # raises ValueError for malformed ports
            username = parts.username
            password = parts.password
            raw_host = parts.hostname or ""
        except ValueError:
            return Decision(False, ("URL_INVALID",))
        host = _normalize_host(raw_host)
        reasons = []
        if scheme not in self.allowed_schemes:
            reasons.append("URL_SCHEME_UNSUPPORTED")
        if port is not None and not (1 <= port <= 65535):
            reasons.append("URL_PORT_INVALID")
        if username or password:
            # Blocks http://169.254.169.254@allowed.example/ smuggling.
            reasons.append("URL_CREDENTIALS_FORBIDDEN")
        if not host:
            reasons.append("URL_INVALID")
        elif host in METADATA_HOSTNAMES or host.endswith(
                ".metadata.google.internal"):
            reasons.append("METADATA_ENDPOINT")
        elif _looks_like_encoded_ip(host):
            reasons.append("ENCODED_IP_FORBIDDEN")
        else:
            try:
                literal = ipaddress.ip_address(host)
            except ValueError:
                literal = None
            if literal is not None:
                blocked = _evaluate_address(literal)
                if blocked:
                    reasons.append(blocked)
                elif host not in self.allowed_hosts:
                    reasons.append("HOST_NOT_ALLOWLISTED")
            elif host not in self.allowed_hosts:
                reasons.append("HOST_NOT_ALLOWLISTED")
            elif resolver is None:
                reasons.append("RESOLVER_MISSING")
            else:
                try:
                    addresses = list(resolver(host))
                except Exception:
                    reasons.append("RESOLUTION_FAILED")
                else:
                    if not addresses:
                        reasons.append("RESOLUTION_EMPTY")
                    for addr in addresses:
                        try:
                            ip = ipaddress.ip_address(str(addr))
                        except ValueError:
                            reasons.append("RESOLUTION_FAILED")
                            break
                        if _evaluate_address(ip):
                            # Allowlisted name pointing at metadata/link-local.
                            reasons.append("RESOLVED_ADDRESS_BLOCKED")
                            break
        if reasons:
            return Decision(False, tuple(reasons), host=host)
        return Decision(True, (), host=host)

    def check_redirect_chain(self, urls, resolver=None):
        """Re-evaluate every hop; one poisoned redirect fails the chain."""
        for index, url in enumerate(urls):
            decision = self.check_url(url, resolver=resolver)
            if not decision.allowed:
                reasons = tuple(f"HOP{index}_{r}" for r in decision.reasons)
                return Decision(False, reasons + ("REDIRECT_CHAIN_DENIED",),
                                host=decision.host, hop=index)
        return Decision(True, ())


# --------------------------------------------------------------------------
# Project-root boundary
# --------------------------------------------------------------------------

def is_within_root(root, path):
    """True when path equals or descends from root; never fooled by /ab vs /a."""
    if not isinstance(root, str) or not isinstance(path, str):
        return False
    try:
        return os.path.commonpath([root, path]) == root
    except ValueError:
        return False


class BoundaryDecision:
    __slots__ = ("allowed", "path", "reason")

    def __init__(self, allowed, path="", reason=""):
        self.allowed = allowed
        self.path = path
        self.reason = reason

    def __repr__(self):
        return (f"BoundaryDecision(allowed={self.allowed!r}, "
                f"path={self.path!r}, reason={self.reason!r})")


class RootBoundary:
    """Containment for one project root: lexical and OS symlink enforcement.

    Components are audited in OS order on the RAW joined path: normpath would
    cancel a "symlink/.." pair before ".." is applied to the link target, the
    bridge/../other-root escape. The authoritative check is
    realpath(raw joined), which applies ".." to the physical parent of each
    resolved symlink exactly like open(2) traversal; any component or final
    target outside the root fails closed. Third-party project roots are
    unreachable through traversal, symlinked bridges or symlink+.. combos.
    """

    def __init__(self, root):
        if not isinstance(root, str) or not root or "\x00" in root:
            raise ValueError("ROOT_INVALID")
        if not os.path.isabs(root):
            raise ValueError("ROOT_INVALID")
        self.root = os.path.realpath(root)

    def resolve(self, candidate, must_exist=False):
        if not isinstance(candidate, str) or not candidate:
            return BoundaryDecision(False, reason="PATH_INVALID")
        if "\x00" in candidate or any(
            ord(c) < 0x20 or ord(c) == 0x7F for c in candidate
        ):
            return BoundaryDecision(False, reason="PATH_INVALID")
        joined = candidate if os.path.isabs(candidate) else os.path.join(
            self.root, candidate)
        lexical = os.path.normpath(joined)
        if not is_within_root(self.root, lexical):
            return BoundaryDecision(False, reason="PATH_OUTSIDE_ROOT")
        # Audit symlink components on the raw path, in OS traversal order,
        # so a link cancelled lexically by a following ".." is still checked.
        if joined == self.root:
            rel_raw = ""
        elif joined.startswith(self.root + os.sep):
            rel_raw = joined[len(self.root) + 1:]
        else:
            # Absolute path entering the root only via ".." components: no
            # stable prefix exists; the realpath check below is the guard.
            rel_raw = None
        if rel_raw is not None:
            component = self.root
            for part in rel_raw.split(os.sep):
                if not part or part == ".":
                    continue
                component = os.path.join(component, part)
                if os.path.islink(component):
                    target = os.readlink(component)
                    absolute = target if os.path.isabs(target) else os.path.join(
                        os.path.dirname(component), target)
                    if not is_within_root(self.root,
                                          os.path.realpath(absolute)):
                        return BoundaryDecision(False,
                                                reason="SYMLINK_ESCAPE")
        # Authoritative OS resolution on the RAW joined path: ".." is applied
        # to the resolved symlink location, never to its lexical parent.
        real = os.path.realpath(joined)
        if not is_within_root(self.root, real):
            reason = "SYMLINK_ESCAPE" if real != lexical else "PATH_OUTSIDE_ROOT"
            return BoundaryDecision(False, reason=reason)
        if must_exist and not os.path.lexists(real):
            return BoundaryDecision(False, path=real, reason="PATH_MISSING")
        return BoundaryDecision(True, path=real)


# --------------------------------------------------------------------------
# Disclosure scanning (result media and cross-client continuity)
# --------------------------------------------------------------------------

CLASS_PERSONAL = "personal"
CLASS_PROFESSIONAL = "professional"
CLASS_PUBLIC = "public"
CLASS_UNCLASSIFIED = "unclassified"
CLASSIFICATIONS = (CLASS_PERSONAL, CLASS_PROFESSIONAL, CLASS_PUBLIC,
                   CLASS_UNCLASSIFIED)

DEST_OWNER_LOCAL = "owner-local"
DEST_SAME_CLIENT = "same-client"
DEST_OTHER_CLIENT = "other-client"
DEST_EXTERNAL = "external"
DESTINATIONS = (DEST_OWNER_LOCAL, DEST_SAME_CLIENT, DEST_OTHER_CLIENT,
                DEST_EXTERNAL)

_CLASS_ALLOWED_DESTINATIONS = {
    CLASS_PERSONAL: frozenset({DEST_OWNER_LOCAL}),
    CLASS_PROFESSIONAL: frozenset({DEST_OWNER_LOCAL, DEST_SAME_CLIENT}),
    CLASS_PUBLIC: frozenset(DESTINATIONS),
    CLASS_UNCLASSIFIED: frozenset({DEST_OWNER_LOCAL}),  # fail-closed default
}


@dataclass(frozen=True)
class Field:
    """One outbound field with its classification. No storage, no copying."""

    name: str
    classification: str
    text: str = ""


@dataclass(frozen=True)
class DisclosureReport:
    ok: bool
    findings: tuple = ()


def scan_record(destination, fields):
    """Screen a continuity record or result payload for a known destination.

    Unknown destinations fail closed. Unclassified fields are treated as the
    most restrictive class and disclosed only to the owner locally.
    """
    if destination not in DESTINATIONS:
        return DisclosureReport(False, ("DESTINATION_NOT_TRUSTED",))
    findings = []
    for field in fields:
        name = getattr(field, "name", "")
        cls = getattr(field, "classification", CLASS_UNCLASSIFIED)
        if cls not in _CLASS_ALLOWED_DESTINATIONS:
            findings.append(f"CLASSIFICATION_UNKNOWN:{name}")
            cls = CLASS_UNCLASSIFIED
        if destination not in _CLASS_ALLOWED_DESTINATIONS[cls]:
            if cls == CLASS_PERSONAL:
                findings.append(f"PERSONAL_LEAK:{name}")
            elif cls == CLASS_PROFESSIONAL:
                findings.append(f"PROFESSIONAL_LEAK:{name}")
            else:
                findings.append(f"UNCLASSIFIED_DISCLOSURE:{name}")
    return DisclosureReport(not findings, tuple(findings))


_PATH_TOKEN = re.compile(r"/[A-Za-z0-9._\-/]*[A-Za-z0-9._\-]")


def scan_path_disclosure(destination, text, boundary):
    """Flag absolute paths outside the project root in outbound text.

    Owner-local output may reference the real tree; anything crossing a client
    or egress boundary must not expose host paths or third-party roots.
    """
    if not isinstance(text, str):
        return DisclosureReport(False, ("DESTINATION_NOT_TRUSTED",))
    if destination == DEST_OWNER_LOCAL:
        return DisclosureReport(True)
    if destination not in DESTINATIONS:
        return DisclosureReport(False, ("DESTINATION_NOT_TRUSTED",))
    leaks = tuple(
        f"ABSOLUTE_PATH_DISCLOSURE:{token}"
        for token in _PATH_TOKEN.findall(text)
        # Raw resolution (same rule as RootBoundary.resolve): ".." after a
        # symlink applies to the link target, so normpath must not pre-cancel.
        if not is_within_root(boundary.root, os.path.realpath(token))
    )
    return DisclosureReport(not leaks, leaks)


def check_media(media_path, boundary):
    """Result media must live inside the project root: no cross-root reads."""
    decision = boundary.resolve(media_path, must_exist=False)
    if not decision.allowed:
        reason = ("MEDIA_OUTSIDE_ROOT"
                  if decision.reason in ("PATH_OUTSIDE_ROOT", "SYMLINK_ESCAPE")
                  else decision.reason)
        return BoundaryDecision(False, reason=reason)
    return BoundaryDecision(True, path=decision.path)


# --------------------------------------------------------------------------
# OS sandbox evidence verdict
# --------------------------------------------------------------------------

STATUS_QUALIFIED = "QUALIFIED"
STATUS_NOT_A_SANDBOX = "NOT_A_SANDBOX"
STATUS_UNKNOWN = "UNKNOWN"

RECOGNIZED_OS_CONTROLS = frozenset({
    "landlock",
    "seccomp",
    "user-namespace",
    "network-namespace",
    "read-only-rootfs",
    "no-root-socket",
})


@dataclass(frozen=True)
class SandboxVerdict:
    status: str
    gaps: tuple = ()


def sandbox_verdict(policy_socket_present, os_controls=(),
                    observed_independently=False):
    """Refuse to call a policy socket a sandbox without independent OS proof.

    Negative acceptance: socket-only evidence yields NOT_A_SANDBOX and records
    the OS_PROOF_MISSING gap; self-reported controls stay UNKNOWN.
    """
    gaps = []
    if not policy_socket_present:
        gaps.append("POLICY_SOCKET_MISSING")
    controls = tuple(os_controls or ())
    if not controls:
        gaps.append("OS_PROOF_MISSING")
    unrecognized = tuple(sorted(
        c for c in controls if c not in RECOGNIZED_OS_CONTROLS))
    gaps.extend(f"OS_CONTROL_UNRECOGNIZED:{c}" for c in unrecognized)
    if controls and not observed_independently:
        gaps.append("OS_PROOF_NOT_INDEPENDENT")
    if not gaps:
        return SandboxVerdict(STATUS_QUALIFIED)
    if "OS_PROOF_MISSING" in gaps or "POLICY_SOCKET_MISSING" in gaps:
        return SandboxVerdict(STATUS_NOT_A_SANDBOX, tuple(gaps))
    return SandboxVerdict(STATUS_UNKNOWN, tuple(gaps))


# --------------------------------------------------------------------------
# Combined request evaluation (integration convenience)
# --------------------------------------------------------------------------

def evaluate_egress_request(url, destination, fields, text,
                            policy, boundary, resolver=None):
    """One-stop fail-closed check: URL egress + disclosure + path leak scan.

    All three checks always run so the returned reasons list is complete;
    any single failure denies the request.
    """
    url_decision = policy.check_url(url, resolver=resolver)
    reasons = list(url_decision.reasons)
    record = scan_record(destination, fields)
    reasons.extend(record.findings)
    paths = scan_path_disclosure(destination, text, boundary)
    reasons.extend(paths.findings)
    allowed = url_decision.allowed and record.ok and paths.ok
    return Decision(allowed, tuple(reasons), host=url_decision.host)
