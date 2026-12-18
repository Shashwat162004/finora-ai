"""FINORA 04. Atomic import of the Module 03 snapshot. Run from the project root."""
import csv
from getpass import getpass
from pathlib import Path
from decimal import Decimal

from dotenv import dotenv_values
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError
import psycopg

ROOT = Path(__file__).resolve().parents[2]
CUSTOMERS = ROOT / "data/raw/finora_demo/customers.csv"
PAYMENTS = ROOT / "data/processed/clean_transactions.csv"
COLUMNS = {
    "customers": "customer_id home_city typical_spend_inr".split(),
    "transactions": ("transaction_id customer_id transaction_timestamp amount_paise "
                     "category merchant payment_method city status new_device is_fraud").split(),
}


def stage(cur, table, path):
    # All SQL identifiers come from the two fixed definitions above.
    columns = COLUMNS[table]
    fields = ["timestamp" if c == "transaction_timestamp" else c for c in columns]
    cur.execute(f"CREATE TEMP TABLE incoming_{table} (LIKE finora.{table} INCLUDING INDEXES) ON COMMIT DROP")
    count = 0
    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream)
        missing = set(fields) - set(rows.fieldnames or [])
        if missing:
            raise ValueError(f"{path.name} missing {sorted(missing)}")
        with cur.copy(f"COPY incoming_{table} ({', '.join(columns)}) FROM STDIN") as copy:
            for row in rows:
                copy.write_row(tuple(row[f] for f in fields))
                count += 1
    if not count:
        raise ValueError(f"{path.name} contains no records")
    return count


def load(engine):
    with engine.begin() as connection:
        with connection.connection.driver_connection.cursor() as cur:
            cur.execute("SELECT current_database(), current_user")
            if cur.fetchone() != ("finora_ai", "finora_loader"):
                raise ValueError("Expected finora_ai and finora_loader.")
            cur.execute("SET LOCAL lock_timeout = '10s'")
            cur.execute("SELECT pg_advisory_xact_lock(421003)")
            counts = [stage(cur, "customers", CUSTOMERS), stage(cur, "transactions", PAYMENTS)]
            if counts != [5000, 99000]:
                raise ValueError(f"Expected the demo snapshot of 5000 and 99000 rows. Found {counts}")
            inserted = []
            for table, fields in COLUMNS.items():
                cols = ", ".join(fields)
                cur.execute(f"INSERT INTO finora.{table} ({cols}) SELECT {cols} "
                            f"FROM incoming_{table} ON CONFLICT ({fields[0]}) DO NOTHING")
                inserted.append(cur.rowcount)
                # A repeated ID is safe only if all stored values match the input.
                cur.execute(f"""SELECT EXISTS (
                    (SELECT {cols} FROM incoming_{table} EXCEPT SELECT {cols} FROM finora.{table})
                    UNION ALL
                    (SELECT {cols} FROM finora.{table} EXCEPT SELECT {cols} FROM incoming_{table})
                )""")
                if cur.fetchone()[0]:
                    raise ValueError(f"Existing {table} differs from this snapshot. No changes committed.")
            cur.execute("""SELECT count(*) FILTER (WHERE status='Success'),
                                count(*) FILTER (WHERE status='Failed'),
                                coalesce(sum(amount_paise) FILTER (WHERE status='Success'),0)
                           FROM finora.transactions""")
            success, failed, total = cur.fetchone()
    print(f"Customers: {counts[0]:,} | Inserted: {inserted[0]:,}")
    print(f"Transactions: {counts[1]:,} | Inserted: {inserted[1]:,}")
    print(f"Successful: {success:,} | Failed: {failed:,}")
    print(f"Successful payment volume: INR {Decimal(total)/100:,.2f}")
    print("Verified both tables against the CSV files. Commit complete.")


def main():
    config = dotenv_values(ROOT / ".env", interpolate=False)
    password = config.get("FINORA_DB_PASSWORD") or getpass("finora_loader password: ")
    url = URL.create("postgresql+psycopg", username="finora_loader", password=password,
                     host="127.0.0.1", port=int(config.get("FINORA_DB_PORT", "5432")),
                     database="finora_ai")
    engine = create_engine(url, connect_args={"connect_timeout": 8}, hide_parameters=True)
    try:
        load(engine)
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        main()
    except (SQLAlchemyError, psycopg.Error) as exc:
        cause = getattr(exc, "orig", exc)
        raise SystemExit("Database error: " + str(cause).splitlines()[0]) from None
    except (ValueError, OSError, csv.Error) as exc:
        raise SystemExit(str(exc)) from None
