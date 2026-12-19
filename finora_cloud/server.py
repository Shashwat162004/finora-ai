from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI,Request
from fastapi.responses import FileResponse,JSONResponse
from fastapi.exceptions import RequestValidationError
from db import initialize
import finora_auth,finora_studio

@asynccontextmanager
async def lifespan(app):
    initialize()
    yield
app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.include_router(finora_auth.router)
app.include_router(finora_studio.router)

@app.exception_handler(RequestValidationError)
async def invalid(request,exc):
    return JSONResponse({'detail':'Check the input format and length.'},422)

@app.middleware('http')
async def policy(request:Request,call_next):
    if request.method == 'POST':
        length=request.headers.get('content-length','')
        maximum=2097152 if request.url.path=='/studio/upload' else 32768
        if not length.isdigit() or len(length)>9 or int(length)>maximum:
            return JSONResponse({'detail':'Missing size or request too large.'},413)
    res=await call_next(request)
    res.headers.update({'Cache-Control':'no-store','X-Content-Type-Options':'nosniff',
        'Referrer-Policy':'no-referrer','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"})
    return res

@app.get('/health')
def health():
    return {'status':'ok'}

@app.get('/')
@app.get('/app')
def home():
    return FileResponse(Path(__file__).with_name('studio.html'))
