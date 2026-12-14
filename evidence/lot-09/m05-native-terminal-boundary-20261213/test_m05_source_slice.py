import io, os, pathlib, subprocess, tarfile, tempfile, unittest
from m05_source_slice import object_id, source_slice, tree_id

class SourceSlice(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=pathlib.Path(self.tmp.name)
        ref=self.root/'ref';ref.mkdir()
        self.rows={'app/a.txt':b'hello','app/z/b.ps1':b'line\n','app/z.txt':b'other','package.json':b'{}'}
        for name,data in self.rows.items():
            p=ref/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
        env=dict(os.environ,GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null')
        def git(*args):return subprocess.check_output(['git',*args],cwd=ref,env=env,text=True,stderr=subprocess.DEVNULL).strip()
        git('init','-q');git('add','app','package.json');tree=git('write-tree');app=git('rev-parse',tree+':app')
        self.assertEqual(tree_id(ref/'app'),app)
        self.spec=dict(prefix='fixture',trees={'app':app},files={'package.json':object_id('blob',b'{}')},normalize={'app/z/b.ps1':(object_id('blob',b'line\n'),5)},count=4,size=sum(map(len,self.rows.values())))
    def make(self, rows, extra=None):
        arc=self.root/'source.tar.gz'
        with tarfile.open(arc,'w:gz') as tar:
            for name,data in rows:
                item=tarfile.TarInfo(name);item.size=len(data);item.mode=0o644;tar.addfile(item,io.BytesIO(data))
            if extra is not None:tar.addfile(extra)
        return arc
    def entries(self):return [('fixture/'+k,v) for k,v in self.rows.items()]
    def run_slice(self,arc):return source_slice(arc,self.root/'dest',**self.spec)
    def test_exact_slice_ignores_unselected(self):
        result=self.run_slice(self.make(self.entries()+[('fixture/unrelated',b'ignored')]))
        self.assertEqual(result['files'],4);self.assertEqual(result['normalized'],[]);self.assertFalse((self.root/'dest/unrelated').exists())
    def test_only_exact_normalization(self):
        entries=[(k,v.replace(b'\n',b'\r\n') if k.endswith('.ps1') else v) for k,v in self.entries()]
        result=self.run_slice(self.make(entries));self.assertEqual(result['normalized'],['app/z/b.ps1'])
    def test_bad_tree(self):
        entries=[(k,b'wrong' if k.endswith('a.txt') else v) for k,v in self.entries()]
        with self.assertRaisesRegex(ValueError,'TREE_PIN'):self.run_slice(self.make(entries))
    def test_duplicate_selected(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE_SELECTED_ENTRY'):self.run_slice(self.make(self.entries()+[self.entries()[0]]))
    def test_traversal(self):
        with self.assertRaisesRegex(ValueError,'ARCHIVE_PATH_OR_PREFIX'):self.run_slice(self.make([('fixture/../outside',b'bad')]))
        self.assertFalse((self.root/'outside').exists())
    def test_symlink(self):
        item=tarfile.TarInfo('fixture/app/link');item.type=tarfile.SYMTYPE;item.linkname='/etc/passwd'
        with self.assertRaisesRegex(ValueError,'NONCANONICAL_SOURCE_TYPE'):self.run_slice(self.make(self.entries(),item))
    def test_cap(self):
        with self.assertRaisesRegex(ValueError,'SELECTED_SOURCE_CAP'):self.run_slice(self.make([('fixture/app/a.txt',b'x'*100)]))
    def test_existing_dest_no_overwrite(self):
        (self.root/'dest').mkdir();(self.root/'dest/keep').write_text('keep')
        with self.assertRaises(FileExistsError):self.run_slice(self.make(self.entries()))
        self.assertEqual((self.root/'dest/keep').read_text(),'keep')

if __name__=='__main__':
    print('PID',os.getpid(),flush=True)
    unittest.main(verbosity=2)
