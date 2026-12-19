"""FINORA 15. From the project root run
pipenv run python -m uvicorn finora_api:app --host 127.0.0.1 --port 8000
Local synthetic demo only. Local accounts and bearer tokens.
"""
from fastapi import Depends, APIRouter
from fastapi.exceptions import RequestValidationError
import finora_auth as auth
from functools import lru_cache
import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal

import os
DESKTOP = os.environ.get('FINORA_NATIVE') == '1'
import psycopg
from dotenv import dotenv_values
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from src.ai_assistant import finora_groq as bot

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
app = FastAPI(title="FINORA AI", version="0.15.0", description=(
    "Local synthetic demo. Payments use the configured local data source. ML reports are saved snapshots. "
    "All date filters are inclusive, in IST. Register and log in. Paste access_token into Authorize."))
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"])


app.include_router(auth.router)
app.add_exception_handler(RequestValidationError, auth.validation_error)
api = APIRouter(dependencies=[Depends(auth.current)])


def config():
    return dotenv_values(ROOT / ".env", interpolate=False)


def database():
    cfg = config()
    if not cfg.get("FINORA_DB_PASSWORD"):
        raise HTTPException(503, "Missing FINORA_DB_PASSWORD in the project .env file.")
    try:
        port = int(cfg.get("FINORA_DB_PORT", "5432"))
    except (ValueError, TypeError):
        raise HTTPException(503, "Invalid database port.") from None
    return psycopg.connect(dbname="finora_ai", host="127.0.0.1", port=port,
                           user="finora_loader", password=cfg["FINORA_DB_PASSWORD"],
                           connect_timeout=5, options="-c default_transaction_read_only=on -c statement_timeout=8000")


@app.exception_handler(psycopg.Error)
async def database_error(request: Request, exc: Exception):
    return JSONResponse(status_code=503, content={"detail": "Check PostgreSQL, .env and finora_loader access."})


@lru_cache(maxsize=1)
def _dashboard(path, identity):
    # Treat the parsed snapshot as read-only. Only the requested slice leaves analytics().
    with path.open(encoding="utf-8-sig") as stream:
        return json.load(stream)


def report(name):
    try:
        if name == "analytics/dashboard.json":
            path = REPORTS / name
            stat = path.stat()
            return _dashboard(path, (stat.st_ino, stat.st_mtime_ns, stat.st_size))
        with (REPORTS/name).open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f)) if name.endswith(".csv") else json.load(f)
    except (OSError, csv.Error, ValueError):
        raise HTTPException(503, f"Regenerate reports/{name} before using this endpoint.") from None


@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")


@app.get("/health", tags=["System"])
def health():
    if DESKTOP:
        from finora_local import initialize
        initialize()
        return {"status":"ok","database":"sqlite","synthetic":True,"desktop":True}
    with database() as db:
        db.execute("SELECT 1 FROM finora.transactions LIMIT 1")
    return {"status":"ok", "database":"connected", "synthetic":True}


@api.get("/api/overview", tags=["Payments"])
def overview(start: date | None = None, end: date | None = None,
             category: Literal["Food","Shopping","Travel","Electronics"] | None = None):
    if start and end and start > end:
        raise HTTPException(422, "Start date must be on or before end date.")
    where, params = [], []
    if start:
        where.append("transaction_timestamp >= (%s::date::timestamp AT TIME ZONE 'Asia/Kolkata')")
        params.append(start)
    if end:
        where.append("transaction_timestamp < ((%s::date + 1)::timestamp AT TIME ZONE 'Asia/Kolkata')")
        params.append(end)
    if category:
        where.append("category = %s")
        params.append(category)
    sql = """SELECT count(*), count(*) FILTER (WHERE status='Success'),
        coalesce(sum(amount_paise) FILTER (WHERE status='Success'),0),
        count(DISTINCT customer_id) FILTER (WHERE status='Success')
        FROM finora.transactions"""
    if where:
        sql += " WHERE " + " AND ".join(where)
    if DESKTOP:
        from finora_local import select
        sql = sql.replace("(%s::date::timestamp AT TIME ZONE 'Asia/Kolkata')", "?")
        sql = sql.replace("((%s::date + 1)::timestamp AT TIME ZONE 'Asia/Kolkata')", "date(?, '+1 day')")
        n, paid, total, customers = select(sql, [v.isoformat() if isinstance(v,date) else v for v in params])[0]
    else:
        with database() as db:
            n, paid, total, customers = db.execute(sql, params).fetchone()
    return {"attempts":n, "successful":paid, "failed":n-paid, "paying_customers":customers,
            "success_pct":round(100*paid/n, 2) if n else None,
            "successful_volume_inr":format(Decimal(total)/100, ".2f"),
            "average_payment_inr":format(Decimal(total)/100/paid, ".2f") if paid else None,
            "source":"Local synthetic CSV" if DESKTOP else "finora.transactions", "synthetic":True}


