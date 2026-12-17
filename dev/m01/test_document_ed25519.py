from pathlib import Path
import subprocess
import tempfile
import unittest

from document_ed25519 import MAX_PAYLOAD, OPENSSL, make_verifier

def openssl(*args):
    subprocess.run([OPENSSL,*map(str,args)], check=True,capture_output=True,timeout=5,
                   env={"PATH":"/usr/bin:/bin","LC_ALL":"C","OPENSSL_CONF":"/dev/null"})

class Producer(unittest.TestCase):
    def setUp(self):
        manager=tempfile.TemporaryDirectory()
        self.addCleanup(manager.cleanup)
        d=Path(manager.name).resolve()
        self.d=d
        self.owner,self.owner_public=self.make("owner")
        self.recipient,self.recipient_public=self.make("recipient")
        self.payload=b'jarvis-m03-authorized-documents/v1\n{"action":"admit","scope":"fixture"}'

    def make(self,name):
        private=self.d/(name+".key")
        public=self.d/(name+".pub")
        openssl("genpkey","-algorithm","ED25519","-out",private)
        self.assertEqual(private.stat().st_mode & 0o077,0)
        openssl("pkey","-in",private,"-pubout","-out",public)
        return private,public

    def sign(self,key,body):
        inp=self.d/"fixture.claims"
        dst=self.d/"fixture.sig"
        inp.write_bytes(body)
        openssl("pkeyutl","-sign","-rawin","-inkey",key,"-in",inp,"-out",dst)
        return dst.read_bytes()

    def test_exact_owner_key_and_payload(self):
        owner=make_verifier(self.owner_public)
        self.assertTrue(owner(self.payload,self.sign(self.owner,self.payload)))
        self.assertEqual(len(owner.public_key_sha256),64)

    def test_read_signer_not_owner(self):
        owner=make_verifier(self.owner_public)
        recipient=make_verifier(self.recipient_public)
        sig=self.sign(self.recipient,self.payload)
        self.assertFalse(owner(self.payload,sig))
        self.assertTrue(recipient(self.payload,sig))

    def test_modified_bytes_or_domain_fail(self):
        owner=make_verifier(self.owner_public)
        sig=self.sign(self.owner,self.payload)
        self.assertFalse(owner(self.payload.replace(b'"admit"',b'"read"'),sig))
        self.assertFalse(owner(self.payload.replace(b'/v1',b'/v2'),sig))
        self.assertFalse(owner(self.payload+b" ",sig))

    def test_constructor_snapshot_is_not_new_untrusted_key(self):
        old=make_verifier(self.owner_public)
        original=self.owner_public.read_bytes()
        self.owner_public.write_bytes(self.recipient_public.read_bytes())
        self.assertNotEqual(original,self.owner_public.read_bytes())
        signed=self.sign(self.recipient,self.payload)
        self.assertFalse(old(self.payload,signed))
        self.assertTrue(make_verifier(self.owner_public)(self.payload,signed))

    def test_length_and_type_refused(self):
        owner=make_verifier(self.owner_public)
        self.assertFalse(owner(b"a"*(MAX_PAYLOAD+1),b"x"*64))
        self.assertFalse(owner(self.payload,b"x"*63))
        self.assertFalse(owner(bytearray(self.payload),b"x"*64))
        self.assertFalse(owner(b"",b"x"*64))

    def test_refuse_private_or_untrusted_public_file(self):
        with self.assertRaises(ValueError): make_verifier(self.owner)
        self.owner_public.chmod(0o666)
        with self.assertRaises(ValueError): make_verifier(self.owner_public)

    def test_refuse_symlink(self):
        alias=self.d/"link.pem"
        alias.symlink_to(self.owner_public)
        with self.assertRaises(ValueError): make_verifier(alias)

if __name__=="__main__":
    unittest.main()
