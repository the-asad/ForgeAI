"""Judge-independence policy (requirement 5: defence against self-preference).

Provider HTTP calls are replaced by in-memory stubs: no network, no quota. The real RoutedLLM,
LLM.json, judge_suite and scorecard code paths run unchanged.

A. Gemini agent + available Groq judge        -> Groq judges.
B. Groq judge rate-limited/unavailable        -> Gemini is never asked to judge.
C. Independent judge unavailable              -> semantic check = independent_judge_unavailable, never a pass,
                                                 case stays in the denominator, surfaced in the scorecard.
D. Deterministic checks still run             -> and a deterministic failure still fails the case.
E. Ordinary (non-judge) calls                 -> normal Gemini -> Groq fallback still works.
F. Historical demo evidence                   -> byte-identical to what the runs produced.
"""
import hashlib
import json
from pathlib import Path

import pytest

from forgeai.judge import judge_suite, scorecard
from forgeai.llm import JudgeUnavailable, ProviderUnavailable, RoutedLLM
from forgeai.schemas import AgentResponse, EvalCase, EvalSuite, Evidence
from forgeai.settings import DEFAULT_SETTINGS_PATH, load_settings
from pydantic import BaseModel

FAKE = "fake-test-secret-value-123"
ROOT = Path(__file__).parent.parent


class Echo(BaseModel):
    ok: bool


def _llm(monkeypatch, groq="ok", gemini="ok", judge_provider="groq"):
    """RoutedLLM with stubbed provider transports. Each stub records the roles it was asked to serve."""
    monkeypatch.setenv("GEMINI_API_KEY", FAKE)
    monkeypatch.setenv("GROQ_API_KEY", FAKE)
    monkeypatch.setenv("FORGEAI_LLM_PROVIDER", "gemini")
    s = load_settings(DEFAULT_SETTINGS_PATH, env_path=None)
    s.llm.cache_dir = None
    s.llm.fallback = "groq"
    s.judge.provider = judge_provider
    llm = RoutedLLM(s)
    calls = {"gemini": [], "groq": []}

    def stub(name, mode):
        def chat(messages, temperature, max_tokens):
            calls[name].append(messages[1]["content"][:40])
            if mode == "rate_limit":
                raise ProviderUnavailable("rate_limit", "HTTP 429")
            if mode == "server_error":
                raise ProviderUnavailable("server_error", "HTTP 503")
            user = messages[1]["content"]
            if "### CASE" in user:  # judge batch: every fact supported, no unsupported claims
                ids = [ln.split("### CASE ")[1].strip() for ln in user.splitlines() if ln.startswith("### CASE ")]
                return json.dumps({"cases": [{"case_id": i, "facts": [{"fact": "five days", "supported_by_answer": True, "quote": "5 days"}],
                                              "unsupported_claims": []} for i in ids]}), {}
            return json.dumps({"ok": True}), {}
        return chat

    llm.clients["gemini"].chat = stub("gemini", gemini)
    llm.clients["groq"].chat = stub("groq", groq)
    return llm, calls


CASE = EvalCase(case_id="E1", category="answerable", question="How long is compassionate leave?", expected_behavior="answer",
                expected_docs=["policy_md"], expected_chunks=["policy_md#c1"], key_facts=["five days"])
SUITE = EvalSuite(suite_id="s", cases=[CASE])
EVID = [Evidence(chunk_id="policy_md#c1", doc_id="policy_md", score=1.0, snippet="Staff may take five days of compassionate leave.")]


def _resp(generated_by=("gemini",), citations=("policy_md#c1",)):
    # Paraphrased answer ("5 days"): the exact-fact check cannot resolve it, so the semantic judge is needed.
    return AgentResponse(answer="You can take 5 days.", citations=list(citations), refused=False,
                         retrieved=EVID, generated_by=list(generated_by))


# ----------------------------------------------------------------------------- A
def test_A_available_groq_judges_gemini_answers(monkeypatch):
    llm, calls = _llm(monkeypatch)
    [res] = judge_suite(llm, SUITE, {"E1": _resp()})
    assert calls["groq"] and not calls["gemini"]
    assert res.verdict == "pass"
    assert any(c.name == "facts_semantic" and c.passed for c in res.checks)


# ----------------------------------------------------------------------------- B
@pytest.mark.parametrize("failure", ["rate_limit", "server_error"])
def test_B_unavailable_groq_never_falls_back_to_gemini(monkeypatch, failure):
    llm, calls = _llm(monkeypatch, groq=failure)
    judge_suite(llm, SUITE, {"E1": _resp()})
    assert calls["groq"], "the independent judge must be tried"
    assert calls["gemini"] == [], "Gemini generated the answer and must never judge it"


def test_B_router_refuses_same_family_judge_directly(monkeypatch):
    llm, calls = _llm(monkeypatch, groq="rate_limit")
    assert llm.chain("judge", frozenset({"gemini"})) == ["groq"]
    with pytest.raises(JudgeUnavailable, match="independent_judge_unavailable"):
        llm.json(Echo, "s", "u", role="judge", route="judge", exclude=frozenset({"gemini"}))
    assert calls["gemini"] == []


def test_B_answer_written_by_groq_fallback_is_not_judged_by_groq(monkeypatch):
    llm, calls = _llm(monkeypatch)
    [res] = judge_suite(llm, SUITE, {"E1": _resp(generated_by=("groq",))})
    assert calls["groq"] == [] and calls["gemini"] == []
    assert res.verdict == "error"


def test_B_without_judge_provider_the_non_generator_is_used(monkeypatch):
    llm, calls = _llm(monkeypatch, judge_provider=None)
    [res] = judge_suite(llm, SUITE, {"E1": _resp(generated_by=("gemini",))})
    assert calls["groq"] and not calls["gemini"] and res.verdict == "pass"


