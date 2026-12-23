"""HTTP API. Run with `uvicorn intellicredit.api:app` from the backend folder."""

from __future__ import annotations

import json
import os
from collections.abc import Iterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from . import samples
from .memo import build_memo
from .pipeline import counterfactuals, run, stream
from .schema import Application

app = FastAPI(title="IntelliCredit", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "http://localhost:8080").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/samples")
def list_samples() -> list[dict]:
    return [{"id": p.stem, "company": samples.load(p.stem).company} for p in sorted(samples.SAMPLES_DIR.glob("*.json"))]


@app.get("/samples/{name}")
def get_sample(name: str) -> Application:
    if name not in {p.stem for p in samples.SAMPLES_DIR.glob("*.json")}:
        raise HTTPException(404, f"unknown sample: {name}")
    return samples.load(name)


@app.post("/appraise")
def appraise(application: Application) -> dict:
    reports = run(application)
    return {"reports": reports, "counterfactuals": counterfactuals(application, reports)}


@app.post("/appraise/stream")
def appraise_stream(application: Application) -> StreamingResponse:
    """One JSON object per line: a report per agent as it finishes, then the counterfactuals."""
    def lines() -> Iterator[str]:
        reports = {}
        for report in stream(application):
            reports[report.agent] = report
            yield json.dumps({"type": "report", "report": report.model_dump(mode="json")}) + "\n"
        yield json.dumps({"type": "counterfactuals", "items": counterfactuals(application, reports)}) + "\n"
    return StreamingResponse(lines(), media_type="application/x-ndjson")


@app.post("/memo")
def memo(application: Application) -> Response:
    reports = run(application)
    return Response(build_memo(application, reports, counterfactuals(application, reports)),
                    media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    headers={"Content-Disposition": 'attachment; filename="credit-appraisal-memo.docx"'})
