"""FINORA 11. Exact linear interventional SHAP contributions on the log-odds scale.
Use only the trusted local joblib created by Module 08. The reference population
is the final fitting sample (training plus validation), excluding test payments.
"""
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from train_fraud import features

ROOT = Path(__file__).resolve().parents[2]
FRAUD = ROOT / "reports/fraud"
OUT = ROOT / "reports/explanations"
NAMES = {"new_device": "New device", "outside_home_city": "Outside home city",
         "early_hours": "Midnight to 6 am IST", "log_relative_spend": "Amount vs typical spend",
         "log_amount": "Payment amount", "category": "Payment category"}


def explain():
    bundle = joblib.load(FRAUD / "fraud_model.joblib")
    model = bundle["model"]
    if not isinstance(model, LogisticRegression) or list(model.classes_) != [0, 1]:
        raise ValueError("This explainer requires Module 08's binary logistic regression model.")
    df = pd.read_csv(ROOT / "data/processed/clean_transactions.csv").set_index("transaction_id", verify_integrity=True)
    df["local_time"] = pd.to_datetime(df.timestamp, utc=True).dt.tz_convert("Asia/Kolkata")
    fit = df.local_time.dt.strftime("%Y-%m") <= bundle["trained_through"]
    scores = pd.read_csv(FRAUD / "test_scores.csv").set_index("transaction_id", verify_integrity=True)
    if not fit.any() or scores.empty or set(scores.index) != set(df.index[~fit]):
        raise ValueError("Test IDs do not match the cleaned data. Rerun Module 08.")
    x = features(df)[bundle["features"]]
    if list(x.columns) != list(model.feature_names_in_):
        raise ValueError("Feature order differs from the model.")
    reference = x.loc[fit].mean()
    weights = model.coef_[0]
    base = float(model.intercept_[0] + reference.to_numpy() @ weights)
    # For a linear logit, phi_j = beta_j * (x_j - mean_j).
    parts = (x.loc[scores.index] - reference).mul(weights, axis=1)
    categories = [c for c in parts if c.startswith("category_")]
    parts["category"] = parts[categories].sum(axis=1)
    parts = parts.drop(columns=categories)
    reconstructed = 1 / (1 + np.exp(-(base + parts.sum(axis=1))))
    error = float((reconstructed - scores.risk_score).abs().max())
    if not np.allclose(reconstructed, scores.risk_score, atol=1e-9, rtol=0):
        raise ValueError("Scores do not match. Regenerate Module 08 outputs together.")
    queue = scores.index[scores.review.astype("string").str.lower().eq("true")]
    if queue.empty:
        raise ValueError("No payments selected for review.")
    OUT.mkdir(parents=True, exist_ok=True)
    export = scores[["risk_score", "review"]].copy()
    export["baseline_log_odds"] = base
    export.join(parts.add_prefix("phi_")).to_csv(OUT / "contributions.csv")
    importance = parts.abs().mean().sort_values(ascending=False)
    importance.rename("mean_absolute_log_odds").to_csv(OUT / "importance.csv", index_label="factor")
    cases = []
    for tid in queue:
        row = df.loc[tid]
        cases.append(dict(id=tid, risk=float(scores.at[tid, "risk_score"]),
                          amount=int(row.amount_paise)/100, category=str(row.category),
                          time=str(row.local_time), label=int(scores.at[tid, "simulated_label"]),
                          factors={NAMES[k]: float(v) for k,v in parts.loc[tid].items()}))
    result = dict(synthetic=True, scale="log odds", base=base, max_error=error,
                  test_rows=len(scores), reference_rows=int(fit.sum()), cases=cases)
    payload = json.dumps(result, allow_nan=False)
    (OUT / "review.json").write_text(payload, encoding="utf-8")
    (OUT / "review.html").write_text(PAGE.replace("__DATA__", payload.replace("<", r"\u003c")), encoding="utf-8")
    print(f"Verified {len(scores):,} scores | Review cases: {len(queue)} | Max error: {error:.2e}")
    print("Largest mean absolute contributions:", ", ".join(NAMES[k] for k in importance.head(3).index))
    print("Open", OUT / "review.html")


PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Finora AI | Risk review</title>
<style>
*{box-sizing:border-box}body{background:#0a101a;color:#eff5ff;font:15px/1.5 system-ui;margin:0}
main{max-width:860px;margin:auto;padding:4%}section{background:#121c2c;border:1px solid #27354b;border-radius:16px;padding:4%}
header,.row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
strong{color:#54e4b3}h1{letter-spacing:-1px;margin-bottom:8px}p,small{color:#a9bcd2}select{background:#192639;color:white;padding:10px;border:1px solid #415673;border-radius:8px}
b{font-size:30px;display:block}.factor{display:grid;grid-template-columns:33% 1fr 62px;gap:10px;align-items:center;margin:19px 0;font-size:14px}
.track{position:relative;background:#202e42;height:12px;border-radius:4px}.track:after{content:"";position:absolute;left:50%;height:20px;top:-4px;background:#adc0d5;width:1px}
i{position:absolute;height:100%;border-radius:3px}output{text-align:right;font-variant-numeric:tabular-nums}hr{border:0;border-top:1px solid #324056;margin:24px 0}
</style><main><header><strong>FINORA AI &nbsp; / &nbsp; RISK REVIEW</strong><small>Synthetic test data</small></header>
<h1>Why was this payment flagged?</h1><p>The review queue contains the highest-scoring 1% of test payments, rounded up.</p>
<section><div class="row"><label>Payment &nbsp;<select id="pick"></select></label><small id="time"></small></div>
<p id="info"></p><div class="row"><div>Model score<b id="risk"></b></div><div>Simulated label<b id="truth"></b></div></div><hr>
<h3>Contributions to log-odds</h3><div class="row"><strong>← Lower score</strong><span style="color:#ffb675">Higher score →</span></div>
<div id="bars"></div><p id="equation"></p></section>
<p>Each bar compares a feature with its average in the fitting data. Add all contributions to the baseline, then apply the logistic function. These values explain the model score, not the cause of fraud. Bar scales adjust per payment.</p></main>
<script>
const report=__DATA__,el=id=>document.getElementById(id);
report.cases.forEach((c,i)=>el('pick').add(new Option((i+1)+' · '+c.id,i)));
function render(){
const c=report.cases[Number(el('pick').value)],f=Object.entries(c.factors).sort((a,b)=>Math.abs(b[1])-Math.abs(a[1]));
el('time').textContent=c.time;el('info').textContent=c.category+' · '+c.amount.toLocaleString('en-IN',{style:'currency',currency:'INR'});
el('risk').textContent=(100*c.risk).toFixed(2)+'%';el('truth').textContent=c.label?'Fraud':'Non-fraud';
el('bars').replaceChildren();let total=report.base;
for(const [k,v] of f){total+=v;let w=49*Math.abs(v)/(Math.abs(f[0][1])||1),d=document.createElement('div');d.className='factor';
d.innerHTML='<span></span><div class="track"><i></i></div><output></output>';d.firstChild.textContent=k;
Object.assign(d.querySelector('i').style,{background:v>0?'#ffb675':'#54e4b3',width:w+'%',left:(v>0?50:50-w)+'%'});
d.lastChild.textContent=(v>0?'+':'')+v.toFixed(3);el('bars').append(d)}
el('equation').textContent='Baseline '+report.base.toFixed(3)+' → Final log-odds '+total.toFixed(3)}
el('pick').onchange=render;render();
</script></html>"""

if __name__ == "__main__":
    explain()
