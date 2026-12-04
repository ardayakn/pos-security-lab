"""Run a reproducible refund race with temporary synthetic data."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import tempfile
from ledger import Ledger, Principal, Conflict

with tempfile.TemporaryDirectory() as directory:
    ledger=Ledger(Path(directory)/'demo.db')
    manager=Principal('example-manager','example-shop','manager')
    ledger.create_sale(manager,'example-sale',10000)
    def request(number):
        try:
            status=ledger.refund(manager,'example-sale',7000,f'request-{number}')
        except Conflict as error:
            status=str(error)
        return {'request':number,'status':status}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(request,[1,2]))
    print(json.dumps({'sale_cents':10000,'requested_refunds_cents':14000,'results':results},indent=2))
