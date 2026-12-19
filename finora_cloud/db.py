import os
from contextlib import contextmanager

@contextmanager
def connect():
    url=os.environ.get('DATABASE_URL')
    if not url:
        raise RuntimeError('Configure a dedicated Neon DATABASE_URL.')
    if url=='sqlite-test' and os.environ.get('FINORA_TEST_FILE') and not os.getenv('RENDER'):
        import sqlite3
        con=sqlite3.connect(os.environ['FINORA_TEST_FILE'],timeout=10)
        con.execute('PRAGMA foreign_keys=ON')
    else:
        import psycopg
        con=psycopg.connect(url,sslmode='verify-full',sslrootcert='/etc/ssl/certs/ca-certificates.crt',connect_timeout=10,prepare_threshold=None)
    class Store:
        def execute(self,sql,args=()):
            return con.execute(sql if url=='sqlite-test' else sql.replace('?','%s'),args)
        def lock(self):
            if url=='sqlite-test':
                con.execute('BEGIN IMMEDIATE')
            else:
                con.execute('SELECT pg_advisory_xact_lock(804210)')
    try:
        yield Store()
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()

def initialize():
    with connect() as db:
        db.execute('CREATE TABLE IF NOT EXISTS studio_users (username TEXT PRIMARY KEY, salt BYTEA NOT NULL, digest BYTEA NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS studio_sessions (id TEXT PRIMARY KEY, owner TEXT REFERENCES studio_users(username) ON DELETE CASCADE, expires BIGINT NOT NULL)')
        db.execute('CREATE TABLE IF NOT EXISTS datasets(owner TEXT REFERENCES studio_users(username) ON DELETE CASCADE, id TEXT, name TEXT, created TIMESTAMP DEFAULT CURRENT_TIMESTAMP, n INTEGER, payload BYTEA, settings TEXT, PRIMARY KEY(owner,id))')