@api.get("/api/analytics/{group}", dependencies=[Depends(auth.analyst)], tags=["Reports"])
def analytics(group: Literal["monthly","daily","hourly","category","city","merchant","customer","payment_method","device"],
              limit: int = Query(12, ge=1, le=366), offset: int = Query(0, ge=0)):
    snapshot = report("analytics/dashboard.json")
    rows = snapshot["tables"][group]
    return {"generated_utc":snapshot["generated_utc"], "total":len(rows), "rows":rows[offset:offset+limit]}


@api.get("/api/fraud/metrics", tags=["Reports"])
def fraud_metrics():
    return report("fraud/metrics.json")


@api.get("/api/fraud/review/{transaction_id}", dependencies=[Depends(auth.analyst)], tags=["Reports"])
def review(transaction_id: str):
    """Only payments selected for review have saved case explanations."""
    data = report("explanations/review.json")
    for case in data["cases"]:
        if case["id"] == transaction_id.upper():
            return {"case":case, "scale":data["scale"], "base":data["base"], "synthetic":True}
    raise HTTPException(404, "No saved review for this ID. This does not establish fraud status.")


@api.get("/api/segments", tags=["Reports"])
def segments():
    return {"metrics":report("segmentation/metrics.json"), "segments":report("segmentation/segment_summary.csv")}


@api.get("/api/forecast", tags=["Reports"])
def forecast():
    return {"metrics":report("forecast/metrics.json"), "daily":report("forecast/forecast.csv")}


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    question: str = Field(min_length=1, max_length=400, examples=["Report: How many fraud cases did the model miss?"])
    use_groq: bool = Field(False, description="Send the Report question and retrieved evidence to Groq.")


@api.post("/api/copilot", dependencies=[Depends(auth.analyst)], tags=["Copilot"])
def ask(body: Question):
    """Examples: Payments in January 2026 | Why was TXN089954 flagged? | Report: Compare customer segments"""
    q = body.question
    is_report = q.lower().startswith("report:")
    if body.use_groq and not is_report:
        raise HTTPException(422, "Groq is available only for questions starting with Report:")
    cfg = config()
    if body.use_groq and not cfg.get("GROQ_API_KEY"):
        raise HTTPException(503, "Groq key missing. Use local mode or set GROQ_API_KEY.")
    if not DESKTOP and not is_report and "txn" not in q.lower() and not cfg.get("FINORA_DB_PASSWORD"):
        raise HTTPException(503, "Missing database configuration.")
    try:
        text = bot.answer(q, cfg, remote=body.use_groq)
    except (OSError, KeyError, json.JSONDecodeError):
        raise HTTPException(503, "Report unavailable. Regenerate the relevant module.") from None
    except ValueError:
        raise HTTPException(422, "Unsupported wording or date. Try Payments in January 2026.") from None
    mode = "local"
    if body.use_groq:
        mode = "groq" if text.startswith("Groq summary:") else "local_fallback"
    return {"mode":mode, "synthetic":True, "answer":text}


app.include_router(api)
