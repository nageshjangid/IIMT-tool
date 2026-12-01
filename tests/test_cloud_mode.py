"""Cloud configuration smoke test in a separate subprocess so env is set before app import."""
import os, subprocess, sys, tempfile, unittest
class CloudModeSmokeTest(unittest.TestCase):
    def test_cloud_startup_and_restricted_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            env=os.environ.copy()
            env.update(IIMT_DATA_DIR=directory, IIMT_ACCESS_MODE='cloud',
                       RENDER_EXTERNAL_HOSTNAME='iimt-example.onrender.com')
            code = "from app import app; c=app.test_client(); print(app.config['SESSION_COOKIE_SECURE']); print(c.get('/setup',headers={'Host':'iimt-example.onrender.com'}).status_code); print(c.get('/login',headers={'Host':'iimt-example.onrender.com'}).status_code)"
            r=subprocess.run([sys.executable,'-c',code],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,0,r.stderr)
            self.assertEqual(r.stdout.strip().splitlines(),['True','403','503'])
if __name__=='__main__': unittest.main()
