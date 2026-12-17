from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from dev.m04.evidence_synthesis import compile_brief, main
from dev.m04.evidence_synthesis_fixture import exact_inputs
from jarvis.core import Refusal, canonical


class DecisionFromObservation(unittest.TestCase):
    def compute(self, edit=None):
        return compile_brief(*exact_inputs(edit))

    def test_decision_is_prioritized_with_concrete_citations(self):
        value=self.compute()
        export,reprise,isolement,controle,validation=value["criteres"]
        self.assertEqual(value["decision"],"NE_PAS_CONCLURE_A_LA_MISE_EN_SERVICE")
        self.assertEqual(value["blocages_documentaires_critiques"],4)
        self.assertEqual(export["exigence"],{"piece":"E01","ligne":1})
        self.assertEqual(export["tests_archives"]["preuves"],[{"piece":"E02","ligne":1}])
        self.assertEqual(export["tests_archives"]["mentions"],2)
        self.assertEqual(export["tests_archives"]["preuves_distinctes"],1)
        self.assertEqual(reprise["tests_archives"]["etat"],"RESULTATS_CONTRADICTOIRES")
        self.assertEqual(isolement["tests_archives"]["etat"],"HORS_ENVIRONNEMENT")
        self.assertEqual(controle["usage_date"]["date_derniere"],"2026-12-16T10:18:00Z")
        self.assertEqual(controle["usage_date"]["etat"],"POSITIF_CONSIGNE")
        self.assertEqual(validation["tests_archives"]["etat"],"NON_ETABLI")
        self.assertEqual(value["etat_du_service_maintenant"],"NON_VERIFIE_PAR_CE_DOSSIER")

    def test_changed_evidence_changes_only_the_matching_conclusion(self):
        old=self.compute()
        new=self.compute("required_pass")
        self.assertEqual(new["blocages_documentaires_critiques"],3)
        self.assertEqual(new["criteres"][0]["usage_date"]["etat"],"POSITIF_CONSIGNE")
        self.assertEqual(new["criteres"][1:],old["criteres"][1:])
        self.assertNotEqual(new["decision"],"SERVICES_ACTIFS")

    def test_inconsistent_identity_does_not_vote_by_majority(self):
        for case in ("same_hash_disagrees","run_drift"):
            out=self.compute(case)
            row=out["criteres"][0]["tests_archives"]
            self.assertEqual(row["etat"],"IDENTITE_CONTRADICTOIRE")
            self.assertIsNone(row["preuves_distinctes"])
            self.assertEqual(len(row["preuves"]),2)

    def test_future_or_receipt_rebound_to_another_criterion_refused_even_when_pinned(self):
        for case in ("cross_topic_replay","future"):
            with self.subTest(case=case),self.assertRaises(Refusal):
                self.compute(case)

    def test_same_test_does_not_count_as_usage_even_with_a_new_alias_or_hash(self):
        for case in ("archive_reclassified_as_usage","archive_execution_rebranded"):
            with self.subTest(case=case),self.assertRaises(Refusal):
                self.compute(case)

    def test_missing_bytes_sha_or_manifest_fails_closed(self):
        raw,pin,files=exact_inputs()
        shortened={k:v for k,v in files.items() if k!="E02"}
        for r,p,f in ((raw,pin,shortened),(raw,b"pin",files),(raw+b" ",pin,files),
                      (raw,pin,{**files,"E01":files["E01"]+b" "})):
            with self.assertRaises(Refusal):
                compile_brief(r,p,f)

    def test_internals_do_not_leave_the_projection(self):
        raw=canonical(self.compute())
        for forbidden in ("execution","sha256","SYNTH-","receipt","https://","export_1","reprise_2"):
            self.assertNotIn(forbidden,raw)

    def test_cli_exact_files_and_wrong_exhibit(self):
        raw,pin,files=exact_inputs()
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            m=base/"manifest.json"
            m.write_bytes(raw)
            argv=["--manifest",str(m),"--manifest-pin",pin]
            for eid,data in files.items():
                p=base/eid
                p.write_bytes(data)
                argv+=["--exhibit",eid+"="+str(p)]
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err:
                self.assertEqual(main(argv),0)
            self.assertEqual(err.getvalue(),"")
            self.assertEqual(out.getvalue(),canonical(self.compute())+"\n")
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                self.assertEqual(main(argv+["--exhibit","E99=/never/read"]),2)
            self.assertEqual(out.getvalue(),"")
