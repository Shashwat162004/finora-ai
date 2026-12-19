"""Single-process localhost demo. Accounts persist, tokens expire on restart."""
import argparse
import secrets
import sqlite3
import time
from collections import deque
from contextlib import closing
from pathlib import Path
from threading import Lock, Semaphore

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, ConfigDict, Field, SecretStr

import os
DESKTOP = os.environ.get('FINORA_NATIVE') == '1'
DB = Path.home() / ".finora" / "users.sqlite3"
if DESKTOP:
    DB = DB.parent / "desktop" / DB.name
KEY = secrets.token_bytes(32)
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe())
bearer = HTTPBearer(auto_error=False)
router = APIRouter(prefix="/auth", tags=["Accounts"])
attempts = deque()
lock = Lock()
workers = Semaphore(2)


def connect():
    DB.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    db.execute("""CREATE TABLE IF NOT EXISTS users(
        username TEXT PRIMARY KEY, digest TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'viewer' CHECK(role IN ('viewer','analyst')),
        revision INTEGER NOT NULL DEFAULT 0)""")
    return db


def limit():
    with lock:
        now = time.monotonic()
        while attempts and attempts[0] <= now - 60:
            attempts.popleft()
        if len(attempts) >= 12:
            raise HTTPException(429, "Local login and registration limit. Retry in one minute.")
        attempts.append(now)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-z0-9_]{3,32}$")
    password: SecretStr = Field(min_length=15, max_length=128)


async def validation_error(request: Request, exc: RequestValidationError):
    # Keep credentials out of error responses.
    if request.url.path.startswith("/auth/"):
        return JSONResponse({"detail": "Use only username (3-32 lowercase letters, digits or underscore) and password (15-128 characters)."}, 422)
    from fastapi.exception_handlers import request_validation_exception_handler
    return await request_validation_exception_handler(request, exc)


def unauthorized():
    return HTTPException(401, "Invalid credentials or expired session.", headers={"WWW-Authenticate":"Bearer"})


@router.post("/register", status_code=201, dependencies=[Depends(limit)])
def register(data: Credentials):
    with workers:
        digest = hasher.hash(data.password.get_secret_value())
    try:
        with closing(connect()) as db, db:
            db.execute("INSERT INTO users(username,digest) VALUES(?,?)", (data.username, digest))
    except sqlite3.IntegrityError:
        raise HTTPException(409, "Username unavailable.") from None
    return {"username": data.username, "role": "viewer"}


@router.post("/login", dependencies=[Depends(limit)])
def login(data: Credentials):
    with closing(connect()) as db:
        row = db.execute("SELECT digest, revision FROM users WHERE username=?", (data.username,)).fetchone()
    try:
        with workers:
            hasher.verify(row[0] if row else dummy, data.password.get_secret_value())
    except VerifyMismatchError:
        raise unauthorized() from None
    if not row:
        raise unauthorized()
    now = int(time.time())
    token = jwt.encode(dict(sub=data.username, rev=row[1], iat=now, exp=now+1800), KEY, algorithm="HS256")
    return {"access_token":token, "token_type":"bearer", "expires_in":1800}


def current(auth: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if not auth:
        raise unauthorized()
    try:
        claims = jwt.decode(auth.credentials, KEY, algorithms=["HS256"],
                            options={"require":["sub","exp","iat","rev"]})
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    with closing(connect()) as db:
        row = db.execute("SELECT role FROM users WHERE username=? AND revision=?",
                         (claims["sub"],claims["rev"])).fetchone()
    if not row:
        raise unauthorized()
    return {"username":claims["sub"], "role":row[0]}


@router.get("/me")
def me(user=Depends(current)):
    return user


def analyst(user=Depends(current)):
    if user["role"] != "analyst":
        raise HTTPException(403, "Analyst access required.")


def set_role(username, role):
    with closing(connect()) as db, db:
        result = db.execute("UPDATE users SET role=?, revision=revision+1 WHERE username=?", (role, username))
        if not result.rowcount:
            raise SystemExit("Register that username first.")
    print("Role updated. Sign in again.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Change an existing local account role.")
    parser.add_argument("username")
    parser.add_argument("role", choices=["viewer", "analyst"])
    args = parser.parse_args()
    set_role(args.username, args.role)
