# ForgeAI pre-submission audit

Date: 2026-12-18. Audited against the OceanAI Jr. GenAI Engineer assignment PDF and the stored run artifacts.
Every claim below comes from a file, a test or a command listed here. Nothing was re-scored by hand.

**Result: 9 PASS, 0 PARTIAL, 0 FAIL for the current implementation.** Requirement 5 moved from PARTIAL to PASS after the judge-independence fix (below), which the tests prove. The historical procurement demo still discloses that 6 of its final-evaluation cases were judged by the agent's own model family under the earlier fallback policy. Those judgments were not independent, and the fix does not change that after the fact.

## Verification results

| Check | Command | Result |
|---|---|---|
| Python tests (incl. API, pipeline, guards, judge independence, unseen-domain smoke test) | `.venv/bin/pytest -q` | **57 passed, 0 failed** (1 third-party deprecation warning) |
| Artifact validation, both demos (no LLM calls) | `.venv/bin/python scripts/validate_runs.py runs/*` | **72/72 checks passed** |
| Frontend production build | `cd web && npx next build` | **compiled, static page generated** |
| Secret scan (exact `.env` key values + `AIza…`/`gsk_…`/`sk-…` patterns) over all 131 commit candidates | inline script (values never printed) | **0 hits**; also 0 e-mail addresses or local `/Users/` paths |
| `.env` ignored | `git check-ignore -v .env` | ignored (`.gitignore:2`) |
| Reloaded final agents, real LLM, CLI | `forgeai chat --agent runs/<run>/final_agent.json -q …` | HR and procurement answered with citations (below) |

## Requirement matrix (9/9 audited)

Run folders: HR = `runs/20261218-164258_hr-policy/`, Procurement (P) = `runs/20261218-164857_spares-procurement/`.

