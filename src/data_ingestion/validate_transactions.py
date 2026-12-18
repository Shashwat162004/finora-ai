"""FINORA module 02. Run from the project root. Raw files remain unchanged."""
import argparse
import json
import logging
from pathlib import Path
from zipfile import BadZipFile

import pandas as pd

DEMO = Path("data/raw/finora_demo")
COLUMNS = "transaction_id customer_id timestamp amount category merchant payment_method city status new_device is_fraud".split()


def load_table(path, required):
    """Read one CSV or the first XLSX sheet, preserving ID formatting."""
    path = Path(path)
    readers = {".csv": pd.read_csv, ".xlsx": pd.read_excel}
    reader = readers.get(path.suffix.lower())
    if reader is None:
        raise ValueError(f"Expected CSV or XLSX: {path}")
    df = reader(path, dtype="string", keep_default_na=False)
    missing = sorted(set(required) - set(df.columns))
    if missing:
        raise ValueError(f"{path} is missing columns: {', '.join(missing)}")
    if df.empty:
        raise ValueError(f"No data rows in {path}")
    return df


def validate(transactions, customers):
    """Keep the first exact copy. Flag all versions of conflicting IDs."""
    ids = customers["customer_id"].str.strip().fillna("")
    if ids.eq("").any() or ids.duplicated().any():
        raise ValueError("Customer IDs must be present and unique.")
    t = transactions[COLUMNS].astype("string").fillna("").apply(lambda s: s.str.strip())
    duplicate = transactions.duplicated()
    unique = t.loc[~duplicate, "transaction_id"]
    conflict = unique[unique.duplicated(keep=False)]
    amount = pd.to_numeric(t.amount, errors="coerce")
    invalid = amount.isna() | amount.isin([float("inf"), -float("inf")])
    checks = {
        "duplicate": duplicate,
        "conflicting_id": t.transaction_id.isin(conflict),
        "invalid_transaction_id": ~t.transaction_id.str.fullmatch(r"TXN[0-9]+"),
        "unknown_customer": ~t.customer_id.isin(ids),
        "missing_amount": t.amount.eq(""),
        "invalid_amount": t.amount.ne("") & invalid,
        "negative_amount": amount.lt(0) & ~invalid,
        "zero_amount": amount.eq(0),
        "invalid_timestamp": pd.to_datetime(t.timestamp, format="ISO8601", errors="coerce", utc=True).isna(),
        "missing_details": t[["category", "merchant", "city"]].eq("").any(axis=1),
        "invalid_payment": ~t.payment_method.isin(["UPI", "Card", "Cash"]),
        "invalid_status": ~t.status.isin(["Success", "Failed"]),
        "invalid_device_flag": ~t.new_device.str.lower().isin(["true", "false"]),
        "invalid_fraud_label": ~t.is_fraud.isin(["0", "1"]),
    }
    reasons = pd.Series("", index=t.index, dtype="string")
    for reason, mask in checks.items():
        reasons.loc[mask] = reasons.loc[mask] + reason + "|"
    bad = reasons.ne("")
    rejected = transactions.loc[bad].copy()
    rejected["source_record"] = rejected.index + 1
    rejected["validation_issues"] = reasons[bad].str.rstrip("|")
    summary = {
        "rows": len(t), "customers": len(ids), "accepted": int((~bad).sum()),
        "flagged": int(bad.sum()), "quality_percent": round(100 * float((~bad).mean()), 2),
        "issue_counts": {k: int(v.sum()) for k, v in checks.items()},
    }
    return transactions.loc[~bad].copy(), rejected, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transactions", type=Path, default=DEMO / "transactions.csv")
    parser.add_argument("--customers", type=Path, default=DEMO / "customers.csv")
    args = parser.parse_args()
    tx = load_table(args.transactions, COLUMNS)
    customers = load_table(args.customers, ["customer_id"])
    accepted, flagged, report = validate(tx, customers)
    clean = Path("data/processed/validated_transactions.csv")
    review = Path("reports/flagged_transactions.csv")
    summary = Path("reports/validation_summary.json")
    for path in (clean, review, summary):
        if path.resolve() in (args.transactions.resolve(), args.customers.resolve()):
            raise ValueError("Input and output paths must differ.")
        path.parent.mkdir(parents=True, exist_ok=True)
    accepted.to_csv(clean, index=False)
    flagged.to_csv(review, index=False)
    summary.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for key in ("rows", "customers", "accepted", "flagged"):
        print(f"{key.title()}: {report[key]:,}")
    print(f"Quality: {report['quality_percent']:.2f}%")
    for reason, count in report["issue_counts"].items():
        if count:
            print(f"  {reason}: {count:,}")
    print(f"Saved {clean}, {review} and {summary}")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        main()
    except (ValueError, OSError, BadZipFile, ImportError) as exc:
        logging.error("Validation failed: %s", exc)
        raise SystemExit(1)
