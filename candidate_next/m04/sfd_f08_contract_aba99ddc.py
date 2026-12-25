"""SFD F08 — contrat de navigation interactive isolee (candidat DEV local).

Perimetre : contrat synthetique/local uniquement et tests nominaux/negatifs.
Aucun vrai navigateur, aucun fichier, aucune action externe, aucune
installation ni deploiement. Une preuve locale n'est pas une qualification
produit.

Pipeline strict d'une tache autorisee, dans un contexte isole :
  1. preparer l'action et le domaine        -> prepare()
  2. verifier le droit                      -> check_right()
  3. executer le geste precis admis         -> execute()
  4. verifier le resultat et le recu        -> verify()

Regles du contrat :
- seuls les gestes admis sont executables ; chaque domaine porte sa propre
  liste de gestes admis ;
- formulaire / achat / message / sign-in / CAPTCHA / session privee sont des
  mutations reservees : soumises uniquement sur autorisation OWNER explicite,
  sinon verdict RESERVED_AWAIT_OWNER (attendre OWNER, ou poursuivre de facon
  autonome une autre capacite admise) ;
- un navigateur alternatif n'est jamais installe de force ;
- effet unique : une mutation reussie n'est jamais repetee ; un effet ambigu
  (issue inconnue) n'est jamais rejoue ;
- tout est fixture synthetique : l'etat et le rendu ecran sont lisibles au
  client et ne pretendent jamais un usage physique reel.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Tuple

SCOPE = "DEV_CANDIDATE_ONLY"
PRODUCTION = False
LOCAL_PROOF_IS_NOT_PRODUCT_QUALIFICATION = True
SYNTHETIC = "SYNTHETIC_FIXTURE_ONLY"
PHYSICAL_USAGE = "NOT_CLAIMED"
BROWSER_KIND = "SYNTHETIC_FIXTURE_BROWSER"

# --- gestes -----------------------------------------------------------------
GESTURE_VIEW = "view"
GESTURE_SCROLL = "scroll"
GESTURE_CLICK = "click"
GESTURE_READ = "read"
READONLY_GESTURES = frozenset({GESTURE_VIEW, GESTURE_SCROLL, GESTURE_CLICK, GESTURE_READ})

GESTURE_SUBMIT_FORM = "submit_form"
GESTURE_PURCHASE = "purchase"
GESTURE_SEND_MESSAGE = "send_message"
GESTURE_SIGN_IN = "sign_in"
GESTURE_CAPTCHA = "captcha"
GESTURE_PRIVATE_SESSION = "private_session"
RESERVED_GESTURES = frozenset({
    GESTURE_SUBMIT_FORM,
    GESTURE_PURCHASE,
    GESTURE_SEND_MESSAGE,
    GESTURE_SIGN_IN,
    GESTURE_CAPTCHA,
    GESTURE_PRIVATE_SESSION,
})

GESTURE_INSTALL_ALTERNATE_BROWSER = "install_alternate_browser"
FORBIDDEN_GESTURES = frozenset({GESTURE_INSTALL_ALTERNATE_BROWSER})

KNOWN_GESTURES = READONLY_GESTURES | RESERVED_GESTURES | FORBIDDEN_GESTURES
EFFECTFUL_GESTURES = RESERVED_GESTURES

# --- verdicts de droit ------------------------------------------------------
ADMITTED = "ADMITTED"
ADMITTED_MUTATION = "ADMITTED_MUTATION"
REFUSED_DOMAIN = "REFUSED_DOMAIN"
REFUSED_GESTURE = "REFUSED_GESTURE"
RESERVED_AWAIT_OWNER = "RESERVED_AWAIT_OWNER"

# --- etapes du pipeline -----------------------------------------------------
STAGE_PREPARED = "PREPARED"
STAGE_RIGHT_CHECKED = "RIGHT_CHECKED"
STAGE_EXECUTED = "EXECUTED"
STAGE_CLOSED = "CLOSED"

# --- issue d'effet et verification ------------------------------------------
EFFECT_DONE = "EFFECT_DONE"
EFFECT_AMBIGUOUS = "EFFECT_AMBIGUOUS"
VERIFIED = "VERIFIED"
BLOCK_RESULT_MISMATCH = "BLOCK_RESULT_MISMATCH"
UNKNOWN_EFFECT_OUTCOME = "UNKNOWN_EFFECT_OUTCOME"


class Refusal(Exception):
    """Refus technique du contrat (aucun effet produit)."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- fixtures ---------------------------------------------------------------
