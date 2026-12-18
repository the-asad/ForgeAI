"""Focused tests for the assignment's dangerous requirements (no network)."""
import pytest

from forgeai.optimizer import ALLOWED_FIELDS, ForbiddenChange, apply_change, changed_paths, leakage_check
from forgeai.runtime import OUTPUT_CONTRACT
from forgeai.schemas import (AgentDefinition, CapabilityNeed, DocInfo, DocumentInventory, EvalCase, EvalSuite,
                             PromptSpec, Requirements, RetrievalConfig, Topic)
from forgeai.settings import ConfigError, load_settings
from forgeai.tools import calculator, select_tools


def agent():
    return AgentDefinition(agent_id="a", name="n", description="d",
                           prompt=PromptSpec(role="r", scope="s", grounding_rules="g", refusal_policy="p", answer_rules="a"),
                           retrieval=RetrievalConfig(chunk_size=800, chunk_overlap=100, top_k=4),
                           output_contract=OUTPUT_CONTRACT, knowledge={"path": "knowledge", "doc_ids": []})


def test_each_category_changes_only_its_fields():
    a = agent()
    new = apply_change(a, "wrong_refusal", "prompt.refusal_policy", "new policy", "t")
    assert changed_paths(a, new) - {"version", "parent_version", "created_by"} == {"prompt.refusal_policy"}
    assert new.version == 1 and new.parent_version == 0
    new = apply_change(a, "retrieval_miss", "retrieval.top_k", 7, "t")
    assert new.retrieval.top_k == 7 and new.prompt == a.prompt


@pytest.mark.parametrize("cat,field", [
    ("retrieval_miss", "prompt.grounding_rules"),   # retrieval fix may not touch prompt
    ("hallucination", "retrieval.top_k"),
    ("wrong_refusal", "prompt.grounding_rules"),
    ("prompt_defect", "tools"),                      # tool set never modifiable
    ("prompt_defect", "output_contract.type"),
])
def test_forbidden_changes_rejected(cat, field):
    with pytest.raises(ForbiddenChange):
        apply_change(agent(), cat, field, "x", "t")


def test_no_category_may_touch_tools_or_contract():
    for fields in ALLOWED_FIELDS.values():
        assert all(f.startswith(("prompt.", "retrieval.")) for f in fields)


def test_leakage_guard_blocks_pasted_eval_content():
    suite = EvalSuite(suite_id="s", cases=[EvalCase(case_id="E01", category="answerable", question="How many days of annual leave do part time staff get?",
                                                    expected_behavior="answer", key_facts=["25 working days of paid annual leave"])])
    assert leakage_check("Example: how many days of annual leave do part time staff get? Answer 25.", suite)
    assert leakage_check("Remember staff get 25 working days of paid annual leave.", suite)
    assert leakage_check("Answer only from the context and cite the passage ids you used.", suite) is None


def test_max_iterations_and_question_limit_cannot_be_configured_higher(tmp_path):
    p = tmp_path / "s.yaml"
    for body in ["optimizer:\n  max_iterations: 5\n", "intake:\n  max_clarifying_questions: 9\n", "evals:\n  min_cases: 5\n"]:
        p.write_text(body)
        with pytest.raises(ConfigError):
            load_settings(p, env_path=None)


def _req(caps):
    return Requirements(purpose="p", scope="s", audience="a", tone="t", brief="b",
                        must_answer=[Topic(id="T1", topic="policy rules"), Topic(id="T2", topic="fees")],
                        must_refuse=[], capabilities=caps)


def _inv(tabular=False):
    docs = [DocInfo(doc_id="d1", rel_path="d1.md", type="md", bytes=1, sha256="x")]
    if tabular:
        docs.append(DocInfo(doc_id="t1", rel_path="t1.csv", type="csv", bytes=1, sha256="y", columns=["a", "b"], row_count=3))
    return DocumentInventory(root=".", documents=docs)


def test_tool_selection_deny_by_default():
    b, dec = select_tools(_req([]), _inv())
    assert b == [] and all(not d.selected for d in dec) and len(dec) == 4


def test_tool_selection_requires_topic_and_precondition():
    caps = [CapabilityNeed(capability="live_weather", justification="would be nice", topic_ids=[]),       # no topic -> reject
            CapabilityNeed(capability="current_date", justification="x", topic_ids=["T99"]),             # unknown topic -> reject
            CapabilityNeed(capability="structured_lookup", justification="look up rows", topic_ids=["T1"]),  # no CSV -> reject
            CapabilityNeed(capability="arithmetic", justification="compute fee totals", topic_ids=["T2"])]
    b, dec = select_tools(_req(caps), _inv(tabular=False))
    assert [x.name for x in b] == ["calculator"]
    b, _ = select_tools(_req(caps), _inv(tabular=True))
    assert sorted(x.name for x in b) == ["calculator", "csv_lookup"] and b[0].topic_ids


def test_calculator_is_safe():
    assert calculator("1240 * 2 * (1 - 0.08)")["result"] == 2281.6
    assert "error" in calculator("__import__('os').system('ls')")
    assert "error" in calculator("9 ** 99999")
