"""M05 DEV · a separate, read-only view of the M06 quarantine checks."""
from __future__ import annotations

import argparse
from html import escape
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from jarvis.core import Store, canonical, digest
from jarvis.dashboard import _PILOT_CSS
from jarvis.m06_archive import compare_quarantined_copy
from jarvis.m06_review import ReviewError
from jarvis.model import strict_json


_STATES = {
    "MATCHED": ("Copie et pièces vérifiées", "Les quatre recherches retrouvent les mêmes libellés dans les sept contenus d’origine."),
    "RECEIPT_ONLY": ("Identité de l’archive vérifiée", "Les pièces n’ont pas été fournies pour cette lecture. Aucun chiffre de contenu réaffiché."),
    "MISSING": ("Comparaison refusée", "Les pièces fournies ne correspondent pas à la comparaison attendue. Les anciens chiffres n’ont pas été utilisés."),
    "STOP": ("Lecture refusée sous STOP", "Le STOP de la copie interdit cette lecture, même si le reçu conservé séparément correspond."),
    "UNKNOWN": ("Résultat non confirmé", "La copie et la preuve ne concordent pas dans cette portée. Aucun chiffre ni action de reprise."),
}
_TERMS = ("L06=ADMIS", "L06=REFUSÉ", "L06=REPORTÉ", "L06")
_PINS = ("archive_sha256", "attempt_id", "review_sha256", "request_digest", "task_id", "profiled_fence_sha256")


def _frozen(observation):
    """Detach and compare relevant controller data, not a local status cache."""
    return strict_json(canonical(observation))


def archive_card(copy, *, selected, current, retained=None):
    """Present only the selected DEV proof, with an independent fresh observation.

    The caller owns authority and supplies a quarantined copy. This does not
    open a user file, authenticate or restore an account, or create a route.
    Never pass a fixture resolver as proof of real permission.
    """
    base = dict(state="UNKNOWN", findings=[], authority_granted=False,
                resume_allowed=False, replay_allowed=False, effect_confirmed=False)
    try:
        # Keep a pinned context outside the copy and detach the selected bytes.
        project, task = selected
        checked = _frozen(current(project, task))
        keep = None if retained is None else {**retained, "sources": retained["sources"].copy()}
        try:
            proof = compare_quarantined_copy(copy, project=project, task_id=task, current=current, retained=keep)
        except ReviewError as failure:
            if str(failure) == "M06_BASELINE_SOURCES":
                return dict(base, state="MISSING")
            if str(failure) in ("M06_COPY_STOP","M06_STOP"):
                return dict(base, state="STOP")
            return base
        if (proof["status"] != "DEV_ARCHIVE_MATCH_ONLY" or proof["authority_granted"] is not False
              or proof["resume_allowed"] is not False or proof["replay_allowed"] is not False
              or _frozen(current(project, task)) != checked):
            return base
        if keep is None:
            return dict(base, state="RECEIPT_ONLY")
        if proof["retained"] != "DEV_SOURCE_RENDER_AND_COUNTS_MATCH" or keep != retained:
            return base
        brief = strict_json(keep["brief"].decode())
        if (brief["project"] != project or brief["task_id"] != task
              or any(brief[k] != checked[k] for k in _PINS if k != "archive_sha256")
              or brief["review"] != "DEV_TEXT_REVIEWED" or brief["semantic_claim"] != "UNKNOWN"
              or brief["authority_granted"] is not False or brief["task_finish"] != "NOT_EXECUTED"
              or brief["distinct_contents"] != 7
              or tuple(r["query"] for r in brief["findings"]) != _TERMS):
            return base
        findings = []
        for f in brief["findings"]:
            lo, hi = f["lower_bound"], f["upper_bound"]
            if not (type(lo) is int and type(hi) is int and 0 <= lo <= hi <= 7):
                return base
            findings.append(dict(term=f["query"], lower=lo, upper=hi))
        # Even a successful family of comparisons is not the next right to read.
        if _frozen(current(project, task)) != checked:
            return base
        return dict(base, state="MATCHED", findings=findings, references={k:checked[k] for k in _PINS})
    except Exception:
        return base


def _reference(label, value):
    v = "".join(f"<span>{escape(value[i:i+16])}</span>" for i in range(0,len(value),16))
    return f"<dt>{label}</dt><dd><code>{v}</code></dd>"