@dataclass(frozen=True)
class FixtureAction:
    """Geste fixture : observation declaree, eventuel effet ambigu, cible."""

    gesture: str
    target: str
    observation: str
    ambiguous: bool = False
    navigate_to: Optional[str] = None


@dataclass(frozen=True)
class FixturePage:
    url: str
    domain: str
    title: str
    lines: Tuple[str, ...] = ()
    actions: Mapping[Tuple[str, str], FixtureAction] = field(default_factory=dict)

    def action(self, gesture: str, target: str) -> FixtureAction:
        found = self.actions.get((gesture, target))
        if found is None:
            raise Refusal("TARGET_NOT_IN_FIXTURE")
        return found


class FixtureWorld:
    """Monde ferme : aucune URL hors fixture n'existe."""

    def __init__(self, pages: Iterable[FixturePage]):
        by_url: Dict[str, FixturePage] = {}
        for page in pages:
            if not page.url or not page.domain:
                raise Refusal("INVALID_FIXTURE")
            if page.url in by_url:
                raise Refusal("DUPLICATE_PAGE")
            for key, action in page.actions.items():
                if key != (action.gesture, action.target):
                    raise Refusal("INVALID_FIXTURE")
                if action.gesture not in KNOWN_GESTURES:
                    raise Refusal("GESTURE_FORBIDDEN")
                if action.gesture in FORBIDDEN_GESTURES:
                    raise Refusal("GESTURE_FORBIDDEN")
                if not action.observation:
                    raise Refusal("INVALID_FIXTURE")
            by_url[page.url] = page
        for page in by_url.values():
            for action in page.actions.values():
                if action.navigate_to is not None and action.navigate_to not in by_url:
                    raise Refusal("INVALID_FIXTURE")
        self._pages = by_url

    def page(self, url: str) -> FixturePage:
        found = self._pages.get(url)
        if found is None:
            raise Refusal("URL_NOT_IN_FIXTURE")
        return found

    @property
    def urls(self) -> Tuple[str, ...]:
        return tuple(sorted(self._pages))


class RightsPolicy:
    """Droits par domaine : seuls les gestes listes sont admis."""

    def __init__(self, allowed: Mapping[str, Iterable[str]]):
        policy: Dict[str, frozenset] = {}
        for domain, gestures in allowed.items():
            if not domain:
                raise Refusal("INVALID_FIXTURE")
            for gesture in gestures:
                if gesture not in KNOWN_GESTURES or gesture in FORBIDDEN_GESTURES:
                    raise Refusal("GESTURE_FORBIDDEN")
            policy[domain] = frozenset(gestures)
        self._allowed = policy

    def gestures_for(self, domain: str) -> Optional[frozenset]:
        return self._allowed.get(domain)

    @property
    def domains(self) -> Tuple[str, ...]:
        return tuple(sorted(self._allowed))


@dataclass(frozen=True)
class OwnerAuthorization:
    """Autorisation OWNER explicite et nominative pour une mutation reservee."""

    token: str
    domain: str
    gesture: str
    target: Optional[str] = None

    def covers(self, domain: str, gesture: str, target: str) -> bool:
        return (
            self.domain == domain
            and self.gesture == gesture
            and (self.target is None or self.target == target)
        )


@dataclass(frozen=True)
class RightVerdict:
    verdict: str
    reason: str
    authorization_token: Optional[str] = None


@dataclass(frozen=True)
class GestureResult:
    result_id: str
    effect_id: str
    observation: str
    outcome: str
    synthetic: str = SYNTHETIC


@dataclass
class ActionTicket:
    ticket_id: str
    session_id: str
    domain: str
    gesture: str
    target: str
    expected: str
    stage: str = STAGE_PREPARED
    right: Optional[str] = None
    authorization_token: Optional[str] = None
    result: Optional[GestureResult] = None
    verification: Optional[str] = None
    receipt_id: Optional[str] = None


