"""FINORA 09 | Exploratory RFM clustering of paying customers in synthetic data."""
from pathlib import Path
import json

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/segmentation"
FEATURES = ["recency_days", "payments", "volume_inr"]


def profiles(tx):
    if tx.empty or tx.isna().any().any() or tx.transaction_id.duplicated().any():
        raise ValueError("Use the complete, deduplicated Module 03 CSV.")
    if not tx.status.isin(["Success", "Failed"]).all() or not tx.amount_paise.gt(0).all():
        raise ValueError("Invalid payment status or amount.")
    dates = pd.to_datetime(tx.local_date, format="%Y-%m-%d")
    cutoff = dates.max() + pd.Timedelta(days=1)
    paid = tx.assign(day=dates).loc[tx.status.eq("Success")]
    rfm = paid.groupby("customer_id").agg(
        last_payment=("day", "max"), payments=("transaction_id", "size"),
        volume_paise=("amount_paise", "sum"))
    rfm["recency_days"] = (cutoff - rfm.last_payment).dt.days
    rfm["volume_inr"] = rfm.volume_paise / 100
    return rfm, cutoff.date().isoformat()


def run():
    tx = pd.read_csv(ROOT / "data/processed/clean_transactions.csv",
                     usecols=["transaction_id", "customer_id", "local_date", "amount_paise", "status"])
    rfm, cutoff = profiles(tx)
    x = rfm[FEATURES]
    scale = make_pipeline(FunctionTransformer(np.log1p), StandardScaler())
    z = scale.fit_transform(x)
    if len(x.drop_duplicates()) < 7:
        raise ValueError("At least seven distinct paying customer profiles are required.")
    models, scores = {}, {}
    for k in range(2, 7):
        model = KMeans(n_clusters=k, random_state=42, n_init=20).fit(z)
        models[k] = model
        scores[k] = float(silhouette_score(z, model.labels_))
        print(f"k={k} | silhouette {scores[k]:.4f}")
    k = max(scores, key=scores.get)
    best = models[k]
    other = KMeans(n_clusters=k, random_state=91, n_init=20).fit_predict(z)
    stability = float(adjusted_rand_score(best.labels_, other))
    # Assign readable IDs in ascending order of median successful volume.
    medians = rfm.groupby(best.labels_).volume_paise.median().sort_values()
    names = {int(label): f"S{i}" for i, label in enumerate(medians.index, 1)}
    rfm["segment"] = [names[int(label)] for label in best.labels_]
    summary = rfm.groupby("segment").agg(
        customers=("payments", "size"), median_days_since_payment=("recency_days", "median"),
        median_payments=("payments", "median"), median_volume_inr=("volume_inr", "median"),
        volume_paise=("volume_paise", "sum"))
    summary["volume_share_pct"] = 100 * summary.volume_paise / summary.volume_paise.sum()
    paid = tx.loc[tx.status.eq("Success")]
    if (summary.customers.sum() != paid.customer_id.nunique()
            or rfm.payments.sum() != len(paid) or summary.volume_paise.sum() != paid.amount_paise.sum()):
        raise ValueError("Customer totals did not reconcile.")
    metrics = dict(synthetic=True, cutoff_exclusive_ist=cutoff, paying_customers=len(rfm),
                   excluded_nonpayers=int(tx.customer_id.nunique()-len(rfm)),
                   selected_k=k, silhouette_by_k=scores, second_seed_adjusted_rand=stability,
                   sklearn_version=sklearn.__version__, features=FEATURES)
    OUT.mkdir(parents=True, exist_ok=True)
    rfm.to_csv(OUT / "customer_segments.csv", float_format="%.2f")
    summary.to_csv(OUT / "segment_summary.csv", float_format="%.2f")
    (OUT / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    joblib.dump(dict(preprocessor=scale, model=best, segment_names=names, metadata=metrics),
                OUT / "segmentation.joblib")
    print(f"Selected k={k} | Paying customers: {len(rfm):,} | Second-seed ARI: {stability:.3f}")
    print(summary.drop(columns="volume_paise").round(2).to_string())
    print("Verified totals. Saved to", OUT)


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        run()
