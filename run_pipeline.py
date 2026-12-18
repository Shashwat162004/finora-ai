"""FINORA 05. Run with pipenv run python run_pipeline.py in the project root."""
import csv
import json
import logging
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
RAW = ROOT / "data/raw/finora_demo"
STEPS = (
    ("Validate", "src/data_ingestion/validate_transactions.py"),
    ("Transform", "src/data_cleaning/transform_transactions.py"),
    ("Load and compare", "src/database/load_postgres.py"),
)


def check_inputs():
    from dotenv import dotenv_values

    if not dotenv_values(ROOT / ".env", interpolate=False).get("FINORA_DB_PASSWORD"):
        raise ValueError("Set FINORA_DB_PASSWORD in the project .env file.")
    for path in [RAW / "transactions.csv", RAW / "customers.csv",
                 *(ROOT / script for _, script in STEPS)]:
        if not path.is_file():
            raise FileNotFoundError(f"Missing {path.relative_to(ROOT)}")


def reconcile():
    """Check the committed data by month in Indian local time."""
    import psycopg
    from dotenv import dotenv_values

    cfg = dotenv_values(ROOT / ".env", interpolate=False)
    validation = json.loads((REPORTS / "validation_summary.json").read_text(encoding="utf-8"))
    with (REPORTS / "monthly_summary.csv").open(encoding="utf-8-sig", newline="") as stream:
        expected = [(row["month"], int(row["attempts"]), int(row["successful"]),
                     int(row["failed"]), int(row["active_customers"]), int(row["successful_paise"]))
                    for row in csv.DictReader(stream)]
    with psycopg.connect(host="127.0.0.1", dbname="finora_ai", user="finora_loader",
                         password=cfg["FINORA_DB_PASSWORD"], port=int(cfg.get("FINORA_DB_PORT", 5432)),
                         connect_timeout=8) as db:
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
        customers = db.execute("SELECT count(*) FROM finora.customers").fetchone()[0]
        actual = db.execute("""
            SELECT to_char(transaction_timestamp AT TIME ZONE 'Asia/Kolkata','YYYY-MM'),
                   count(*), count(*) FILTER (WHERE status='Success'),
                   count(*) FILTER (WHERE status='Failed'), count(DISTINCT customer_id),
                   coalesce(sum(amount_paise) FILTER (WHERE status='Success'),0)
            FROM finora.transactions GROUP BY 1 ORDER BY 1
        """).fetchall()
    if (expected != actual or not actual or customers != validation["customers"]
            or sum(row[1] for row in actual) != validation["accepted"]):
        raise ValueError("Post-commit checks failed. Inspect the database and monthly report.")
    return {
        "validation": validation, "months_verified": len(actual),
        "successful": sum(row[2] for row in actual), "failed": sum(row[3] for row in actual),
        "successful_paise": int(sum(row[5] for row in actual)),
    }


def main():
    REPORTS.mkdir(exist_ok=True)
    start = perf_counter()
    now = datetime.now(timezone.utc)
    prefix = REPORTS / (now.strftime("pipeline_%Y%m%dT%H%M%SZ_") + uuid4().hex[:8])
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s",
                        handlers=[logging.StreamHandler(), logging.FileHandler(
                            prefix.with_suffix(".log"), encoding="utf-8")])
    result = {"started_utc": now.isoformat(), "status": "failed", "steps": []}
    try:
        for name, script in [("Check inputs", None), *STEPS, ("Verify monthly SQL totals", None)]:
            step = {"name": name, "status": "failed"}
            result["steps"].append(step)
            tick = perf_counter()
            logging.info("Starting %s", name)
            try:
                if script:
                    # Use the active Pipenv interpreter. Keep raw errors out of saved logs.
                    process = subprocess.run([sys.executable, str(ROOT / script)], cwd=ROOT,
                                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                             text=True, errors="replace", timeout=600)
                    if process.returncode:
                        raise RuntimeError(f"{script} exited with {process.returncode}. See terminal.")
                    logging.info("%s", process.stdout.strip())
                elif name == "Check inputs":
                    check_inputs()
                else:
                    result.update(reconcile())
                step["status"] = "passed"
            finally:
                step["seconds"] = round(perf_counter() - tick, 3)
                logging.info("%s: %s in %.3fs", name, step["status"], step["seconds"])
        result["status"] = "passed"
    except Exception as exc:
        message = str(exc) if isinstance(exc, (RuntimeError, FileNotFoundError, ValueError, ImportError)) else type(exc).__name__
        result["error"] = message
        logging.error("%s", message)
    finally:
        result["seconds"] = round(perf_counter() - start, 3)
        report = prefix.with_suffix(".json")
        report.write_text(json.dumps(result, indent=2), encoding="utf-8")
        logging.info("Pipeline %s in %.3fs. Report: %s", result["status"], result["seconds"], report)
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    sys.exit(main())
