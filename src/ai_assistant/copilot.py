"""FINORA 12. Local report assistant. Optional --groq routes questions only.
Run from the repository root. Only fixed read-only queries can reach PostgreSQL.
"""
import argparse
import json
import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

import psycopg
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / "reports"
HELP = """Ask about the full synthetic dataset:
  Summarize payments
  Which city has the highest payment volume?
  Top 5 customers | Top categories | Payment methods
  Monthly trend | Forecast next month
  Why was TXN089954 flagged? | Fraud model performance
  help | exit"""
GROUPS = {"city": "city", "customer": "customer_id", "category": "category",
          "method": "payment_method",
          "monthly": "to_char(transaction_timestamp AT TIME ZONE 'Asia/Kolkata','YYYY-MM')"}
TOOLS = [*GROUPS, "overview", "forecast", "risk", "fraud", "unsupported"]


def read_report(name):
    return json.loads((REPORTS / name).read_text(encoding="utf-8"))


def local(q):
    for pattern, tool in [
        (r"forecast|predict|next month", "forecast"),
        (r"flagged|explain payment|explain transaction", "risk"),
        (r"fraud|recall|precision|roc.auc", "fraud"),
        (r"city|cities", "city"), (r"categor", "category"),
        (r"method|payment mode|upi", "method"), (r"customer|spender", "customer"),
        (r"monthly|month by month|trend", "monthly"),
        (r"overview|summary|summari[sz]e|payment|transactions?|volume|success rate|failed", "overview"),
    ]:
        if re.search(pattern, q.lower()):
            return tool
    return "unsupported"


def route_remote(question, cfg):
    # Remote output is a single allowlisted intent. Never execute generated SQL.
    payload = {"model": cfg.get("FINORA_GROQ_MODEL") or "openai/gpt-oss-20b",
               "temperature": 0, "messages": [
        {"role": "system", "content": "Classify the user's question. Return exactly one word from "
         + ", ".join(TOOLS) + ". city, customer, category, method rank successful payment volume. "
         "monthly gives all months. forecast is next month only. fraud gives evaluation metrics. "
         "overview gives overall payment metrics. For filters or unsupported queries say unsupported."},
        {"role": "user", "content": question}]}
    req = Request("https://api.groq.com/openai/v1/chat/completions",
                  data=json.dumps(payload).encode(),
                  headers={"Content-Type": "application/json", "Authorization": "Bearer " + cfg["GROQ_API_KEY"]})
    with urlopen(req, timeout=15) as resp:
        name = json.load(resp)["choices"][0]["message"]["content"].strip().lower()
    return name if name in TOOLS else "unsupported"


def explain(tid):
    data = read_report("explanations/review.json")
    case = next((c for c in data["cases"] if c["id"] == tid), None)
    if case is None:
        return f"{tid} is absent from the review queue. Its fraud status cannot be inferred."
    factors = sorted(case["factors"].items(), key=lambda pair: -pair[1])
    reasons = ", ".join(f"{name} ({v:+.3f})" for name,v in factors if v > 0)
    label = "fraud" if case["label"] else "non-fraud"
    return (f"{tid} | INR {case['amount']:,.2f} | {case['category']} | {case['time']}\n"
            f"Model score {case['risk']:.2%}. Simulated label: {label}.\n"
            "Selected in the top 1% by score, rounded up.\n"
            f"Factors increasing model log-odds: {reasons or 'none'}.\n"
            "Source: reports/explanations/review.json")


def forecast():
    r = read_report("forecast/metrics.json")
    start = date.fromisoformat(r["last_observation"]) + timedelta(days=1)
    end = start + timedelta(days=r["horizon_days"]-1)
    return (f"Forecast {start} to {end}: INR {r['forecast_total_inr']:,.2f} in successful payments.\n"
            f"{r['selected']} test WAPE: {r['test']['wape_pct']}%. "
            f"Historical mean test WAPE: {r['historical_mean_test']['wape_pct']}%. Lower is better.\n"
            "Source: reports/forecast/metrics.json")