| # | Requirement | Implementation | Tests | HR evidence | Procurement evidence | Status |
|---|---|---|---|---|---|---|
| 1 | Intake interviewer (≤5 questions → structured requirements) | `forgeai/factory.py` (`run_intake`), `prompts/intake_*.md`, cap enforced in Python and by config validation (`settings.py`, `le=5`) | `test_clarifications_capped_at_5` (fake asks 7, 5 kept), `test_max_iterations_and_question_limit_cannot_be_configured_higher` | `requirements.json`: 2 questions, answered as recorded assumptions (unattended) | `requirements.json`: 5 questions, all recorded assumptions | **PASS** |
| 2 | Groundability guard | `factory.py` (`run_groundability`): BM25 evidence plus 1 batched LLM call. Python downgrades invalid citations and moves unsupported topics to must-refuse | `test_unsupported_topic_flagged_and_moved_to_refuse`, `test_absent_topic_is_refused_and_tools_deny_by_default` | `groundability.json`: 7 supported, 2 partial, **"relocation allowance" unsupported** → `requirements_final.json` must_refuse | 4 supported, 1 partial, **"live stock levels", "purchase order placement" unsupported**; ERP ordering listed as unsupported request | **PASS** |
| 3 | Declarative agent generator (prompt, retrieval, tools, output contract) | `factory.py` (`generate_agent`), `schemas.py` (`AgentDefinition`), `tools.py` (`select_tools`, deny by default) | `test_tool_selection_deny_by_default`, `test_tool_selection_requires_topic_and_precondition`, `test_tool_selection_rejects_unjustified`, `test_final_agent_reloads_*` | `agent_v0.json`, `tool_selection.json` (all 4 rejected) | `agent_v0.json`, `tool_selection.json` (csv_lookup + calculator selected) | **PASS** |
| 4 | Eval generator (≥20 generated cases, prompts committed) | `forgeai/evals.py`, `prompts/eval_*.md` (committed); key facts verified verbatim in source; OOS candidates verified; calculator results computed by our calculator | `test_eval_suite_min_20_and_validated`, validator | `eval_suite.json`: **26 valid** (11 answerable, 4 ambiguous, 2 multi-doc, 9 OOS), 1 rejected | **31 valid** (10 answerable, 8 ambiguous, 2 multi-doc, 8 OOS, 3 tool-required), 2 rejected | **PASS** (one generated label is wrong: HR E22, below) |
| 5 | Hybrid judge, defended against position, self-preference and verbosity bias | `forgeai/judge.py`, `forgeai/llm.py` (`RoutedLLM.chain`, `JudgeUnavailable`), `prompts/judge.md`. Deterministic checks first (contract, refusal, citations ⊆ retrieved, source retrieved, tool used, exact facts), then a batched LLM judge on a **different family** (Groq gpt-oss-20b vs Gemini agent). **Judge-independence policy:** each answer records `generated_by`. The judge route uses only the judge provider (plus explicitly configured independent fallbacks, none today) minus the answer's generators, with no generic fallback. If none is available, the case gets `independent_judge_unavailable`, never a pass, and stays in the denominator; the scorecard and report show it. Also: anonymous authorship; absolute per-fact yes/no with quotes, no pairwise A/B (so position bias has nothing to work on); "length and style do not matter, do not reward longer answers"; deterministic override of judge-flagged claims found verbatim in evidence | `tests/test_judge_independence.py` (23 tests: A Groq judges when available; B Gemini never judges its own answers on Groq rate-limit or 5xx, and Groq never judges Groq-written answers; C an unavailable judge is never a pass, stays in the denominator, and the scorecard counts it; D deterministic checks still run and can fail the case; E ordinary calls keep Gemini → Groq fallback; F historical evidence byte-identical). Turning the policy off makes 7 of them fail | 6/6 judge batches on Groq (`logs/llm_calls.jsonl`); run predates the policy | **Historical, predates the policy:** 10/12 batches on Groq; 2 fell back to Gemini on Groq rate limits. In the final v0 evaluation this covered 6 of 22 LLM-judged cases (E13, E15–E19, all passed). Not re-judged, still disclosed in `final_report.md`, `review_notes.json` and the README | **PASS** (current implementation). Remaining caveat: the judge is not calibrated against human labels |
| 6 | Critic → optimizer (4 categories, targeted, ≤3 iterations, every change logged) | `judge.py` (`diagnose`, deterministic rule tree), `optimizer.py` (field whitelist, leakage guard), `pipeline.py` (keep/revert, best-not-last, suite hash check after every evaluation) | `test_each_category_changes_only_its_fields`, `test_forbidden_changes_rejected[*]` (5), `test_no_category_may_touch_tools_or_contract`, `test_leakage_guard_blocks_pasted_eval_content`, `test_iterations_bounded_and_suite_frozen`, validator | `iterations/iter_1/action.json`: hallucination → `prompt.grounding_rules`, 96.15% → 96.15%, **reverted** | iter_1: wrong_refusal → `prompt.refusal_policy`, 93.55% → 90.32% (fixed E14, regressed E30/E31), **reverted**. iter_2: prompt_defect → `prompt.answer_rules`, 93.55% → 90.32% (regressed E31), **reverted** | **PASS** |
| 7 | Honest reporting | `forgeai/report.py`: built only from artifacts (`forgeai report --run` rebuilds it). Shows version lineage, per-failure attribution (agent / retrieval / judge / eval label), judge-independence disclosure and limitations; warns at 100% | `test_attribution_classes`, `test_relabel_fixes_duplicate_versions_without_touching_results` | `final_report.md` (96%, E22 attributed to *eval label (suspected)*, plus human note) | `final_report.md` (94%, lineage v0 → v1 (reverted) → v2 (reverted), final v0) | **PASS** |
| 8 | Runnable generic chat runner | `forgeai/runtime.py` (`AgentRuntime`). The same class is used by the evaluator (`pipeline._evaluate` → `judge.execute_suite`), the CLI (`cli.py chat`) and the API (`api.py /agents/{id}/chat`) | `test_final_agent_reloads_in_generic_runtime`, `test_final_agent_reloads_from_disk`, `test_api_reads_runs_and_chats` | Real CLI query on `final_agent.json` (below) | Real CLI query on `final_agent.json` using calculator (below) | **PASS** |
| 9 | Two full demos with committed artifacts | `demos/hr_policy/`, `demos/spares_procurement/` (briefs, docs, synthesis prompts); runs on real Gemini + Groq | `test_committed_demo_runs_pass_all_artifact_checks[*]` (2) | 26 artifacts, status completed | 32 artifacts, status completed | **PASS** |

### Artifact validation per run (from `scripts/validate_runs.py`)

Both runs pass all of these checks:
- the manifest parses and its status is `completed`
- `document_inventory`, `requirements`, `requirements_final`, `groundability`, `agent_v0`, `eval_suite`, `final_agent` and every `iterations/iter_k/{agent,results,scorecard,diagnoses,action}` parse with the pipeline's own Pydantic contracts
- each suite has at least 20 cases, with unique ids
- `eval_suite.json`'s sha256 equals the hash frozen in the manifest: HR `19826d80…`, P `dc96d199…`
- every iteration's results cover the whole frozen suite, and every scorecard matches its results
- failure categories are a subset of {retrieval_miss, prompt_defect, hallucination, wrong_refusal}
- there are at most 3 iterations (HR 1, P 2)
- each candidate branches from the best-so-far version and differs from it **only** in the action's whitelisted field
- score before and after are recorded and match the scorecards
- reverted changes did not improve the score
- agent versions are unique
- `final_agent.json` equals the best version (v0 in both runs)
- the manifest's final pass rate matches the scorecard of the final version

