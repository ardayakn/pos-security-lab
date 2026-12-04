from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
from ledger import Ledger, Principal, Conflict


def run(payload):
    amount, refunds = payload['sale_cents'], payload['refunds_cents']
    if type(amount) is not int or not 1 <= amount <= 100000000:
        raise ValueError('sale_cents must be an integer between 1 and 100000000')
    if not isinstance(refunds, list) or not 1 <= len(refunds) <= 16 or any(type(value) is not int or not 1 <= value <= 100000000 for value in refunds):
        raise ValueError('provide 1–16 positive integer refunds')
    with tempfile.TemporaryDirectory() as directory:
        ledger = Ledger(Path(directory) / 'demo.db')
        identity = Principal('example-manager', 'example', 'manager')
        ledger.create_sale(identity, 'example-sale', amount)
        def attempt(item):
            number, value = item
            try:
                outcome = ledger.refund(identity, 'example-sale', value, str(number))
            except Conflict as error:
                outcome = str(error)
            return dict(request=number, amount_cents=value, result=outcome)
        with ThreadPoolExecutor(max_workers=min(8, len(refunds))) as pool:
            results = list(pool.map(attempt, enumerate(refunds, 1)))
        accepted = sum(item['amount_cents'] for item in results if item['result'] == 'accepted')
    return {'message': 'Eşzamanlı iade senaryosu gerçek SQLite işlemleriyle tamamlandı.',
            'metrics': {'Satış (kuruş)': amount, 'İade edilen (kuruş)': accepted, 'İstek': len(refunds)},
            'findings': [dict(rule='refund_rejected', **item) for item in results if item['result'] != 'accepted'],
            'details': {'invariant_refunds_do_not_exceed_sale': accepted <= amount, 'requests': results}}