def fraud():
    r = read_report("fraud/metrics.json")
    return (f"{r['selected_model']} | {r['splits']['test']['rows']:,} test attempts. "
            f"{r['true_positives']} simulated positives among {r['reviewed']} reviewed. "
            f"Missed {r['missed']}. Precision {r['precision']:.2%}, recall {r['recall']:.2%}.\n"
            "Source: reports/fraud/metrics.json")


def payments(tool, limit, cfg):
    if not cfg.get("FINORA_DB_PASSWORD"):
        return "Set FINORA_DB_PASSWORD in the project .env file."
    with psycopg.connect(host="127.0.0.1", user="finora_loader", dbname="finora_ai",
                         password=cfg["FINORA_DB_PASSWORD"], port=int(cfg.get("FINORA_DB_PORT", 5432)),
                         connect_timeout=6, options="-c default_transaction_read_only=on -c statement_timeout=8000") as db:
        if tool == "overview":
            n, paid, total = db.execute("""SELECT count(*), count(*) FILTER (WHERE status='Success'),
                coalesce(sum(amount_paise) FILTER (WHERE status='Success'),0)
                FROM finora.transactions""").fetchone()
            if not paid:
                return f"{n:,} attempts and no successful payments."
            text = (f"{n:,} attempts | {paid:,} successful | {n-paid:,} failed | {paid/n:.2%} success\n"
                    f"Successful payment volume: INR {total/100:,.2f}. Average: INR {total/100/paid:,.2f}.")
        else:
            # SQL fragments are constants. User text never enters SQL.
            order = "1" if tool == "monthly" else "2 DESC, 1"
            rows = db.execute(f"""SELECT {GROUPS[tool]}, sum(amount_paise)
                FROM finora.transactions WHERE status='Success'
                GROUP BY 1 ORDER BY {order} LIMIT %s""", (None if tool == "monthly" else limit,)).fetchall()
            text = f"Successful payment volume by {tool} (INR)\n" + "\n".join(
                f"{key}  {Decimal(value)/100:,.2f}" for key, value in rows)
    return text + "\nSource: PostgreSQL finora.transactions | Full dataset, IST"


def answer(q, cfg, remote=False):
    ids = re.findall(r"\bTXN\d+\b", q.upper())
    if ids:
        return explain(ids[0]) if len(ids)==1 else "Ask about one transaction at a time."
    if re.search(r"\b(delete|drop|update|insert|alter|truncate|password|secret|revenue|profit)\b", q, re.I):
        return "I support read-only payment analytics. Type help for supported questions."
    tool = local(q)
    if remote:
        try:
            tool = route_remote(q, cfg)
        except (OSError, ValueError, IndexError, KeyError, TypeError, AttributeError):
            print("Groq unavailable. Using local routing.")
    if tool == "risk":
        return "Include a transaction ID, for example TXN089954."
    if tool == "forecast":
        return forecast()
    if tool == "fraud":
        return fraud()
    if tool in GROUPS or tool == "overview":
        match = re.search(r"\btop\s+(\d{1,3})\b", q, re.I)
        limit = max(1, min(20, int(match[1]))) if match else 5
        return payments(tool, limit, cfg)
    return HELP


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--groq", action="store_true", help="Send question text to Groq for routing")
    remote = parser.parse_args().groq
    cfg = dotenv_values(ROOT / ".env", interpolate=False)
    if remote and not cfg.get("GROQ_API_KEY"):
        raise SystemExit("Set GROQ_API_KEY in .env or omit --groq for local mode.")
    print("FINORA AI | Synthetic demo | " + ("Groq receives question text" if remote else "Local keyword routing"))
    print(HELP)
    while True:
        try:
            q = input("\nYou > ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"quit","exit"}:
            break
        if not q or q.lower() == "help":
            print(HELP)
            continue
        try:
            print(answer(q,cfg,remote))
        except psycopg.Error:
            print("Database query failed. Check PostgreSQL, the port and finora_loader access.")
        except FileNotFoundError as exc:
            print("Missing report:", Path(exc.filename).name, "Run the matching ML script first.")
        except (ValueError, KeyError, OSError):
            print("Check the project configuration and regenerate missing or invalid reports.")


if __name__ == "__main__":
    main()
