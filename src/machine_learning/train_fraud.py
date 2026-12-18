"""FINORA 08. Rank synthetic payment attempts for review, never auto-decline.
Train on earlier months, select by validation average precision, test once on
the newest two months. The top 1% queue is a retrospective review budget.
"""
import json
import math
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "data/processed/clean_transactions.csv"
OUT = ROOT / "reports/fraud"
BUDGET = 0.01


def features(df):
    # Customer typical spend and home city are fixed synthetic profile attributes.
    typical = pd.to_numeric(df.typical_spend_inr)
    amount = pd.to_numeric(df.amount_paise) / 100
    if (typical <= 0).any() or (amount <= 0).any():
        raise ValueError("Expected positive spend and payment amounts.")
    x = pd.DataFrame(index=df.index)
    x["new_device"] = df.new_device.astype("string").str.lower().map({"true": 1, "false": 0})
    x["outside_home_city"] = df.city.ne(df.home_city).astype(int)
    x["early_hours"] = df.local_time.dt.hour.lt(6).astype(int)
    x["log_relative_spend"] = np.log(amount / typical)
    x["log_amount"] = np.log1p(amount)
    for cat in ("Electronics", "Shopping", "Travel", "Food"):
        x["category_" + cat] = df.category.eq(cat).astype(int)
    if not np.isfinite(x.to_numpy(dtype=float)).all():
        raise ValueError("Missing or invalid feature values.")
    return x


def main():
    df = pd.read_csv(SOURCE)
    if df.transaction_id.duplicated().any() or df.isna().any().any():
        raise ValueError("Run validation and transformation first.")
    df["local_time"] = pd.to_datetime(df.timestamp, utc=True).dt.tz_convert("Asia/Kolkata")
    month = df.local_time.dt.strftime("%Y-%m")
    months = sorted(month.unique())
    if len(months) < 6:
        raise ValueError("At least six months are required.")
    train, valid, test = month < months[-4], month.isin(months[-4:-2]), month >= months[-2]
    x, y = features(df), df.is_fraud
    splits = {}
    for name, mask in zip(["train", "validation", "test"], [train, valid, test]):
        if set(y[mask]) != {0, 1}:
            raise ValueError(f"{name} needs both binary classes.")
        splits[name] = dict(rows=int(mask.sum()), positives=int(y[mask].sum()),
                            start=month[mask].min(), end=month[mask].max())
    candidates = {
        "logistic_regression": LogisticRegression(max_iter=1000),
        "gradient_boosting": HistGradientBoostingClassifier(
            max_iter=80, max_leaf_nodes=8, min_samples_leaf=150,
            learning_rate=0.06, l2_regularization=3, early_stopping=False, random_state=42),
    }
    validation_ap = {}
    for name, model in candidates.items():
        model.fit(x[train], y[train])
        validation_ap[name] = float(average_precision_score(y[valid], model.predict_proba(x[valid])[:, 1]))
        print(f"{name} validation AP: {validation_ap[name]:.4f}")
    winner = max(validation_ap, key=validation_ap.get)
    model = candidates[winner].fit(x[~test], y[~test])
    scores = model.predict_proba(x[test])[:, 1]
    labels = y[test]
    ranked = df.loc[test, ["transaction_id", "timestamp", "amount_paise", "category"]].copy()
    ranked["risk_score"] = scores
    ranked["simulated_label"] = labels
    ranked = ranked.sort_values(["risk_score", "transaction_id"], ascending=[False, True])
    k = math.ceil(len(ranked) * BUDGET)
    ranked["review"] = np.arange(len(ranked)) < k
    hits = int(ranked.head(k).simulated_label.sum())
    base = float(labels.mean())
    report = dict(synthetic=True, sklearn_version=sklearn.__version__, splits=splits,
                  validation_ap=validation_ap, selected_model=winner, features=list(x),
                  test_prevalence=base, average_precision=float(average_precision_score(labels, scores)),
                  roc_auc=float(roc_auc_score(labels, scores)), review_budget=BUDGET,
                  reviewed=k, true_positives=hits, false_positives=k-hits,
                  missed=int(labels.sum())-hits, precision=hits/k,
                  recall=hits/int(labels.sum()), lift=(hits/k)/base)
    OUT.mkdir(parents=True, exist_ok=True)
    ranked.to_csv(OUT / "test_scores.csv", index=False)
    ranked.head(k).to_csv(OUT / "review_queue.csv", index=False)
    (OUT / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    joblib.dump({"model": model, "features": list(x), "trained_through": months[-3],
                 "sklearn_version": sklearn.__version__}, OUT / "fraud_model.joblib")
    print(f"Selected: {winner} | Test: {months[-2]} through {months[-1]}")
    print(f"Test rows: {len(labels):,} | Simulated positives: {int(labels.sum())} ({base:.2%})")
    print(f"Average precision: {report['average_precision']:.4f} | ROC AUC: {report['roc_auc']:.4f}")
    print(f"Reviewed: {k} | Hits: {hits} | False positives: {k-hits}")
    print(f"Precision: {hits/k:.2%} | Recall: {report['recall']:.2%} | Lift: {report['lift']:.2f}x")
    print("Synthetic evaluation only. Saved to", OUT)


if __name__ == "__main__":
    with threadpool_limits(limits=2):
        main()
