"""FINORA 06. PostgreSQL payment analytics for the synthetic transaction dataset.

All attempts include failed payments. Volume and average ticket include only
successful payments. Synthetic fraud labels are counted across all attempts.
Money is aggregated in integer paise. INR fields are decimal strings in JSON.
"""
import csv
import json
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import psycopg
from dotenv import dotenv_values
from psycopg.rows import dict_row

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports" / "analytics"
# Only these fixed expressions enter the query.
DIMENSIONS = {
    "overview": "'All'::text",
    "monthly": "to_char(local_ts, 'YYYY-MM')",
    "daily": "to_char(local_ts, 'YYYY-MM-DD')",
    "hourly": "to_char(local_ts, 'HH24')",
    "category": "category",
    "city": "city",
    "payment_method": "payment_method",
    "merchant": "merchant",
    "device": "CASE WHEN new_device THEN 'New' ELSE 'Known' END",
    "customer": "customer_id",
}
QUERY = """
WITH payments AS (
    SELECT *, transaction_timestamp AT TIME ZONE 'Asia/Kolkata' AS local_ts
    FROM finora.transactions
)
SELECT {dimension} AS segment,
       count(*) AS attempts,
       count(*) FILTER (WHERE status='Success') AS successful,
       count(*) FILTER (WHERE status='Failed') AS failed,
       count(DISTINCT customer_id) AS customers_attempting,
       count(DISTINCT customer_id) FILTER (WHERE status='Success') AS paying_customers,
       coalesce(sum(amount_paise) FILTER (WHERE status='Success'),0)::bigint AS volume_paise,
       count(*) FILTER (WHERE is_fraud) AS simulated_fraud_labels
FROM payments GROUP BY 1 ORDER BY 1
"""
ADDITIVE = ("attempts", "successful", "failed", "volume_paise", "simulated_fraud_labels")


def ratio(a, b):
    if not b:
        return None
    return (Decimal(a) / b).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def summarize(db):
    tables = {}
    for name, expr in DIMENSIONS.items():
        rows = db.execute(QUERY.format(dimension=expr)).fetchall()
        if not rows:
            raise ValueError("No transactions. Run the ETL pipeline first.")
        previous = None
        for row in rows:
            n, paid, amount = row["attempts"], row["successful"], row["volume_paise"]
            if paid + row["failed"] != n:
                raise ValueError("Unexpected transaction status.")
            row["success_pct"] = ratio(paid * 100, n)
            row["volume_inr"] = ratio(amount, 100)
            row["avg_success_inr"] = ratio(amount, paid * 100)
            row["simulated_fraud_pct"] = ratio(row["simulated_fraud_labels"] * 100, n)
            if name == "monthly":
                year, month = map(int, row["segment"].split("-"))
                number = year * 12 + month
                row["volume_mom_pct"] = None
                if previous and previous[0] == number - 1:
                    row["volume_mom_pct"] = ratio((amount - previous[1]) * 100, previous[1])
                previous = number, amount
        if name in ("customer", "merchant", "category", "city", "payment_method"):
            rows.sort(key=lambda r: (-r["volume_paise"], r["segment"]))
        tables[name] = rows
    total = tables["overview"][0]
    for name, rows in tables.items():
        for key in ADDITIVE:
            if sum(row[key] for row in rows) != total[key]:
                raise ValueError(f"Reconciliation failed for {name} / {key}")
    return tables


def main():
    cfg = dotenv_values(ROOT / ".env", interpolate=False)
    if not cfg.get("FINORA_DB_PASSWORD"):
        raise ValueError("Check FINORA_DB_PASSWORD in the project .env file.")
    with psycopg.connect(host="127.0.0.1", port=int(cfg.get("FINORA_DB_PORT", 5432)),
                         user="finora_loader", dbname="finora_ai", connect_timeout=8,
                         password=cfg["FINORA_DB_PASSWORD"], row_factory=dict_row) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        tables = summarize(db)
    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with (OUT / f"{name}.csv").open("w", newline="", encoding="utf-8") as target:
            writer = csv.DictWriter(target, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    data = {"generated_utc": datetime.now(timezone.utc).isoformat(),
            "timezone": "Asia/Kolkata", "currency": "INR", "synthetic": True,
            "tables": tables}
    temp = OUT / "dashboard.json.tmp"
    temp.write_text(json.dumps(data, default=str, ensure_ascii=False), encoding="utf-8")
    temp.replace(OUT / "dashboard.json")
    t = tables["overview"][0]
    print(f"Attempts: {t['attempts']:,} | Successful: {t['successful']:,} | Failed: {t['failed']:,}")
    print(f"Success rate: {t['success_pct']}%")
    print(f"Successful payment volume: INR {t['volume_inr']:,}")
    print("Average successful payment (INR):", t["avg_success_inr"])
    print("Top category by successful volume:", tables["category"][0]["segment"])
    print("All breakdowns verified. Reports saved to", OUT)


if __name__ == "__main__":
    try:
        main()
    except psycopg.Error as exc:
        raise SystemExit(f"PostgreSQL error: {str(exc).splitlines()[0]}") from None
    except (OSError, ValueError) as exc:
        raise SystemExit(str(exc)) from None
