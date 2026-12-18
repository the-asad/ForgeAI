import json
from pathlib import Path

import pytest

from forgeai.llm import FakeLLM
from forgeai.pipeline import run_factory
from forgeai.runtime import AgentRuntime, load_agent
from forgeai.settings import load_settings
from tests.fakes import responder

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    s = load_settings(env_path=None)
    out = tmp_path_factory.mktemp("runs")
    return run_factory(FIX / "tiny_brief.md", FIX / "tiny_docs", mode="unattended", llm=FakeLLM(s, responder),
                       settings=s, runs_dir=out, run_name="tiny")


def test_artifacts_exist(run_dir):
    for f in ["manifest.json", "document_inventory.json", "requirements.json", "groundability.json", "agent_v0.json",
              "tool_selection.json", "eval_suite.json", "final_agent.json", "final_report.md", "iterations/iter_0/results.json",
              "iterations/iter_0/scorecard.json", "iterations/iter_0/diagnoses.json"]:
        assert (run_dir / f).exists(), f
    man = json.loads((run_dir / "manifest.json").read_text())
    assert man["status"] == "completed", man


def test_clarifications_capped_at_5(run_dir):
    req = json.loads((run_dir / "requirements.json").read_text())
    assert len(req["clarifications"]) == 5  # fake proposes 7
    assert all(c["answered_by"] == "assumption" for c in req["clarifications"])


def test_unsupported_topic_flagged_and_moved_to_refuse(run_dir):
    g = json.loads((run_dir / "groundability.json").read_text())
    st = {t["topic"]: t["status"] for t in g["topics"]}
    assert st["parking at the branch"] == "unsupported"
    assert g["verdict"] == "proceed_narrowed"
    final = json.loads((run_dir / "requirements_final.json").read_text())
    assert "parking at the branch" in [t["topic"] for t in final["must_refuse"]]
    assert "parking at the branch" not in [t["topic"] for t in final["must_answer"]]


def test_tool_selection_rejects_unjustified(run_dir):
    sel = json.loads((run_dir / "tool_selection.json").read_text())
    chosen = {t["name"] for t in sel["selected"]}
    assert chosen == {"calculator"}  # weather requested without a topic -> rejected; no CSV -> no csv_lookup
    dec = {d["tool"]: d for d in sel["decisions"]}
    assert not dec["weather"]["selected"] and not dec["csv_lookup"]["selected"] and not dec["current_date"]["selected"]


def test_eval_suite_min_20_and_validated(run_dir):
    suite = json.loads((run_dir / "eval_suite.json").read_text())
    assert len(suite["cases"]) >= 20
    cats = {c["category"] for c in suite["cases"]}
    assert {"answerable", "out_of_scope", "ambiguous", "multi_doc"} <= cats
    for c in suite["cases"]:
        assert "NOT IN SOURCE xyzzy" not in c["key_facts"]  # unverifiable facts dropped
        if c["expected_behavior"] == "answer" and c["category"] != "tool_required":
            assert c["key_facts"] and c["expected_docs"]


def test_iterations_bounded_and_suite_frozen(run_dir):
    iters = list((run_dir / "iterations").glob("iter_*"))
    assert 1 <= len(iters) <= 4  # baseline + at most 3
    man = json.loads((run_dir / "manifest.json").read_text())
    import hashlib
    assert hashlib.sha256((run_dir / "eval_suite.json").read_bytes()).hexdigest() == man["eval_suite_sha256"]
    for i in iters:
        if (i / "action.json").exists():
            a = json.loads((i / "action.json").read_text())
            assert a["score_before"] is not None and a["score_after"] is not None and a["decision"] in ("kept", "reverted")


def test_final_agent_reloads_in_generic_runtime(run_dir):
    s = load_settings(env_path=None)
    agent, base = load_agent(run_dir / "final_agent.json")
    rt = AgentRuntime(agent, base, FakeLLM(s, responder))
    r = rt.ask("How long is the loan period for books?")
    assert r.contract_valid and r.retrieved


def test_stored_artifacts_pass_validator(run_dir):
    from scripts.validate_runs import validate
    failed = [m for ok, m in validate(run_dir) if not ok]
    assert not failed, failed
