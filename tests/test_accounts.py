from pathlib import Path
import tempfile
import time
import unittest
import csv
from io import StringIO

from fastapi.testclient import TestClient

from backend.main import create_app


class AccountTests(unittest.TestCase):
    def test_loopback_ports_isolate_login_and_logout(self):
        with tempfile.TemporaryDirectory() as temp, TestClient(
                create_app(Path(temp) / 'primary.sqlite3'), base_url='http://127.0.0.1:8000') as primary, TestClient(
                create_app(Path(temp) / 'alternate.sqlite3'), base_url='http://127.0.0.1:8001') as alternate:
            self.assertTrue(primary.post('/api/v1/auth/demo').is_success)
            original = primary.cookies['mac_examiner']
            alternate.cookies.update(primary.cookies)
            self.assertFalse(alternate.get('/api/v1/auth/session').json()['authenticated'])

            self.assertTrue(alternate.post('/api/v1/auth/demo').is_success)
            self.assertIn('mac_examiner_8001', alternate.cookies)
            primary.cookies.update(alternate.cookies)
            self.assertEqual(primary.cookies['mac_examiner'], original)
            self.assertTrue(primary.get('/api/v1/auth/session').json()['authenticated'])
            self.assertTrue(alternate.get('/api/v1/auth/session').json()['authenticated'])

            logout = alternate.post('/api/v1/auth/logout')
            self.assertEqual(logout.status_code, 204)
            self.assertTrue(logout.headers['set-cookie'].startswith('mac_examiner_8001='))
            self.assertEqual(alternate.cookies['mac_examiner'], original)
            self.assertFalse(alternate.get('/api/v1/auth/session').json()['authenticated'])
            self.assertTrue(primary.get('/api/v1/auth/session').json()['authenticated'])

    def test_registration_ownership_and_restart(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / 'test.sqlite3'
            credentials = {'email': 'owner@example.com', 'password': 'long local password'}
            base_url = 'http://127.0.0.1:8000'
            with TestClient(create_app(path), base_url=base_url) as owner, TestClient(create_app(path), base_url=base_url) as other:
                response = owner.post('/api/v1/auth/register', json={**credentials, 'name': 'Owner'})
                self.assertEqual(response.status_code, 201, response.text)
                self.assertIn('HttpOnly', response.headers['set-cookie'])
                self.assertIn('SameSite=strict', response.headers['set-cookie'])
                client_cookie = owner.cookies.get('mac_examiner')
                self.assertEqual(owner.patch('/api/v1/profile', json={'name': 'Updated'}).json()['name'], 'Updated')
                self.assertEqual(owner.post('/api/v1/configurations', json={'name': 'Rain course', 'config': {'scenario': 'A'}}).status_code, 201)
                config_id = owner.get('/api/v1/configurations').json()[0]['id']
                response = owner.post('/api/v1/runs', json={'config': {'scenario': 'A', 'duration_ms': 300}, 'rate': 0})
                self.assertEqual(response.status_code, 201, response.text)
                run = '/api/v1/runs/' + response.json()['id']
                self.assertEqual(owner.post(run + '/control', json={'action': 'start'}).status_code, 200)
                for _ in range(100):
                    if owner.get(run).json()['state'] == 'completed': break
                    time.sleep(.02)
                else: self.fail('run never completed')
                expected = owner.get(run + '/trace').json()
                csv_export=owner.get(run + '/trace.csv')
                self.assertEqual(csv_export.status_code,200)
                self.assertEqual(list(csv.DictReader(StringIO(csv_export.text)))[-1]['t_ms'],'300')
                pdf=owner.get(run + '/report.pdf')
                self.assertEqual(pdf.status_code,200)
                self.assertTrue(pdf.content.startswith(b'%PDF'))
                self.assertEqual(other.post('/api/v1/auth/demo').json()['role'], 'examiner')
                self.assertEqual(other.get('/api/v1/profile').status_code, 403)
                self.assertEqual(other.get(run + '/results').status_code, 404)
                self.assertEqual(other.post('/api/v1/auth/register', json={'email': 'other@example.com',
                    'password': 'another local password', 'name': 'Other'}).status_code, 201)
                self.assertEqual(other.get('/api/v1/runs').json(), [])
                self.assertEqual(other.delete(run).status_code, 404)
                self.assertEqual(other.get(run + '/trace').status_code, 404)
                self.assertEqual(other.get(run + '/report.pdf').status_code, 404)
                self.assertEqual(other.delete('/api/v1/configurations/' + config_id).status_code, 404)
            with TestClient(create_app(path), base_url=base_url) as restarted:
                restarted.cookies.set('mac_examiner', client_cookie, domain='127.0.0.1')
                self.assertEqual(restarted.get('/api/v1/profile').json()['name'], 'Updated')
                self.assertEqual(restarted.get(run + '/trace').json(), expected)
                self.assertEqual(restarted.get(run + '/frames').json()['frames'][-1]['t_ms'], 300)
                self.assertTrue(restarted.get(run + '/results').json()['complete'])
                self.assertEqual(restarted.get('/api/v1/configurations').json()[0]['id'], config_id)
                self.assertEqual(restarted.post('/api/v1/auth/logout').status_code, 204)
                restarted.cookies.set('mac_examiner', client_cookie, domain='127.0.0.1')
                self.assertEqual(restarted.get(run).status_code, 401)
                restarted.cookies.clear()
                self.assertEqual(restarted.post('/api/v1/auth/login', json={**credentials, 'password':'wrong'}).status_code, 401)
                self.assertEqual(restarted.post('/api/v1/auth/login', json=credentials).status_code, 200)
                self.assertNotEqual(restarted.cookies.get('mac_examiner'), client_cookie)
                self.assertEqual(restarted.post(run+'/control',json={'action':'reset'}).json()['generation'],2)
                self.assertEqual(restarted.delete(run).status_code, 204)
                self.assertEqual(restarted.get(run).status_code, 404)
