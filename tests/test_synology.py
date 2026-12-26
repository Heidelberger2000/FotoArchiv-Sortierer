import tempfile,unittest
from pathlib import Path
from PIL import Image
from app import sorter

class SynologyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name).resolve(); (self.root/'inbox').mkdir(); (self.root/'sorted').mkdir(); self.cfg=sorter.validate_config(self.root,dict(sorter.DEFAULT))
    def tearDown(self): self.tmp.cleanup()
    def photo(self,path):
        p=self.root/path; p.parent.mkdir(parents=True,exist_ok=True); Image.new('RGB',(16,16)).save(p)
    def test_skip_nas_system_artifacts_recursively(self):
        self.photo('inbox/normal/photo.jpg'); self.photo('inbox/normal/@eaDir/photo.jpg/SYNOPHOTO_THUMB.jpg'); self.photo('inbox/#recycle/trash.jpg'); self.photo('inbox/#snapshot/snapshot.jpg'); self.photo('inbox/.snapshot/hidden.jpg'); self.photo('inbox/@SynoRecycle/trash.jpg'); self.photo('inbox/normal/.hidden.jpg')
        self.assertEqual(list(sorter.enumerate_files(self.root,self.cfg,lambda e:self.fail(str(e)))),['inbox/normal/photo.jpg'])
    def test_cannot_select_internal_sources_or_targets(self):
        for name in ['@eaDir','#recycle','#snapshot','.snapshot','@SynoRecycle']:
            (self.root/name).mkdir()
            with self.subTest(name=name):
                with self.assertRaises(sorter.SortError): sorter.validate_config(self.root,{**self.cfg,'sources':[name]})
                with self.assertRaises(sorter.SortError): sorter.validate_config(self.root,{**self.cfg,'destination':name+'/new'})
    def test_metadata_cannot_generate_internal_folder(self):
        self.assertFalse(sorter.ignored_name(sorter.clean('@eaDir')))
