"""Public development fixtures for Git evidence and bounded search (not the business oracle)."""
import hashlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import p0_missions as pm


class DecisionEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.root = Path(cls.tmp.name)
        cls.raw = ('ligne ordinaire\n' * 20000 + 'Non admis : orange.\n' + 'Observation [8] répétée.\n').encode()
        (cls.root/'ETAT.md').write_bytes(cls.raw)
        (cls.root/'oversize.md').write_bytes(cls.raw)
        (cls.root/'autre.md').write_text('Une pièce distincte.\n')
        (cls.root/'table.txt').write_text('oui\n' * 14)
        (cls.root/'binaire').write_bytes(b'texte\x00')
        (cls.root/'long.md').write_text('a' * 12000 + '\n' + 'b' * 12000 + '\n' + 'c' * 18001)
        (cls.root/'filtre').mkdir()
        (cls.root/'filtre/unique').write_text('Cette option reste ouverte.\n')
        for args in [('init','-q'),('add','--all'),('commit','-qm','fixture')]:
            subprocess.run(['git','-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
                            '-c','core.hooksPath=/dev/null','-C',str(cls.root),*args],check=True)
        cls.reader = pm.ReadOnlyGitProject(cls.root, 'formation')
        cls.src = cls.reader.read('ETAT.md',20001,2)

    def verify(self, facts, rec='', sources=None):
        sources = [self.src] if sources is None else sources
        syn = {'observed_facts':facts, 'recommendation':rec, 'unknowns':[],'risks':[]}
        v = pm.verify_synthesis(syn,sources,'La pièce affirme-t-elle orange ?')
        e = pm._decision_evidence(syn,v,[])
        return v,e,pm._render_answer('formation',self.reader.commit,syn,v,sources,e)

    def test_big_state_real_coordinates_and_limit_still_applies_elsewhere(self):
        src = self.src
        self.assertEqual(src['blob_sha256'],hashlib.sha256(self.raw).hexdigest())
        self.assertEqual(src['text'].encode(),self.raw[src['start_byte']:src['end_byte']])
        with self.assertRaises(pm.MissionRefusal): self.reader.read('oversize.md')
        self.assertEqual(self.reader.read('long.md',1,3)['end_line'],1)
        with self.assertRaises(pm.MissionRefusal): self.reader.read('long.md',3,1)

    def test_partial_and_complete_search_have_distinct_scope(self):
        with patch.object(pm,'MAX_TREE_ENTRIES',1):
            coverage = self.reader.search('introuvable')['coverage']
        self.assertTrue(coverage['partial'])
        self.assertIn('TREE_LIMIT',coverage['limits'])
        c = self.reader.search('option','filtre')['coverage']
        self.assertFalse(c['partial'])
        self.assertEqual((c['scanned_files'],c['fully_scanned_files'],c['prefix']),(1,1,'filtre'))
        c = self.reader.search('introuvable')['coverage']
        self.assertIn('UNREADABLE_OR_NON_TEXT',c['limits'])
        self.assertIn('PATH_TYPE_OR_SIZE_EXCLUDED',c['limits'])
        c = self.reader.search('oui','table.txt')['coverage']
        self.assertTrue(c['partial'])
        self.assertIn('MODEL_RESULT_LIMIT',c['limits'])
        self.assertEqual((c['hits_returned'],c['hits_shown_to_model']),(14,10))
        c = self.reader.search('ordinaire','ETAT.md')['coverage']
        self.assertIn('HIT_LIMIT',c['limits'])
        self.assertEqual((c['scanned_files'],c['fully_scanned_files']),(1,0))

    def test_recommendation_not_verified_and_document_brackets_are_data(self):
        fact = {'claim':'Observation [8] répétée.','citations':[1]}
        v,e,reply = self.verify([fact],'Revoir cette observation [1].')
        self.assertEqual(v['verdict'],'SOURCE_EXCERPTS_MATCHED')
        self.assertNotIn('[8]',reply)
        w=e['claims'][0]['witnesses'][0]
        self.assertEqual(w['line'],20002)
        self.assertEqual(self.raw[w['start_byte']:w['end_byte']],fact['claim'].encode())
        self.assertEqual(e['recommendation_status'],'MODEL_INFERENCE_NOT_VERIFIED')
        self.assertEqual(e['recommendation_sources'],[1])
        _,e,reply=self.verify([fact],'Décision sans justificatif.')
        self.assertEqual(e['recommendation_status'],'WITHHELD')
        self.assertNotIn('Décision sans justificatif.',reply)

    def test_wrong_citation_inversion_and_stripped_negation_are_not_truth(self):
        src2=self.reader.read('autre.md')
        for claim,cites in [('Admis : orange.',[1]),('orange.',[1]),('Non admis : orange.',[2]),
                            ('Non admis : orange.',[1,2])]:
            with self.subTest(claim=claim,cites=cites):
                v,e,reply=self.verify([{'claim':claim,'citations':cites}],'Aller de l’avant [1].',[self.src,src2])
                self.assertEqual(v['verdict'],'REJECTED_BY_VERIFIER')
                self.assertNotIn('Aller de l’avant',reply)
                self.assertEqual(e['claims'],[])
        v,e,reply=self.verify([], 'Aller de l’avant sans preuve.')
        self.assertEqual(v['verdict'],'ABSTAIN_INSUFFICIENT_EVIDENCE')
        self.assertNotIn('Aller de l’avant',reply)
        self.assertEqual(e['recommendation_status'],'WITHHELD')

    def test_unknowns_describe_the_case_without_project_wide_absence(self):
        nofacts = {'observed_facts':[], 'recommendation':'', 'unknowns':['Cette preuve est absente du dépôt.'], 'risks':[]}
        v = pm.verify_synthesis(nofacts, [], '')
        e = pm._decision_evidence(nofacts, v, [], 'Quel feu vert [99] ?')
        self.assertIn('Quel feu vert [99] ?', ' '.join(e['unknowns']))
        answer = pm._render_answer('formation',self.reader.commit,nofacts,v,[],e)
        self.assertNotIn('[99]',answer)
        self.assertNotIn('Cette preuve est absente du dépôt.',answer)
        matched = dict(nofacts,observed_facts=[{'claim':'Non admis : orange.','citations':[1]}],
                       unknowns=['Cette preuve est absente du dépôt.', 'Quel accord reste à obtenir ?'])
        v = pm.verify_synthesis(matched, [self.src], '')
        e = pm._decision_evidence(matched,v,[],'')
        self.assertIn('Quel accord reste à obtenir ?', ' '.join(e['unknowns']))
        self.assertNotIn('Cette preuve est absente du dépôt.', ' '.join(e['unknowns']))

    def test_opposed_exact_statements_are_only_attributions_and_abstention_is_possible(self):
        a,b = ({**self.src,'text':'Choix A.'},{**self.src,'text':'Refus du choix A.'})
        v,e,reply = self.verify([{'claim':a['text'],'citations':[1]},{'claim':b['text'],'citations':[2]}],
                                 '',[a,b])
        self.assertEqual(v['verdict'],'SOURCE_EXCERPTS_MATCHED')
        self.assertEqual(e['recommendation_status'],'WITHHELD')
        self.assertIn('pas vérité du projet',reply)
        self.assertEqual(self.verify([],sources=[a,b])[0]['verdict'],'ABSTAIN_INSUFFICIENT_EVIDENCE')

if __name__ == '__main__':
    unittest.main()
