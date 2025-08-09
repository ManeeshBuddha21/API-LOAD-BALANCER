
import os, random, asyncio
from fastapi import FastAPI, HTTPException

app = FastAPI(title="svc_py")

@app.get("/work")
async def work(delay: float = 0.05, fail_rate: float = 0.0):
    await asyncio.sleep(delay)
    if random.random() < fail_rate:
        raise HTTPException(status_code=500, detail="random failure")
    return {"service": "svc_py", "delay": delay, "ok": True}
