
import os
import time
import random
import asyncio
import json
from typing import Dict, List, Optional, Tuple
from fastapi import FastAPI, Request, Response, Depends, HTTPException, status, WebSocket
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.routing import APIRouter
from pydantic import BaseModel
import httpx
import jwt
import redis.asyncio as redis
from prometheus_client import Counter, Histogram, generate_latest, CONTENT_TYPE_LATEST
from loguru import logger

# --- Env
GATEWAY_PORT = int(os.getenv("GATEWAY_PORT", "8080"))
ALGO = os.getenv("GATEWAY_ALGO", "weighted_round_robin")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
JWT_SECRET = os.getenv("JWT_SECRET", "dev_jwt_secret_change_me")
DEFAULT_RETRIES = int(os.getenv("GATEWAY_DEFAULT_RETRIES", "2"))
RETRY_BASE_MS = int(os.getenv("GATEWAY_RETRY_BASE_MS", "100"))
RETRY_MAX_MS = int(os.getenv("GATEWAY_RETRY_MAX_MS", "800"))
RATE_PER_MIN = int(os.getenv("GATEWAY_RATE_PER_MIN", "120"))
BURST = int(os.getenv("GATEWAY_BURST", "40"))

app = FastAPI(title="Gateway", version="1.0")

# --- Metrics
REQS = Counter("gw_requests_total", "Total gateway requests", ["service","route","code"])
LAT = Histogram("gw_latency_seconds", "Gateway upstream latency", ["service","route"])

# --- Redis
redis_client: Optional[redis.Redis] = None

# --- In-memory config (persisted by control plane normally)
class ServiceDef(BaseModel):
    name: str
    version: str = "v1"
    endpoints: List[str]  # e.g. ["http://svc_py:7001", "http://svc_node:7002"]
    weights: List[int]    # same length as endpoints
    healthy: List[bool]   # managed by health checker
    algo: str = ALGO
    canary: Optional[Dict[str,int]] = None  # version->weight

# Seed two services
services: Dict[str, ServiceDef] = {
    "compute": ServiceDef(name="compute", endpoints=["http://svc_py:7001","http://svc_node:7002"],
                          weights=[3,1], healthy=[True,True]),
}

# Connection counts (for least-connections)
conn_counts: Dict[Tuple[str,int], int] = {}

# --- Utils
def _trace_id(req: Request) -> str:
    return req.headers.get("x-trace-id") or f"t{int(time.time()*1000)}{random.randint(1000,9999)}"

def pick_endpoint(svc: ServiceDef) -> Tuple[str,int]:
    if svc.algo == "least_connections":
        # Choose endpoint with min conn count among healthy
        indices = [i for i,h in enumerate(svc.healthy) if h]
        if not indices:
            raise RuntimeError("No healthy backends")
        mins = None
        pick = indices[0]
        for i in indices:
            key = (svc.name, i)
            c = conn_counts.get(key, 0)
            if mins is None or c < mins:
                mins = c; pick = i
        return svc.endpoints[pick], pick
    # default: weighted RR (simple random weight)
    bag = []
    for i, (ep, w) in enumerate(zip(svc.endpoints, svc.weights)):
        if svc.healthy[i] and w > 0:
            bag.extend([i]*w)
    if not bag:
        raise RuntimeError("No healthy backends")
    idx = random.choice(bag)
    return svc.endpoints[idx], idx

async def is_allowed(api_key: str) -> bool:
    # token bucket per minute using Redis
    if not api_key:
        return False
    key = f"rate:{api_key}:{int(time.time()//60)}"
    count = await redis_client.incr(key)
    if count == 1:
        await redis_client.expire(key, 70)
    if count > RATE_PER_MIN + BURST:
        return False
    return True

def backoff(attempt: int) -> float:
    ms = min(RETRY_MAX_MS, RETRY_BASE_MS * (2**attempt))
    return (ms/1000.0) * random.uniform(0.7, 1.3)

# --- Auth
def require_key(req: Request) -> str:
    api_key = req.headers.get("x-api-key", "")
    return api_key

# --- Routes
@app.on_event("startup")
async def startup():
    global redis_client
    redis_client = redis.from_url(REDIS_URL, decode_responses=True)
    logger.info("Gateway started. Algo={}, rate/min={}, burst={}", ALGO, RATE_PER_MIN, BURST)

@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.get("/healthz")
async def healthz():
    return {"ok": True}

@app.api_route("/api/{service}/{path:path}", methods=["GET","POST","PUT","PATCH","DELETE"])
async def proxy(service: str, path: str, request: Request, api_key: str = Depends(require_key)):
    # rate limit
    if not await is_allowed(api_key):
        REQS.labels(service, f"/{path}", "429").inc()
        raise HTTPException(status_code=429, detail="rate limit exceeded")

    svc = services.get(service)
    if not svc:
        REQS.labels(service, f"/{path}", "404").inc()
        raise HTTPException(status_code=404, detail="service not found")

    body = await request.body()
    headers = dict(request.headers)
    headers["x-trace-id"] = _trace_id(request)

    # Try with retries & jitter
    last_exc = None
    for attempt in range(DEFAULT_RETRIES + 1):
        try:
            ep, idx = pick_endpoint(svc)
            conn_counts[(svc.name, idx)] = conn_counts.get((svc.name, idx), 0) + 1
            url = f"{ep}/{path}"
            timeout = httpx.Timeout(10.0, read=10.0)
            async with httpx.AsyncClient(timeout=timeout) as client:
                method = request.method.lower()
                resp = await client.request(method, url, headers=headers, content=body)
            REQS.labels(service, f"/{path}", str(resp.status_code)).inc()
            with LAT.labels(service, f"/{path}").time():
                pass
            # Passive health: mark unhealthy on 5xx spikes
            if resp.status_code >= 500:
                # small chance to trip as sample
                if random.random() < 0.1:
                    svc.healthy[idx] = False
            return Response(content=resp.content, status_code=resp.status_code, headers=dict(resp.headers))
        except Exception as e:
            last_exc = e
            # mark endpoint unhealthy and retry others
            if 'idx' in locals():
                svc.healthy[idx] = False
            if attempt < DEFAULT_RETRIES:
                await asyncio.sleep(backoff(attempt))
        finally:
            if 'idx' in locals():
                conn_counts[(svc.name, idx)] = max(0, conn_counts.get((svc.name, idx), 1) - 1)
    logger.exception("Upstream failure: {}", last_exc)
    REQS.labels(service, f"/{path}", "502").inc()
    raise HTTPException(status_code=502, detail="bad gateway")

# --- Admin (minimal here; full admin is in control/). Included for hot tweaks.
class AlgoBody(BaseModel):
    algo: str

@app.post("/admin/services/{name}/algo")
async def set_algo(name: str, body: AlgoBody):
    svc = services.get(name)
    if not svc:
        raise HTTPException(404, "service not found")
    if body.algo not in {"weighted_round_robin", "least_connections"}:
        raise HTTPException(400, "unsupported algo")
    svc.algo = body.algo
    return {"ok": True, "algo": svc.algo}
