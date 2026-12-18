"""Minimal FastAPI layer. A thin adapter: all orchestration lives in forgeai.pipeline / forgeai.runtime.

  POST /runs                    multipart: brief (text) + files (documents) -> starts a factory run
  GET  /runs                    list runs
  GET  /runs/{run_id}           manifest, stage events, per-iteration scorecards, remaining failures
  GET  /runs/{run_id}/report    final_report.md (text/markdown)
  GET  /runs/{run_id}/artifacts/{path}   any JSON/MD artifact of the run
  POST /agents/{run_id}/chat    {"question": "..."} -> answer from the run's final agent (same runtime as evals)

Run: uvicorn forgeai.api:app --reload --port 8000
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel

from .llm import make_llm
from .pipeline import run_factory
from .runtime import AgentRuntime
from .settings import PROJECT_ROOT, get_settings

app = FastAPI(title="ForgeAI", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

RUNS = PROJECT_ROOT / get_settings().runs_dir
UPLOADS = PROJECT_ROOT / ".uploads"
_runtimes: dict[str, AgentRuntime] = {}
_lock = threading.Lock()


def _run_dir(run_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9_.\-]+", run_id):
        raise HTTPException(400, "invalid run id")
    d = RUNS / run_id
    if not d.is_dir():
        raise HTTPException(404, "run not found")
    return d


def _load(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


@app.get("/health")
def health():
    return {"ok": True}


@app.post("/runs")
async def create_run(brief: str = Form(...), files: list[UploadFile] = File(...), name: Optional[str] = Form(None)):
    if not brief.strip():
        raise HTTPException(400, "brief is empty")
    if not files:
        raise HTTPException(400, "at least one document is required")
    slug = re.sub(r"[^a-z0-9]+", "-", (name or brief).lower())[:30].strip("-") or "run"
    run_id = f"{time.strftime('%Y%m%d-%H%M%S')}_{slug}"
    up = UPLOADS / run_id
    (up / "docs").mkdir(parents=True)
    (up / "brief.md").write_text(brief)
    for f in files:
        fname = Path(f.filename or "file").name  # no path traversal
        (up / "docs" / fname).write_bytes(await f.read())

    def work():
        try:
            run_factory(up / "brief.md", up / "docs", mode="unattended", run_id=run_id)
        except Exception:
            pass  # failure is recorded in the run manifest

    threading.Thread(target=work, daemon=True).start()
    return {"run_id": run_id, "status": "started"}


@app.get("/runs")
def list_runs():
    out = []
    for d in sorted(RUNS.glob("*"), reverse=True):
        m = _load(d / "manifest.json")
        if m:
            out.append({"run_id": d.name, "status": m.get("status"), "final_pass_rate": m.get("final_pass_rate"),
                        "baseline_pass_rate": m.get("baseline_pass_rate"), "started": m.get("started")})
    return out


@app.get("/runs/{run_id}")
def get_run(run_id: str):
    d = _run_dir(run_id)
    man = _load(d / "manifest.json") or {}
    iters = sorted((d / "iterations").glob("iter_*"), key=lambda p: int(p.name.split("_")[1])) if (d / "iterations").exists() else []
    cards = [_load(i / "scorecard.json") for i in iters]
    actions = [_load(i / "action.json") for i in iters]
    final = _load(d / "final_agent.json")
    failures = []
    if final and iters:
        fin = next((i for i, c in zip(iters, cards) if c and c["agent_version"] == final["version"]), iters[-1])
        failures = _load(fin / "diagnoses.json") or []
    tools = _load(d / "tool_selection.json")
    ground = _load(d / "groundability.json")
    return {
        "run_id": run_id, "manifest": {k: v for k, v in man.items() if k != "settings"}, "scorecards": cards,
        "actions": [a for a in actions if a], "remaining_failures": failures,
        "tool_decisions": tools["decisions"] if tools else None,
        "groundability": ground, "requirements": _load(d / "requirements.json"),
        "has_agent": final is not None,
    }


@app.get("/runs/{run_id}/report", response_class=PlainTextResponse)
def get_report(run_id: str):
    p = _run_dir(run_id) / "final_report.md"
    if not p.exists():
        raise HTTPException(404, "report not ready")
    return p.read_text()


@app.get("/runs/{run_id}/artifacts/{path:path}")
def get_artifact(run_id: str, path: str):
    d = _run_dir(run_id).resolve()
    p = (d / path).resolve()
    if not str(p).startswith(str(d)) or not p.is_file() or p.suffix not in (".json", ".md", ".jsonl"):
        raise HTTPException(404, "artifact not found")
    return FileResponse(p)


class ChatRequest(BaseModel):
    question: str
    history: list[tuple[str, str]] = []


@app.post("/agents/{run_id}/chat")
def chat(run_id: str, req: ChatRequest):
    d = _run_dir(run_id)
    agent_path = d / "final_agent.json"
    if not agent_path.exists():
        raise HTTPException(409, "this run has no final agent (halted, failed or still running)")
    with _lock:
        rt = _runtimes.get(run_id)
        if rt is None:
            rt = _runtimes[run_id] = AgentRuntime.from_file(agent_path, make_llm(get_settings()))
    r = rt.ask(req.question, req.history)
    return {"answer": r.answer, "refused": r.refused, "refusal_reason": r.refusal_reason, "citations": r.citations,
            "tool_calls": r.tool_calls, "error": r.error,
            "sources": [{"chunk_id": e.chunk_id, "doc_id": e.doc_id, "score": e.score} for e in r.retrieved]}
