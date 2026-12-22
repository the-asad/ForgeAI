"""Generic-architecture smoke test on an unseen, neutral domain (a university course).

This is NOT a third real demo: it uses the scripted FakeLLM (no API quota). It proves the full
pipeline runs on a corpus that is neither HR nor procurement, with no domain-specific branches:
intake topics come from the brief text, an absent topic is caught by the groundability guard,
tools are selected deny-by-default, >= 20 validated cases are generated, the suite stays frozen,
and every stored artifact passes the same validator used on the real demo runs.
"""
import re
from pathlib import Path

import pytest

from forgeai.llm import FakeLLM
from forgeai.pipeline import run_factory
from forgeai.runtime import AgentRuntime, load_agent
from forgeai.settings import load_settings
from scripts.validate_runs import validate
from tests.fakes import responder as base_responder

FIX = Path(__file__).parent / "fixtures" / "neutral_course"


def brief_driven_responder(role, system, user):
    """Like the base fake, but intake topics are parsed from the brief instead of being scripted."""
    if role == "intake_requirements":
        brief = re.search(r"about (.*?)(?: for the|\.)", user, re.S).group(1)
        topics = [t.strip() for t in re.split(r",| and ", brief) if t.strip()]
        return {"purpose": "Answer student questions", "scope": brief, "audience": "students", "tone": "neutral",
                "must_answer": [{"topic": t, "description": t} for t in topics],
                "must_refuse": [{"topic": "personal grade predictions", "description": "x"}],
                "capabilities": [{"capability": "arithmetic", "justification": "compute late penalties", "topic_ids": ["T2"]},
                                 {"capability": "live_weather", "justification": "nice to have", "topic_ids": []}],
                "unsupported_requests": []}
    if role == "groundability":
        out = []
        for tid, name in re.findall(r"TOPIC (T\d+): ([^\n]*)", user):
            seg = user.split(f"TOPIC {tid}:")[1].split("TOPIC ")[0]
            ids = re.findall(r"\[([a-z0-9_]+#c\d+)\]", seg)
            out.append({"topic_id": tid, "status": "supported" if ids else "unsupported", "evidence_chunk_ids": ids[:1], "rationale": "r"})
        return {"topics": out}
    return base_responder(role, system, user)


@pytest.fixture(scope="module")
def run_dir(tmp_path_factory):
    s = load_settings(env_path=None)
    return run_factory(FIX / "brief.md", FIX / "docs", mode="unattended", llm=FakeLLM(s, brief_driven_responder),
                       settings=s, runs_dir=tmp_path_factory.mktemp("runs"), run_name="neutral")


def test_all_artifact_checks_pass(run_dir):
    failed = [m for ok, m in validate(run_dir) if not ok]
    assert not failed, failed


def test_absent_topic_is_refused_and_tools_deny_by_default(run_dir):
    import json
    g = json.loads((run_dir / "groundability.json").read_text())
    status = {t["topic"]: t["status"] for t in g["topics"]}
    assert status["the campus shuttle timetable"] == "unsupported"
    assert status["grading weights"] in {"supported", "partial"}
    sel = json.loads((run_dir / "tool_selection.json").read_text())
    picked = {t["name"] for t in sel["selected"]}
    assert picked == {"calculator"}  # csv_lookup rejected although a CSV exists: no requirement needs it


def test_final_agent_reloads_from_disk(run_dir):
    s = load_settings(env_path=None)
    agent, base = load_agent(run_dir / "final_agent.json")
    resp = AgentRuntime(agent, base, FakeLLM(s, brief_driven_responder)).ask("What are the grading weights?")
    assert resp.contract_valid


def test_groundability_sees_whole_passages(tmp_path):
    """Regression: evidence was cut to 450 chars, hiding facts late in a passage (topic wrongly 'unsupported')."""
    prompts = []

    def spy(role, system, user):
        if role == "groundability":
            prompts.append(user)
        return brief_driven_responder(role, system, user)

    s = load_settings(env_path=None)
    run_factory(FIX / "brief.md", FIX / "docs", mode="unattended", llm=FakeLLM(s, spy), settings=s, runs_dir=tmp_path, run_name="n")
    late = prompts[0].split("TOPIC T2:")[1].split("TOPIC T3:")[0]
    assert "late submission penalties" in late
    assert "lose 10 percent of the available marks" in late
