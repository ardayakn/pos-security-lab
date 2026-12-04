from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from ledger import Ledger, Principal, Conflict, Denied


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.ledger = Ledger(Path(self.directory.name)/'ledger.db')
        self.manager = Principal('manager-a','alpha','manager')
        self.cashier = Principal('cashier-a','alpha','cashier')
        self.foreign = Principal('manager-b','beta','manager')
        self.ledger.create_sale(self.cashier,'sale-1',10000)

    def tearDown(self):
        self.directory.cleanup()

    def test_two_concurrent_refunds_cannot_exceed_sale(self):
        def attempt(number):
            try:
                return self.ledger.refund(self.manager,'sale-1',7000,f'request-{number}')
            except Conflict:
                return 'rejected'
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(attempt,[1,2]))
        self.assertCountEqual(results,['accepted','rejected'])

    def test_retries_are_idempotent(self):
        self.assertEqual(self.ledger.refund(self.manager,'sale-1',7000,'same'),'accepted')
        self.assertEqual(self.ledger.refund(self.manager,'sale-1',7000,'same'),'duplicate')

    def test_changed_retry_is_rejected(self):
        self.ledger.refund(self.manager,'sale-1',1000,'same')
        with self.assertRaises(Conflict):
            self.ledger.refund(self.manager,'sale-1',2000,'same')

    def test_cashier_cannot_refund(self):
        with self.assertRaises(Denied):
            self.ledger.refund(self.cashier,'sale-1',1000,'refund')

    def test_foreign_manager_cannot_refund(self):
        with self.assertRaises(Denied):
            self.ledger.refund(self.foreign,'sale-1',1000,'refund')

    def test_export_is_scoped_and_minimal(self):
        self.assertEqual(self.ledger.export(self.foreign),[])
        self.assertEqual(self.ledger.export(self.manager),[{'id':'sale-1','amount_cents':10000}])

    def test_cashier_cannot_export(self):
        with self.assertRaises(Denied):
            self.ledger.export(self.cashier)

    def test_invalid_money_is_rejected(self):
        for amount in [True,0,-1,10.5]:
            with self.subTest(amount=amount),self.assertRaises(ValueError):
                self.ledger.refund(self.manager,'sale-1',amount,'invalid')


if __name__=='__main__':
    unittest.main()
