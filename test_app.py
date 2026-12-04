import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

from app import create_server


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.server, self.app = create_server(Path(self.directory.name) / 'test.db')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.directory.cleanup()

    def request(self, path, token=None, body=None, origin=None):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = 'Bearer ' + token
        if origin:
            headers['Origin'] = origin
        request = urllib.request.Request(f'http://127.0.0.1:{self.server.server_port}{path}',
                                         data=json.dumps(body).encode() if body is not None else None,
                                         headers=headers)
        try:
            response = urllib.request.urlopen(request)
        except urllib.error.HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response)

    def login(self, name):
        status, value = self.request('/auth/login', body={'account': name, 'password': self.app.credentials[name]})
        self.assertEqual(status, 200)
        return value['token']

    def test_complete_sale_refund_audit_workflow(self):
        token = self.login('alpha-manager')
        self.assertEqual(self.request('/sales', token, {'id': 'example', 'amount_cents': 10000})[0], 201)
        refund = {'sale_id': 'example', 'amount_cents': 7000, 'request_id': 'same'}
        self.assertEqual(self.request('/refunds', token, refund)[1]['status'], 'accepted')
        self.assertEqual(self.request('/refunds', token, refund)[1]['status'], 'duplicate')
        self.assertEqual(self.request('/sales', token)[1]['sales'][0]['refunded_cents'], 7000)
        self.assertEqual(self.request('/export', token)[1]['sales'], [{'id': 'example', 'amount_cents': 10000}])
        events = self.request('/audit', token)[1]['events']
        self.assertIn('export', [event['action'] for event in events])
        self.assertEqual({event['tenant'] for event in events}, {'alpha'})

    def test_logout_revokes_token(self):
        token = self.login('alpha-manager')
        self.assertEqual(self.request('/auth/logout', token, {})[0], 200)
        self.assertEqual(self.request('/sales', token)[0], 401)

    def test_cross_tenant_refund_and_export_are_blocked(self):
        alpha, beta = self.login('alpha-manager'), self.login('beta-manager')
        self.request('/sales', alpha, {'id': 'example', 'amount_cents': 10000})
        self.assertEqual(self.request('/refunds', beta, {'sale_id': 'example', 'amount_cents': 100, 'request_id': 'r'})[0], 403)
        self.assertEqual(self.request('/export', beta)[1]['sales'], [])

    def test_cashier_cannot_refund_or_export(self):
        token = self.login('alpha-cashier')
        self.request('/sales', token, {'id': 'example', 'amount_cents': 10000})
        self.assertEqual(self.request('/refunds', token, {'sale_id': 'example', 'amount_cents': 100, 'request_id': 'r'})[0], 403)
        self.assertEqual(self.request('/export', token)[0], 403)

    def test_cross_origin_and_tenant_injection_are_rejected(self):
        token = self.login('alpha-manager')
        self.assertEqual(self.request('/sales', token, {'id': 'x', 'amount_cents': 100}, origin='https://attacker.invalid')[0], 403)
        self.assertEqual(self.request('/sales', token, {'id': 'x', 'amount_cents': 100, 'tenant': 'beta'})[0], 400)

    def test_expired_session_and_wrong_password_are_rejected(self):
        token = self.login('alpha-manager')
        principal, _ = self.app.sessions[token]
        self.app.sessions[token] = principal, 0
        self.assertEqual(self.request('/sales', token)[0], 401)
        self.assertEqual(self.request('/auth/login', body={'account': 'alpha-manager', 'password': 'wrong'})[0], 403)