### Tool-selection evidence (`tool_selection.json`)

| Tool | HR | Procurement |
|---|---|---|
| `csv_lookup` | rejected: "no requirement needs capability 'structured_lookup'" | **selected**: "needed by topics ['T1', 'T2']: … look up parts, suppliers, and prices in the spares catalogue"; config `files: [spares_catalogue_csv]` |
| `calculator` | rejected: "no requirement needs capability 'arithmetic'" | **selected**: "needed by topics ['T3']: … calculate order totals with discounts and minimum order quantities" |
| `current_date` | rejected: "no requirement needs capability 'current_date'" | rejected (same reason) |
| `weather` | rejected: "no requirement needs capability 'live_weather'" | rejected (same reason) |

### Reloadability (real LLM, persisted final agents loaded from disk)

- **HR:** `forgeai chat --agent runs/20261218-164258_hr-policy/final_agent.json -q "How many days of paid sick leave at full pay do I get, and what happens after that?"`
  - Output: loaded v0, no tools, 11 chunks.
  - Answer: 20 working days at full pay in a rolling 12 months, then 50% pay for a further 20 days. Cites `leave_policy_md#c2`.
- **Procurement:** `forgeai chat --agent runs/20261218-164857_spares-procurement/final_agent.json -q "What is the unit price of part MAN-4410-52, and what would 3 of them cost before discount?"`
  - Output: loaded v0, tools `['csv_lookup', 'calculator']`, 16 chunks.
  - Answer: 2,310.00 USD, 3 cost 6,930.00 USD. Tool call `calculator({"expression": "2310.00 * 3"})`, cites `spares_catalogue_csv#c0`.

### Unseen-input smoke test (generic architecture, FakeLLM, NOT a third real demo)

`tests/test_unseen_domain.py` runs the full pipeline on `tests/fixtures/neutral_course/`, a university course with a syllabus, integrity rules and an office-hours CSV. Intake topics are parsed from the brief text. The test checks five things:
- "campus shuttle timetable" is flagged unsupported.
- Only `calculator` is selected: `csv_lookup` is rejected even though a CSV exists, because no requirement needs it.
- At least 20 validated cases are generated.
- All validator checks pass.
- The final agent reloads from disk.

`grep -riE "harbour|leave|spare|procure|catalogu|supplier|vessel|relocat|maritime|course|syllab" forgeai/` finds no domain words in the engine or its prompts.

## Demo results

| | HR policy | Spares procurement |
|---|---|---|
| Eval cases (valid / rejected) | 26 / 1 | 31 / 2 |
| Baseline → final | 96% (25/26) → 96% | 94% (29/31) → 94% |
| Optimization iterations | 1 (reverted); then no applicable action | 2 (both reverted); then no applicable action |
| Final agent | v0 | v0 |
| LLM calls | 65 (57 Gemini, 8 Groq, 1 fallback), 358 s | 120 (106 Gemini, 14 Groq, 5 fallbacks), 781 s |

## Remaining failures and causes

| Run | Case | Optimizer category | Attribution | Cause |
|---|---|---|---|---|
| HR | E22 "How many days of bereavement leave…?" | hallucination (answered an OOS-labelled question) | **eval-generation / test-label defect** | The generator labelled the question out of scope, and the OOS verifier did not catch it ("bereavement" never appears in the text). The corpus covers it: compassionate leave is 5 days for a close family member, 2 for other relatives. The agent retrieved that clause first, answered correctly and cited `leave_policy_md#c3`. It is not an agent, retrieval or judge failure. It **still counts** in the 96%, because the frozen suite is not hand-edited. |
| P | E14 "How much do I need to order from Oceanic?" | wrong_refusal | agent | An ambiguous but answerable question: the 500 USD minimum order value was retrieved. The agent set `refused=true` and put that figure only in `refusal_reason`. |
| P | E29 price and stock of MAN-4410-35 | prompt_defect | agent (tool not used) | Correct figures (8,650.00 USD, stock 1), but read from the retrieved CSV chunk instead of calling `csv_lookup`, which the case requires. |

## Corrections made during this audit (no result or score changed)

