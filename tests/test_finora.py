"""Module 18. Integration tests for the FINORA demo snapshot. Run from the repo root."""
import json
import secrets
import tempfile
import unittest
from collections import deque
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from openpyxl import load_workbook

import finora_api as api
import finora_auth as auth
import finora_reports as reports
from finora_web import app


class FinoraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.temp = Path(folder.name)
        for attr, value in [('DB', cls.temp / 'users.db'), ('attempts', deque())]:
            change = patch.object(auth, attr, value)
            change.start()
            cls.addClassCleanup(change.stop)
        cls.client = TestClient(app)
        cls.addClassCleanup(cls.client.close)
        cls.login = dict(username='demo_viewer', password=secrets.token_urlsafe(24))
        for name in ('demo_viewer', 'demo_analyst'):
            body = dict(cls.login, username=name)
            cls.client.post('/auth/register', json=body).raise_for_status()
            if name == 'demo_analyst':
                auth.set_role(name, 'analyst')
            token = cls.client.post('/auth/login', json=body).json()['access_token']
            setattr(cls, name, {'Authorization': 'Bearer '+token})

    def setUp(self):
        auth.attempts.clear()

    def get(self, path, expected=200, headers=None):
        r = self.client.get(path, headers=self.demo_analyst if headers is None else headers)
        self.assertEqual(r.status_code, expected, path)
        return r.json()

    def test_home_and_database(self):
        self.assertIn('Sign in', self.client.get('/app').text)
        self.assertEqual(self.get('/health', headers={})['database'], 'connected')

    def test_public_access(self):
        for path in self.client.get('/openapi.json').json()['paths']:
            if path.startswith('/api/'):
                with self.subTest(path=path):
                    if path == '/api/copilot':
                        self.assertEqual(self.client.post(path, json={'question':'help'}).status_code,401)
                    else:
                        self.get(path,401,{})

    def test_signup_permissions(self):
        r = self.client.post('/auth/register',json=dict(self.login,role='analyst'))
        self.assertEqual(r.status_code,422)
        self.assertNotIn(self.login['password'],r.text)
        self.assertEqual(self.client.post('/auth/register',json=self.login).status_code,409)

    def test_invalid_login(self):
        r = self.client.post('/auth/login',json=dict(self.login,password=secrets.token_urlsafe(24)))
        self.assertEqual(r.status_code,401)

    def test_permissions(self):
        self.assertEqual(self.get('/auth/me',headers=self.demo_viewer)['role'],'viewer')
        self.get('/api/analytics/city',403,self.demo_viewer)
        self.get('/api/fraud/review/TXN089954',403,self.demo_viewer)
        r = self.client.post('/api/copilot',headers=self.demo_viewer,json={'question':'help'})
        self.assertEqual(r.status_code,403)
        self.assertEqual(self.get('/auth/me')['role'],'analyst')

    def test_role_change_expires_token(self):
        data=dict(self.login,username='role_test')
        self.client.post('/auth/register',json=data).raise_for_status()
        token=self.client.post('/auth/login',json=data).json()['access_token']
        auth.set_role('role_test','analyst')
        self.get('/auth/me',401,{'Authorization':'Bearer '+token})

    def test_overview(self):
        d=self.get('/api/overview',headers=self.demo_viewer)
        self.assertEqual((d['attempts'],d['successful'],d['failed'],d['paying_customers']),(99000,94096,4904,5000))
        self.assertEqual(Decimal(d['successful_volume_inr']),Decimal('365061762.93'))

    def test_filters(self):
        self.get('/api/overview?start=2026-02-01&end=2026-01-31',422)
        d=self.get('/api/overview?start=2026-01-01&end=2026-01-31&category=Electronics')
        self.assertEqual(d['attempts'],841)

    def test_analytics(self):
        rows=self.get('/api/analytics/monthly')['rows']
        self.assertEqual(len(rows),12)
        self.assertEqual(sum(r['volume_paise'] for r in rows),36506176293)
        self.assertEqual(len(self.get('/api/analytics/city?limit=2')['rows']),2)

    def test_snapshot_refresh(self):
        with patch.object(api,'REPORTS',self.temp):
            folder=self.temp/'analytics'
            folder.mkdir(exist_ok=True)
            path=folder/'dashboard.json'
            for size in [1,10]:
                data={'generated_utc':'test','tables':{'city':[{}]*size}}
                path.write_text(json.dumps(data),encoding='utf-8')
                self.assertEqual(self.get('/api/analytics/city')['total'],size)
            path.unlink()
            self.get('/api/analytics/city',503)

    def test_risk(self):
        d=self.get('/api/fraud/metrics')
        self.assertEqual(d['true_positives']+d['missed'],d['splits']['test']['positives'])
        self.assertEqual(self.get('/api/fraud/review/TXN089954')['case']['label'],0)
        self.get('/api/fraud/review/TXN000000',404)

    def test_segments(self):
        rows=self.get('/api/segments')['segments']
        self.assertEqual(sum(int(r['customers']) for r in rows),5000)

    def test_forecast(self):
        d=self.get('/api/forecast')
        self.assertEqual(len(d['daily']),31)
        self.assertAlmostEqual(sum(float(r['forecast_inr']) for r in d['daily']),d['metrics']['forecast_total_inr'],delta=.16)

    def test_copilot(self):
        with patch.object(api.bot,'generate',side_effect=AssertionError('Unexpected remote generation')):
            r=self.client.post('/api/copilot',headers=self.demo_analyst,json={'question':'Report: Compare customer segments'})
            self.assertEqual(r.status_code,200)
            self.assertIn('76.47%',r.json()['answer'])

    def test_exports(self):
        with patch.object(reports,'OUT',self.temp):
            reports.build()
            self.assertTrue((self.temp/'finora_report.pdf').read_bytes().startswith(b'%PDF'))
            wb=load_workbook(self.temp/'finora_report.xlsx',read_only=True)
            try:
                self.assertEqual(len(wb.sheetnames),7)
                self.assertEqual(wb['Summary']['B6'].value,99000)
            finally:
                wb.close()
