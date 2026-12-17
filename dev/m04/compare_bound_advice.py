"""What changed between two authorized M04 companion views, not two counters."""
from __future__ import annotations

from dev.m04.bound_tool_advice import TOOLS,active,need,project_for_recipient


def _validate_pair(views):
    for view in views:
        need(tuple(row["outil"] for row in view["outils"])==TOOLS
             and view["perimetre"]=="FIXTURE_SYNTHETIQUE_DEV")


def compare_companions(previous,current,*, previous_authority,current_authority):
    """Both independently authorizable, even if they concern the same document.

    Refuse to read or leak a historical decision merely because the new one is
    allowed. No re-reading of Git files or granting access to either request.
    """
    before=project_for_recipient(previous,**previous_authority)
    after=project_for_recipient(current,**current_authority)
    _validate_pair((before,after))
    changes=[]
    for a,b in zip(before["outils"],after["outils"],strict=True):
        dim=[]
        for key in ("exigence","livraison","test","usage"):
            old,new=a[key]["etat"],b[key]["etat"]
            if old!=new:
                item={"etape":key,"avant":old,"apres":new}
                if key=="test" and "CONTRADICTOIRE" in new:
                    item["reperes_actuels"]=b["test"]["sources"]
                dim.append(item)
        if dim:
            changes.append({"outil":a["outil"],"etapes":dim})
    need(active(previous_authority.get("may_release")) and active(current_authority.get("may_release")))
    return dict(schema="JARVIS-M04-TOOL-ADVICE-DIFF-FIXTURE/1", perimetre="FIXTURE_SYNTHETIQUE_DEV",
                changement=bool(changes or before["decision"]!=after["decision"]),
                decision_avant=before["decision"],decision_apres=after["decision"],
                changements_outils=changes, prochaine_action=after["prochaine_action"],
                limite="Comparaison de deux vues de test autorisées, pas une preuve d’état actuel.")
