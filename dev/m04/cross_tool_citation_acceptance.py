"""M04: accept only the citations actually delivered for the corrected priority (DEV)."""
from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
import re
import runpy
import tempfile

from dev.m04.cross_tool_advice_fixture import ROOT,need,scenario
from jarvis.core import canonical


class Facts(HTMLParser):
    PREFIX="avis-justification-"
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links=[]
        self.rows={}
        self.active_id=None

    def handle_starttag(self,tag,attributes):
        attrs=dict(attributes)
        ref=attrs.get("href","")
        key=attrs.get("id","")
        if tag=="a" and ref.startswith("#"+self.PREFIX):
            self.links.append(ref[1:])
        if tag=="li" and key.startswith(self.PREFIX):
            need(key not in self.rows and self.active_id is None)
            self.rows[key]=""
            self.active_id=key

    def handle_endtag(self,tag):
        if tag=="li" and self.active_id:
            self.active_id=None

    def handle_data(self,data):
        if self.active_id:
            self.rows[self.active_id]+=data


def rendered(raw):
    parsed=Facts()
    parsed.feed(raw.decode("utf-8"))
    need(len(parsed.links)==len(set(parsed.links))==len(parsed.rows)
         and parsed.links==list(parsed.rows) and parsed.active_id is None)
    if parsed.rows:
        need(parsed.links==[f"avis-justification-{n}" for n in range(1,len(parsed.rows)+1)])
    return tuple(parsed.rows.values())


def main():
    known=runpy.run_path(str(ROOT/"dev/m05/lease-readback/test_authorized_advice_view.py"))
    example=known["Example"]
    with tempfile.TemporaryDirectory(prefix="m04-corrected-cross-tool-citation-") as p:
        root=Path(p)
        syntax,syntax_page=scenario(root,"syntax_missing",example,capture_html=True)
        other_tool=next(r for r in syntax["advice_projection"]["outils"] if r["outil"]=="task.verify")
        need({"source":"E03","ligne":3} in other_tool["test"]["sources"])
        needed=syntax["authorized_claims"]
        need(len(needed)==1 and needed[0]["etape"]=="PLAN" and needed[0]["constat"]=="SPECIFIE")
        syntax_facts=rendered(syntax_page)
        need(len(syntax_facts)==1 and "Le plan spécifie python.syntax" in syntax_facts[0]
             and "Aucun test" in syntax_facts[0] and "task.verify" not in syntax_facts[0])

        mix,mix_page=scenario(root,"project_conflict_and_verify_failed",example,capture_html=True)
        mix_facts=rendered(mix_page)
        need(len(mix_facts)==2 and all("project.status" in x and "task.verify" not in x for x in mix_facts)
             and any("résultat positif" in x for x in mix_facts) and any("résultat négatif" in x for x in mix_facts))
        need({x["constat"] for x in mix["authorized_claims"]}=={"PASS","FAIL"})

        identity,identity_page=scenario(root,"manifest_same_execution_disagrees",example,capture_html=True,
                    rule=("git.manifest","IDENTITE_CONTRADICTOIRE","Réconcilier la preuve",("TEST",{"PASS","FAIL"})))
        test=next(r for r in identity["advice_projection"]["outils"] if r["outil"]=="git.manifest")["test"]
        need(test["preuves_distinctes"] is None and len(test["sources"])==2 and rendered(identity_page)==()
             and identity["actual_html_summary"]=="avis indisponible.")
        need("deux résultats".encode() not in identity_page and "Avis documentaire M04".encode() not in identity_page)
        need(all(not re.search(rb"\bE0[1-4]:[0-9]+\b",page) for page in (syntax_page,mix_page,identity_page)))
    print(canonical(dict(schema="JARVIS-M04-ACCEPT-CORRECTED-CROSS-TOOL-CITATIONS-DEV/1",scenarios=[
        dict(name="syntax_missing",counters=syntax["counters"],authorized=syntax["authorized_claims"],
             rendered=list(syntax_facts),neighboring_test_not_borrowed=True,html_sha256=syntax["html_sha256"]),
        dict(name="project_conflict_with_secondary_failure",counters=mix["counters"],authorized=mix["authorized_claims"],
             rendered=list(mix_facts),secondary_failure_not_cited=True,html_sha256=mix["html_sha256"]),
        dict(name="same_manifest_execution_disagrees",counters=identity["counters"],authorized=identity["authorized_claims"],
             same_execution_distinct_count=None,facts_only=True,rendered=[],html_sha256=identity["html_sha256"]),
    ],signed_native_wake=True,unchanged_store_on_reception=True,external_transport=False,
                        iPhone=False,real_model=False,real_corpus=False)))


if __name__=="__main__":
    main()