1. **Procurement version labels.** `scripts/relabel_versions.py` relabelled the iteration-2 candidate from v1 to v2 in `agent.json` and `scorecard.json`. `results.json`, `action.json`, `eval_suite.json` and `final_agent.json` are byte-identical before and after. A test checks this, and the change is recorded in `manifest.json` under `artifact_corrections`. Lineage is now v0 (baseline) → v1 (reverted, from v0) → v2 (reverted, from v0). Final: v0. The HR run needed no relabelling.
2. **Absolute local paths.** `document_inventory.json` stored the machine's absolute folder path. Both runs now store `"root": "knowledge"` (recorded in `artifact_corrections`), and the pipeline writes the relative path for future runs.
3. **Report.** Added version lineage, failure attribution, a judge-independence line computed from the call log, and optional `review_notes.json` (human notes, never used in scoring). Both reports were regenerated from artifacts.
4. **README.** Corrected the E22 explanation (the deterministic refusal check failed it, not the judge, and the agent's retrieval did find the clause). Added the judge-fallback caveat and the verification commands.
5. **Judge-independence policy (requirement 5 fix).** Judge calls never fall back to the answer's generator. When no independent judge is available, the result is `independent_judge_unavailable` (never a pass), counted in `scorecard.json` and shown in the report. Code: `llm.py`, `judge.py`, `runtime.py` (`generated_by`), `settings.py`, `config/settings.yaml`, `report.py`. OOS verification during eval generation moved to a separate `verify` route that keeps the normal fallback, because it does not grade agent answers. No demo was re-run. Stored results, actions, eval suites and call logs are byte-identical (test F). Only `final_report.md` was regenerated, and it still shows the historical fallback, now marked as predating the policy.
6. **Hygiene.** Added `*.tsbuildinfo` and `.claude/` (machine-specific launcher config) to `.gitignore` and removed `__pycache__`. No partial runs, temp files, stale TODOs or debug prints (the only `print` in the engine is the interactive intake prompt).

## Known limitations

- **Availability trade-off:** the judge now prefers independence over availability. With Groq's free tier (100 requests per day per model) a future run can end up with `independent_judge_unavailable` cases, which count as not passed. They are reported, never hidden. Configuring another independent judge provider in `judge.independent_fallbacks` would reduce this. None is configured.
- **Historical demo caveat:** the procurement demo's 6 same-family judgments (E13, E15–E19, final v0) remain as recorded and disclosed.
- **No calibration:** the judge has not been calibrated against human labels, and there is no held-out eval split, so scores may be optimistic.
- **Easy suites:** the generated suites are fairly easy (mid-90s scores). Many cases paraphrase a single passage.
- **Lexical retrieval:** BM25 can miss synonyms, and this also weakens the OOS verifier (the HR E22 case).
- **Call budget:** runs use 65–120 calls, above the 40–50 target. Running the agent once per case per evaluation dominates.
- **Unsupported inputs:** no OCR (scanned PDFs are flagged and skipped), and no `.xlsx` or `.pptx`.

## Model and provider configuration (no secrets)

From `config/settings.yaml` and each run's `manifest.json`:
- **Factory and agent:** Gemini `gemini-3.5-flash-lite` through the OpenAI-compatible endpoint.
- **Fallback:** Groq `openai/gpt-oss-20b`.
- **Semantic judge:** Groq `openai/gpt-oss-20b`, a different family from the agent; `judge.require_independence: true`, `judge.independent_fallbacks: []` (no same-family fallback).
- **Generation settings:** temperature 0.0, max_tokens 2048.
- **Retrieval:** BM25, chunk 800 / overlap 120, top_k 4.
- **Limits:** at most 5 questions, at least 20 eval cases, at most 3 iterations.
- **Keys:** read only from the git-ignored `.env`; `SecretStr`; never logged. Manifests record only `secrets_present` booleans.

## Commands for reviewers

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv -e '.[dev]'
```

```bash
cp .env.example .env   # then add GEMINI_API_KEY and GROQ_API_KEY locally
```

```bash
.venv/bin/pytest -q
```

```bash
.venv/bin/python scripts/validate_runs.py runs/20261218-164258_hr-policy runs/20261218-164857_spares-procurement
```

```bash
.venv/bin/forgeai doctor
```

```bash
.venv/bin/forgeai build --brief path/to/brief.md --docs path/to/docs --unattended
```

```bash
.venv/bin/forgeai chat --agent runs/20261218-164857_spares-procurement/final_agent.json -q "What would 3 units of MAN-4410-52 cost before discount?"
```

```bash
.venv/bin/forgeai report --run runs/20261218-164258_hr-policy
```

```bash
.venv/bin/uvicorn forgeai.api:app --port 8000
```

```bash
cd web && npm install && npm run dev
```
