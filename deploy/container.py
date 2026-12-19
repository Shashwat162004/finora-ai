"""Container-only build adapter and database initializer."""
from pathlib import Path
import sys

def adapt():
    # Only run against the copies inside the Docker build.
    if Path.cwd() != Path('/app'):
        raise SystemExit('Run this step in the Docker build only.')
    for filename in ['finora_api.py','src/ai_assistant/copilot.py','src/ai_assistant/finora_groq.py']:
        p=Path(filename)
        code=p.read_text(encoding='utf-8')
        if code.count('host="127.0.0.1"') != 1:
            raise SystemExit(f'Check the PostgreSQL host in {filename} before building.')
        p.write_text(code.replace('host="127.0.0.1"', 'host="db"'),encoding='utf-8')

def seed(host='db', port=5432, secrets=Path('/run/secrets')):
    import psycopg
    from psycopg import sql
    from dotenv import dotenv_values
    from sqlalchemy import URL, create_engine
    from src.database.load_postgres import load
    admin=(secrets/'admin').read_text().strip()
    password=dotenv_values(secrets/'appconfig',interpolate=False)['FINORA_DB_PASSWORD']
    with psycopg.connect(host=host,port=port,dbname='finora_ai',user='postgres',password=admin) as c:
        if not c.execute("SELECT 1 FROM pg_roles WHERE rolname='finora_loader'").fetchone():
            c.execute(sql.SQL("CREATE ROLE finora_loader LOGIN PASSWORD {}").format(sql.Literal(password)))
        c.execute("""CREATE SCHEMA IF NOT EXISTS finora;
            CREATE TABLE IF NOT EXISTS finora.customers(
              customer_id text PRIMARY KEY, home_city text NOT NULL, typical_spend_inr numeric(15,2) NOT NULL CHECK(typical_spend_inr>0));
            CREATE TABLE IF NOT EXISTS finora.transactions(
              transaction_id text PRIMARY KEY, customer_id text NOT NULL REFERENCES finora.customers(customer_id),
              transaction_timestamp timestamptz NOT NULL, amount_paise bigint NOT NULL CHECK(amount_paise>0),
              category text NOT NULL, merchant text NOT NULL, payment_method text NOT NULL, city text NOT NULL,
              status text NOT NULL CHECK(status IN ('Success','Failed')), new_device boolean NOT NULL, is_fraud boolean NOT NULL);
            GRANT CONNECT,TEMPORARY ON DATABASE finora_ai TO finora_loader;
            GRANT USAGE ON SCHEMA finora TO finora_loader;
            GRANT SELECT,INSERT ON finora.customers,finora.transactions TO finora_loader;""")
    engine=create_engine(URL.create('postgresql+psycopg',username='finora_loader',password=password,host=host,port=port,database='finora_ai'),hide_parameters=True)
    try:
        load(engine)
    finally:
        engine.dispose()
        with psycopg.connect(host=host,port=port,dbname='finora_ai',user='postgres',password=admin) as c:
            c.execute('REVOKE INSERT ON finora.customers,finora.transactions FROM finora_loader')

if __name__=='__main__':
    {'adapt':adapt,'seed':seed}[sys.argv[1]]()