def render_recovery(case):
    """Only summary cards, never replay the old HTML or insert old excerpts."""
    cards = case["cards"]
    if case["scope"] != "SYNTHETIC_COPY_ONLY" or tuple(a["state"] for a in cards) != (
            "MATCHED","RECEIPT_ONLY","MISSING","STOP"):
        raise ValueError("M05_RECOVERY_VIEW_UNAVAILABLE")
    parts = ['''<!doctype html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<title>JARVIS · Lecture d’une copie vérifiée</title><style>''', _PILOT_CSS, '''
body{font-size:16px;line-height:1.45;padding:16px;overflow-wrap:anywhere;background-color:#f1f5f8;color:#14243c}
header,article,footer,main,summary,details{display:block}
header small{color:#0a5b63;font-weight:650}main{max-width:640px}h1{font-size:24px;line-height:1.15;margin:6px 0}
h2{font-size:19px;color:#14243c;margin:6px 0}article{background-color:#fff;border:1px solid #d5dfe6;margin:10px 0}
p,small,dt,footer{color:#41526b}p{margin:6px 0}small{font-size:14px}.hint{border-color:#a75618}
code{font:14px monospace;word-break:break-all}summary{padding:10px 0;min-height:26px;cursor:pointer;color:#0a5b63}
summary:focus-visible{outline:2px solid #126f79;outline-offset:3px}
code span{display:inline-block}dt{margin-top:8px}dd{margin:0}
@supports (display:list-item){summary{display:list-item}}
</style></head><body><main>
<header><small>JARVIS / ESSAI SYNTHÉTIQUE HORS LIGNE</small>
<h1>Lire le résultat d’une copie vérifiée</h1>
<p>Le dépôt Git et le cache de test ont disparu avant la vérification. La copie, la référence indépendante et les pièces de démonstration avaient été conservées.</p></header>''']
    for card in cards:
        state = card["state"]
        if not all(card[k] is False for k in ("authority_granted","resume_allowed","replay_allowed","effect_confirmed")):
            raise ValueError("M05_RECOVERY_VIEW_UNAVAILABLE")
        title, note = _STATES[state]
        parts.append(f'<article><h2>{title}</h2><p>{note}</p>')
        if state=="MATCHED":
            if tuple(f["term"] for f in card["findings"])!=_TERMS:
                raise ValueError("M05_RECOVERY_VIEW_UNAVAILABLE")
            parts.append('<ul>')
            for f in card["findings"]:
                lo, hi = f["lower"], f["upper"]
                if not (type(lo) is int and type(hi) is int and 0 <= lo <= hi <= 7):
                    raise ValueError("M05_RECOVERY_VIEW_UNAVAILABLE")
                val = str(lo) if lo == hi else f"{lo} à {hi}"
                parts.append(f'<li><bdi>{escape(f["term"])}</bdi> : <strong>{val} sur 7</strong></li>')
            parts.append('</ul><p>Les libellés opposés restent visibles. Ce n’est ni un vote ni une validation métier.</p>'
                         '<details><summary>Références de l’archive</summary><dl>')
            for label,k in (("Tâche","task_id"),("Demande","request_digest"),("Tentative","attempt_id"),
                            ("Avis M06","review_sha256"),("Copie contrôlée","archive_sha256")):
                parts.append(_reference(label,card["references"][k]))
            parts.append('</dl></details>')
        elif card["findings"] or "references" in card:
            raise ValueError("M05_RECOVERY_VIEW_UNAVAILABLE")
        parts.append('</article>')
    parts.append('<footer><p class="hint">Constats figés. Aucun accès aux projets réels, '
                 'aucun effet réel confirmé. Aucun droit de reprise ni de rejeu.</p></footer></main></body></html>')
    return "".join(parts)


def example():
    """Only the fixed seven-source synthetic case. No user paths or credentials."""
    from dev.m06.recover_example import _capture

    with TemporaryDirectory(prefix="m05-recovery-view-") as target:
        path = Path(target)/"copy.sqlite"
        with TemporaryDirectory(prefix="m05-recovery-origin-") as work:
            anchor,retained,counts = _capture(Path(work),path)
        assert not Path(work).exists()
        before=path.read_bytes()

        def separate_record(project, task):
            if (project,task)!=(anchor["project"],anchor["task_id"]):
                raise ValueError("Wrong scope")
            # Deliberately a fixture observation, not credentials or live rights.
            return dict(anchor,quarantined=True,stop=False,authority_current=True,
                        lease_invalidated=True,post_snapshot_effects="RECONCILED")

        selected=(anchor["project"],anchor["task_id"])
        with Store(path,Path(target)/"no-cache") as copy:
            args=dict(selected=selected,current=separate_record)
            full=archive_card(copy,retained=retained,**args)
            meta=archive_card(copy,**args)
            incomplete=dict(retained,sources=retained["sources"].copy())
            del incomplete["sources"]["ETAT.md"]
            missing=archive_card(copy,retained=incomplete,**args)
        assert before==path.read_bytes()
        stopped_path=Path(target)/"stopped.sqlite"
        stopped_path.write_bytes(before)
        with Store(stopped_path,Path(target)/"no-cache") as stopped:
            stopped.stop(anchor["project"])
            stop=archive_card(stopped,retained=retained,**args)
        assert before==path.read_bytes()
        assert [(a["lower"],a["upper"]) for a in full["findings"]]==counts
    return dict(scope="SYNTHETIC_COPY_ONLY",cards=[full,meta,missing,stop])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle",action="store_true",help="include the HTML and checks from this same DEV exercise")
    chosen=parser.parse_args()
    case=example()
    html=render_recovery(case)
    if chosen.bundle:
        html=canonical(dict(scope=case["scope"],report=case,html=html,html_sha256=digest(html.encode("utf-8"))))
    sys.stdout.buffer.write(html.encode("utf-8"))


if __name__=="__main__":
    if not __debug__:
        sys.exit("Run the synthetic example without -O")
    main()
