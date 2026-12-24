"""Minimal FastAPI serving layer (roadmap M4.2).

Splits serving from the Gradio UI so the service can scale, rate-limit, and add
security headers independently. Optional for the demo (Gradio can be deployed on its
own); this is the stateless backend the roadmap moves toward.

Run:  pip install fastapi uvicorn && uvicorn src.api:app --port 8000
Then: curl -s localhost:8000/health
      curl -s -X POST localhost:8000/ask -H 'content-type: application/json' \
           -d '{"query":"What does PSLF require?","config":"local-grounded"}'
"""
from __future__ import annotations

import time

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from src.agent import get_agent
from src.config import CONFIGS, DEFAULT_EVAL_CONFIGS
from src.infra import obs
from src.infra.ratelimit import RateLimiter

app = FastAPI(title="PayPath API", version="1.0")

# Per-client rate limiting (roadmap M4.3): a public demo must resist cost-abuse.
_RATE_LIMITER = RateLimiter(capacity=20, refill_per_sec=0.5)  # ~1 req / 2s sustained


class AskRequest(BaseModel):
    query: str
    config: str = DEFAULT_EVAL_CONFIGS[0]


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'none'"
    return response


@app.get("/health")
def health():
    return {"status": "ok", "configs": list(CONFIGS)}


@app.get("/metrics")
def metrics():
    """PII-safe in-process metrics (roadmap M5)."""
    return obs.METRICS.snapshot()


@app.post("/ask")
def ask(req: AskRequest, request: Request):
    client = request.client.host if request.client else "unknown"
    if not _RATE_LIMITER.allow(client):
        return JSONResponse(status_code=429, content={"error": "rate limit exceeded"})
    if req.config not in CONFIGS:
        return JSONResponse(status_code=400, content={"error": f"unknown config '{req.config}'"})
    if not req.query.strip():
        return JSONResponse(status_code=400, content={"error": "query is empty"})

    # The agent applies the PII guardrail and grounding enforcement internally.
    t0 = time.monotonic()
    result = get_agent(req.config).ask(req.query)
    obs.record_ask(req.config, req.query, result, (time.monotonic() - t0) * 1000)
    return {
        "answer": result.answer,
        "tools_called": result.tools_called,
        "config": req.config,
        "error": result.error,
    }
