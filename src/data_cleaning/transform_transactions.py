"""FINORA 03: Enrich accepted purchases and reconcile monthly totals in paise."""
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pandas as pd

PROCESSED = Path("data/processed")
CUSTOMERS = Path("data/raw/finora_demo/customers.csv")
REPORTS = Path("reports")


def paise(value):
    """Reject invalid INR amounts rather than silently rounding them."""
    try:
        amount = Decimal(value)
        if not amount.is_finite() or not 0 < amount < 10**11:
            raise ValueError(f"Invalid INR purchase amount: {value}")
        units = amount * 100
        if units != int(units):
            raise ValueError(f"Fractional paise: {value}")
        return int(units)
    except InvalidOperation as error:
        raise ValueError(f"Invalid INR amount: {value}") from error


def read_table(path, columns):
    frame = pd.read_csv(path, dtype="string", keep_default_na=False, usecols=columns)
    return frame.apply(lambda column: column.str.strip())


def transform(tx, customers):
    if tx.empty or tx.eq("").any().any() or customers.eq("").any().any():
        raise ValueError("Missing data. Check the customer file and rerun validation.")
    if not tx.transaction_id.is_unique:
        raise ValueError("Repeated transaction ID. Check Module 02.")
    if not tx.status.isin(["Success", "Failed"]).all():
        raise ValueError("Unexpected status.")
    df = tx.merge(customers, how="left", on="customer_id", validate="many_to_one")
    if len(df) != len(tx) or df.home_city.isna().any():
        raise ValueError("Customer lookup failed. Check the matching customer file.")

    # The generator includes a UTC offset. Keep local calendar boundaries in India.
    if not df.timestamp.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$").all():
        raise ValueError("Expected timestamps with an explicit UTC offset.")
    local = pd.to_datetime(df.timestamp, format="ISO8601", utc=True).dt.tz_convert("Asia/Kolkata")
    df["timestamp"] = local.dt.strftime("%Y-%m-%dT%H:%M:%S+05:30")
    df["local_date"] = local.dt.strftime("%Y-%m-%d")
    df["month"] = df.local_date.str[:7]
    df["hour_ist"] = local.dt.hour
    df["is_weekend"] = local.dt.day_of_week >= 5
    df["outside_home_city"] = df.city.str.casefold() != df.home_city.str.casefold()
    df["amount_paise"] = df.amount.map(paise).astype("int64")
    df["is_success"] = df.status.eq("Success")
    df["successful_paise"] = df.amount_paise.where(df.is_success, 0)
    df["new_device"] = df.new_device.str.lower().map({"true": True, "false": False})
    df["is_fraud"] = df.is_fraud.map({"0": 0, "1": 1})
    if df.isna().any().any():
        raise ValueError("Unexpected missing value or invalid flag.")

    monthly = df.groupby("month", as_index=False).agg(
        attempts=("transaction_id", "size"),
        successful=("is_success", "sum"),
        active_customers=("customer_id", "nunique"),
        successful_paise=("successful_paise", "sum"),
    )
    monthly["failed"] = monthly.attempts - monthly.successful
    if (monthly.attempts.sum() != len(tx)
            or monthly.successful_paise.sum() != df.loc[df.is_success, "amount_paise"].sum()):
        raise ValueError("Monthly totals did not reconcile.")
    return df, monthly


def main():
    tx = read_table(PROCESSED / "validated_transactions.csv",
                    "transaction_id customer_id timestamp amount category merchant "
                    "payment_method city status new_device is_fraud".split())
    customers = read_table(CUSTOMERS, ["customer_id", "home_city", "typical_spend_inr"])
    df, monthly = transform(tx, customers)
    REPORTS.mkdir(exist_ok=True)
    df.to_csv(PROCESSED / "clean_transactions.csv", index=False)
    monthly.to_csv(REPORTS / "monthly_summary.csv", index=False)
    print(f"Rows: {len(df):,}")
    print(f"Successful: {monthly.successful.sum():,}")
    print(f"Failed: {monthly.failed.sum():,}")
    print(f"Months: {len(monthly)}")
    print(f"Successful payment volume: INR {Decimal(int(monthly.successful_paise.sum())) / 100:,.2f}")
    print("Monthly totals verified.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        raise SystemExit(f"Transformation failed: {exc}") from exc
