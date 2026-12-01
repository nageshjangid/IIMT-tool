"""Run public-mode checks as subprocesses to avoid mode-dependent import globals."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=r"""
from app import app
app.config['WTF_CSRF_ENABLED']=False
with app.test_client() as client:
    assert app.config['SESSION_COOKIE_SECURE']
    assert app.config['ACCESS_MODE']=='tunnel'
    assert 'inventory.example.com' in app.config['TRUSTED_HOSTS']
    r=client.get('/login',headers={'Host':'inventory.example.com'},environ_overrides={'REMOTE_ADDR':'203.0.113.5'})
    assert r.status_code==403, (r.status_code,r.data)
    r=client.get('/login',headers={'Host':'inventory.example.com'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
    assert r.status_code in (200,503), (r.status_code,r.data)
    r=client.get('/setup',headers={'Host':'inventory.example.com'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
    assert r.status_code in (302,403), (r.status_code,r.data)
    r=client.get('/login',headers={'Host':'malicious.example.org'},environ_overrides={'REMOTE_ADDR':'127.0.0.1'})
    assert r.status_code==400, r.status_code
"""
class PublicModeTests(unittest.TestCase):
    def test_public_origin_guards(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            env={**os.environ,'IIMT_DATA_DIR':tmp,'IIMT_ACCESS_MODE':'tunnel','IIMT_PUBLIC_HOSTNAME':'inventory.example.com'}
            run=subprocess.run([sys.executable,'-c',SCRIPT],cwd=ROOT,env=env,capture_output=True,text=True)
            self.assertEqual(run.returncode,0,run.stdout+run.stderr)
if __name__=='__main__': unittest.main()
