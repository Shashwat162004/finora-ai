"""Build a private, process-local SQLite snapshot of the synthetic payments."""
import csv
import sqlite3
from contextlib import closing
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from threading import Lock

_lock = Lock()
_anchor = None
_uri = "file:finora_payments?mode=memory&cache=shared"


def records():
    path = Path(__file__).resolve().parent / 'data/processed/clean_transactions.csv'
    ist = timezone(timedelta(hours=5, minutes=30))
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for r in csv.DictReader(stream):
            stamp = datetime.fromisoformat(r['timestamp'])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=ist)
            yield (r['customer_id'], stamp.astimezone(ist).isoformat(),
                   int(Decimal(r['amount'])*100), r['category'], r['merchant'],
                   r['payment_method'], r['city'], r['status'])


def initialize():
    global _anchor
    with _lock:
        if _anchor is not None:
            return
        db = sqlite3.connect(_uri, uri=True, check_same_thread=False)
        try:
            with db:
                db.execute('CREATE TABLE payments(customer_id,transaction_timestamp,amount_paise,category,merchant,payment_method,city,status)')
                db.executemany('INSERT INTO payments VALUES(?,?,?,?,?,?,?,?)', records())
            _anchor = db
        except BaseException:
            db.close()
            raise


def select(sql, params):
    initialize()
    with closing(sqlite3.connect(_uri, uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        return db.execute(sql.replace('finora.transactions','payments').replace('::text','').replace('%s','?'), params).fetchall()
