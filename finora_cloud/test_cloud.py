import os,tempfile,unittest,secrets,io
from pathlib import Path
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from unittest.mock import patch
from server import app

class Cloud(unittest.TestCase):
    def test_workspace(self):
        with tempfile.TemporaryDirectory() as t,patch.dict(os.environ,DATABASE_URL='sqlite-test',FINORA_TEST_FILE=t+'/test.db'),TestClient(app) as c:
            def account(name):
                body={'username':name,'password':secrets.token_hex(18)}
                c.post('/auth/register',json=body).raise_for_status()
                self.assertEqual(c.post('/auth/login',json=dict(body,password='wrong-password-1234')).status_code,401)
                return {'Authorization':'Bearer '+c.post('/auth/login',json=body).json()['access_token']}
            a,b=account('alice'),account('bob')
            self.assertEqual(c.get('/studio/files').status_code,401)
            def send():
                return c.post('/studio/upload',headers={**a,'X-Finora-Name':'orders.csv'},content=b'category,amount\nA,10\nB,23\n')
            f=send().json()
            p='/studio/files/'+f['id']
            self.assertEqual(c.get(p,headers=b).status_code,404)
            self.assertEqual(c.delete(p,headers=b).status_code,404)
            for act in ['save','xlsx','csv','analyze','rejected']:
                self.assertEqual(c.post(p+'/'+act,headers=b,json={}).status_code,404)
            opts={'metric':1,'group':0}
            self.assertEqual(c.post(p+'/save',headers=a,json=opts).json()['summary']['total'],33)
            self.assertEqual(c.get(p,headers=a).json()['options']['metric'],1)
            wb=load_workbook(io.BytesIO(c.post(p+'/xlsx',headers=a,json=opts).content))
            self.assertEqual(wb['Summary']['B3'].value,33)
            send().raise_for_status()
            send().raise_for_status()
            self.assertEqual(send().status_code,413)
            self.assertEqual(len(c.get('/studio/files',headers=a).json()),3)
            c.delete(p,headers=a).raise_for_status()
            c.post('/auth/logout',headers=a,json={}).raise_for_status()
            self.assertEqual(c.get('/studio/files',headers=a).status_code,401)
