import tempfile,unittest,time
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image
from app import main

class APITest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); base=Path(self.tmp.name); main.ROOT=base/'photos'; main.DATA=base/'data'; (main.ROOT/'inbox').mkdir(parents=True); (main.ROOT/'sorted').mkdir(); main.WORKER=None
        self.client=TestClient(main.app); self.client.__enter__(); self.h={}
    def tearDown(self):
        if main.WORKER: main.WORKER.join(10)
        self.client.__exit__(None,None,None); self.tmp.cleanup()
    def login(self):
        r=self.client.post('/api/login',json={'username':'admin','password':'admin'}); self.assertEqual(r.status_code,200); self.h={'X-CSRF-Token':r.json()['csrf']}; self.assertTrue(r.json()['must_change'])
        self.assertEqual(self.client.get('/api/state').status_code,403)
        r=self.client.post('/api/password',headers=self.h,json={'current_password':'admin','new_password':'new-test-password!'}); self.assertEqual(r.status_code,200,r.text)
    def wait(self,jid,statuses):
        for i in range(150):
            r=self.client.get(f'/api/jobs/{jid}').json();
            if r['job']['status'] in statuses: return r
            time.sleep(.025)
        self.fail('Background job timeout')
    def test_health_and_static_ui(self):
        r=self.client.get('/health'); self.assertEqual(r.json(),{'status':'ok','version':'1.1.1'}); self.assertIn('frame-ancestors',r.headers['content-security-policy']); self.assertEqual(self.client.get('/').status_code,200); self.assertIn('FotoArchiv Sortierer',self.client.get('/').text); self.assertEqual(self.client.get('/static/app.js').status_code,200)
    def test_restart_read_mode(self):
        self.login(); self.assertEqual(self.client.post('/api/mode',headers=self.h,json={'mode':'write','password':'new-test-password!','acknowledge':True}).status_code,200); main.init(); self.assertEqual(self.client.get('/api/state').json()['mode'],'read')
    def test_full_workflow(self):
        self.assertEqual(self.client.get('/api/state').status_code,401); self.login(); self.assertEqual(self.client.get('/api/state').json()['mode'],'read')
        self.assertEqual(self.client.put('/api/config',json={}).status_code,403)
        p=main.ROOT/'inbox'/'one.jpg'; Image.new('RGB',(20,20)).save(p); (p.parent/'two.jpg').write_bytes(p.read_bytes())
        cfg=self.client.get('/api/state').json()['config']; cfg.update(criteria=['duplicate','format'],action='move'); self.assertEqual(self.client.put('/api/config',json=cfg,headers=self.h).status_code,200)
        jid=self.client.post('/api/jobs',headers=self.h).json()['id']; res=self.wait(jid,{'ready','failed'}); self.assertEqual(res['job']['status'],'ready',res); self.assertEqual(len(res['entries']),2); self.assertEqual(sum(r['duplicate'] for r in res['entries']),1); self.assertTrue(p.exists()); self.assertFalse(any((main.ROOT/'sorted').iterdir()))
        execute={'password':'new-test-password!','acknowledge':True,'action':'move'}
        self.assertEqual(self.client.post(f'/api/jobs/{jid}/execute',headers=self.h,json=execute).status_code,403)
        self.assertEqual(self.client.post('/api/mode',headers=self.h,json={'mode':'write','password':'wrong','acknowledge':True}).status_code,403)
        self.assertEqual(self.client.post('/api/mode',headers=self.h,json={'mode':'write','password':'new-test-password!','acknowledge':False}).status_code,400)
        self.assertEqual(self.client.post('/api/mode',headers=self.h,json={'mode':'write','password':'new-test-password!','acknowledge':True}).status_code,200)
        self.assertEqual(self.client.post(f'/api/jobs/{jid}/execute',headers=self.h,json=execute).status_code,200); res=self.wait(jid,{'completed','completed_with_errors','interrupted'}); self.assertEqual(res['job']['status'],'completed',res); self.assertFalse(p.exists()); self.assertEqual(len(list((main.ROOT/'sorted').rglob('*.jpg'))),2)
        self.assertEqual(self.client.post('/api/mode',headers=self.h,json={'mode':'read','password':'wrong'}).status_code,403)
        self.assertEqual(self.client.post('/api/mode',headers=self.h,json={'mode':'read','password':'new-test-password!'}).status_code,200)
    def test_roles(self):
        self.login(); r=self.client.post('/api/users',headers=self.h,json={'username':'operator','role':'operator','password':'operator-initial-1'}); self.assertEqual(r.status_code,200)
        self.client.post('/api/logout',headers=self.h); r=self.client.post('/api/login',json={'username':'operator','password':'operator-initial-1'}); h={'X-CSRF-Token':r.json()['csrf']}; self.assertEqual(self.client.post('/api/password',headers=h,json={'current_password':'operator-initial-1','new_password':'operator-new-pass'}).status_code,200)
        self.assertEqual(self.client.get('/api/users').status_code,403); self.assertEqual(self.client.post('/api/mode',headers=h,json={'mode':'write','password':'operator-new-pass','acknowledge':True}).status_code,403)
        self.assertEqual(self.client.get('/api/state').status_code,200)
