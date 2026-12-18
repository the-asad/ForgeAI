"""Correct agent version labels in a run produced before candidate versions were made unique.

Older runs gave every optimization candidate the version "best + 1", so two reverted candidates
could both be labelled v1. The current pipeline labels the candidate of iteration k as vk.
This script applies that rule to stored artifacts, without calling an LLM:

- iterations/iter_k/agent.json   -> "version": k
- iterations/iter_k/scorecard.json -> "agent_version": k
- final_agent.json is relabelled only if it is byte-for-byte the agent of an iteration whose label changed

Results, verdicts, scores and the eval suite are never touched. Every change is recorded in
manifest.json under "artifact_corrections", and the report is regenerated from the artifacts.

Usage: python scripts/relabel_versions.py runs/<run_id>
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from forgeai.report import write_report


def _load(p: Path):
    return json.loads(p.read_text())


def _dump(p: Path, obj) -> None:
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + "\n")


def relabel(run_dir: Path) -> list[str]:
    man_p = run_dir / "manifest.json"
    man = _load(man_p)
    suite_before = hashlib.sha256((run_dir / "eval_suite.json").read_bytes()).hexdigest()
    changes: list[str] = []
    final_p = run_dir / "final_agent.json"
    final = _load(final_p)
    for it_dir in sorted((run_dir / "iterations").glob("iter_*"), key=lambda p: int(p.name.split("_")[1])):
        k = int(it_dir.name.split("_")[1])
        if k == 0:
            continue
        agent_p, card_p = it_dir / "agent.json", it_dir / "scorecard.json"
        agent, card = _load(agent_p), _load(card_p)
        old = agent["version"]
        if old == k and card["agent_version"] == k:
            continue
        was_final = agent == final
        agent["version"] = k
        card["agent_version"] = k
        _dump(agent_p, agent)
        _dump(card_p, card)
        changes.append(f"iteration {k}: candidate relabelled v{old} -> v{k} (agent.json, scorecard.json)")
        if was_final:
            final["version"] = k
            _dump(final_p, final)
            man["final_agent_version"] = k
            changes.append(f"final_agent.json relabelled v{old} -> v{k}")
    if changes:
        if hashlib.sha256((run_dir / "eval_suite.json").read_bytes()).hexdigest() != suite_before:
            raise RuntimeError("eval suite changed; aborting")
        man.setdefault("artifact_corrections", []).extend(
            [f"{c} (labels only; scripts/relabel_versions.py)" for c in changes])
        _dump(man_p, man)
        write_report(run_dir)
    return changes


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        out = relabel(Path(arg))
        print(f"{arg}: " + ("; ".join(out) if out else "no relabelling needed"))
