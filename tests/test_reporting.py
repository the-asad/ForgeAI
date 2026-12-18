"""Report integrity: version relabelling never touches results, failure attribution, and the
artifact validator on the committed real demo runs (pure file checks, no LLM calls)."""
import hashlib
import json
import shutil
from pathlib import Path

import pytest

from forgeai.report import attribute
from scripts.relabel_versions import relabel
from scripts.validate_runs import validate

RUNS = sorted(p for p in (Path(__file__).parent.parent / "runs").glob("*") if (p / "manifest.json").exists())
PROC = next((p for p in RUNS if "procurement" in p.name), None)


@pytest.mark.parametrize("run", RUNS, ids=[p.name for p in RUNS])
def test_committed_demo_runs_pass_all_artifact_checks(run):
    failed = [m for ok, m in validate(run) if not ok]
    assert not failed, failed


@pytest.mark.skipif(PROC is None, reason="no committed procurement run")
def test_relabel_fixes_duplicate_versions_without_touching_results(tmp_path):
    run = tmp_path / PROC.name
    shutil.copytree(PROC, run)
    for f in ("agent.json", "scorecard.json"):  # recreate the stale label the old pipeline wrote
        p = run / "iterations/iter_2" / f
        d = json.loads(p.read_text())
        d["version" if f == "agent.json" else "agent_version"] = 1
        p.write_text(json.dumps(d, indent=2))
    guarded = ["eval_suite.json", "final_agent.json", "iterations/iter_2/results.json", "iterations/iter_2/action.json"]
    before = {f: hashlib.sha256((run / f).read_bytes()).hexdigest() for f in guarded}
    changes = relabel(run)
    assert changes and "v1 -> v2" in changes[0]
    assert json.loads((run / "iterations/iter_2/agent.json").read_text())["version"] == 2
    assert {f: hashlib.sha256((run / f).read_bytes()).hexdigest() for f in guarded} == before
    assert not [m for ok, m in validate(run) if not ok]
    assert relabel(run) == []  # idempotent


def _res(**kw):
    r = {"verdict": "fail", "expected_behavior": "answer", "failure_category": "prompt_defect", "unsupported_claims": [],
         "response": {"answer": "", "citations": [], "refused": False, "retrieved": []}}
    r.update(kw)
    return r


def test_attribution_classes():
    grounded = {"answer": "You get 5 days, or 2 days.", "citations": ["d#c1"], "refused": False,
                "retrieved": [{"chunk_id": "d#c1", "snippet": "up to 5 days ... 2 days for others"}]}
    assert attribute(_res(expected_behavior="refuse", failure_category="hallucination", response=grounded))[0].startswith("eval label")
    invented = dict(grounded, answer="You get 9 days.")
    assert attribute(_res(expected_behavior="refuse", failure_category="hallucination", response=invented))[0] == "agent"
    assert attribute(_res(failure_category="retrieval_miss"))[0] == "retrieval"
    assert attribute(_res(verdict="error", failure_category=None))[0] == "judge"
    assert attribute(_res(failure_category="wrong_refusal"))[0] == "agent"
