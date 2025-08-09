
import os
import time
from typing import List, Optional
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
import jwt
from loguru import logger

from models import db, Service, User, ServiceEndpoint, SessionLocal, init_db

JWT_SECRET = os.getenv("JWT_SECRET", "dev_jwt_secret_change_me")

auth = HTTPBearer()
app = FastAPI(title="Control Plane", version="1.0")

class LoginBody(BaseModel):
    email: str
    password: str

class NewService(BaseModel):
    name: str
    algo: str = "weighted_round_robin"

class NewEndpoint(BaseModel):
    url: str
    weight: int = 1

def require_admin(creds: HTTPAuthorizationCredentials = Depends(auth)):
    try:
        claims = jwt.decode(creds.credentials, JWT_SECRET, algorithms=["HS256"])
        if claims.get("role") != "admin":
            raise HTTPException(status_code=403, detail="forbidden")
        return claims
    except Exception:
        raise HTTPException(status_code=401, detail="invalid token")

@app.on_event("startup")
def startup():
    init_db()
    logger.info("Control plane started")

@app.post("/login")
def login(body: LoginBody):
    with SessionLocal() as s:
        user = s.query(User).filter_by(email=body.email).first()
        if not user or not user.verify(body.password):
            raise HTTPException(status_code=401, detail="invalid credentials")
        token = jwt.encode({"sub": user.email, "role": "admin", "iat": int(time.time())}, JWT_SECRET, algorithm="HS256")
        return {"token": token}

@app.post("/services", dependencies=[Depends(require_admin)])
def create_service(body: NewService):
    with SessionLocal() as s:
        if s.query(Service).filter_by(name=body.name).first():
            raise HTTPException(400, "service exists")
        svc = Service(name=body.name, algo=body.algo)
        s.add(svc); s.commit()
        return {"ok": True}

@app.post("/services/{name}/endpoints", dependencies=[Depends(require_admin)])
def add_endpoint(name: str, ep: NewEndpoint):
    with SessionLocal() as s:
        svc = s.query(Service).filter_by(name=name).first()
        if not svc:
            raise HTTPException(404, "service not found")
        s.add(ServiceEndpoint(service_id=svc.id, url=ep.url, weight=ep.weight))
        s.commit()
        return {"ok": True}

@app.get("/services")
def list_services(token=Depends(require_admin)):
    with SessionLocal() as s:
        out = []
        for svc in s.query(Service).all():
            eps = s.query(ServiceEndpoint).filter_by(service_id=svc.id).all()
            out.append({"name": svc.name, "algo": svc.algo,
                        "endpoints": [{"url": e.url, "weight": e.weight} for e in eps]})
        return out
