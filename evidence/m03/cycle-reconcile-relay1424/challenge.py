"""Challenge a reader mutating its copy; the held lease and expected operation must remain fixed."""
from witness import ReconciliationTests

class MutationChallenge(ReconciliationTests):
    def test_reader_mutation_does_not_change_frozen_operation(self):
        memory,_,_=self.create("alpha",two=False)
        from jarvis.supervisor import Supervisor
        def reader(grant,claim):
            pages=self._read_document_pages(memory,grant,claim)
            claim[0].update(op="sha256",source_sha="0"*64,owner="other",generation=99)
            return pages
        r=Supervisor(self.store,[memory]).cycle(document_observer=reader)
        self.assertEqual(r["execution"]["status"],"DONE_VERIFIED")
        receipts=self.store.status()["receipts"]
        self.assertEqual(len(receipts),1)
        self.assertEqual(receipts[0]["generation"],1)

def correct(sup):
    old="        _, running = claim\n        if memory.head() != grant.commit or running() is not True:"
    new="        _, running = claim\n        expected_sha, expected_op = lease[\"source_sha\"], lease[\"op\"]\n        if memory.head() != grant.commit or running() is not True:"
    assert sup.count(old)==1
    sup=sup.replace(old,new,1)
    old='if doc.sha256 != lease["source_sha"]:'
    assert sup.count(old)==1
    sup=sup.replace(old,"if doc.sha256 != expected_sha:",1)
    old='result = doc.sha256 if lease["op"] == "sha256" else len(raw.splitlines())'
    assert sup.count(old)==1
    return sup.replace(old,'result = doc.sha256 if expected_op == "sha256" else len(raw.splitlines())',1)
