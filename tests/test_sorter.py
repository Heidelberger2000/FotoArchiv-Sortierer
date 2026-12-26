import os, tempfile, time, unittest, hashlib
from pathlib import Path
from PIL import Image
from app import sorter

class SorterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name).resolve(); (self.root/'inbox').mkdir(); (self.root/'sorted').mkdir()
        self.cfg=sorter.validate_config(self.root,dict(sorter.DEFAULT))
    def tearDown(self): self.tmp.cleanup()
    def image(self,name='a.jpg'):
        p=self.root/'inbox'/name; im=Image.new('RGB',(64,48),(100,80,40)); exif=Image.Exif(); exif[36867]='2020:05:06 12:00:00'; exif[271]='Canon'; exif[272]='Test'; im.save(p,exif=exif); return p
    def plan(self,p,cfg=None,dup=False,collision=False): return sorter.planned_file(self.root,p.relative_to(self.root).as_posix(),cfg or self.cfg,lambda _:dup,lambda t:collision and '__' not in t)
    def test_metadata_combinations_and_copy(self):
        p=self.image(); cfg=sorter.validate_config(self.root,{**self.cfg,'criteria':['year','month','day','camera','format','resolution','duplicate','quality','gps']}); e=self.plan(p,cfg,True)
        self.assertIn('sorted/2020/05/06/Canon Test/JPG/64x48/Duplikat/',e['target']); self.assertIn('Ohne-GPS',e['target']); self.assertEqual(sorter.execute_file(self.root,e,'copy')[0],'done'); self.assertEqual(p.read_bytes(),(self.root/e['target']).read_bytes()); self.assertTrue(p.exists())
    def test_move_verified(self):
        p=self.image(); e=self.plan(p); expected=p.read_bytes(); self.assertEqual(sorter.execute_file(self.root,e,'move')[0],'done'); self.assertFalse(p.exists()); self.assertEqual((self.root/e['target']).read_bytes(),expected)
    def test_collision_and_no_overwrite(self):
        p=self.image(); e=self.plan(p,collision=True); self.assertIn('__2.jpg',e['target']); target=self.root/e['target']; target.parent.mkdir(parents=True); target.write_bytes(b'protected');
        with self.assertRaises(sorter.SortError): sorter.execute_file(self.root,e,'move')
        self.assertEqual(target.read_bytes(),b'protected'); self.assertTrue(p.exists())
    def test_stale_source(self):
        p=self.image(); e=self.plan(p); p.write_bytes(b'new');
        with self.assertRaises(sorter.SortError): sorter.execute_file(self.root,e,'move')
        self.assertEqual(p.read_bytes(),b'new'); self.assertFalse((self.root/e['target']).exists())
    def test_unsafe_paths(self):
        for dest in ['inbox/sub','../outside','/etc','inbox']:
            with self.subTest(dest=dest),self.assertRaises(sorter.SortError): sorter.validate_config(self.root,{**self.cfg,'destination':dest})
        (self.root/'symlink').symlink_to('/tmp',target_is_directory=True)
        with self.assertRaises(sorter.SortError): sorter.validate_config(self.root,{**self.cfg,'destination':'symlink/out'})
    def test_symlink_file(self):
        p=self.image(); q=self.root/'inbox'/'link.jpg'; q.symlink_to(p)
        with self.assertRaises(sorter.SortError): self.plan(q)
    def test_target_symlink_after_preview(self):
        p=self.image(); e=self.plan(p); outside=self.root/'outside'; outside.mkdir(); (self.root/'sorted').rmdir(); (self.root/'sorted').symlink_to(outside,target_is_directory=True)
        with self.assertRaises(sorter.SortError): sorter.execute_file(self.root,e,'move')
        self.assertTrue(p.exists()); self.assertFalse(any(outside.iterdir()))
    def test_unknown_exif_and_format(self):
        p=self.root/'inbox'/'test.cr3'; p.write_bytes(b'raw data'); e=self.plan(p,{**self.cfg,'date_fallback':False}); self.assertIn('Unbekanntes-Jahr',e['target']); self.assertEqual(e['meta']['format'],'CR3')
    def test_large_header_no_decode_bomb(self):
        # Generate only TIFF header with dimensions and strip metadata; no 108 MP allocation.
        import struct
        p=self.root/'inbox'/'large.tif'; tags=[(256,4,1,12000),(257,4,1,9000),(258,3,1,8),(259,3,1,1),(262,3,1,1),(273,4,1,200),(277,3,1,1),(278,4,1,9000),(279,4,1,108000000)]
        p.write_bytes(b'II'+struct.pack('<HIH',42,8,len(tags))+b''.join(struct.pack('<HHII',*t) for t in tags)+struct.pack('<I',0))
        e=self.plan(p,{**self.cfg,'criteria':['resolution','quality']}); self.assertEqual(e['meta']['resolution'],'12000x9000'); self.assertEqual(e['meta']['quality'],'Nicht-bewertet'); self.assertIn('Dekodierlimit',e['meta']['note'])
