"""FINORA AI | Synthetic purchases in INR. Run from the repository root."""
from pathlib import Path

import numpy as np
import pandas as pd


def generate(seed=42):
    rng = np.random.default_rng(seed)
    n = 99_500  # Add 500 duplicate rows after generating the unique purchases.
    cities = np.array(["Delhi", "Mumbai", "Gurugram", "Chandigarh", "Bengaluru", "Pune"])
    customers = pd.DataFrame({
        "customer_id": [f"C{i:05d}" for i in range(1, 5001)],
        "home_city": rng.choice(cities, 5000),
        "typical_spend_inr": rng.integers(200, 3001, 5000),
    })
    ids = rng.permutation(np.r_[np.arange(5000), rng.integers(5000, size=n-5000)])
    profile = customers.iloc[ids]
    category = rng.choice(4, n, p=[.35, .4, .1, .15])
    new_device = rng.random(n) < .09
    city = np.where(rng.random(n) < .15, rng.choice(cities, n), profile.home_city)
    hour = rng.choice(24, n, p=np.array([1]*6 + [8]*18)/150)
    timestamp = (pd.Timestamp("2025-12-01", tz="Asia/Kolkata")
                 + pd.to_timedelta(rng.integers(365, size=n), unit="D")
                 + pd.to_timedelta(hour, unit="h")
                 + pd.to_timedelta(rng.integers(3600, size=n), unit="s"))
    multiplier = rng.lognormal(0, .8, n)
    amount = profile.typical_spend_inr.to_numpy() * multiplier * np.array([1, .4, 8, 3])[category]
    # Simulated target for pipeline testing only. Never use it as a model input.
    risk = .003 + .055*new_device + .025*(hour < 6) + .04*(multiplier > 4)
    risk += .025*(city != profile.home_city.to_numpy())
    transactions = pd.DataFrame({
        "transaction_id": [f"TXN{i:06d}" for i in range(1, n+1)],
        "customer_id": profile.customer_id.to_numpy(),
        "timestamp": timestamp,
        "amount": amount.round(2),
        "category": np.array(["Shopping", "Food", "Electronics", "Travel"])[category],
        "merchant": np.array(["NovaMart", "MintCafe", "PixelHub", "HillTransit"])[category],
        "payment_method": rng.choice(["UPI", "Card", "Cash"], n, p=[.55, .35, .1]),
        "city": city,
        "status": rng.choice(["Success", "Failed"], n, p=[.95, .05]),
        "new_device": new_device,
        "is_fraud": (rng.random(n) < risk).astype(int),
    })
    # Separate groups make validation counts predictable.
    rows = rng.choice(n, 1000, replace=False)
    transactions.loc[rows[:300], "amount"] = np.nan
    transactions.loc[rows[300:500], "amount"] *= -1
    raw = pd.concat([transactions, transactions.iloc[rows[500:]]], ignore_index=True)
    return customers, raw.sort_values("timestamp", ignore_index=True)


def main():
    out = Path("data/raw/finora_demo")
    if not Path("Pipfile").is_file():
        raise SystemExit("Run this command from the finora-ai folder containing Pipfile.")
    if out.exists():
        raise SystemExit(f"{out} already exists. Keeping your files unchanged.")
    customers, raw = generate()
    counts = (len(raw), raw.transaction_id.nunique(), raw.duplicated().sum(),
              raw.amount.isna().sum(), raw.amount.lt(0).sum())
    if counts != (100000, 99500, 500, 300, 200):
        raise ValueError(f"Unexpected dataset counts: {counts}")
    out.mkdir(parents=True)
    customers.to_csv(out / "customers.csv", index=False)
    raw.to_csv(out / "transactions.csv", index=False, float_format="%.2f")
    print(f"Saved to {out.resolve()}")
    for name, value in zip(["Rows", "Unique IDs", "Duplicates", "Missing amounts",
                            "Negative amounts"], counts):
        print(f"{name}: {value:,}")


if __name__ == "__main__":
    main()
