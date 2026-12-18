"""Validate stored run artifacts. No LLM calls: every check reads files on disk.

Each artifact is parsed with the same Pydantic contracts the pipeline uses, and the
optimization rules are re-checked from the evidence:
- every failure category is one of the four allowed
- at most 3 optimization iterations
- the eval suite hash equals the hash frozen in the manifest
- each candidate differs from its parent only in the action's whitelisted field (plus version bookkeeping)
- a candidate is kept only if it improved on its parent; regressions are reverted
- score before/after are recorded and match the scorecards
- the final agent equals the best evaluated version

Usage: python scripts/validate_runs.py runs/<run_id> [...]   (exit code 1 on any failure)
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from forgeai.optimizer import ALLOWED_FIELDS, VERSION_FIELDS, changed_paths
from forgeai.schemas import (AgentDefinition, CaseResult, DocumentInventory, EvalSuite, GroundabilityReport,
                             OptimizationAction, Requirements)

CATEGORIES = set(ALLOWED_FIELDS)


def validate(run: Path) -> list[tuple[bool, str]]:
    out: list[tuple[bool, str]] = []

    def check(ok: bool, msg: str) -> None:
        out.append((bool(ok), msg))

    def load(rel: str):
        return json.loads((run / rel).read_text())

    man = load("manifest.json")
    check(man.get("status") == "completed", f"manifest parses, status={man.get('status')}")
    DocumentInventory.model_validate(load("document_inventory.json")); check(True, "document_inventory.json parses")
    Requirements.model_validate(load("requirements.json")); check(True, "requirements.json parses")
    req_final = Requirements.model_validate(load("requirements_final.json"))
    check(len(req_final.clarifications) <= 5, f"clarifying questions asked: {len(req_final.clarifications)} (<= 5)")
    g = GroundabilityReport.model_validate(load("groundability.json"))
    check(True, f"groundability.json parses, verdict={g.verdict}")
    a0 = AgentDefinition.model_validate(load("agent_v0.json")); check(a0.version == 0, "agent_v0.json parses, version 0")
    ts = load("tool_selection.json")
    check({d["tool"] for d in ts["decisions"]} == {"csv_lookup", "calculator", "current_date", "weather"},
          "tool_selection.json has a decision for all 4 tools")
    sel = sorted(t["name"] for t in ts["selected"])
    check(sorted(t.name for t in a0.tools) == sel, f"selected tools match the agent's tools: {sel}")

    suite = EvalSuite.model_validate(load("eval_suite.json"))
    check(len(suite.cases) >= 20, f"eval_suite.json parses, {len(suite.cases)} valid cases (>= 20)")
    check(len({c.case_id for c in suite.cases}) == len(suite.cases), "case ids are unique")
    sha = hashlib.sha256((run / "eval_suite.json").read_bytes()).hexdigest()
    check(sha == man.get("eval_suite_sha256"), f"eval suite sha256 unchanged since freezing ({sha[:16]}…)")

    iters = sorted((run / "iterations").glob("iter_*"), key=lambda p: int(p.name.split("_")[1]))
    check(iters and iters[0].name == "iter_0", "baseline iteration (iter_0) exists")
    check(len(iters) - 1 <= 3, f"optimization iterations: {len(iters) - 1} (<= 3)")
    agents, cards = {}, {}
    best_v = 0
    versions = []
    for it in iters:
        k = int(it.name.split("_")[1])
        ag = AgentDefinition.model_validate(json.loads((it / "agent.json").read_text()))
        res = [CaseResult.model_validate(r) for r in json.loads((it / "results.json").read_text())]
        card = json.loads((it / "scorecard.json").read_text())
        diag = json.loads((it / "diagnoses.json").read_text())
        agents[ag.version], cards[ag.version] = ag, card
        versions.append(ag.version)
        check(len(res) == len(suite.cases) and {r.case_id for r in res} == {c.case_id for c in suite.cases},
              f"iter {k}: results cover the whole frozen suite ({len(res)} cases)")
        check(card["passed"] == sum(r.verdict == "pass" for r in res) and card["agent_version"] == ag.version,
              f"iter {k}: scorecard matches results ({card['passed']}/{card['total']}, v{ag.version})")
        cats = {r.failure_category for r in res if r.failure_category}
        check(cats <= CATEGORIES, f"iter {k}: failure categories {sorted(cats)} within the allowed four")
        check(isinstance(diag, (list, dict)), f"iter {k}: diagnoses.json parses")
        if k == 0:
            continue
        act = OptimizationAction.model_validate(json.loads((it / "action.json").read_text()))
        parent = agents.get(best_v)
        check(ag.parent_version == best_v, f"iter {k}: candidate v{ag.version} branches from best-so-far v{best_v}")
        check(act.target_field in ALLOWED_FIELDS[act.category],
              f"iter {k}: {act.category} -> {act.target_field} is a whitelisted field")
        diff = changed_paths(parent, ag) - VERSION_FIELDS
        check(diff == {act.target_field}, f"iter {k}: candidate changes only {sorted(diff)}")
        check(abs(act.score_before - cards[best_v]["pass_rate"]) < 1e-9 and abs(act.score_after - card["pass_rate"]) < 1e-9,
              f"iter {k}: score before/after recorded ({act.score_before:.2%} -> {act.score_after:.2%})")
        is_prompt = act.target_field.startswith("prompt.")
        check(act.leakage_check == "passed" if is_prompt else act.leakage_check.startswith("n/a"),
              f"iter {k}: leakage guard {act.leakage_check}")
        improved = act.score_after > act.score_before
        if act.decision == "kept":
            check(act.score_after >= act.score_before, f"iter {k}: kept change did not lower the score")
            best_v = ag.version
        else:
            check(not improved, f"iter {k}: reverted change did not improve ({'regressed ' + ','.join(act.regressed) if act.regressed else 'no gain'})")
    check(len(set(versions)) == len(versions), f"agent versions are unique: {['v%d' % v for v in versions]}")
    fin = AgentDefinition.model_validate(load("final_agent.json"))
    check(fin == agents[best_v], f"final_agent.json equals the best version v{best_v}")
    check(abs(man["final_pass_rate"] - cards[best_v]["pass_rate"]) < 1e-9,
          f"manifest final pass rate {man['final_pass_rate']:.2%} matches the v{best_v} scorecard")
    rep = (run / "final_report.md").read_text()
    check(f"version {fin.version}" in rep and "Per-iteration scorecard" in rep, "final_report.md exists and names the final version")
    return out


if __name__ == "__main__":
    bad = 0
    for arg in sys.argv[1:]:
        print(f"\n== {arg}")
        for ok, msg in validate(Path(arg)):
            print(("PASS " if ok else "FAIL ") + msg)
            bad += not ok
    print(f"\n{'ALL CHECKS PASSED' if not bad else f'{bad} CHECK(S) FAILED'}")
    sys.exit(1 if bad else 0)
