"""Tests nominaux et negatifs du contrat SFD F08 — navigation isolee (DEV local).

Couvre chaque critere d'acceptation : pipeline prepare -> droit -> execution ->
verification/recu, gestes admis uniquement, mutations reservees sur autorisation,
pas de session privee non admise, pas d'installation forcee, effet unique et
aucune repetition d'effet ambigu, fixtures uniquement, etat/rendu lisibles sans
pretention d'usage physique. Preuve locale seulement : ce n'est pas une
qualification produit.
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import sfd_f08_contract_aba99ddc as contract

HOME_URL = "fixture://docs.local/home"
GUIDE_URL = "fixture://guide.local/guide"
CART_URL = "fixture://shop.local/cart"


def build_world() -> contract.FixtureWorld:
    home = contract.FixturePage(
        url=HOME_URL,
        domain="docs.local",
        title="Docs Home",
        lines=("synthetic fixture page", "no real browsing here"),
        actions={
            ("view", "page"): contract.FixtureAction("view", "page", "VIEW docs.local/home"),
            ("scroll", "page"): contract.FixtureAction("scroll", "page", "SCROLL docs.local/home"),
            ("click", "guide_link"): contract.FixtureAction(
                "click", "guide_link", "NAVIGATE guide.local/guide", navigate_to=GUIDE_URL
            ),
            ("submit_form", "newsletter"): contract.FixtureAction(
                "submit_form", "newsletter", "FORM_SUBMITTED newsletter"
            ),
            ("submit_form", "survey"): contract.FixtureAction("submit_form", "survey", "FORM_SUBMITTED survey"),
            ("sign_in", "account"): contract.FixtureAction("sign_in", "account", "SIGN_IN account"),
            ("captcha", "challenge"): contract.FixtureAction(
                "captcha", "challenge", "CAPTCHA_PRESENTED challenge"
            ),
            ("private_session", "session"): contract.FixtureAction(
                "private_session", "session", "PRIVATE_SESSION_OPENED session"
            ),
        },
    )
    guide = contract.FixturePage(
        url=GUIDE_URL,
        domain="guide.local",
        title="Guide",
        lines=("synthetic guide page",),
        actions={
            ("view", "page"): contract.FixtureAction("view", "page", "VIEW guide.local/guide"),
            # existe en fixture mais non admis par les droits de guide.local
            ("scroll", "page"): contract.FixtureAction("scroll", "page", "SCROLL guide.local/guide"),
            ("click", "home_link"): contract.FixtureAction(
                "click", "home_link", "NAVIGATE docs.local/home", navigate_to=HOME_URL
            ),
            ("purchase", "report"): contract.FixtureAction(
                "purchase", "report", "PURCHASE_OUTCOME_UNKNOWN report", ambiguous=True
            ),
            ("send_message", "support"): contract.FixtureAction(
                "send_message", "support", "MESSAGE_SENT support"
            ),
        },
    )
    cart = contract.FixturePage(
        url=CART_URL,
        domain="shop.local",
        title="Cart",
        lines=("synthetic cart page",),
        actions={("view", "page"): contract.FixtureAction("view", "page", "VIEW shop.local/cart")},
    )
    return contract.FixtureWorld([home, guide, cart])


def build_rights() -> contract.RightsPolicy:
    return contract.RightsPolicy({"docs.local": ("view", "scroll", "click"), "guide.local": ("view", "click")})


class SfdF08ContractTests(unittest.TestCase):
    def setUp(self):
        self.world = build_world()
        self.rights = build_rights()

    def session(self, start=HOME_URL, auths=(), sid="s-1"):
        return contract.IsolatedBrowser(
            self.world, self.rights, sid, start, owner_authorizations=auths, clock=lambda: 1000.0
        )

    def drive(self, browser, domain, gesture, target, expected=None):
        ticket = browser.prepare(domain, gesture, target, expected)
        verdict = browser.check_right(ticket)
        result = browser.execute(ticket)
        verification = browser.verify(ticket)
        return ticket, verdict, result, verification

    # ------------------------------ nominal --------------------------------
    def test_nominal_view_pipeline_produces_verified_receipt(self):
        browser = self.session()
        ticket, verdict, result, verification = self.drive(browser, "docs.local", "view", "page")
        self.assertEqual(verdict.verdict, contract.ADMITTED)
        self.assertEqual(result.observation, "VIEW docs.local/home")
        self.assertEqual(verification["status"], contract.VERIFIED)
        receipt = verification["receipt"]
        self.assertEqual(receipt["effect_id"], result.effect_id)
        self.assertEqual(receipt["expected_sha256"], receipt["observed_sha256"])
        self.assertEqual([r["receipt_id"] for r in browser.receipts()], [receipt["receipt_id"]])
        self.assertEqual(ticket.stage, contract.STAGE_CLOSED)

    def test_click_navigates_and_client_state_reflects_transition(self):
        browser = self.session()
        before = browser.capture_state()
        self.assertEqual(before["state"]["url"], HOME_URL)
        self.drive(browser, "docs.local", "click", "guide_link")
        after = browser.capture_state()
        self.assertEqual(after["state"]["url"], GUIDE_URL)
        self.assertEqual(after["state"]["domain"], "guide.local")
        self.assertEqual(after["state"]["history"], [HOME_URL, GUIDE_URL])
        self.assertIn(GUIDE_URL, after["screenshot"])

    def test_authorized_form_submit_produces_single_verified_receipt(self):
        auth = contract.OwnerAuthorization("AUTH-1", "docs.local", "submit_form", "newsletter")
        browser = self.session(auths=(auth,))
        ticket, verdict, result, verification = self.drive(browser, "docs.local", "submit_form", "newsletter")
        self.assertEqual(verdict.verdict, contract.ADMITTED_MUTATION)
        self.assertEqual(verdict.authorization_token, "AUTH-1")
        self.assertEqual(result.outcome, contract.EFFECT_DONE)
        self.assertEqual(verification["status"], contract.VERIFIED)
        effects = browser.effects()
        self.assertEqual(len(effects), 1)
        self.assertEqual(effects[0]["receipt_id"], verification["receipt"]["receipt_id"])

    def test_awaiting_owner_other_capacity_still_available(self):
        browser = self.session()
        ticket = browser.prepare("docs.local", "submit_form", "newsletter")
        verdict = browser.check_right(ticket)
        self.assertEqual(verdict.verdict, contract.RESERVED_AWAIT_OWNER)
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(ticket)
        self.assertEqual(caught.exception.reason, "RESERVED_AWAIT_OWNER")
        self.assertEqual(browser.effects(), ())
        self.assertEqual(browser.receipts(), ())
        # poursuite autonome d'une autre capacite admise, sans attendre OWNER
        _, _, _, verification = self.drive(browser, "docs.local", "view", "page")
        self.assertEqual(verification["status"], contract.VERIFIED)

    # ------------------------------ negatif ---------------------------------
    def test_reserved_mutations_refused_without_authorization(self):
        reserved_on_home = [
            ("submit_form", "newsletter"),
            ("submit_form", "survey"),
            ("sign_in", "account"),
            ("captcha", "challenge"),
            ("private_session", "session"),
        ]
        browser = self.session()
        for gesture, target in reserved_on_home:
            ticket = browser.prepare("docs.local", gesture, target)
            verdict = browser.check_right(ticket)
            self.assertEqual(verdict.verdict, contract.RESERVED_AWAIT_OWNER, (gesture, target))
            with self.assertRaises(contract.Refusal) as caught:
                browser.execute(ticket)
            self.assertEqual(caught.exception.reason, "RESERVED_AWAIT_OWNER", (gesture, target))
        guide = self.session(start=GUIDE_URL, sid="s-guide")
        for gesture, target in (("purchase", "report"), ("send_message", "support")):
            ticket = guide.prepare("guide.local", gesture, target)
            self.assertEqual(guide.check_right(ticket).verdict, contract.RESERVED_AWAIT_OWNER)
            with self.assertRaises(contract.Refusal):
                guide.execute(ticket)
        self.assertEqual(browser.effects(), ())
        self.assertEqual(browser.receipts(), ())
        self.assertEqual(guide.effects(), ())
        self.assertEqual(guide.receipts(), ())

    def test_private_session_never_opened_without_authorization(self):
        browser = self.session()
        ticket = browser.prepare("docs.local", "private_session", "session")
        self.assertEqual(browser.check_right(ticket).verdict, contract.RESERVED_AWAIT_OWNER)
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(ticket)
        self.assertEqual(caught.exception.reason, "RESERVED_AWAIT_OWNER")
        self.assertEqual(browser.capture_state()["state"]["url"], HOME_URL)

    def test_owner_authorization_is_single_use(self):
        auth = contract.OwnerAuthorization("AUTH-2", "docs.local", "submit_form")
        browser = self.session(auths=(auth,))
        first = browser.prepare("docs.local", "submit_form", "newsletter")
        second = browser.prepare("docs.local", "submit_form", "survey")
        browser.check_right(first)
        browser.check_right(second)
        browser.execute(first)
        self.assertEqual(browser.verify(first)["status"], contract.VERIFIED)
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(second)
        self.assertEqual(caught.exception.reason, "AUTHORIZATION_CONSUMED")
        self.assertEqual(len(browser.effects()), 1)

    def test_ambiguous_effect_recorded_once_and_never_repeated(self):
        auth = contract.OwnerAuthorization("AUTH-3", "guide.local", "purchase", "report")
        browser = self.session(start=GUIDE_URL, auths=(auth,))
        first = browser.prepare("guide.local", "purchase", "report")
        second = browser.prepare("guide.local", "purchase", "report")
        browser.check_right(first)
        browser.check_right(second)
        result = browser.execute(first)
        self.assertEqual(result.outcome, contract.EFFECT_AMBIGUOUS)
        verification = browser.verify(first)
        self.assertEqual(verification["status"], contract.UNKNOWN_EFFECT_OUTCOME)
        self.assertIsNone(verification["receipt"])
        # aucune repetition de l'effet ambigu : ni sur un billet deja verifie...
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(second)
        self.assertEqual(caught.exception.reason, "AMBIGUOUS_EFFECT_NO_REPEAT")
        # ...ni sur un nouveau billet
        with self.assertRaises(contract.Refusal) as caught:
            browser.prepare("guide.local", "purchase", "report")
        self.assertEqual(caught.exception.reason, "AMBIGUOUS_EFFECT_NO_REPEAT")
        self.assertEqual(len(browser.effects()), 1)
        self.assertEqual(browser.receipts(), ())

    def test_effect_unique_second_mutation_refused(self):
        auth = contract.OwnerAuthorization("AUTH-4", "guide.local", "send_message", "support")
        browser = self.session(start=GUIDE_URL, auths=(auth,))
        first = browser.prepare("guide.local", "send_message", "support")
        second = browser.prepare("guide.local", "send_message", "support")
        browser.check_right(first)
        browser.check_right(second)
        browser.execute(first)
        self.assertEqual(browser.verify(first)["status"], contract.VERIFIED)
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(second)
        self.assertEqual(caught.exception.reason, "EFFECT_UNIQUE")
        with self.assertRaises(contract.Refusal) as caught:
            browser.prepare("guide.local", "send_message", "support")
        self.assertEqual(caught.exception.reason, "EFFECT_UNIQUE")
        self.assertEqual(len(browser.effects()), 1)

    def test_pipeline_stage_order_enforced(self):
        browser = self.session()
        ticket = browser.prepare("docs.local", "view", "page")
        with self.assertRaises(contract.Refusal) as caught:
            browser.verify(ticket)
        self.assertEqual(caught.exception.reason, "NOT_EXECUTED")
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(ticket)
        self.assertEqual(caught.exception.reason, "RIGHT_NOT_CHECKED")
        browser.check_right(ticket)
        with self.assertRaises(contract.Refusal) as caught:
            browser.check_right(ticket)
        self.assertEqual(caught.exception.reason, "STAGE_ORDER")
        browser.execute(ticket)
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(ticket)
        self.assertEqual(caught.exception.reason, "STAGE_ORDER")
        self.assertEqual(browser.verify(ticket)["status"], contract.VERIFIED)
        with self.assertRaises(contract.Refusal) as caught:
            browser.verify(ticket)
        self.assertEqual(caught.exception.reason, "ALREADY_CLOSED")

    def test_install_alternate_browser_never_forced(self):
        browser = self.session()
        with self.assertRaises(contract.Refusal) as caught:
            browser.install_alternate_browser()
        self.assertEqual(caught.exception.reason, "INSTALL_REFUSED")
        with self.assertRaises(contract.Refusal) as caught:
            browser.prepare("docs.local", "install_alternate_browser", "firefox")
        self.assertEqual(caught.exception.reason, "GESTURE_FORBIDDEN")
        self.assertEqual(browser.receipts(), ())

    def test_fixture_rejects_installation_actions(self):
        page = contract.FixturePage(
            url="fixture://bad.local/x",
            domain="bad.local",
            title="Bad",
            actions={
                ("install_alternate_browser", "firefox"): contract.FixtureAction(
                    "install_alternate_browser", "firefox", "INSTALLED"
                )
            },
        )
        with self.assertRaises(contract.Refusal) as caught:
            contract.FixtureWorld([page])
        self.assertEqual(caught.exception.reason, "GESTURE_FORBIDDEN")

    def test_only_admitted_gestures_for_each_domain(self):
        # le geste existe en fixture sur ce domaine mais n'y est pas admis
        guide = self.session(start=GUIDE_URL, sid="s-guide")
        ticket = guide.prepare("guide.local", "scroll", "page")
        verdict = guide.check_right(ticket)
        self.assertEqual(verdict.verdict, contract.REFUSED_GESTURE)
        with self.assertRaises(contract.Refusal) as caught:
            guide.execute(ticket)
        self.assertEqual(caught.exception.reason, "REFUSED_GESTURE")
        self.assertEqual(guide.effects(), ())
        self.assertEqual(guide.receipts(), ())
        # le meme geste, admis sur docs.local, s'execute normalement
        home = self.session(sid="s-home")
        _, verdict, _, verification = self.drive(home, "docs.local", "scroll", "page")
        self.assertEqual(verdict.verdict, contract.ADMITTED)
        self.assertEqual(verification["status"], contract.VERIFIED)

    def test_unknown_domain_refused_by_right_check(self):
        browser = self.session(start=CART_URL, sid="s-shop")
        ticket = browser.prepare("shop.local", "view", "page")
        verdict = browser.check_right(ticket)
        self.assertEqual(verdict.verdict, contract.REFUSED_DOMAIN)
        with self.assertRaises(contract.Refusal) as caught:
            browser.execute(ticket)
        self.assertEqual(caught.exception.reason, "REFUSED_DOMAIN")
        self.assertEqual(browser.receipts(), ())

    def test_target_outside_fixture_refused(self):
        browser = self.session()
        with self.assertRaises(contract.Refusal) as caught:
            browser.prepare("docs.local", "view", "external-https-target")
        self.assertEqual(caught.exception.reason, "TARGET_NOT_IN_FIXTURE")
        with self.assertRaises(contract.Refusal) as caught:
            self.world.page("https://real-world.example/")
        self.assertEqual(caught.exception.reason, "URL_NOT_IN_FIXTURE")

    def test_wrong_client_expectation_blocks_false_success(self):
        browser = self.session()
        ticket = browser.prepare("docs.local", "view", "page", expected="VIEW forged success")
        browser.check_right(ticket)
        browser.execute(ticket)
        verification = browser.verify(ticket)
        self.assertEqual(verification["status"], contract.BLOCK_RESULT_MISMATCH)
        self.assertIsNone(verification["receipt"])
        self.assertEqual(browser.receipts(), ())
        with self.assertRaises(contract.Refusal) as caught:
            browser.verify(ticket)
        self.assertEqual(caught.exception.reason, "ALREADY_CLOSED")

    def test_foreign_ticket_rejected_between_sessions(self):
        first = self.session(sid="s-1")
        second = self.session(sid="s-2")
        ticket = first.prepare("docs.local", "view", "page")
        with self.assertRaises(contract.Refusal) as caught:
            second.check_right(ticket)
        self.assertEqual(caught.exception.reason, "FOREIGN_TICKET")
        with self.assertRaises(contract.Refusal) as caught:
            second.execute(ticket)
        self.assertEqual(caught.exception.reason, "FOREIGN_TICKET")

    def test_isolated_sessions_share_no_effects_or_receipts(self):
        auth = contract.OwnerAuthorization("AUTH-5", "docs.local", "submit_form", "newsletter")
        first = self.session(sid="s-1", auths=(auth,))
        second = self.session(sid="s-2")
        self.drive(first, "docs.local", "submit_form", "newsletter")
        self.assertEqual(len(first.effects()), 1)
        self.assertEqual(second.effects(), ())
        self.assertEqual(second.receipts(), ())
        # l'effet unique est propre a la session : l'autre session peut agir
        self.drive(second, "docs.local", "view", "page")
        self.assertEqual(len(second.receipts()), 1)
        self.assertNotEqual(first.receipts()[0]["session_id"], second.receipts()[0]["session_id"])

    def test_state_is_client_readable_and_claims_no_physical_usage(self):
        browser = self.session()
        self.drive(browser, "docs.local", "view", "page")
        captured = browser.capture_state()
        screenshot, state = captured["screenshot"], captured["state"]
        self.assertIsInstance(screenshot, str)
        self.assertIn(HOME_URL, screenshot)
        self.assertIn("Docs Home", screenshot)
        self.assertIn(contract.SYNTHETIC, screenshot)
        self.assertIn("physical_usage=" + contract.PHYSICAL_USAGE, screenshot)
        self.assertEqual(state["physical_usage"], contract.PHYSICAL_USAGE)
        self.assertEqual(state["synthetic"], contract.SYNTHETIC)
        self.assertEqual(state["browser"], contract.BROWSER_KIND)
        self.assertEqual(state["url"], HOME_URL)
        self.assertEqual(len(state["effects"]), 0)  # lecture seule : aucun effet de mutation
        self.assertEqual(len(state["receipts"]), 1)
        for receipt in browser.receipts():
            self.assertEqual(receipt["physical_usage"], contract.PHYSICAL_USAGE)
            self.assertEqual(receipt["synthetic"], contract.SYNTHETIC)

    def test_receipts_are_unique_and_bijection_with_verified_actions(self):
        browser = self.session()
        self.drive(browser, "docs.local", "view", "page")
        self.drive(browser, "docs.local", "scroll", "page")
        receipts = browser.receipts()
        self.assertEqual(len(receipts), 2)
        ids = [receipt["receipt_id"] for receipt in receipts]
        effects = [receipt["effect_id"] for receipt in receipts]
        self.assertEqual(len(set(ids)), 2)
        self.assertEqual(len(set(effects)), 2)
        self.assertEqual(sorted(browser.capture_state()["state"]["receipts"]), sorted(ids))

    def test_refused_gesture_leaves_no_effect_and_no_receipt(self):
        browser = self.session()
        ticket = browser.prepare("docs.local", "sign_in", "account")
        verdict = browser.check_right(ticket)
        self.assertEqual(verdict.verdict, contract.RESERVED_AWAIT_OWNER)
        with self.assertRaises(contract.Refusal):
            browser.execute(ticket)
        self.assertEqual(browser.effects(), ())
        self.assertEqual(browser.receipts(), ())
        refusals = browser.refusals()
        self.assertEqual([entry["reason"] for entry in refusals], ["RESERVED_AWAIT_OWNER"])

    # --------------------- contrat local : pas d'externe --------------------
    def test_module_is_local_contract_only(self):
        source = (Path(__file__).resolve().parent / "sfd_f08_contract_aba99ddc.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imported = set()
        calls = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imported.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imported.add(node.module.split(".")[0])
            elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                calls.add(node.func.id)
        self.assertTrue(
            imported <= {"__future__", "hashlib", "json", "time", "dataclasses", "typing"},
            f"imports externes interdits: {sorted(imported)}",
        )
        for forbidden in ("open", "exec", "eval", "compile", "__import__", "input"):
            self.assertNotIn(forbidden, calls)
        self.assertNotIn("socket", source)
        self.assertNotIn("subprocess", source)
        self.assertNotIn("selenium", source.lower())
        self.assertNotIn("playwright", source.lower())

    def test_scope_is_dev_candidate_only(self):
        self.assertEqual(contract.SCOPE, "DEV_CANDIDATE_ONLY")
        self.assertFalse(contract.PRODUCTION)
        self.assertTrue(contract.LOCAL_PROOF_IS_NOT_PRODUCT_QUALIFICATION)


if __name__ == "__main__":
    unittest.main()
