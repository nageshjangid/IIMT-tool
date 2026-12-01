"""Integration regression suite; run python -m unittest discover -s tests -v."""
import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook,load_workbook

# Ensure test data is isolated before importing the application module.
TEMP=tempfile.TemporaryDirectory(prefix='iimt_tests_')
os.environ['IIMT_DATA_DIR']=TEMP.name
from app import app,init_db,ASSET_COLUMNS,EMP_COLUMNS


class IIMTTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config.update(TESTING=True,WTF_CSRF_ENABLED=False)

    def setUp(self):
        with app.app_context():
            con=sqlite3.connect(app.config['DATABASE'])
            con.execute('DELETE FROM maintenance')
            con.execute('DELETE FROM assignments')
            con.execute('DELETE FROM assets')
            con.execute('DELETE FROM employees')
            con.execute('DELETE FROM users')
            con.execute('DELETE FROM vendors')
            con.commit();con.close()
        self.client=app.test_client()

    def query(self,sql):
        con=sqlite3.connect(app.config['DATABASE']);rows=con.execute(sql).fetchall();con.close();return rows

    def login(self):
        r=self.client.post('/setup',data={'username':'officeadmin','password':'unique-long-pass-123','confirm':'unique-long-pass-123'},follow_redirects=True)
        self.assertIn(b'Administrator sign in',r.data)
        r=self.client.post('/login',data={'username':'officeadmin','password':'unique-long-pass-123'},follow_redirects=True)
        self.assertIn(b'Dashboard',r.data)

    def add_asset(self,name='Laptop A'):
        return self.client.post('/assets/new',data={'asset_name':name,'category':'Laptops','status':'Available','purchase_cost':'1000'},follow_redirects=True)

    def test_database_initialization_and_security(self):
        self.assertTrue({'assets','users','employees','assignments'}.issubset({r[0] for r in self.query("SELECT name FROM sqlite_master WHERE type='table'")}))
        self.assertEqual(self.client.get('/assets').status_code,302)
        self.login()
        self.assertEqual(len(self.query('SELECT password_hash FROM users')),1)
        self.assertNotIn('unique-long-pass-123',self.query('SELECT password_hash FROM users')[0][0])
        self.assertEqual(self.client.get('/setup').status_code,302)

    def test_asset_edit_and_assignment_history(self):
        self.login()
        self.client.post('/employees',data={'employee_id':'EMP-001','name':'Employee One','employment_status':'Active'})
        self.client.post('/employees',data={'employee_id':'EMP-002','name':'Employee Two','employment_status':'Active'})
        response=self.add_asset()
        self.assertIn(b'IIMT-000001',response.data)
        self.assertEqual(len(self.query('SELECT id FROM assets')),1)
        self.client.post('/assets/1/edit',data={'asset_name':'Renamed Laptop','category':'Laptops','status':'Available','serial_number':'SERIAL01'})
        self.assertEqual(self.query('SELECT asset_name FROM assets')[0][0],'Renamed Laptop')
        self.client.post('/assets/1/assign',data={'employee_id':'1','issue_date':'2026-01-01','remarks':'First issue'})
        self.assertEqual(self.query('SELECT status FROM assets')[0][0],'Assigned')
        self.client.post('/assets/1/return',data={'return_date':'2026-02-01','remarks':'Returned'})
        self.client.post('/assets/1/assign',data={'employee_id':'2','issue_date':'2026-03-01'})
        history=self.query('SELECT employee_id,issue_date,return_date FROM assignments ORDER BY id')
        self.assertEqual(history,[(1,'2026-01-01','2026-02-01'),(2,'2026-03-01',None)])
        self.assertEqual(self.query('SELECT status FROM assets')[0][0],'Assigned')
        self.assertIn(b'Employee One',self.client.get('/assets/1').data)
        self.assertIn(b'Employee Two',self.client.get('/assets/1').data)
        self.assertEqual(len(self.query('SELECT id FROM assignments')),2)

    def test_excel_template_import_export_and_rollback(self):
        self.login()
        r=self.client.get('/template/assets')
        self.assertEqual(r.status_code,200)
        w=load_workbook(io.BytesIO(r.data));self.assertEqual([c.value for c in w.active[1]],ASSET_COLUMNS)
        ws=w.active
        item=dict(asset_name='Bulk laptop',category='Laptops',serial_number='BULK1',status='Available')
        ws.append([item.get(c,'') for c in ASSET_COLUMNS]);stream=io.BytesIO();w.save(stream);stream.seek(0)
        response=self.client.post('/import',data={'kind':'assets','file':(stream,'assets.xlsx')},content_type='multipart/form-data',follow_redirects=True)
        self.assertIn(b'Imported 1 assets',response.data)
        self.assertEqual(self.query('SELECT asset_name FROM assets')[0][0],'Bulk laptop')
        out=self.client.get('/export/assets')
        self.assertEqual(out.status_code,200)
        exportbook=load_workbook(io.BytesIO(out.data));self.assertEqual(exportbook.active['A2'].value,'IIMT-000001')
        self.assertEqual(exportbook.active['B2'].value,'Bulk laptop')
        w=Workbook();ws=w.active;ws.append(ASSET_COLUMNS)
        ws.append([{'asset_name':'Okay','category':'Monitors','status':'Available'}.get(c,'') for c in ASSET_COLUMNS])
        ws.append([{'asset_name':'Bad','category':'Unknown','status':'Available'}.get(c,'') for c in ASSET_COLUMNS])
        stream=io.BytesIO();w.save(stream);stream.seek(0)
        response=self.client.post('/import',data={'kind':'assets','file':(stream,'assets.xlsx')},content_type='multipart/form-data',follow_redirects=True)
        self.assertIn(b'Row 3',response.data)
        self.assertEqual(len(self.query('SELECT id FROM assets')),1)

    def test_maintenance_reports_and_backup(self):
        self.login();self.add_asset()
        self.client.post('/assets/1/maintenance',data={'service_date':'2026-06-01','description':'Changed battery','cost':'100'})
        self.assertEqual(self.query('SELECT description FROM maintenance')[0][0],'Changed battery')
        self.assertEqual(self.client.get('/reports?type=warranty').status_code,200)
        self.assertEqual(self.client.get('/reports?type=category&format=xlsx').status_code,200)
        r=self.client.post('/backup')
        self.assertEqual(r.status_code,200)
        self.assertTrue(r.data.startswith(b'SQLite format 3'))


if __name__=='__main__':unittest.main()
