"""Module 16. Run instead of the API-only server."""
from pathlib import Path
from fastapi.responses import FileResponse
from finora_api import app

app.version = "0.16.0"


@app.get("/app", include_in_schema=False)
def workspace():
    return FileResponse(Path(__file__).with_name("finora.html"), headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        "X-Content-Type-Options": "nosniff",
    })
