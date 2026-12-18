"""ForgeAI orchestrator: one function runs the whole factory and writes every artifact.

No business logic lives in the CLI or API; both call `run_factory`.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import time
from pathlib import Path
from typing import Callable, Optional

from .documents import chunk_corpus, inspect_folder
from .evals import generate_eval_suite, suite_hash
from .factory import generate_agent, run_groundability, run_intake
from .judge import execute_suite, judge_suite, scorecard
from .llm import LLM, make_llm
from .optimizer import choose_category, propose_action
from .report import write_report
from .runtime import AgentRuntime
from .schemas import AgentDefinition, CaseResult, EvalSuite
from .settings import PROJECT_ROOT, Settings, get_settings
from .tools import select_tools

Progress = Callable[[str, str], None]


def _write(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(obj, "model_dump_json"):
        path.write_text(obj.model_dump_json(indent=2))
    else:
        path.write_text(json.dumps(obj, indent=2, default=lambda o: o.model_dump() if hasattr(o, "model_dump") else str(o)))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Run:
    def __init__(self, run_dir: Path, settings: Settings, progress: Optional[Progress]):
        self.dir = run_dir
        self.settings = settings
        self.progress = progress
        self.t0 = time.time()
        self.manifest: dict = {"run_id": run_dir.name, "status": "running", "stages": [], "started": time.strftime("%Y-%m-%dT%H:%M:%S")}

    def stage(self, name: str, detail: str = "") -> None:
        rec = {"stage": name, "t": round(time.time() - self.t0, 1), "detail": detail}
        self.manifest["stages"].append(rec)
        with (self.dir / "events.jsonl").open("a") as f:
            f.write(json.dumps(rec) + "\n")
        self.save_manifest()
        if self.progress:
            self.progress(name, detail)

    def save_manifest(self) -> None:
        _write(self.dir / "manifest.json", self.manifest)


def _evaluate(llm: LLM, agent: AgentDefinition, run_dir: Path, suite: EvalSuite, iteration: int) -> tuple[list[CaseResult], dict]:
    runtime = AgentRuntime(agent, run_dir, llm)
    responses = execute_suite(runtime, suite)
    results = judge_suite(llm, suite, responses)
    return results, scorecard(results, agent.version, iteration)


def _save_iteration(d: Path, agent: AgentDefinition, results: list[CaseResult], card: dict, action=None) -> None:
    _write(d / "agent.json", agent)
    _write(d / "results.json", [r.model_dump() for r in results])
    _write(d / "diagnoses.json", [
        {"case_id": r.case_id, "category": r.category, "verdict": r.verdict, "failure_category": r.failure_category, "diagnosis": r.diagnosis}
        for r in results if r.verdict != "pass"
    ])
    _write(d / "scorecard.json", card)
    if action is not None:
        _write(d / "action.json", action)


def _better(card: dict, best: dict) -> bool:
    if card["pass_rate"] != best["pass_rate"]:
        return card["pass_rate"] > best["pass_rate"]
    return card["hallucinations"] < best["hallucinations"]


def run_factory(
    brief_path: Path | str,
    docs_dir: Path | str,
    mode: str = "unattended",
    answers: Optional[dict] = None,
    llm: Optional[LLM] = None,
    settings: Optional[Settings] = None,
    runs_dir: Optional[Path] = None,
    run_name: Optional[str] = None,
    progress: Optional[Progress] = None,
    answer_fn=None,
    run_id: Optional[str] = None,
) -> Path:
    settings = settings or get_settings()
    brief_path, docs_dir = Path(brief_path), Path(docs_dir)
    brief = brief_path.read_text().strip()
    slug = run_name or re.sub(r"[^a-z0-9]+", "-", brief.lower())[:30].strip("-")
    run_id = run_id or f"{time.strftime('%Y%m%d-%H%M%S')}_{slug}"
    runs_root = Path(runs_dir) if runs_dir else PROJECT_ROOT / settings.runs_dir
    run_dir = runs_root / run_id
    (run_dir / "input").mkdir(parents=True)
    shutil.copy(brief_path, run_dir / "input" / "brief.md")
    shutil.copytree(docs_dir, run_dir / "knowledge", ignore=shutil.ignore_patterns(".*"))

    llm = llm or make_llm(settings)
    llm.set_call_log(run_dir / "logs" / "llm_calls.jsonl")
    run = Run(run_dir, settings, progress)
    run.manifest.update({
        "brief_sha256": _sha(brief_path), "source_docs": str(docs_dir), "intake_mode": mode,
        "settings": settings.public_dict(), "llm_backend": llm.describe(),
    })
    try:
        _factory(run, llm, settings, brief, mode, answers, answer_fn)
    except Exception as e:
        run.manifest["status"] = "failed"
        run.manifest["error"] = settings.redact(f"{type(e).__name__}: {e}")[:1000]
        run.stage("failed", run.manifest["error"])
        raise
    finally:
        run.manifest["llm_usage"] = {**llm.stats, "by_provider": llm.by_provider}
        run.manifest["elapsed_s"] = round(time.time() - run.t0, 1)
        run.save_manifest()
    return run_dir


def _factory(run: Run, llm: LLM, settings: Settings, brief: str, mode: str, answers, answer_fn) -> None:
    d = run.dir
    # ---------------------------------------------------------------- inspection
    run.stage("inspecting", "inventory + text extraction")
    inv, texts = inspect_folder(d / "knowledge")
    inv.root = "knowledge"  # stored relative to the run dir: no absolute local paths in committed artifacts
    _write(d / "document_inventory.json", inv)
    if not texts:
        run.manifest.update(status="halted", stop_reason="no usable documents in folder")
        run.stage("halted", run.manifest["stop_reason"])
        write_report(d)
        return

    # ---------------------------------------------------------------- intake
    run.stage("intake", f"mode={mode}")
    kw = {"answer_fn": answer_fn} if answer_fn else {}
    req = run_intake(llm, settings, brief, inv, mode=mode, answers=answers, **kw)
    _write(d / "requirements.json", req)

    # ---------------------------------------------------------------- groundability
    run.stage("groundability", f"{len(req.must_answer)} must-answer topics")
    pre_tools, _ = select_tools(req, inv)
    tool_caps = {tid: b.name for b in pre_tools for tid in b.topic_ids}
    r = settings.retrieval
    chunks = chunk_corpus(inv, texts, r.chunk_size, r.chunk_overlap)
    ground, req_final = run_groundability(llm, settings, req, chunks, tool_caps)
    _write(d / "groundability.json", ground)
    _write(d / "requirements_final.json", req_final)
    if ground.verdict == "halt":
        run.manifest.update(status="halted", stop_reason="groundability guard: documents do not support the brief's core topics")
        run.stage("halted", run.manifest["stop_reason"])
        write_report(d)
        return

    # ---------------------------------------------------------------- generation
    run.stage("generating", "tool selection + agent definition")
    tools, decisions = select_tools(req_final, inv)
    _write(d / "tool_selection.json", {"selected": tools, "decisions": decisions})
    agent = generate_agent(llm, settings, req_final, ground, tools, inv, agent_id=run.dir.name)
    _write(d / "agent_v0.json", agent)

    # ---------------------------------------------------------------- evals (frozen)
    run.stage("eval_generation", "")
    a_chunks = chunk_corpus(inv, texts, agent.retrieval.chunk_size, agent.retrieval.chunk_overlap)
    suite = generate_eval_suite(llm, settings, req_final, ground, inv, a_chunks, tools)
    _write(d / "eval_suite.json", suite)
    frozen = _sha(d / "eval_suite.json")
    run.manifest["eval_suite_sha256"] = frozen
    run.manifest["eval_cases"] = len(suite.cases)
    if len(suite.cases) < settings.evals.min_cases:
        run.manifest["eval_warning"] = f"only {len(suite.cases)} valid cases generated (< {settings.evals.min_cases})"

    # ---------------------------------------------------------------- iteration 0 (baseline)
    run.stage("evaluating", "iteration 0 (baseline)")
    results, card = _evaluate(llm, agent, d, suite, 0)
    _save_iteration(d / "iterations" / "iter_0", agent, results, card)
    best = (agent, results, card)
    history = [card]
    exhausted: set[str] = set()
    tried: set[str] = set()
    stop_reason = f"reached maximum of {settings.optimizer.max_iterations} optimization iterations"

    # ---------------------------------------------------------------- critic -> optimizer loop (max 3)
    for it in range(1, settings.optimizer.max_iterations + 1):
        cur_agent, cur_results, cur_card = best
        if not any(x.verdict == "fail" for x in cur_results):
            stop_reason = "no remaining classified failures"
            break
        proposal = None
        while proposal is None:
            cat = choose_category(cur_results, exhausted)
            if cat is None:
                break
            run.stage("optimizing", f"iteration {it}: targeting {cat}")
            proposal = propose_action(llm, cur_agent, cat, cur_results, suite, it, tried)
            if proposal is None:
                exhausted.add(cat)
        if proposal is None:
            stop_reason = "no applicable targeted action left for the remaining failure categories"
            break
        new_agent, action = proposal
        new_agent = new_agent.model_copy(update={"version": it})  # unique version per iteration (candidates branch from the best)
        run.stage("evaluating", f"iteration {it}: {action.target_field}")
        new_results, new_card = _evaluate(llm, new_agent, d, suite, it)
        if _sha(d / "eval_suite.json") != frozen:  # the optimizer must never touch the suite
            raise RuntimeError("eval suite changed during optimization")
        before = {x.case_id: x.verdict for x in cur_results}
        after = {x.case_id: x.verdict for x in new_results}
        action.score_before, action.score_after = cur_card["pass_rate"], new_card["pass_rate"]
        action.fixed = sorted(k for k in after if after[k] == "pass" and before.get(k) != "pass")
        action.regressed = sorted(k for k in after if after[k] != "pass" and before.get(k) == "pass")
        if _better(new_card, cur_card) or (new_card["pass_rate"] == cur_card["pass_rate"] and new_card["hallucinations"] <= cur_card["hallucinations"] and action.fixed):
            action.decision = "kept"
            best = (new_agent, new_results, new_card)
        else:
            action.decision = "reverted"
            tried.add(action.target_field)
        new_card["action"] = {"field": action.target_field, "category": action.category, "decision": action.decision}
        _save_iteration(d / "iterations" / f"iter_{it}", new_agent, new_results, new_card, action)
        history.append(new_card)
    run.manifest["stop_reason"] = stop_reason

    # ---------------------------------------------------------------- final
    final_agent, final_results, final_card = best
    _write(d / "final_agent.json", final_agent)
    run.manifest.update(status="completed", final_agent_version=final_agent.version,
                        baseline_pass_rate=history[0]["pass_rate"], final_pass_rate=final_card["pass_rate"])
    run.stage("reporting", "")
    run.save_manifest()
    write_report(d)
    run.stage("completed", f"final pass rate {final_card['pass_rate']:.0%}")
