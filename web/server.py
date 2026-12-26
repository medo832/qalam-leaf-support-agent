"""Public demo API, deployed on Vercel.

POST /api/try runs the same decide() function that the production poller uses and that the
eval sets measured. Nothing is sent: the page shows what the agent would do.
The page itself is public/index.html, which Vercel serves from its CDN.
"""

import logging
import os

import psycopg
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from pydantic_ai.exceptions import ModelHTTPError

from app import db
from app.decide import decide

logger = logging.getLogger("demo")

# Protects the free Groq quota: the whole demo stops for the day after this many runs.
MAX_RUNS_PER_DAY = 120

app = FastAPI(title="Qalam & Leaf demo", docs_url=None, redoc_url=None, openapi_url=None)


class TryRequest(BaseModel):
    subject: str = Field(default="", max_length=150)
    message: str = Field(min_length=1, max_length=2000)


class TryResponse(BaseModel):
    action: str
    section: str
    reason: str
    reply: str
    proposed_action: str | None = None
    stage: str
    language: str | None = None
    issue_step: str | None = None


def build_thread(subject: str, message: str) -> str:
    """Format a typed email the way format_thread formats a Gmail thread. There is no sender name."""
    return f"Subject: {subject.strip() or 'Question'}\n\nCustomer (visitor@example.com):\n{message.strip()}"


@app.post("/api/try")
def try_agent(body: TryRequest) -> TryResponse:
    try:
        allowed = db.take_demo_slot(MAX_RUNS_PER_DAY)
    except psycopg.Error as error:
        # One short line in the logs; the message names the problem, not the credentials.
        logger.error("Database error: %s: %s", type(error).__name__, str(error).strip().splitlines()[-1])
        raise HTTPException(status_code=500, detail="database_error") from error
    if not allowed:
        raise HTTPException(status_code=429, detail="daily_limit")

    try:
        decision = decide(build_thread(body.subject, body.message))
    except ModelHTTPError as error:
        if error.status_code == 429:
            raise HTTPException(status_code=503, detail="model_busy") from error
        raise HTTPException(status_code=502, detail="model_error") from error
    return TryResponse(**decision.model_dump())


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# On Vercel the CDN serves public/. Locally, serve it from here so `uvicorn web.server:app` works.
if not os.getenv("VERCEL"):
    from fastapi.staticfiles import StaticFiles

    app.mount("/", StaticFiles(directory="public", html=True), name="public")
