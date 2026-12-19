"""FINORA 13. Scoped SQL and retrieval over generated synthetic reports.
Run with no flags for local evidence. --groq sends only report questions and
retrieved summaries to Groq. SQL results and TXN lookups remain local.
"""
import argparse
import csv
import json
import re
from datetime import date
from decimal import Decimal
from urllib.request import Request, urlopen

from dotenv import dotenv_values
import psycopg
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

if __package__:
    from . import copilot as core
else:
    import copilot as core

HELP = """FINORA | Synthetic data
  Payments in January 2026
  Top 3 cities for Electronics in January 2026
  Top 5 customers for Food
  Payments for Travel in 2026-05
  Report: How many records failed validation?
  Report: Did the forecast beat the historical mean?
  Report: How many fraud cases did the model miss?
  Report: Compare customer segments
  Why was TXN089954 flagged?
  help / exit
SQL supports one category and one month. Rankings use successful volume."""
MONTHS = "january february march april may june july august september october november december".split()
DIM = {"cities": "city", "customers": "customer_id", "categories": "category",
       "methods": "payment_method", "merchants": "merchant"}
PATTERN = re.compile(
    r"(?:payments|payment volume|top (\d{1,2}) (cities|customers|categories|methods|merchants))"
    r"(?: for (electronics|food|shopping|travel))?"
    r"(?: in ([a-z]+ \d{4}|\d{4}-\d{2}))?[?]?"
)


def plan(question):
    match = PATTERN.fullmatch(" ".join(question.lower().split()))
    if not match:
        raise ValueError("Unsupported filter or wording. Type help for examples.")
    limit, group, category, month = match.groups()
    if limit and not 1 <= int(limit) <= 20:
        raise ValueError("Choose 1 to 20 results.")
    conditions, params, scope = [], [], []
    if category:
        conditions.append("category = %s")
        params.append(category.title())
        scope.append(category.title())
    if month:
        try:
            if " " in month:
                word, year = month.split()
                number = MONTHS.index(word) + 1
            else:
                year, number = month.split("-")
                number = int(number)
            start = date(int(year), number, 1)
            stop = date(start.year + int(number == 12), number % 12 + 1, 1)
        except ValueError:
            raise ValueError("Use January 2026 or 2026-01.") from None
        conditions.extend(["transaction_timestamp >= %s", "transaction_timestamp < %s"])
        params.extend([f"{d.isoformat()}T00:00:00+05:30" for d in (start, stop)])
        scope.append(start.strftime("%Y-%m") + " IST")
    # Identifiers come from DIM. Only bound parameters contain user values.
    if group:
        select = DIM[group]
        conditions.append("status='Success'")
    else:
        select = "'All attempts'::text"
    sql = f"""SELECT {select}, count(*), count(*) FILTER (WHERE status='Success'),
              coalesce(sum(amount_paise) FILTER (WHERE status='Success'),0)
              FROM finora.transactions"""
    if conditions:
        sql += " WHERE " + " AND ".join(conditions)
    if group:
        sql += " GROUP BY 1 ORDER BY 4 DESC, 1 LIMIT %s"
        params.append(int(limit))
    return sql, params, group, " / ".join(scope) or "Full dataset"


def query(q, cfg):
    sql, params, group, scope = plan(q)
    if not cfg.get("FINORA_DB_PASSWORD"):
        raise ValueError("Configure FINORA_DB_PASSWORD in .env.")
    with psycopg.connect(host="127.0.0.1", user="finora_loader", dbname="finora_ai",
                         port=int(cfg.get("FINORA_DB_PORT", 5432)), password=cfg["FINORA_DB_PASSWORD"],
                         connect_timeout=6, options="-c default_transaction_read_only=on -c statement_timeout=8000") as db:
        rows = db.execute(sql, params).fetchall()
    lines = [scope + " | Successful payment volume"]
    for name, attempts, successes, paise in rows:
        if attempts:
            suffix = "" if group else f" / {attempts:,} attempts"
            lines.append(f"{name}: INR {Decimal(paise)/100:,.2f} | {successes:,} successes{suffix}")
    if len(lines) == 1:
        lines.append("No matching payments.")
    return "\n".join(lines + ["Source: PostgreSQL finora.transactions"])


