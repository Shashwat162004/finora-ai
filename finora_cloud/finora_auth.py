import hashlib,hmac,secrets,time
from collections import deque
from threading import Lock,BoundedSemaphore
from fastapi import APIRouter,HTTPException,Header,Depends
from pydantic import BaseModel,Field
from db import connect

router=APIRouter(prefix='/auth')
class Credentials(BaseModel):
    username:str=Field(pattern=r'^[a-z0-9_]{3,32}$')
    password:str=Field(min_length=15,max_length=128)

attempts=deque()
guard=Lock()
slots=BoundedSemaphore(2)
def limit():
    with guard:
        now=time.monotonic()
        while attempts and attempts[0]<now-60:
            attempts.popleft()
        if len(attempts)>=30 or not slots.acquire(blocking=False):
            raise HTTPException(429,'Busy. Retry in a minute.')
        attempts.append(now)
    try:
        yield
    finally:
        slots.release()

def derive(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000)

@router.post('/register',dependencies=[Depends(limit)])
def register(c:Credentials):
    salt=secrets.token_bytes(16)
    digest=derive(c.password,salt)
    with connect() as db:
        db.lock()
        if db.execute('SELECT count(*) FROM studio_users').fetchone()[0]>=40:
            raise HTTPException(409,'Pilot account limit reached.')
        if not db.execute('INSERT INTO studio_users VALUES (?,?,?) ON CONFLICT DO NOTHING',(c.username,salt,digest)).rowcount:
            raise HTTPException(409,'Username unavailable.')
    return {'created':True}

def sid(t):
    return hashlib.sha256(t.encode()).hexdigest()

@router.post('/login',dependencies=[Depends(limit)])
def login(c:Credentials):
    with connect() as db:
        row=db.execute('SELECT salt,digest FROM studio_users WHERE username=?',(c.username,)).fetchone()
    hashed=derive(c.password,row[0] if row else bytes(16))
    if not row or not hmac.compare_digest(hashed,row[1]):
        raise HTTPException(401,'Invalid credentials.')
    t=secrets.token_urlsafe(32)
    now=int(time.time())
    with connect() as db:
        db.execute('DELETE FROM studio_sessions WHERE expires<=? OR owner=?',(now,c.username))
        db.execute('INSERT INTO studio_sessions VALUES(?,?,?)',(sid(t),c.username,now+3600))
    return {'access_token':t}

def current(authorization:str=Header(default='')):
    if authorization.startswith('Bearer ') and len(authorization)==50:
        with connect() as db:
            row=db.execute('SELECT owner FROM studio_sessions WHERE id=? AND expires>?',(sid(authorization[7:]),int(time.time()))).fetchone()
        if row:
            return dict(username=row[0],role='Member')
    raise HTTPException(401,'Please sign in.')

@router.get('/me')
def me(user=Depends(current)):
    return user

@router.post('/logout')
def logout(authorization:str=Header(default='')):
    with connect() as db:
        db.execute('DELETE FROM studio_sessions WHERE id=?',(sid(authorization[7:]),))
    return {'signed_out':True}
