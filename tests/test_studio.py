import unittest
import tempfile
import io
from collections import deque
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
import finora_auth as auth
from finora_web import app
import finora_studio as studio

EX=Path(__file__).resolve().parents[1]/'examples'

class WorkspaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        for name,val in [('DB',Path(tmp.name)/'users.db'),('attempts',deque())]:
            p=patch.object(auth,name,val)
            p.start()
            cls.addClassCleanup(p.stop)
        cls.api=TestClient(app)
        cls.addClassCleanup(cls.api.close)
        for who in ['first','second']:
            body={'username':who,'password':'temporary-test-only-12345'}
            cls.api.post('/auth/register',json=body).raise_for_status()
            token=cls.api.post('/auth/login',json=body).json()['access_token']
            setattr(cls,who,{'Authorization':'Bearer '+token})

    def upload(self,data,name='a.csv',status=201):
        res=self.api.post('/studio/upload',content=data,headers={**self.first,'X-Finora-Name':name})
        self.assertEqual(res.status_code,status,res.text[:200])
        self.assertEqual(res.headers.get('cache-control'),'no-store')
        return res.json()

    def test_project_formats(self):
        for ext in ['csv','json','xlsx']:
            f=EX/('sample_sales.'+ext)
            info=self.upload(f.read_bytes(),f.name)
            self.assertEqual(info['rows'],256)
            opts=info['options']
            opts.update(dedup=True,unit='₹')
            path='/studio/files/'+info['id']
            d=self.api.post(path+'/save',json=opts,headers=self.first).json()
            self.assertEqual(d['summary']['total'],552463)
            self.assertEqual(d['quality']['kept'],254)
            self.assertEqual(len(d['forecast']['next']),7)
            self.assertEqual(len(d['forecast']['test']),3)
            self.assertEqual(d['outliers'],2)
            self.assertTrue(self.api.get(path,headers=self.first).json()['options']['dedup'])
            book=load_workbook(io.BytesIO(self.api.post(path+'/xlsx',json=opts,headers=self.first).content))
            self.assertEqual(book['Cleaned view'].max_row,255)
            self.assertEqual(book['Flags'].max_row,3)
            self.assertEqual(book['Summary']['B3'].value,552463)
            book.close()

    def test_isolation(self):
        f=self.upload(b'item,cost\nA,6\n')
        p='/studio/files/'+f['id']
        self.assertEqual(self.api.get(p).status_code,401)
        self.assertEqual(self.api.get(p,headers=self.second).status_code,404)
        self.assertEqual(self.api.delete(p,headers=self.second).status_code,404)
        for action in ('analyze','save','csv','rejected','xlsx'):
            self.assertEqual(self.api.post(p+'/'+action,json={},headers=self.second).status_code,404)
        self.assertEqual(self.api.delete(p,headers=self.first).status_code,200)
        self.assertEqual(self.api.get(p,headers=self.first).status_code,404)

    def test_bad_inputs(self):
        for bad in [b'x,X\n1,2',b'a,b\nx,y,z',b'\x00\n1',b'name\n',b'k\n'+b'a'*2049]:
            self.upload(bad,status=422)
        self.upload(b'[{"x":{"nested":3}}]','bad.json',422)
        self.upload(b'[{"x":1,"x":2}]','bad.json',422)
        self.upload(b'no','bad.xlsx',422)
        self.upload(b'no','bad.exe',422)
        with patch.object(studio,'LIMIT',3):
            self.upload(b'1234',status=413)

    def test_formulas(self):
        wb=Workbook()
        wb.active.append(['a'])
        wb.active.append(['=1+2'])
        out=io.BytesIO()
        wb.save(out)
        self.upload(out.getvalue(),'test.xlsx',422)
        x=self.upload(b'item,cost\n=1+1,-20\n')
        path='/studio/files/'+x['id']
        content=self.api.post(path+'/csv',json={'metric':1},headers=self.first).text
        self.assertIn("'=1+1",content)
        self.assertIn('"-20"',content)

    def test_filters_and_answers(self):
        f=self.upload(b'date,amount,product,status\n01/03/2026,10,A,Paid\n02/03/2026,20,B,Paid\n03/03/2026,30,A,Failed')
        options=dict(metric=1,group=2,when=0,status=3,accepted='Paid',question='Top product')
        path='/studio/files/'+f['id']+'/analyze'
        post=lambda **kw:self.api.post(path,json={**options,**kw},headers=self.first)
        result=post().json()
        self.assertEqual(result['summary']['total'],30)
        self.assertIn('B  20.00',result['answer'])
        self.assertIn('note',result['forecast'])
        self.assertEqual(post(start='2026-03-02').json()['summary']['total'],20)
        self.assertEqual(post(category='A').json()['summary']['total'],10)
        self.assertEqual(post(category='absent').json()['summary']['n'],0)
        self.assertEqual(post(when=1).status_code,422)
        self.assertEqual(post(end='2026-01-01',start='2026-03-01').status_code,422)

    def test_missing_and_bad_numbers(self):
        rows=[['10','A'],['20','B'],['','C'],['bad','D'],['-3','E'],['','']]
        d,_,rejected=studio.analyze(['amount','id'],rows,studio.Options(metric=0,missing='median',negative=True))
        self.assertEqual(d['summary']['total'],45)
        self.assertEqual(len(rejected),3)
        self.assertEqual(d['quality']['imputed'],1)
        self.assertEqual(d['quality']['reasons']['Blank row'],1)
        self.assertEqual(rows[2],['','C'])
        self.assertEqual(studio.number('₹1,24,500.50'),124500.5)
        self.assertIsNone(studio.number('1,2,34'))

    def test_sparse_series(self):
        values={f'2026-01-{i:02d}':i for i in range(1,30)}
        values.update({f'2026-03-{i:02d}':i for i in range(1,12)})
        self.assertIn('note',studio.forecast(values))

if __name__=='__main__':
    unittest.main()