class IsolatedBrowser:
    """Contexte de navigation isole, synthetique, sans aucun effet externe."""

    def __init__(
        self,
        world: FixtureWorld,
        rights: RightsPolicy,
        session_id: str,
        start_url: str,
        owner_authorizations: Iterable[OwnerAuthorization] = (),
        clock: Callable[[], float] = time.time,
    ):
        if not session_id:
            raise Refusal("INVALID_SESSION")
        self._world = world
        self._rights = rights
        self.session_id = session_id
        self._page = world.page(start_url)
        self._history: List[str] = [self._page.url]
        self._clock = clock
        self._seq = 0
        self._tickets: Dict[str, ActionTicket] = {}
        self._effects: Dict[Tuple[str, str, str], Dict[str, Any]] = {}
        self._receipts: Dict[str, Dict[str, Any]] = {}
        self._refusals: List[Dict[str, Any]] = []
        self._authorizations: List[Dict[str, Any]] = [
            {"authorization": auth, "consumed": False} for auth in owner_authorizations
        ]

    # -- pipeline : 1. preparer action et domaine ----------------------------
    def prepare(
        self,
        domain: str,
        gesture: str,
        target: str,
        expected: Optional[str] = None,
    ) -> ActionTicket:
        if gesture in FORBIDDEN_GESTURES:
            self._record_refusal(domain, gesture, target, "GESTURE_FORBIDDEN")
            raise Refusal("GESTURE_FORBIDDEN")
        if gesture not in KNOWN_GESTURES:
            self._record_refusal(domain, gesture, target, "GESTURE_UNKNOWN")
            raise Refusal("GESTURE_UNKNOWN")
        if domain != self._page.domain:
            self._record_refusal(domain, gesture, target, "DOMAIN_NOT_CURRENT")
            raise Refusal("DOMAIN_NOT_CURRENT")
        action = self._page.action(gesture, target)  # TARGET_NOT_IN_FIXTURE si absent
        if gesture in EFFECTFUL_GESTURES:
            self._assert_effect_replayable(domain, gesture, target)
        self._seq += 1
        ticket = ActionTicket(
            ticket_id=digest_text(canonical({
                "session": self.session_id,
                "seq": self._seq,
                "domain": domain,
                "gesture": gesture,
                "target": target,
            })),
            session_id=self.session_id,
            domain=domain,
            gesture=gesture,
            target=target,
            expected=action.observation if expected is None else expected,
        )
        self._tickets[ticket.ticket_id] = ticket
        return ticket

    # -- pipeline : 2. verifier le droit -------------------------------------
    def check_right(self, ticket: ActionTicket) -> RightVerdict:
        self._assert_owned(ticket)
        if ticket.stage != STAGE_PREPARED:
            raise Refusal("STAGE_ORDER")
        allowed = self._rights.gestures_for(ticket.domain)
        token: Optional[str] = None
        if allowed is None:
            verdict, reason = REFUSED_DOMAIN, "DOMAIN_NOT_AUTHORIZED"
        elif ticket.gesture in RESERVED_GESTURES:
            match = self._find_authorization(ticket, consume=False)
            if match is None:
                verdict, reason = RESERVED_AWAIT_OWNER, "MUTATION_REQUIRES_OWNER_AUTHORIZATION"
            else:
                verdict, reason, token = ADMITTED_MUTATION, "OWNER_AUTHORIZED", match.token
        elif ticket.gesture in allowed:
            verdict, reason = ADMITTED, "GESTURE_ADMITTED"
        else:
            verdict, reason = REFUSED_GESTURE, "GESTURE_NOT_ADMITTED_FOR_DOMAIN"
        ticket.right = verdict
        ticket.authorization_token = token
        ticket.stage = STAGE_RIGHT_CHECKED
        return RightVerdict(verdict, reason, token)

    # -- pipeline : 3. executer le geste precis dans le contexte isole -------
    def execute(self, ticket: ActionTicket) -> GestureResult:
        self._assert_owned(ticket)
        if ticket.stage == STAGE_PREPARED:
            self._record_refusal(ticket.domain, ticket.gesture, ticket.target, "RIGHT_NOT_CHECKED")
            raise Refusal("RIGHT_NOT_CHECKED")
        if ticket.stage != STAGE_RIGHT_CHECKED:
            raise Refusal("STAGE_ORDER")
        if ticket.right in (REFUSED_DOMAIN, REFUSED_GESTURE):
            self._record_refusal(ticket.domain, ticket.gesture, ticket.target, ticket.right)
            raise Refusal(ticket.right)
        if ticket.right == RESERVED_AWAIT_OWNER:
            self._record_refusal(ticket.domain, ticket.gesture, ticket.target, "RESERVED_AWAIT_OWNER")
            raise Refusal("RESERVED_AWAIT_OWNER")
        if ticket.right not in (ADMITTED, ADMITTED_MUTATION):
            raise Refusal("RIGHT_NOT_CHECKED")
        key = (ticket.domain, ticket.gesture, ticket.target)
        if ticket.gesture in EFFECTFUL_GESTURES:
            self._assert_effect_replayable(*key)
            if self._find_authorization(ticket, consume=True) is None:
                self._record_refusal(*key, "AUTHORIZATION_CONSUMED")
                raise Refusal("AUTHORIZATION_CONSUMED")
        action = self._page.action(ticket.gesture, ticket.target)
        outcome = EFFECT_AMBIGUOUS if action.ambiguous else EFFECT_DONE
        effect_id = digest_text(canonical({
            "session": self.session_id,
            "ticket": ticket.ticket_id,
            "domain": ticket.domain,
            "gesture": ticket.gesture,
            "target": ticket.target,
        }))
        result = GestureResult(
            result_id=digest_text(canonical({"effect": effect_id, "observation": action.observation})),
            effect_id=effect_id,
            observation=action.observation,
            outcome=outcome,
        )
        if ticket.gesture in EFFECTFUL_GESTURES:
            self._effects[key] = {
                "effect_id": effect_id,
                "domain": ticket.domain,
                "gesture": ticket.gesture,
                "target": ticket.target,
                "outcome": outcome,
                "created": self._clock(),
                "receipt_id": None,
            }
        if action.navigate_to is not None and outcome == EFFECT_DONE:
            self._page = self._world.page(action.navigate_to)
            self._history.append(self._page.url)
        ticket.result = result
        ticket.stage = STAGE_EXECUTED
        return result

    # -- pipeline : 4. verifier le resultat et le recu -----------------------
    def verify(self, ticket: ActionTicket) -> Dict[str, Any]:
        self._assert_owned(ticket)
        if ticket.stage == STAGE_CLOSED:
            raise Refusal("ALREADY_CLOSED")
        if ticket.stage != STAGE_EXECUTED:
            raise Refusal("NOT_EXECUTED")
        result = ticket.result
        assert result is not None
        if result.outcome == EFFECT_AMBIGUOUS:
            ticket.verification = UNKNOWN_EFFECT_OUTCOME
            ticket.stage = STAGE_CLOSED
            return {
                "status": UNKNOWN_EFFECT_OUTCOME,
                "reason": "EFFECT_OUTCOME_UNKNOWN_NO_RECEIPT",
                "receipt": None,
            }
        if result.observation != ticket.expected:
            ticket.verification = BLOCK_RESULT_MISMATCH
            ticket.stage = STAGE_CLOSED
            self._record_refusal(ticket.domain, ticket.gesture, ticket.target, "PROPOSAL_MISMATCH")
            return {
                "status": BLOCK_RESULT_MISMATCH,
                "reason": "OBSERVATION_MISMATCH_NO_RECEIPT",
                "receipt": None,
            }
        receipt_id = digest_text(canonical({
            "session": self.session_id,
            "ticket": ticket.ticket_id,
            "effect": result.effect_id,
        }))
        evidence = canonical({
            "session_id": self.session_id,
            "ticket_id": ticket.ticket_id,
            "domain": ticket.domain,
            "gesture": ticket.gesture,
            "target": ticket.target,
            "effect_id": result.effect_id,
            "result_id": result.result_id,
            "observed_sha256": digest_text(result.observation),
            "expected_sha256": digest_text(ticket.expected),
            "outcome": result.outcome,
            "synthetic": SYNTHETIC,
            "physical_usage": PHYSICAL_USAGE,
        })
        receipt = {
            "receipt_id": receipt_id,
            "session_id": self.session_id,
            "ticket_id": ticket.ticket_id,
            "effect_id": result.effect_id,
            "domain": ticket.domain,
            "gesture": ticket.gesture,
            "target": ticket.target,
            "observed_sha256": digest_text(result.observation),
            "expected_sha256": digest_text(ticket.expected),
            "synthetic": SYNTHETIC,
            "physical_usage": PHYSICAL_USAGE,
            "created": self._clock(),
            "evidence": evidence,
        }
        self._receipts[receipt_id] = receipt
        if (ticket.domain, ticket.gesture, ticket.target) in self._effects:
            self._effects[(ticket.domain, ticket.gesture, ticket.target)]["receipt_id"] = receipt_id
        ticket.receipt_id = receipt_id
        ticket.verification = VERIFIED
        ticket.stage = STAGE_CLOSED
        return {"status": VERIFIED, "reason": "RESULT_AND_RECEIPT_VERIFIED", "receipt": receipt}

    # -- garde installation ---------------------------------------------------
    def install_alternate_browser(self) -> None:
        """Un navigateur alternatif n'est jamais installe de force."""
        self._record_refusal("-", GESTURE_INSTALL_ALTERNATE_BROWSER, "-", "INSTALL_REFUSED")
        raise Refusal("INSTALL_REFUSED")

    # -- lecture client : etat navigateur + rendu ecran ----------------------
    def capture_state(self) -> Dict[str, Any]:
        page = self._page
        width = 72
        frame = ["+" + "-" * width + "+", "| " + SYNTHETIC.ljust(width - 2) + "|"]
        frame.append("| " + page.url.ljust(width - 2) + "|")
        frame.append("| " + page.title.ljust(width - 2) + "|")
        frame.append("+" + "-" * width + "+")
        for line in page.lines:
            frame.append("| " + line.ljust(width - 2) + "|")
        for (gesture, target), action in sorted(page.actions.items()):
            suffix = " -> " + action.navigate_to if action.navigate_to else ""
            frame.append("| " + ("> " + gesture + ":" + target + suffix).ljust(width - 2) + "|")
        frame.append("+" + "-" * width + "+")
        frame.append("| " + ("physical_usage=" + PHYSICAL_USAGE).ljust(width - 2) + "|")
        frame.append("+" + "-" * width + "+")
        state = {
            "session_id": self.session_id,
            "browser": BROWSER_KIND,
            "synthetic": SYNTHETIC,
            "physical_usage": PHYSICAL_USAGE,
            "url": page.url,
            "domain": page.domain,
            "title": page.title,
            "history": list(self._history),
            "effects": [dict(entry) for entry in self._effects.values()],
            "receipts": sorted(self._receipts),
            "refusals": [dict(entry) for entry in self._refusals],
        }
        return {"screenshot": "\n".join(frame), "state": state}

    def receipts(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(dict(receipt) for receipt in self._receipts.values())

    def effects(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(dict(entry) for entry in self._effects.values())

    def refusals(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(dict(entry) for entry in self._refusals)

    # -- internes -------------------------------------------------------------
    def _assert_owned(self, ticket: ActionTicket) -> None:
        if self._tickets.get(ticket.ticket_id) is not ticket or ticket.session_id != self.session_id:
            raise Refusal("FOREIGN_TICKET")

    def _assert_effect_replayable(self, domain: str, gesture: str, target: str) -> None:
        prior = self._effects.get((domain, gesture, target))
        if prior is None:
            return
        if prior["outcome"] == EFFECT_AMBIGUOUS:
            self._record_refusal(domain, gesture, target, "AMBIGUOUS_EFFECT_NO_REPEAT")
            raise Refusal("AMBIGUOUS_EFFECT_NO_REPEAT")
        self._record_refusal(domain, gesture, target, "EFFECT_UNIQUE")
        raise Refusal("EFFECT_UNIQUE")

    def _find_authorization(self, ticket: ActionTicket, consume: bool) -> Optional[OwnerAuthorization]:
        for entry in self._authorizations:
            if entry["consumed"]:
                continue
            auth: OwnerAuthorization = entry["authorization"]
            if auth.covers(ticket.domain, ticket.gesture, ticket.target):
                if consume:
                    entry["consumed"] = True
                return auth
        return None

    def _record_refusal(self, domain: str, gesture: str, target: str, reason: str) -> None:
        self._refusals.append({
            "domain": domain,
            "gesture": gesture,
            "target": target,
            "reason": reason,
            "created": self._clock(),
        })