def documents():
    docs = []
    for path, title, reader in [
        ("fraud/metrics.json", "fraud detection model performance missed miss cases precision recall", core.fraud),
        ("forecast/metrics.json", "forecast historical mean ridge prediction error baseline WAPE", core.forecast),
    ]:
        if (core.REPORTS/path).is_file():
            docs.append((path, title, reader().split("Source:")[0].strip()))
    path = "validation_summary.json"
    if (core.REPORTS/path).is_file():
        v = core.read_report(path)
        issues = ", ".join(f"{k.replace('_',' ')}={n}" for k,n in v["issue_counts"].items() if n)
        docs.append((path, "data quality validation failed records duplicates missing negative amounts",
                     f"Rows {v['rows']:,}, accepted {v['accepted']:,}, flagged {v['flagged']:,}. {issues}"))
    path = "segmentation/segment_summary.csv"
    if (core.REPORTS/path).is_file():
        with (core.REPORTS/path).open(encoding="utf-8-sig", newline="") as f:
            details = [f"{r['segment']}: {r['customers']} customers, {r['volume_share_pct']}% of volume, "
                       f"median {r['median_payments']} payments" for r in csv.DictReader(f)]
        docs.append((path, "customer segments clusters spending segmentation RFM", "\n".join(details)))
    return docs


def retrieve(q):
    docs = documents()
    if not docs:
        return []
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    matrix = vectorizer.fit_transform([title + " " + body for _,title,body in docs])
    scores = cosine_similarity(vectorizer.transform([q]), matrix)[0]
    return [docs[i] for i in scores.argsort()[::-1][:2] if scores[i] >= max(.05, .42*scores.max())]


def generate(q, evidence, cfg):
    payload = {"model": cfg.get("FINORA_GROQ_MODEL") or "openai/gpt-oss-20b",
               "messages": [{"role":"system","content":
                "Explain synthetic FINORA metrics in at most three sentences using only the supplied evidence. "
                "Cite [1] or [2] as provided. If insufficient, say so. Do not invent figures."},
                {"role":"user","content":json.dumps({"question":q, "evidence":evidence})}]}
    request = Request("https://api.groq.com/openai/v1/chat/completions",
                      data=json.dumps(payload).encode(), headers={"Content-Type":"application/json",
                      "Authorization":"Bearer " + cfg["GROQ_API_KEY"]})
    with urlopen(request, timeout=20) as response:
        return json.load(response)["choices"][0]["message"]["content"].strip()


def answer(q, cfg, remote=False):
    q = q.strip()
    if q.lower().startswith("report:"):
        question = q.split(":", 1)[1].strip()
        docs = retrieve(question)
        if not docs:
            return "No matching report evidence. Type help for available topics."
        evidence = "\n".join(f"[{i}] reports/{path}\n{body}" for i,(path,_,body) in enumerate(docs, 1))
        if remote:
            try:
                summary = generate(question, evidence, cfg)
            except (OSError, ValueError, KeyError, AttributeError, IndexError, TypeError) as e:
                print("Error type:", type(e).__name__)
                print("HTTP status:", getattr(e, "code", "N/A"))
                summary = "Groq unavailable. Showing local evidence."
            return summary + "\n\n" + evidence
        return evidence
    if re.fullmatch(r"(?:why was )?(TXN\d+)(?: flagged)?[?]?", q, re.I):
        return core.explain(re.search(r"TXN\d+", q.upper())[0])
    return query(q, cfg)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--groq", action="store_true", help="Share Report questions and matching evidence with Groq")
    remote = parser.parse_args().groq
    cfg = dotenv_values(core.ROOT / ".env", interpolate=False)
    if remote and not cfg.get("GROQ_API_KEY"):
        raise SystemExit("Add GROQ_API_KEY to .env or omit --groq.")
    print("Groq receives Report questions and retrieved summaries." if remote else "Local mode | SQL + report retrieval")
    print(HELP)
    while True:
        try:
            q = input("\nYou > ").strip()
            if q.lower() in ("quit", "exit"):
                break
            print(HELP if q.lower() in ("help", "") else answer(q, cfg, remote))
        except (EOFError, KeyboardInterrupt):
            break
        except psycopg.Error:
            print("PostgreSQL error. Check service, credentials, port and permissions.")
        except (OSError, KeyError, ValueError) as exc:
            print("Check the question or generated reports.", str(exc))


if __name__ == "__main__":
    main()