# ----------------------------------------------------------------------------- C
def test_C_missing_semantic_judgment_is_never_a_pass(monkeypatch):
    llm, _ = _llm(monkeypatch, groq="rate_limit")
    results = judge_suite(llm, SUITE, {"E1": _resp()})
    [res] = results
    assert res.verdict == "error" and res.verdict != "pass"
    judge_check = next(c for c in res.checks if c.name == "llm_judge")
    assert not judge_check.passed and judge_check.detail.startswith("independent_judge_unavailable")
    assert res.diagnosis.startswith("independent_judge_unavailable")
    card = scorecard(results, 0, 0)
    assert card["total"] == 1 and card["passed"] == 0 and card["errors"] == 1 and card["pass_rate"] == 0.0
    assert card["independent_judge_unavailable"] == 1


# ----------------------------------------------------------------------------- D
def test_D_deterministic_checks_still_run_and_can_fail_the_case(monkeypatch):
    llm, _ = _llm(monkeypatch, groq="rate_limit")
    [ok_case] = judge_suite(llm, SUITE, {"E1": _resp()})
    det = {c.name: c.passed for c in ok_case.checks if c.method == "deterministic"}
    assert {"contract_valid", "refusal_behavior", "citations_valid", "source_retrieved", "facts_exact"} <= set(det)
    assert det["contract_valid"] and det["citations_valid"] and det["source_retrieved"]
    [bad] = judge_suite(llm, SUITE, {"E1": _resp(citations=("invented#c9",))})
    assert bad.verdict == "fail" and bad.failure_category == "prompt_defect"
    assert "citation" in bad.diagnosis and "semantic judgment unavailable" in bad.diagnosis


# ----------------------------------------------------------------------------- E
def test_E_ordinary_calls_keep_gemini_to_groq_fallback(monkeypatch):
    llm, calls = _llm(monkeypatch, gemini="server_error")
    assert llm.json(Echo, "s", "u", role="agent").ok
    assert calls["gemini"] and calls["groq"] and llm.last_provider() == "groq"
    assert llm.chain("default") == ["gemini", "groq"]
    assert llm.chain("verify") == ["groq", "gemini"]  # factory-side verification is not answer judging


# ----------------------------------------------------------------------------- F
HISTORICAL = {
    "20261218-164258_hr-policy/eval_suite.json": "19826d801656d80783a8f692aa550cf8ccadc63d5616e36f5c1f8f5156514f84",
    "20261218-164857_spares-procurement/eval_suite.json": "dc96d199eee402ad94153841866205fd6e9835ee15d28fbd9300b7e7c4066eb1",
    "20261218-164258_hr-policy/iterations/iter_0/results.json": "4520bd4a7a24b5aed593a6052da064684bcdb8455440326bbc818e637424d67c",
    "20261218-164258_hr-policy/iterations/iter_1/results.json": "cf4b0b4dc176ee2a96d945042e0eea9446538e2b297adb43632d8f5575d225ae",
    "20261218-164857_spares-procurement/iterations/iter_0/results.json": "4d0ab0aa5b054603efcc9f1b0f75fdfc01d83f5423eb16ed4c01a7ebc53eb31f",
    "20261218-164857_spares-procurement/iterations/iter_1/results.json": "9b82c905490fe2a8f39bde7b27c108c0f9de8966362c35888401a228379dca04",
    "20261218-164857_spares-procurement/iterations/iter_2/results.json": "b0d89447b9d0655f14042f57957c92721067bbbb4a979056729f2a9577d15805",
    "20261218-164258_hr-policy/iterations/iter_1/action.json": "568a1f1ace31aaea4c6585c6d2864028af67d467a225c5b8d7c45fdfe01585c2",
    "20261218-164857_spares-procurement/iterations/iter_1/action.json": "585e92322d34f53fed8d85928fb538c62af9b5b44a3369c9a4406ed8bd1e8f63",
    "20261218-164857_spares-procurement/iterations/iter_2/action.json": "646fe9b59a91aeb5ce16638431f435ab6088be3282b8bfb7ff595b04a9730388",
    "20261218-164258_hr-policy/logs/llm_calls.jsonl": "fbd69038cee4f50e9ca77ba491a73ef95c1216d8cb12a9d81d76190b6445da0d",
    "20261218-164857_spares-procurement/logs/llm_calls.jsonl": "abf1ea987c656d9da3d76122a40682cdbab952207539414e30d54c53a032b6df",
}
SCORES = {"20261218-164258_hr-policy": (0.9615, 0.9615, 26), "20261218-164857_spares-procurement": (0.9355, 0.9355, 31)}


@pytest.mark.parametrize("rel", sorted(HISTORICAL))
def test_F_historical_evidence_unchanged(rel):
    p = ROOT / "runs" / rel
    if not p.exists():
        pytest.skip("demo run not present")
    assert hashlib.sha256(p.read_bytes()).hexdigest() == HISTORICAL[rel]


@pytest.mark.parametrize("run", sorted(SCORES))
def test_F_historical_scores_unchanged_and_fallback_still_disclosed(run):
    d = ROOT / "runs" / run
    if not d.exists():
        pytest.skip("demo run not present")
    man = json.loads((d / "manifest.json").read_text())
    base, final, n = SCORES[run]
    assert (man["baseline_pass_rate"], man["final_pass_rate"], man["eval_cases"]) == (base, final, n)
    report = (d / "final_report.md").read_text()
    if "procurement" in run:
        assert "2 batch(es) fell back to the agent's own family" in report
        notes = json.loads((d / "review_notes.json").read_text())
        assert any("E13, E15-E19" in n["case_id"] for n in notes["notes"])
