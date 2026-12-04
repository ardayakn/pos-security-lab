"""Tenant-scoped sale/refund ledger for security regression testing."""
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
import sqlite3


@dataclass(frozen=True)
class Principal:
    account: str
    tenant: str
    role: str


class Denied(PermissionError):
    pass


class Conflict(ValueError):
    pass


class Ledger:
    def __init__(self, path):
        self.path = Path(path)
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sales(
                    id TEXT PRIMARY KEY, tenant TEXT NOT NULL,
                    amount INTEGER NOT NULL CHECK(amount>0));
                CREATE TABLE IF NOT EXISTS refunds(
                    request_id TEXT PRIMARY KEY, sale_id TEXT NOT NULL,
                    amount INTEGER NOT NULL CHECK(amount>0),
                    account TEXT NOT NULL,
                    FOREIGN KEY(sale_id) REFERENCES sales(id));
            """)
            db.commit()

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.execute('PRAGMA foreign_keys=ON')
        return db

    def create_sale(self, principal, sale_id, amount):
        if principal.role not in ('cashier', 'manager'):
            raise Denied('sale creation denied')
        if not isinstance(sale_id, str) or not 1 <= len(sale_id) <= 100:
            raise ValueError('invalid sale id')
        if type(amount) is not int or amount <= 0:
            raise ValueError('amount must be positive integer cents')
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO sales VALUES(?,?,?)',
                       (sale_id, principal.tenant, amount))

    def refund(self, principal, sale_id, amount, request_id):
        if principal.role != 'manager':
            raise Denied('manager required')
        if type(amount) is not int or amount <= 0:
            raise ValueError('amount must be positive integer cents')
        if not isinstance(request_id, str) or not 1 <= len(request_id) <= 100:
            raise ValueError('invalid request id')
        with closing(self.connect()) as db:
            try:
                db.execute('BEGIN IMMEDIATE')
                sale = db.execute(
                    'SELECT amount FROM sales WHERE id=? AND tenant=?',
                    (sale_id, principal.tenant)).fetchone()
                if sale is None:
                    raise Denied('sale unavailable')
                prior = db.execute(
                    'SELECT sale_id,amount,account FROM refunds WHERE request_id=?',
                    (request_id,)).fetchone()
                if prior:
                    if prior != (sale_id, amount, principal.account):
                        raise Conflict('request id reused with different refund')
                    db.commit()
                    return 'duplicate'
                total = db.execute(
                    'SELECT COALESCE(SUM(amount),0) FROM refunds WHERE sale_id=?',
                    (sale_id,)).fetchone()[0]
                if total + amount > sale[0]:
                    raise Conflict('refund exceeds sale')
                db.execute('INSERT INTO refunds VALUES(?,?,?,?)',
                           (request_id, sale_id, amount, principal.account))
                db.commit()
                return 'accepted'
            except Exception:
                db.rollback()
                raise

    def export(self, principal):
        if principal.role != 'manager':
            raise Denied('manager required')
        with closing(self.connect()) as db:
            return [{'id': row[0], 'amount_cents': row[1]} for row in db.execute(
                'SELECT id,amount FROM sales WHERE tenant=? ORDER BY id',
                (principal.tenant,))]

    def list_sales(self, principal):
        if principal.role not in ('cashier', 'manager'):
            raise Denied('sale read denied')
        with closing(self.connect()) as db:
            return [{'id': row[0], 'amount_cents': row[1], 'refunded_cents': row[2]}
                    for row in db.execute('''SELECT s.id,s.amount,
                    COALESCE(SUM(r.amount),0) FROM sales s
                    LEFT JOIN refunds r ON r.sale_id=s.id
                    WHERE s.tenant=? GROUP BY s.id,s.amount ORDER BY s.id''',
                    (principal.tenant,))]
