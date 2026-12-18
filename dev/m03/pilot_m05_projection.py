"""DEV bridge from one checked pilot question to the pinned M05 renderer.

Only the git.source contradiction fixture is in scope. This is not a
general HTML parser, a listener, delivery authorization or a model adapter.
"""
from __future__ import annotations

import re

from jarvis.core import Refusal, canonical, digest

ACTION = "RECONCILE_SOURCE_TEST"
TOOL = "git.source"
LABEL = "Avis documentaire M04, confirmé par la règle M02 sans modèle"
DISPLAY_ACTION = "Ne pas conclure sur git.source : réconcilier d’abord les deux résultats contradictoires."
OUTCOMES = {"FAIL":"Un résultat négatif est consigné pour git.source.",
            "PASS":"Un résultat positif est consigné pour git.source."}


class CheckedPilotDisplay:
    """One renderer instance with no retained advice across Store fences."""

    def __init__(self,fence):
        self.fence=fence
        self.origin=None
        self.confirmed=False

    def reset(self):
        self.origin=None
        self.confirmed=False

    def bind(self,checked,admitted):
        self.reset()
        if (type(checked) is not dict or checked.get("status")!="NON_AUTHORIZING_ADVICE"
                or checked.get("origin")!="CHECKED_PROPOSAL" or checked.get("authority_granted") is not False
                or self.fence._scope_tx_cookie is None):
            return False
        item=checked["advice"]
        if (item.get("action")!=ACTION or item.get("tool")!=TOOL or item.get("usage")!="NON_ETABLI"
                or type(item.get("evidence")) is not list or len(item["evidence"])!=2):
            return False
        outcomes=[]
        for ref in item["evidence"]:
            v=admitted.resolve(ref["source"],ref["ligne"])
            if v["outil"]!=TOOL or v["repere"]!=ref or v["etape"]!="TEST" or v["constat"] not in OUTCOMES:
                return False
            outcomes.append(v["constat"])
        if set(outcomes)!=set(OUTCOMES):
            return False
        self.origin=(self.fence._scope_tx_cookie,digest(canonical(admitted.advice).encode()),
                     item["action"],canonical(item["evidence"]),tuple(outcomes))
        return True

    def decide(self,view,current,*,intent):
        from json import loads
        self.confirmed=False
        if not self.origin or intent!="L06_NEXT_STEP_FROM_VERIFIED_PROOFS":
            raise Refusal("PILOT_DISPLAY_NOT_AVAILABLE")
        cookie,projection,action,refs,_=self.origin
        if (cookie is not self.fence._scope_tx_cookie or not self.fence.db.in_transaction
                or digest(canonical(view).encode())!=projection or current() is not True):
            raise Refusal("PILOT_DISPLAY_NOT_AVAILABLE")
        self.confirmed=True
        return dict(decision_route="VERIFIED_RULE_NO_MODEL",public_action=action,wire_calls=0,tool_calls=0,
            synthetic_reviewed_evidence=loads(refs),inferred_live_usage=False,new_execution_authority=False)

    def verify_frame(self,body):
        """Compare actual bytes at handoff with the verified decision and facts."""
        if (not self.confirmed or not self.origin or self.origin[0] is not self.fence._scope_tx_cookie
                or not self.fence.db.in_transaction or type(body) is not bytes or not 1<=len(body)<=262144):
            return False
        try:
            html=body.decode("utf-8")
        except UnicodeError:
            return False
        action=re.findall(r'<p><strong>Recommandation :</strong> ([^<]+)</p>',html)
        anchors=re.findall(r'<a href="#avis-justification-([0-9]+)">',html)
        refs=re.findall(r'<li id="avis-justification-([0-9]+)">([^<]+)</li>',html)
        want=list(zip(("1","2"),(OUTCOMES[value] for value in self.origin[-1]),strict=True))
        return (action==[DISPLAY_ACTION] and html.count(LABEL)==1
                and anchors==["1","2"] and refs==want)
