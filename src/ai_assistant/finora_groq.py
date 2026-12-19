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
from urllib.error import HTTPError, URLError
from urllib.request import Request, HTTPRedirectHandler, build_opener
import socket
import ssl
from http.client import HTTPException


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def diagnostic(err):
    # Never echo request headers, URLs, raw exceptions or response bodies.
    if isinstance(err, HTTPError):
        code = err.code
        hint = {400: "Request rejected. Check the configured model.",
                401: "Authentication failed. Check GROQ_API_KEY in the project .env.",
                403: "Access denied. Check project permissions and network restrictions.",
                404: "Endpoint or model unavailable. Check FINORA_GROQ_MODEL.",
                407: "Proxy authentication required.",
                413: "Request too large. Shorten the question.",
                422: "Request rejected. Check model settings.",
                429: "Rate or usage limit reached. Check usage before retrying."}.get(
                    code, "Server error. Retry later." if code >= 500 else "Request failed.")
        try:
            raw = err.read(8192)
            if code == 403 and (b"cloudflare" in raw.lower() or b"error code: 1010" in raw.lower()):
                hint = "Possible gateway block. Check your network or proxy policy."
            elif code == 403 and raw.lstrip().startswith(b"<"):
                hint = "HTML denial page. Check the network or gateway. Model access is unconfirmed."
            reason = json.loads(raw).get("error", {}).get("code")
            hint = {"model_permission_blocked_org": "Organization model block. Check https://console.groq.com/settings/limits",
                    "model_permission_blocked_project": "Project model block. Check https://console.groq.com/settings/project/limits",
                    "model_decommissioned": "Model retired. Choose an active model in .env.",
                    "model_not_found": "Model unavailable to this account. Check FINORA_GROQ_MODEL.",
                    "invalid_api_key": "Invalid key. Update GROQ_API_KEY in .env.",
                    "rate_limit_exceeded": "Rate limit reached. Wait before retrying."}.get(reason, hint)
        except Exception:
            pass
        return f"HTTP {code} - {hint}"
    cause = err.reason if isinstance(err, URLError) else err
    if isinstance(cause, ssl.SSLError):
        return "TLS error. Check system time and network certificates."
    if isinstance(cause, socket.gaierror):
        return "DNS lookup failed for the API or proxy."
    if isinstance(cause, TimeoutError):
        return "Connection timed out. Try again later."
    if isinstance(cause, (OSError, HTTPException)):
        return "Network connection failed. Check connectivity and proxy settings."
    return "Unexpected or empty response. Check model settings."


from dotenv import dotenv_values
import os
DESKTOP = os.environ.get('FINORA_NATIVE') == '1'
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
    if DESKTOP:
        from finora_local import select
        rows = select(sql, params)
    else:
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
    return "\n".join(lines + ["Source: Local synthetic CSV" if DESKTOP else "Source: PostgreSQL finora.transactions"])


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
    key = (cfg.get("GROQ_API_KEY") or "").strip()
    model = (cfg.get("FINORA_GROQ_MODEL") or "").strip() or "openai/gpt-oss-20b"
    if not key or not key.isascii() or not key.isprintable() or " " in key or key == "your_new_api_key":
        return "Groq configuration error. Check GROQ_API_KEY in .env. Showing local evidence."
    payload = {"model": model,
               "messages": [{"role":"system","content":
                "Explain synthetic FINORA metrics in at most three sentences using only the supplied evidence. "
                "Cite [1] or [2] as provided. If insufficient, say so. Do not invent figures."},
                {"role":"user","content":json.dumps({"question":q, "evidence":evidence})}]}
    request = Request("https://api.groq.com/openai/v1/chat/completions",
                      data=json.dumps(payload).encode(), headers={"Content-Type":"application/json",
                      "User-Agent":"FinoraAI/1.1", "Authorization":"Bearer " + key})
    with build_opener(NoRedirect()).open(request, timeout=35) as response:
        summary = json.load(response)["choices"][0]["message"]["content"].strip()
        if not summary:
            raise ValueError("Empty response")
        return "Groq summary: " + summary.replace(key, "[redacted]")


def compare_segments():
    path = "segmentation/segment_summary.csv"
    with (core.REPORTS / path).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    if len(rows) < 2:
        return "At least two segments are required. Regenerate the segmentation report."
    rows.sort(key=lambda row: int(row["volume_paise"]), reverse=True)
    lines = ["Local comparison by successful payment volume (highest first)"]
    for row in rows:
        lines.append(
            f"{row['segment']} accounts for {row['volume_share_pct']}% of volume "
            f"with {int(row['customers']):,} customers and a median of "
            f"{float(row['median_payments']):g} payments per customer."
        )
    return "\n".join(lines + [f"Source: reports/{path}"])


def answer(q, cfg, remote=False):
    q = q.strip()
    if q.lower().startswith("report:"):
        question = q.split(":", 1)[1].strip()
        # The comparison has a fixed answer in the CSV. Avoid generation errors.
        if re.fullmatch(r"compare\s+(?:the\s+)?(?:customer\s+)?segments[.?!]?", question, re.I):
            return compare_segments()
        docs = retrieve(question)
        if not docs:
            return "No matching report evidence. Type help for available topics."
        evidence = "\n".join(f"[{i}] reports/{path}\n{body}" for i,(path,_,body) in enumerate(docs, 1))
        if remote:
            try:
                summary = generate(question, evidence, cfg)
            except (HTTPException, OSError, ValueError, KeyError, AttributeError, IndexError, TypeError) as exc:
                summary = "Groq unavailable: " + diagnostic(exc) + " Showing local evidence."
            return summary + "\n\n" + evidence
        return evidence
    if re.fullmatch(r"(?:why was )?(TXN\d+)(?: flagged)?[?]?", q, re.I):
        return core.explain(re.search(r"TXN\d+", q.upper())[0])
    return query(q, cfg)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--groq", action="store_true", help="Share Report questions and matching evidence with Groq")
    parser.add_argument("--check", action="store_true", help="Test Groq using a synthetic one-line prompt")
    args = parser.parse_args()
    remote = args.groq or args.check
    cfg = dotenv_values(core.ROOT / ".env", interpolate=False)
    if remote and not cfg.get("GROQ_API_KEY"):
        raise SystemExit("Add GROQ_API_KEY to .env or omit --groq.")
    if args.check:
        try:
            print(generate("Reply with the word OK.", "[1] Connection test: OK", cfg))
        except (HTTPException, OSError, ValueError, KeyError, AttributeError, IndexError, TypeError) as exc:
            raise SystemExit(diagnostic(exc)) from None
        return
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
