"""FINORA 10. Fixed-origin 31-day payment volume forecasts for synthetic data.
Four validation windows select a method. Two later windows evaluate it.
At each origin, only already observed days are available to the forecaster.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports/forecast"
H = 31


def daily_volume():
    df = pd.read_csv(ROOT / "data/processed/clean_transactions.csv",
                     usecols=["transaction_id", "local_date", "status", "amount_paise"])
    if df.isna().any().any() or df.transaction_id.duplicated().any():
        raise ValueError("Missing data or repeated transaction IDs. Rerun validation.")
    if not df.status.isin(["Success", "Failed"]).all() or df.amount_paise.le(0).any():
        raise ValueError("Unexpected status or purchase amount.")
    dates = pd.to_datetime(df.local_date, format="%Y-%m-%d")
    paid = df.amount_paise.where(df.status.eq("Success"), 0)
    daily = paid.groupby(dates).sum().sort_index().asfreq("D")
    if daily.isna().any() or len(daily) < 6*H + 90:
        raise ValueError("Need continuous daily records for at least 276 days.")
    return daily / 100


def candidates(history):
    y = history.to_numpy()
    future = pd.date_range(history.index[-1] + pd.Timedelta(days=1), periods=H)
    def calendar(index):
        return np.column_stack([np.eye(7)[index.dayofweek], index.day <= 5, index.is_month_end])
    model = Ridge(alpha=12).fit(calendar(history.index), y)
    return pd.DataFrame({
        "historical_mean": y.mean(),
        "recent_28_day_mean": y[-28:].mean(),
        "repeat_last_week": np.resize(y[-7:], H),
        "calendar_ridge": model.predict(calendar(future)).clip(min=0),
    }, index=future).round(2)


def metrics(actual, prediction):
    error = prediction - actual
    return {"daily_mae_inr": round(float(error.abs().mean()), 2),
            "daily_rmse_inr": round(float(np.sqrt((error**2).mean())), 2),
            "wape_pct": round(float(100*error.abs().sum()/actual.sum()), 2) if actual.sum() else None}


def backtest(series, offsets):
    blocks = []
    for offset in offsets:
        stop = len(series) - offset*H
        pred = candidates(series.iloc[:stop])
        pred["actual"] = series.iloc[stop:stop+H]
        pred["origin"] = series.index[stop-1].date().isoformat()
        if pred.isna().any().any():
            raise ValueError("Backtest date alignment failed.")
        blocks.append(pred)
    return pd.concat(blocks)


def plot(series, test, forecast, winner):
    fig, ax = plt.subplots(figsize=(12, 5), layout="constrained")
    fig.patch.set_facecolor("#0b1220")
    ax.set_facecolor("#0b1220")
    ax.plot(series.tail(100)/100000, color="#94aac8", lw=1.5, label="Observed")
    ax.plot(test.index, test[winner]/100000, color="#ffbd76", lw=2, label="Held-out forecast")
    ax.plot(forecast.index, forecast/100000, color="#54e4b3", lw=2.5, label="Next 31 days")
    ax.axvspan(forecast.index[0], forecast.index[-1], color="#54e4b3", alpha=.07)
    ax.set_title("FINORA AI    /    Daily successful payments", loc="left", color="white", pad=20, fontsize=17)
    ax.set_ylabel("INR lakh", color="#b5c6db")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.tick_params(colors="#b5c6db")
    ax.grid(axis="y", color="#25334a")
    ax.spines[:].set_visible(False)
    ax.legend(frameon=False, labelcolor="white", ncol=3, loc="upper left")
    ax.margins(y=.24)
    ax.set_xlabel("Synthetic data   /   IST   /   " + winner.replace("_", " "), color="#aabbcd")
    fig.savefig(OUT / "payment_forecast.png", dpi=150)
    plt.close(fig)


def main():
    series = daily_volume()
    validation = backtest(series, [6, 5, 4, 3])
    scores = {m: metrics(validation.actual, validation[m])
              for m in validation.columns if m not in ("actual", "origin")}
    winner = min(scores, key=lambda m: scores[m]["daily_mae_inr"])
    test = backtest(series, [2, 1])
    result = metrics(test.actual, test[winner])
    baseline = metrics(test.actual, test["historical_mean"])
    forecast = candidates(series)[winner].rename("forecast_inr")
    total = round(float(forecast.sum()), 2)
    report = dict(synthetic=True, target="successful payment volume in INR", horizon_days=H,
                  validation=scores, selection_metric="daily_mae_inr", selected=winner,
                  test_start=str(test.index[0].date()), test_end=str(test.index[-1].date()),
                  test=result, historical_mean_test=baseline, forecast_total_inr=total, last_observation=str(series.index[-1].date()))
    OUT.mkdir(parents=True, exist_ok=True)
    forecast.to_csv(OUT / "forecast.csv", index_label="date", float_format="%.2f")
    pd.concat([validation.assign(split="validation"),test.assign(split="test")]).to_csv(
        OUT / "backtest.csv", index_label="date", float_format="%.2f")
    (OUT / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    plot(series, test, forecast, winner)
    for name, score in scores.items():
        print(f"{name}: validation daily MAE INR {score['daily_mae_inr']:,.2f}")
    print(f"Selected: {winner} | Test daily MAE: INR {result['daily_mae_inr']:,.2f}")
    print("Historical mean test daily MAE: INR", baseline["daily_mae_inr"])
    print(f"Test WAPE: {result['wape_pct']}%")
    print(f"{forecast.index[0].date()} through {forecast.index[-1].date()}: INR {total:,.2f}")
    print("Synthetic exercise only. Reports saved to", OUT)


if __name__ == "__main__":
    main()
