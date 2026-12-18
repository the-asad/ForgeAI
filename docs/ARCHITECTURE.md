# ForgeAI: Architecture and Requirements Analysis

> Status: design only. No application code yet.
> Source of truth: *OceanAI Jr. GenAI Engineer Campus Recruitment: The Agent That Builds Agents* (3 pages).
> Every design decision below must hold for an **unseen brief and an unseen document folder, run unattended**.

---

## 0. Critical findings: where the plan conflicts with the assignment

Read these first. Each one changes the design.

1. **The assignment expects a small open model.** It says *"every stage runs on a small, imperfect open model"* and *"LLM-as-judge with a local model is fine"*. The proposed stack names no model. If ForgeAI only works on GPT-4-class or Claude-class APIs, it dodges the central difficulty the reviewers want to see. **Decision:** the default is a local 7–8B instruct model served by Ollama. An `LLMClient` abstraction can also reach any OpenAI-compatible endpoint, such as a hosted open model, for speed. Every prompt, parser and threshold is tuned against the small model, not a frontier one.

2. **"Runs unattended" conflicts with "asks up to 5 clarifying questions".** Both are mandatory, so the intake stage needs three modes:
   - `interactive`: a CLI dialogue (the default when stdin is a TTY)
   - `answers-file`: answers are supplied in a YAML/JSON file
   - `unattended`: no human. Each question is still generated and logged. The system then answers it with an **explicit, logged assumption** (`answered_by: "assumption"`), and the report lists every assumption.

   A pipeline that blocks on `input()` during the review fails requirement 8 and the review itself.

3. **Next.js is not required and should be built last.** UI and hosting are an *optional stretch goal*, and the assignment suggests Streamlit or Gradio. The core requirements accept a CLI. Next.js plus FastAPI adds two runtimes, CORS, process management and a second build system. **Decision:** keep the stack, but the engine is a Python package driven by a CLI. FastAPI is a thin wrapper added after all 9 core requirements pass. Next.js comes after that. Also note that free-tier hosting cannot run a local LLM, so a hosted demo needs a remote open-model endpoint.

4. **Latency is the largest practical risk for the live review.** A rough budget for one run:

   | Stage | LLM calls |
   |---|---|
   | Intake | ~4 |
   | Groundability | ~8 |
   | Generation | ~3 |
   | Eval generation and validation | ~40 |
   | 4 evaluation rounds × ~25 cases, agent + judge | ~200 |
   | Diagnosis and optimization | ~6 |

   That is roughly **250+ calls**. At 5–15 s per call for a 7B model on a laptop, a run takes 20–60 minutes. This must be **measured in milestone 0**, before any further design work. Mitigations: short output contracts, deterministic checks before LLM judging, a call cache, bounded concurrency, and a `--profile fast` option.

5. **Optimizing against the same 20 cases you report is overfitting.** Requirement 6 iterates on the eval set, and requirement 7 asks for honesty. **Decision:** generate about 30 cases and split them deterministically into **dev** (used by the optimizer) and **held-out** (reported only, never used for diagnosis). The report shows both scores. This turns "we improved from 60% to 85%" from a claim into evidence.

6. **The optimizer can cheat, and must be prevented from doing so.** A small model asked to "fix failing cases" will paste the failing questions and answers into the system prompt as few-shot examples. **Decision:** every prompt patch passes a leakage guard (n-gram overlap against eval questions and key facts) and is rejected if it matches. The optimizer also cannot edit the eval suite, the judge, the requirements or the scoring rules. Those files are frozen and hashed.

---

## 1. Requirement decomposition

For each requirement: **Asks** = what OceanAI explicitly requests · **Tests** = the capability being evaluated · **Evidence** = what the repo must contain to prove it · **Traps** = ways a submission can look correct while violating the requirement.

### R1: Intake interviewer
- **Asks:** read the brief, inspect the document folder, ask at most 5 clarifying questions (a CLI is fine), and write a structured requirements document with scope, audience, tone, must-answer topics and must-refuse topics.
- **Tests:** turning vague human intent into a machine-checkable spec. Asking *useful* questions, meaning ones informed by both the documents and the brief, not generic ones. Respecting a hard limit.
- **Evidence:** `01_intake/document_inventory.json`, `clarifications.json` (each question, answer, `answered_by`, and why it was asked), `requirements.json` plus a readable `requirements.md`. Tests should cover: the question limit is enforced in code; unattended mode completes; an empty or unreadable folder is handled.
- **Traps:**
  - Asking questions without first inspecting the documents, so the questions ignore what the documents contain.
  - Enforcing "≤5" only in the prompt, not in code.
  - Requirements stored as free text rather than a schema, so later stages re-parse prose.
  - Must-answer topics copied from the brief without IDs, so nothing downstream can trace back to them.
  - Blocking on input in unattended mode.
  - Asking questions whose answers never change the output.

### R2: Groundability guard
- **Asks:** if the brief asks for something the documents cannot support, flag it *at the requirements stage*. Do not generate an agent that will hallucinate the gap away.
- **Tests:** distrust of one's own pipeline. Evidence-based gating before generation.
- **Evidence:** `02_groundability/groundability.json` and `.md`. Each must-answer topic is marked supported, partial, unsupported or tool-supported, with retrieved evidence (chunk IDs, scores, snippets). Unsupported topics show up as explicit refusal rules in the agent prompt and as out-of-scope eval cases. A test fixture where the brief asks for something absent from the documents must be flagged.
- **Traps:**
  - Asking the LLM "can these documents support this brief?" in one call with no evidence. A small model says yes.
  - Flagging the gap but then generating the agent anyway with no consequence.
  - Treating tool-answerable topics (such as today's date) as ungroundable.
  - Running the check after generation instead of at the requirements stage.

### R3: Agent generator
- **Asks:** from requirements and documents, produce a complete *declarative* agent definition: system prompt, chunking and retrieval parameters, tool selection from the registry (only what the brief needs), and an output contract.
- **Tests:** prompt engineering one step removed. Separating configuration from code. Disciplined tool selection.
- **Evidence:** `03_agent/agent_v0.json` (data only, no code), `prompt_v0.md`, and `tool_selection.json` (selected *and rejected* tools with reasons tied to requirement IDs). A schema validation test. A test showing that the HR-style brief attaches no weather tool.
- **Traps:**
  - The "definition" is really a Python class or depends on demo-specific code.
  - Chunking parameters are emitted but the runtime ignores them.
  - Tool selection by an unchecked LLM call, so a weather tool gets attached because the model is helpful.
  - An output contract that exists only as prose ("answer concisely") and is not machine-checkable.

### R4: Eval generator
- **Asks:** at least 20 cases generated from the documents. Answerable cases carry expected grounding (source document and key facts). Out-of-scope cases must be refused. Edge cases include ambiguous phrasing and answers spanning two documents. Cases must be generated, not hand-written. Commit the generation prompts.
- **Tests:** whether the evals can be trusted to judge an agent you did not hand-craft.
- **Evidence:** `04_evals/eval_suite.json` (frozen and hashed), `generation_log.jsonl` (source chunk, prompt ID and raw output for each case), `rejected_cases.json` (cases that failed validation, with reasons), coverage statistics per document, category and requirement. The prompts live in `forgeai/prompts/`.
- **Traps:**
  - Key facts that are not actually in the cited source. The model invents them, and then the "correct" agent fails.
  - All questions drawn from the first chunk of the first document.
  - Out-of-scope questions that are absurd ("what is the capital of France?") rather than near-miss, so refusals are trivial.
  - "Multi-document" cases that one document can answer.
  - Fewer than 20 *valid* cases after validation, reported silently as 20.
  - The eval suite changing between iterations.

### R5: Judge
- **Asks:** automated per-case scoring: grounded? correct against the expected facts? refused when it should? A local LLM judge is acceptable, but it must be defended against position bias, self-preference and verbosity bias, or combined with deterministic checks.
- **Tests:** knowing how LLM judges fail, and engineering around it.
- **Evidence:** per-case `results.jsonl` with each check's method (deterministic or LLM), evidence and verdict. A **negative-control run** (a deliberately broken agent must score low). A **judge calibration** file: about 20 judgments hand-labelled once, with the agreement rate.
- **Traps:**
  - A single "rate this answer 1–10" prompt.
  - Detecting refusals by regex on English phrases.
  - The judge seeing the agent's own reasoning or version.
  - No check that cited sources were actually retrieved.
  - Never testing whether the judge can detect a bad answer.

### R6: Critic–optimizer loop
- **Asks:** run evals, classify every failure (retrieval miss, prompt defect, hallucination, wrong refusal), apply a *targeted* fix rather than a full regeneration, and re-run. At most 3 iterations. Log every change: what changed, why, which failures it addressed, score before and after.
- **Tests:** a closed-loop engineering process. Mapping cause to fix. Avoiding regressions.
- **Evidence:** `05_iterations/iter_N/` containing `diagnosis.json`, `actions.json` (a typed diff with a rationale and the targeted case IDs), the agent version diff, and a scorecard with before and after scores, fixed cases and regressed cases.
- **Traps:**
  - "Targeted fix" that is actually "ask the LLM to rewrite the whole prompt given the failures".
  - Classifying failures with an LLM alone, without retrieval evidence.
  - Keeping the last iteration even when it is worse.
  - Not re-running passing cases, so regressions go unseen.
  - Leaking eval answers into the prompt.
  - Running more than 3 iterations or counting them differently than stated.

### R7: Honest reporting
- **Asks:** the final agent definition, a per-iteration scorecard, and a report that states what still fails and why. *"A factory that claims 100% is suspicious; a factory that explains its 78% is hired."*
- **Tests:** intellectual honesty, and whether the system can explain itself.
- **Evidence:** `06_report/final_report.md` containing the scorecard table, remaining failures grouped by category with causes, groundability gaps, assumptions made, judge reliability, the held-out score, and limitations.
- **Traps:**
  - Reporting only the best number.
  - Hiding error cases (timeouts, parse failures) by excluding them from the denominator.
  - No explanation of why each failure remains.
  - Prose generated by an LLM that contradicts the actual scorecard. Numbers must come from code, not from an LLM.

### R8: Runnable product
- **Asks:** the generated agent must actually run. A minimal generic chat runner (CLI or simple UI) loads any produced definition.
- **Tests:** that the definition is a real artifact, not documentation.
- **Evidence:** `forgeai chat runs/<id>/06_report/final_agent.json` works on both demo runs and on an unseen run. **The evaluator and the chat runner use the same runtime code.**
- **Traps:**
  - The eval harness and the chat runner have different code paths, so what was evaluated is not what ships.
  - The runner depends on objects held in memory during the factory run.
  - The agent definition contains absolute paths from the build machine.

### R9: Two full demonstrations
- **Asks:** two very different briefs and document sets, run end to end, with complete artifacts committed.
- **Tests:** generalization.
- **Evidence:** `runs/demo_*` folders committed in full, plus demo input folders and the synthesis prompts for any synthetic documents.
- **Traps:**
  - Two demos that are structurally the same.
  - Demo-specific code branches.
  - Artifacts edited by hand after the run.
  - Demos that only pass because of tuning that will not transfer.

### Cross-cutting assets from "Data & assets"
- **Tool registry of 3–4 tools.** Attaching only what a brief needs is explicitly tested.
- **Commit the synthesis prompts** for any synthetic documents, and the eval generation prompts.
- **Review conditions:** unseen inputs, unattended, in front of the reviewers. A preflight check (`forgeai doctor`) and run-time predictability matter as much as model quality.

---

## 2. End-to-end pipeline

```
 brief.md + docs/                                            Legend: [D] deterministic Python
      │                                                              [L] LLM
      ▼                                                              [H] hybrid (LLM proposes, code validates)
 ┌─────────────────────────┐
 │ 0 PREFLIGHT        [D]  │ model reachable, folder readable, disk, network (for HTTP tool)
 └──────────┬──────────────┘
            ▼
 ┌─────────────────────────┐
 │ 1 DOCUMENT INSPECTION   │ load → extract text/tables → hash → detect empty/scanned → chunk → index
 │                    [H]  │ [D] all of the above; [L] 1-line summary + key terms per doc (optional, cheap)
 └──────────┬──────────────┘
            ▼
 ┌─────────────────────────┐
 │ 2 INTAKE / CLARIFY [H]  │ [L] draft requirements + propose ≤5 questions (ranked by expected impact)
 │                         │ [D] cap at 5, dedupe, route to human / answers-file / assumption
 │                         │ [L] finalize Requirements; [D] schema-validate, assign IDs
 └──────────┬──────────────┘
            ▼
 ┌─────────────────────────┐
 │ 3 GROUNDABILITY    [H]  │ [D] per topic: retrieve top-k evidence, score coverage
 │                         │ [D] map capability needs → tool registry (date/weather/calc/csv)
 │                         │ [L] per topic: "does THIS evidence support answering?" (binary + quote)
 │                         │ [D] verdict: proceed / narrow scope / HALT
 └──────────┬──────────────┘
            ▼
 ┌─────────────────────────┐
 │ 4 AGENT GENERATION [H]  │ [L] system prompt sections from requirements (templated skeleton)
 │   + RETRIEVAL CONFIG    │ [D] retrieval defaults from document statistics (sizes, structure)
 │   + TOOL SELECTION      │ [H] tools: LLM proposes with requirement IDs; code checks preconditions
 │   + OUTPUT CONTRACT     │ [D] fixed output schema (answer, citations, refused, tool_calls)
 └──────────┬──────────────┘
            ▼
 ┌─────────────────────────┐
 │ 5 EVAL GENERATION  [H]  │ [D] stratified chunk sampling, quotas, doc-pairs for multi-doc
 │                         │ [L] question + key facts from given chunk(s)
 │                         │ [D] validate facts ⊂ source, dedupe, check answerability, split dev/held-out
 │                         │ [D] freeze + hash
 └──────────┬──────────────┘
            ▼
 ┌─────────────────────────┐◄──────────────────────────────┐
 │ 6 AGENT EXECUTION  [H]  │ same runtime as chat runner   │
 │                         │ [D] retrieve, tool exec       │
 │                         │ [L] answer under contract     │
 └──────────┬──────────────┘                               │
            ▼                                              │
 ┌─────────────────────────┐                               │
 │ 7 JUDGING          [H]  │ [D] contract, refusal flag,   │
 │                         │     citations, numeric facts  │
 │                         │ [L] per-fact entailment and   │
 │                         │     unsupported-claim check   │
 └──────────┬──────────────┘                               │
            ▼                                              │
 ┌─────────────────────────┐                               │
 │ 8 FAILURE DIAGNOSIS [D] │ rule tree over retrieval +    │
 │   (LLM only tiebreak)   │ judge evidence → category     │
 └──────────┬──────────────┘                               │
            ▼                                              │
     stop? ─── yes ──► 10                                  │
            │ no (iter < 3, actionable failures, budget)   │
            ▼                                              │
 ┌─────────────────────────┐                               │
 │ 9 TARGETED OPTIMIZE[H]  │ [D] pick dominant category,   │
 │                         │     allowed-field whitelist   │
 │                         │ [L] write a section patch     │
 │                         │ [D] leakage guard, diff, new  │
 │                         │     agent version             │──── re-evaluate (full dev suite) ┘
 └─────────────────────────┘
            ▼
 ┌─────────────────────────┐
 │ 10 SELECT + REPORT [D]  │ choose best version (not last); run held-out once; numbers from code;
 │   (LLM: prose only for  │ LLM may write explanatory prose, which is then checked against numbers
 │    failure narratives)  │
 └─────────────────────────┘
```

**Principle:** the LLM *proposes*, Python *decides*. Anything that is counted, compared, gated or reported as a number is deterministic.

---

## 3. System architecture

```
                ┌──────────────┐   ┌──────────────┐
                │  CLI (typer) │   │ FastAPI (thin│  ← later
                └──────┬───────┘   │  adapter)    │
                       │           └──────┬───────┘
                       ▼                  ▼
               ┌────────────────────────────────┐
               │ pipeline/orchestrator          │  state machine, checkpoints, stop rules
               └───┬────────┬────────┬────────┬─┘
     ┌─────────────┘        │        │        └──────────────┐
     ▼                      ▼        ▼                       ▼
 factory/               evals/    judge/                optimize/
 intake, ground-        generator  deterministic,       diagnose, actions,
 ability, generator,    validator  llm_judge, scorer    optimizer, leakage
 tool_selection
     │                      │        │                       │
     └──────────┬───────────┴────┬───┴───────────┬───────────┘
                ▼                ▼               ▼
          runtime/agent      retrieval/       llm/  (client, structured output,
          (THE generic       (bm25, embed,     retry, cache, call log)
           runner)            hybrid, index)
                │                ▲
                ▼                │
             tools/          ingest/ (loaders, inventory, chunking)
            (registry)
                         schemas/  (Pydantic contracts, used by every module)
                         prompts/  (versioned .md templates, committed)
                         store/    (run directory I/O, hashing, manifests)
                         report/   (scorecards, markdown report)
```

| Layer | Responsibility | Notes and justification |
|---|---|---|
| **API layer** | CLI first (`forge`, `chat`, `doctor`, `eval`, `report`). FastAPI later: start a run, stream `events.jsonl`, serve artifacts, chat with an agent. | The CLI is the product; the API is an adapter. No business logic in either. |
| **Orchestration** | Explicit state machine. Each stage reads typed inputs and writes typed artifacts to disk. Resumable from the last checkpoint. | Plain Python, no workflow framework. About 200 lines that you can defend line by line. |
| **Domain schemas** | Pydantic v2 models for every contract in §4. | Also produce the JSON schemas used for constrained decoding. |
| **Document processing** | Loaders for pdf, txt, md, csv, docx, html, json. Inventory. Chunking (structure-aware: headings and paragraphs; CSV handled as tables, not text). | Unsupported or failed files are recorded, not dropped silently. |
| **Retrieval** | BM25 plus dense embeddings, fused with reciprocal rank. In-memory numpy index persisted to the run directory. | Corpora here are small, so a vector database is unnecessary. Hybrid search helps with exact terms (part numbers, policy codes) that small embedding models miss. |
| **LLM abstraction** | One `LLMClient` with `complete()` and `structured(schema)`. Backends: Ollama, OpenAI-compatible. Retry with validation-error feedback. Content-hash cache. Every call logged with role (generator, agent, judge). | Separate model settings for the agent and the judge, so a different family can judge. |
| **Prompt management** | Templates as `.md` files with Jinja2 placeholders, each with an ID and version. Their hashes are recorded in the run manifest. | Satisfies "commit the generation prompts". The code contains no prompts. |
| **Generated-agent runtime** | Loads an `AgentDefinition`. Runs retrieve → (bounded tool loop) → answer under the output contract. Returns a trace (retrieved chunks, tool calls, raw output). | **The single code path for eval and chat.** |
| **Tool registry** | 4 tools, each with a schema, preconditions, capability tags, a network flag and a timeout. | Tools are pure functions with typed I/O. |
| **Eval generation** | Sampling, LLM case writing, validation, freezing, dev/held-out split. | |
| **Eval execution** | Runs the runtime over the suite with bounded concurrency. Per-case errors are captured, never raised. | |
| **Judging** | Deterministic checks first, LLM checks second, combined by a fixed rule. | |
| **Failure diagnosis** | Rule tree over evidence. The LLM is used only when the rules are inconclusive, and that is flagged. | |
| **Targeted optimization** | Typed actions limited to an allowed list of fields. Section-level prompt patches. Leakage guard. Revert on regression. | |
| **Artifact persistence** | `store/` writes the run directory. Append-only event log. Atomic writes. | The filesystem is the database. The UI reads files. |
| **Reporting** | Scorecards and the final report built from artifacts only, so they can be rebuilt with `forgeai report <run>`. | |
| **Frontend** | Next.js run viewer and chat. Built last. | Reads the artifacts through the API. |

---

## 4. Data contracts

Field lists only; no code yet. Every object carries `schema_version`. Every artifact carries `run_id` and the hashes of its inputs.

**RunManifest:** `run_id`, `created_at`, `status`, `mode` (interactive / answers-file / unattended), model configs (generator, agent, judge, embedder), seed, git SHA, prompt template hashes, input hashes (brief, each document), stage timings, token and call counts, `stop_reason`.

**DocumentInventory:** `documents[]` with `doc_id` (stable, derived from relative path and hash), `rel_path`, `type`, `bytes`, `sha256`, `pages`, `char_count`, `extract_status` (ok / empty / failed / suspected_scanned / unsupported), `structure` (headings count, tables), `tabular` (columns, dtypes, row_count, sample_rows, for CSV), `summary`, `key_terms`. Also `warnings[]`, `totals`.

**Clarification:** `id`, `question`, `why_asked` (which ambiguity it resolves), `answer`, `answered_by` (human / answers_file / assumption), `affects` (requirement fields).

**Requirements:** `brief_text`, `agent_purpose`, `audience`, `tone`, `language`, `scope_summary`, `must_answer[]` (`id`, `topic`, `description`, `origin`: brief or clarification), `must_refuse[]` (`id`, `topic`, `reason`), `capabilities_requested[]` (computation, live data, date awareness, structured lookup), `unsupported_requests[]` (things no document or tool can do, such as "send emails"), `assumptions[]`, `clarifications[]`, `constraints`.

**GroundabilityReport:** `topics[]` with `requirement_id`, `status` (supported / partial / unsupported / tool_supported), `evidence[]` (`chunk_id`, `doc_id`, `score`, `snippet`), `judge_rationale`, `method`. Also `overall_verdict` (proceed / proceed_narrowed / halt), `scope_adjustments[]` (topic moved to refuse, with reason), `coverage_ratio`.

**ToolDefinition** (registry, static): `name`, `description`, `input_schema`, `output_schema`, `capability_tags`, `preconditions` (for example "a tabular document exists"), `network`, `timeout_s`, `side_effects: none`.

**ToolBinding** (in the agent): `tool_name`, `config` (for example the `doc_id` of the CSV, never an absolute path), `justification`, `requirement_ids[]`. Plus `rejected_tools[]` with reasons.

**RetrievalConfig:** `chunk_size`, `chunk_overlap`, `chunk_strategy`, `top_k`, `hybrid_alpha` (BM25 vs dense weight), `min_score`, `query_rewrite` (bool), `index_fingerprint` (hash of documents and chunk params).

**OutputContract:** JSON schema for agent output: `answer`, `citations[]` (`doc_id`, `chunk_id`), `refused` (bool), `refusal_reason`, `tool_calls_used[]`. Optional `needs_clarification`. Plus rendering rules for the chat runner.

**PromptSpec:** named sections: `role`, `audience_and_tone`, `scope`, `grounding_rules`, `refusal_policy`, `tool_guidance`, `output_format`. Rendered text plus a hash. *Sections exist so the optimizer can patch exactly one.*

**AgentDefinition:** `agent_id`, `version`, `parent_version`, `created_by` (generator, or `optimizer:<action_id>`), `requirements_hash`, `prompt: PromptSpec`, `retrieval: RetrievalConfig`, `tools: ToolBinding[]`, `output_contract`, `model` (name, temperature, max_tokens), `knowledge` (doc_ids, index fingerprint). Self-contained and relocatable.

**EvalCase:** `case_id`, `category` (answerable / out_of_scope / multi_doc / ambiguous / tool_required), `split` (dev / held-out), `question`, `expected_behavior` (answer / refuse / answer_or_clarify), `expected_sources[]` (`doc_id`, `chunk_id`), `key_facts[]` (`text`, `match`: exact_number / exact_phrase / semantic, `source_span`), `expected_tool`, `requirement_ids[]`, `provenance` (prompt ID, source chunks, model, seed), `validation` (checks passed).

**EvalSuite:** `suite_id`, `sha256`, `cases[]`, `quotas_requested` and `quotas_achieved` (with reasons for shortfall), `coverage` (per doc, per category, per requirement), `rejected[]`, `frozen_at`.

**CheckResult:** `name`, `method` (deterministic / llm), `passed`, `score`, `evidence`, `judge_model`.

**EvalResult:** `case_id`, `agent_version`, `iteration`, `trace` (retrieved chunk IDs and scores, tool calls, raw output, parse status), `parsed_output`, `checks[]`, `verdict` (pass / fail / error), `latency_ms`, `tokens`.

**Scorecard:** per agent version and split: pass rate overall and per category, grounding rate, key-fact recall, refusal precision and recall, hallucination count, error count, latency p50 and p95, retrieval hit rate (expected source in top-k).

**FailureDiagnosis:** `case_id`, `category` (retrieval_miss / prompt_defect / hallucination / wrong_refusal), `signals` (the rule inputs that fired), `confidence`, `classified_by` (rule / llm_tiebreak).

**OptimizationAction:** `action_id`, `iteration`, `target_category`, `target_field` (must be on that category's allowed list), `before`, `after`, `diff`, `rationale`, `addressed_case_ids[]`, `leakage_check`, and outcome fields: `score_before`, `score_after`, `fixed[]`, `regressed[]`, `decision` (kept / reverted).

**IterationRecord:** `n`, `agent_version_in`, `agent_version_out`, `scorecard`, `diagnoses[]`, `actions[]`, `delta`, `continue_or_stop` with reason.

**FinalReport:** run summary, best version and why it was selected, scorecard table across iterations (dev and held-out), remaining failures by category with per-case explanation, groundability gaps, assumptions, tool selection rationale, judge reliability (calibration, negative control), known limitations, reproducibility block.

---

## 5. State machine (one run)

```
CREATED
  └─► PREFLIGHT ──fail──► FAILED(preflight)            [model down, empty folder, no readable docs]
        └─► INSPECTING ──no usable docs──► HALTED(no_corpus)
              └─► CLARIFYING  (≤5 Qs; human | answers-file | assumption; timeout → assumption)
                    └─► REQUIREMENTS_READY
                          └─► [optional HUMAN_CHECKPOINT: approve/edit]    (stretch)
                          └─► GROUNDABILITY_CHECKED
                                ├─ verdict=halt ──► HALTED(ungroundable)  → report still produced
                                └─ proceed / proceed_narrowed
                                      └─► GENERATING ─(schema invalid after N retries)─► FAILED(generation)
                                            └─► AGENT_V0_READY
                                                  └─► EVALS_GENERATING
                                                        ├─ valid < 20 ─► EVALS_DEGRADED (continue, flagged)
                                                        └─► EVALS_FROZEN
                                                              └─► EVALUATING(iter=0) ─► DIAGNOSED
                                                                    │
                     ┌──────────────────────────────────────────────┘
                     ▼
              stop check:  all dev pass │ iter == 3 │ no actionable failures │
                           no improvement last round │ budget exceeded
                     │ continue                                   │ stop
                     ▼                                            ▼
              OPTIMIZING(iter+1) ─► EVALUATING(iter+1) ─►  SELECTING_BEST ─► HELD_OUT_EVAL
              (regression → revert action, version kept for record)          └─► REPORTING
                                                                                  └─► COMPLETED
                                                                                      | COMPLETED_WITH_FAILURES
```

Rules:
- **Clarification happens once**, after inspection (so questions are informed by the documents) and before requirements are finalized. Each question must name the requirement field it resolves. Questions are ranked, and the list is cut at 5 in code.
- **Unsupported requirements** do not stop the run unless the *core purpose* is unsupported (coverage ratio below threshold, or no must-answer topic supported). Otherwise the scope is narrowed: the topic moves to `must_refuse` with the reason "not covered by the provided documents", and it gets out-of-scope eval cases. A brief asking for a capability no tool provides (for example "book flights") goes into `unsupported_requests`.
- **Iteration counting:** iteration 0 is the baseline evaluation; iterations 1–3 are optimize → re-evaluate rounds. This interpretation is written in the README.
- **Partial failures:** a per-case runtime or judge error produces verdict `error`. It counts as not passed and is reported separately; it is never dropped from the denominator. If more than X% of cases error, the run is marked `degraded`.
- **Every terminal state, including HALTED and FAILED, writes a report.** "We refused to build this agent because…" is a valid and honest outcome.
- **Checkpointing:** each stage writes its artifact atomically. `forgeai resume <run_id>` restarts from the last completed stage. This matters during a live review.

---

## 6. Evaluation strategy

### 6.1 Generating trustworthy cases
- **Deterministic sampling.** A seeded, stratified sample of chunks across documents, weighted by length, skipping boilerplate (tables of contents, headers) using simple heuristics.
- **Per-category generation:**
  - *Answerable:* LLM receives one chunk and returns a question plus 1–3 key facts **copied as spans**.
  - *Multi-doc:* pick chunk pairs from *different* documents with high cross-document term overlap. Generate a question needing both, with facts from each.
  - *Ambiguous:* rewrite a validated answerable question colloquially or underspecified. The expected behavior is `answer_or_clarify`.
  - *Out-of-scope:* (a) from `must_refuse` topics, (b) from groundability-unsupported topics, (c) **near-miss**: same domain, but no supporting evidence in the corpus, verified by low retrieval scores.
  - *Tool-required:* only when a tool is attached. For the CSV lookup, the **expected value is computed in Python from the CSV**, so the ground truth is fully deterministic.
- **Validation (deterministic):**
  - Each key fact must fuzzy-match a span in its source chunk.
  - Retrieving the question against the index should find the source in top-N. If not, the question is flagged as "hard" rather than discarded.
  - Near-duplicate questions are removed.
  - Out-of-scope questions must have a max retrieval score below a threshold.
  - Targets: about 30 valid cases, minimum 20. A shortfall is reported, not padded.
- **Freeze.** The suite is hashed. Every later stage asserts the hash.

### 6.2 Judging a case: layered checks

| # | Check | Method | Applies to |
|---|---|---|---|
| 1 | Output parses against the contract | deterministic | all |
| 2 | Refusal correctness via the `refused` flag | deterministic | all |
| 3 | Citations ⊆ retrieved chunks (no fabricated citations) | deterministic | answered |
| 4 | Expected source cited / retrieved | deterministic | answerable |
| 5 | Numeric and exact-phrase key facts present (normalized) | deterministic | answerable |
| 6 | Semantic key facts: one yes/no question **per fact**, with a required quote from the answer | LLM | answerable |
| 7 | Unsupported claims: the answer is split into claims; each is checked against **retrieved context only** (supported / unsupported) | LLM | answered |
| 8 | Tool used when expected; tool output reflected | deterministic | tool cases |

A case **passes** only if every applicable check passes. The rule is fixed and versioned. Hallucination (check 7 failing, or answering an out-of-scope case) is reported as its own severe count, not averaged away.

**Refusal flag vs text:** since the refusal flag comes from the model's own structured output, also run a cheap consistency check (flag true but a long substantive answer present → mark inconsistent). This avoids English-only regexes.

### 6.3 Reducing known judge biases
- **Self-preference.**
  - The judge never sees the agent's identity, version or prompt.
  - It grades against **expected facts extracted from the source** and against **retrieved context**, never "is this a good answer?".
  - Where possible, the judge model is from a different family than the agent model (configurable). The report states which models were used.
  - **Judge-independence policy (implemented after the first demo runs).** Independence takes precedence over availability. Each agent answer records the providers that produced it (`generated_by`). The judge route may use only the configured judge provider and any explicitly configured *independent* fallbacks, minus the answer's generators. There is no generic fallback. If no independent judge is available, the semantic check is recorded as `independent_judge_unavailable`. Deterministic checks still run. The case fails if a deterministic check failed, otherwise it is an `error`. It is never a pass and never leaves the denominator. The scorecard counts it and the report shows it. Ordinary generation and agent calls keep the normal primary → fallback chain. Factory-side verification calls that do not grade agent answers use a separate `verify` route that allows fallback. Motivation: in the stored procurement demo, a Groq rate limit made the old generic fallback hand 2 judge batches to Gemini, the agent's own family. That run stays as it happened and is disclosed.
- **Verbosity bias.**
  - No holistic scores.
  - Per-fact binary questions plus per-claim support checks. A longer answer creates *more* claims to verify, so padding is penalized, not rewarded.
  - The output contract caps answer length.
- **Position bias.** Single-answer grading has no positional comparison. Where pairwise comparison is used (the prompt tournament stretch goal), run both orders and count only consistent verdicts; inconsistent ones are ties. Within a prompt, the context goes before the answer in a fixed order.
- **False claims of success.**
  - **Negative control:** each run also evaluates a sabotaged agent (no retrieval, or an empty context). If it scores above a threshold, the judge is flagged unreliable in the report.
  - **Positive control:** feeding the gold source chunk as the "answer" should pass key-fact checks.
  - **Calibration:** about 20 judgments are hand-labelled once per demo and the agreement rate is reported.
  - All headline numbers are computed in code.
  - A 100% dev score triggers a warning in the report ("suite may be too easy") and shows the held-out score next to it.
  - Judge temperature 0. JSON-schema-constrained output. A judge parse failure becomes `error`, never `pass`.

---

## 7. Optimization strategy

### 7.1 Diagnosis: a deterministic rule tree over evidence

```
expected=answer:
  expected source NOT in retrieved top-k            → RETRIEVAL_MISS
  source retrieved, agent refused                   → WRONG_REFUSAL
  source retrieved, unsupported claims present      → HALLUCINATION
  source retrieved, facts missing / contract broken → PROMPT_DEFECT
expected=refuse:
  agent answered with claims not in context         → HALLUCINATION
  agent answered, claims are grounded in context    → PROMPT_DEFECT (scope rule too weak; also flag case for review)
expected=answer_or_clarify: same as answer, but clarification counts as pass
```

Precedence matters. A refusal with no evidence retrieved is a *retrieval miss*: the agent behaved correctly given its context. Ambiguous cases with conflicting signals go to an LLM tiebreak, recorded as `classified_by: llm_tiebreak`.

### 7.2 What each category may change

| Category | May modify | May NOT modify |
|---|---|---|
| Retrieval miss | `retrieval.top_k`, `hybrid_alpha`, `chunk_size`/`overlap` (triggers re-index), `query_rewrite`, `min_score` | prompt, tools |
| Prompt defect | one `PromptSpec` section: `output_format`, `scope`, `tool_guidance`; output-contract field descriptions | retrieval, tools |
| Hallucination | `grounding_rules` section, `min_score` (raise), `model.temperature` (lower), require citations | scope expansion |
| Wrong refusal | `refusal_policy` section (narrow it), `scope` (add in-scope topics **from requirements only**), `min_score` (lower), `top_k` (raise) | grounding rules |

Never modifiable by the optimizer: the eval suite, judge, scoring rules, requirements, groundability verdict, or the tool set. Tool changes would mean regeneration, which this stage does not do. Tool defects are reported instead.

### 7.3 Per iteration
1. Count dev failures by category. Pick the category with the highest *severity-weighted* count (hallucination > wrong refusal > retrieval miss > prompt defect). At most 1–2 actions per iteration, so the effect of each change can be attributed.
2. Parameter actions are chosen deterministically (for example `top_k` 4 → 8). Prompt actions: the LLM receives the current section, the category description, and *abstracted* failure patterns. It does not get the raw eval questions or answers. It returns a replacement for **that section only**.
3. Leakage guard: reject patches with high n-gram overlap with any eval question or key fact.
4. Re-run the **full** dev suite. Record fixed and regressed cases. If the net score drops or hallucinations rise, revert the action (keep the record) and stop or try the next category.
5. Hallucination fixes and wrong-refusal fixes pull in opposite directions. That tension is logged, and the scorecard shows both metrics so trade-offs stay visible.

---

## 8. Tool selection

**Registry (4 tools):**

| Tool | Capability tags | Precondition (deterministic) | Notes |
|---|---|---|---|
| `csv_lookup` | structured_lookup, filtering | corpus contains ≥1 tabular file; bound to that `doc_id` | filter, select and aggregate over rows; stdlib `csv`; column names from the inventory |
| `calculator` | arithmetic | requirements include computation (quantities, totals, durations, conversions) | safe AST evaluator, **never `eval`** |
| `current_date` | temporal | requirements need "today", deadlines, elapsed time, or the documents contain date-relative rules | returns ISO date; timezone configurable |
| `weather` (Open-Meteo) | live_external_data | requirements need current or forecast weather for a location | keyless geocoding + forecast; timeout; degrades gracefully when offline |

**Selection is hybrid and deny-by-default:**
1. The LLM maps each `must_answer` topic and `capabilities_requested` entry to the tool capabilities they need, and must cite requirement IDs for each tool.
2. Code rejects any tool that (a) cites no requirement ID, (b) fails its precondition (a CSV tool with no CSV), or (c) has a justification that does not reference a capability tag.
3. Selected and rejected tools are both written with reasons.
4. A tool that is selected but never called during evaluation is flagged in the report as "possibly unnecessary".

**Testing incorrect attachment:**
- Unit tests with fixed requirement fixtures and a fake LLM that deliberately proposes every tool. The validator must strip the unjustified ones.
- Integration tests over a matrix of small briefs, each with the expected tool set (for example a prose-only policy brief → none; a pricing table brief → CSV + calculator; an outdoor-operations brief → weather + date), scored by set precision and recall.
- A tool-precision metric in every run report.
- Avoid keyword lists that encode demo vocabulary. Preconditions are structural (file types, requirement capability tags), not words like "spares".

---

## 9. Artifact and evidence design

```
runs/<run_id>/                       run_id = <UTC timestamp>_<slug>_<short hash>
├── manifest.json                    RunManifest: models, seeds, prompt hashes, input hashes, status, timings, stop_reason
├── events.jsonl                     append-only stage transitions (UI and API read this)
├── input/
│   ├── brief.md
│   └── documents.json               relative paths + sha256 (documents themselves live in demos/<name>/docs)
├── 01_inspection/
│   ├── document_inventory.json
│   └── chunks.jsonl                 every chunk with id, doc_id, span — needed to audit citations
├── 02_intake/
│   ├── clarifications.json
│   ├── requirements.json
│   └── requirements.md
├── 03_groundability/
│   ├── groundability.json
│   └── groundability.md
├── 04_agent/
│   ├── agent_v0.json
│   ├── prompt_v0.md
│   └── tool_selection.json          selected + rejected, with reasons
├── 05_evals/
│   ├── eval_suite.json              frozen; sha256 in manifest
│   ├── generation_log.jsonl
│   ├── rejected_cases.json
│   └── coverage.json
├── 06_iterations/
│   ├── iter_0/ results.jsonl  scorecard.json  diagnosis.json
│   ├── iter_1/ actions.json  agent_v1.json  agent_v0_to_v1.diff  results.jsonl  scorecard.json  diagnosis.json
│   └── …
├── 07_controls/
│   ├── negative_control.json
│   └── judge_calibration.json       (when labels exist)
├── 08_report/
│   ├── final_agent.json             best version (copy), loadable by `forgeai chat`
│   ├── scorecards.json              all iterations × splits
│   └── final_report.md
└── logs/
    └── llm_calls.jsonl              role, template id, prompt hash, response, latency, tokens, cache hit
```

Index files (`embeddings.npy`) are rebuildable and are gitignored, except where small. `forgeai report <run>` regenerates `08_report` from the other files, which proves the report is derived from the artifacts and not written separately.

Changes from your sketch: inspection is split from intake; controls get their own folder; `chunks.jsonl` is included so citations can be audited; `events.jsonl` serves as the UI's data source; and every iteration has a diff file.

---

## 10. Two demonstrations

**Recommended: follow the assignment's own two suggestions, deliberately built to contrast.**

| | Demo A: HR policy assistant (shore staff) | Demo B: ship-spares procurement assistant |
|---|---|---|
| Corpus | 3 prose policy PDFs (leave, travel, code of conduct) | catalogue **CSV** + 2 supplier terms PDFs |
| Data shape | long unstructured prose, cross-referencing clauses | structured rows + semi-structured terms |
| Expected tools | **none** (maybe `current_date`) | `csv_lookup` + `calculator` |
| Dominant risk | wrong refusal / hallucinated policy details | retrieval miss on exact part numbers, arithmetic errors |
| Refusal profile | many must-refuse topics (legal advice, salary of others, medical) | few; out-of-scope is mainly "not in catalogue" |
| Groundability gap | brief deliberately asks about a topic absent from the policies (e.g. relocation allowance) → must be flagged | brief asks for live supplier stock levels → unsupported capability |

Why this contrast is meaningful:
- It exercises both halves of tool selection: zero tools, and the right two.
- It exercises both retrieval regimes: semantic prose versus exact-identifier matching, where hybrid BM25 is useful.
- It produces different failure category mixes, so the optimizer exercises different actions.
- Each demo plants one groundability gap on purpose, so requirement 2 is visibly demonstrated.

They fit OceanAI's maritime context without making the code maritime-specific.

**Also needed, not committed as demos:** 3–4 small **rehearsal folders that are never used for tuning**. Examples: a public software license FAQ, a university course handbook, a weather-dependent outdoor-activity brief (the only case that exercises the weather tool), and a single-document folder. This is how you simulate the unseen review honestly. If you tune on them, they stop being unseen.

---

## 11. Unseen-review readiness: places it can break

**Inputs**
- File types not handled: `.docx`, `.xlsx`, `.html`, `.json`, `.pptx`, mixed case extensions, nested folders, hidden files (`.DS_Store`), symlinks.
- Scanned PDFs with no text layer. Detect them (characters per page ≈ 0), record them as `suspected_scanned`, and do not crash. OCR is out of scope; say so.
- Encodings: UTF-16 or Latin-1 text and CSVs; BOMs; CSVs with `;` delimiters, no header, duplicate columns, or numbers formatted like `1,234.50`.
- Very large files (truncate and warn), very small corpora (1 document, which makes multi-doc cases impossible: report "not applicable", do not fake them), an empty folder.
- Non-English documents or briefs. The language is detected and recorded; prompts say "respond in the language of the requirements".
- Filenames with spaces or Unicode. `doc_id` must not depend on filename characters.
- Brief variants: 1 sentence, 3 paragraphs, bullet lists, a brief that names tools explicitly, a brief requesting impossible capabilities.

**Hidden hard-coding**
- Few-shot examples in prompts drawn from HR or procurement. Use neutral or synthetic domains in the examples, or none.
- Keyword lists for tools or refusals ("leave", "part number", "I'm sorry").
- Chunk size, `top_k` and thresholds tuned to the demo corpora. Derive defaults from document statistics and keep the constants in one config file.
- Eval quotas that assume ≥3 documents or a CSV.
- Hard-coded column names, file names or paths. Absolute paths in agent definitions.
- Assuming the weather tool has network access.

**Brittle parsing**
- A small model's JSON: trailing prose, markdown fences, truncated output, wrong enum casing. Use constrained decoding (Ollama `format` with a JSON schema) + Pydantic validation + a retry that includes the error + a bounded fallback. Never `json.loads` on raw text without these.
- Citation IDs the model invents. Validate them against the retrieved set.
- Token limits: long chunks × `top_k` overflowing a small context window. Budget the context explicitly.

**Operational**
- Ollama not running, model not pulled, the embedding model missing. `forgeai doctor` checks all of these before the review.
- A run longer than the review slot. Measure it, provide a `--profile fast`, and make runs resumable.
- Cache contamination. Cache keys include model, template hash and inputs, so a new corpus can never hit old entries.
- Non-determinism. Temperature 0 and fixed seeds where the backend supports them, recorded in the manifest. State that exact reproducibility is not guaranteed on all backends.

---

## 12. Technology decisions (minimum stack)

| Dependency | Why | Rejected alternative |
|---|---|---|
| Python 3.11+ | AI ecosystem, team expectation | — |
| **Pydantic v2** | every contract; JSON schema export for constrained decoding | dataclasses (no validation) |
| **httpx** | Ollama / OpenAI-compatible APIs and Open-Meteo, one client | vendor SDKs (two code paths) |
| **Ollama** (runtime, not a pip dependency) | local open models, JSON-schema output, embeddings, one install | vLLM (GPU server, too heavy for a laptop) |
| **pypdf** | pure-Python PDF text extraction, permissive license | PyMuPDF (better extraction but AGPL; acceptable later if extraction quality hurts) |
| **python-docx** | `.docx` is very likely in an unseen folder | — |
| **rank-bm25** (or a 40-line BM25 you write) | lexical retrieval for identifiers and codes | Elasticsearch |
| **numpy** | cosine similarity over a few thousand vectors | FAISS, Chroma, pgvector (unnecessary at this scale and harder to inspect) |
| Embeddings via Ollama (`nomic-embed-text` or similar) | avoids installing torch / sentence-transformers | sentence-transformers (about 2 GB of dependencies) |
| **Jinja2** | prompt templates as committed `.md` files with loops and conditionals | f-strings in code (prompts hidden in code) |
| **typer** (+ rich, optional) | CLI with interactive prompts | — |
| **pytest** | tests, with a `FakeLLM` for deterministic pipeline tests | — |
| FastAPI + uvicorn | *later*: thin API for the UI | — |
| Next.js + TS + Tailwind | *last*: run viewer and chat | Streamlit (cheaper; acceptable fallback if time is short) |

**Not used: LangChain, LlamaIndex, DSPy, CrewAI or other agent frameworks.** The assignment evaluates *your* orchestration, prompt design and eval logic. A framework hides exactly the parts the reviewers want to inspect, and makes "explain this line" questions harder to answer. Also not used: databases, Redis, Celery or Docker for the core. The run directory is the persistence layer.

**Model choice** is decided by milestone 0 measurements. Candidates: a 7–8B instruct model with reliable JSON-schema output for the agent and generator, and a different-family model of similar size for the judge, if RAM allows. Record the exact tags in the manifest.

---

## 13. Implementation roadmap

Core requirements first. Each milestone ends with green tests and a committed artifact.

| # | Objective | Files / modules | Acceptance criteria | Tests | Evidence |
|---|---|---|---|---|---|
| **M0** | Foundations + model feasibility | `pyproject.toml`, `forgeai/config.py`, `llm/{client,structured,cache,log}.py`, `cli.py doctor`, `scripts/bench_llm.py` | `forgeai doctor` passes; a structured call returns a valid Pydantic object on ≥95% of 50 benchmark calls; latency per call measured for 2–3 candidate models | FakeLLM; retry-on-invalid-JSON; cache key correctness | `docs/model_benchmark.md` with numbers and the chosen models |
| **M1** | Ingestion, inventory, chunking, index | `ingest/{loaders,inventory,chunking}.py`, `retrieval/{bm25,embed,hybrid,index}.py` | Any folder → inventory + chunks + index; bad files recorded, not fatal | Fixtures: pdf, scanned-like pdf, docx, csv (`;`, BOM), empty folder, nested dirs; retrieval sanity (a known chunk is found) | `01_inspection/*` for a fixture folder |
| **M2** | Walking skeleton: schemas, run store, state machine end to end with stub stages | `schemas/*`, `store/run_store.py`, `pipeline/{state,orchestrator}.py` | `forgeai forge --fake-llm` produces the full run directory tree; resume works | State-transition tests; atomic writes; every terminal state writes a report | A complete (stubbed) `runs/` tree |
| **M3** | Intake + clarification (R1) | `factory/intake.py`, `prompts/intake_*.md` | ≤5 questions enforced in code; 3 modes work; requirements have IDs | Unattended mode never blocks; answers-file mode; question cap | `02_intake/*` on 2 rehearsal folders |
| **M4** | Groundability guard (R2) | `factory/groundability.py`, `prompts/groundability.md` | A planted gap is flagged; scope narrowed or halted per the rules; tool-supported topics recognized | Fixture with a planted gap; all-unsupported → HALTED with report | `03_groundability/*` |
| **M5** | Tools + agent generator + generic runtime + chat (R3, R8) | `tools/*`, `factory/{generator,tool_selection}.py`, `runtime/agent.py`, `cli.py chat` | Valid relocatable `agent_v0.json`; `forgeai chat` answers with citations; tool loop bounded | Tool unit tests (safe calculator, CSV edge cases, weather offline); tool-attachment matrix; runtime contract parsing | `04_agent/*`; a chat transcript |
| **M6** | Eval generator (R4) | `evals/{generator,validator,sampling}.py`, `prompts/eval_*.md` | ≥20 valid cases across all categories; facts validated against sources; frozen hash; dev/held-out split | Fact-in-source validator; single-doc corpus → multi-doc "not applicable"; dedupe | `05_evals/*` |
| **M7** | Judge + controls (R5) | `judge/{deterministic,llm_judge,scorer}.py`, `prompts/judge_*.md` | Every check recorded with its method; negative control scores low; positive control passes | Deterministic check unit tests; judge parse failure → `error` | `06_iterations/iter_0/*`, `07_controls/*` |
| **M8** | Diagnosis + targeted optimizer (R6) | `optimize/{diagnose,actions,optimizer,leakage}.py` | Rule tree classifies every failure; actions limited to the allowed fields; leakage guard; revert on regression; ≤3 iterations | Rule tree table tests; leakage guard rejects a pasted question; field whitelist enforced | `iter_1..3/actions.json` + diffs |
| **M9** | Selection + honest report (R7) | `report/{scorecard,report}.py` | Best version chosen by rule; held-out run once; report rebuildable from artifacts | Report numbers equal recomputed numbers; 100% triggers warning | `08_report/*` |
| **M10** | Demos + unseen rehearsal (R9) | `demos/{hr_policy,spares_procurement}/`, `demos/*/synthesis_prompts/` | Both demos committed in full; 3+ rehearsal folders run unattended without code changes; run time within budget | Full-pipeline smoke test (FakeLLM) in CI | `runs/demo_hr_*`, `runs/demo_spares_*`, a rehearsal log |
| M11 | FastAPI adapter | `api/` | Start run, stream events, read artifacts, chat | API tests | — |
| M12 | Next.js run viewer + chat | `web/` | View any run, step through iterations, chat | — | screenshots |
| S* | Stretch: human checkpoint (cheap, after M3), budget/early stop (cheap, after M8), prompt tournament, regression mode, human baseline | — | — | — | — |

---

## 14. Interview defensibility

| Decision | Likely interviewer question |
|---|---|
| Deterministic gates around LLM proposals | "Which parts of your pipeline would still be correct if the LLM returned garbage?" |
| Groundability via retrieval evidence | "How do you know a topic is unsupported, and not just badly retrieved?" |
| Unattended clarification via logged assumptions | "If nobody answers your questions, isn't the intake step pointless?" |
| Fixed output contract with a `refused` flag | "Why trust the model's own refusal flag? Couldn't it lie?" |
| Judge layering + controls | "How do you know your judge works? What's its error rate?" |
| Per-fact binary judging | "Why not score answers 1–10?" |
| Same model family generating evals and being judged | "Isn't the model grading its own homework?" |
| Dev/held-out split | "With 20 cases and 3 iterations, aren't you just overfitting the eval set?" |
| Rule-based diagnosis | "How do you distinguish a retrieval miss from a hallucination for a given failure?" |
| Allowed-field optimizer + leakage guard | "What stops your optimizer from cheating?" |
| Keep best, not last; revert on regression | "What if iteration 2 fixes 3 cases and breaks 4?" |
| Hybrid BM25 + dense, no vector DB | "Why not Pinecone or Chroma?" "Why hybrid?" |
| No LangChain | "Why reinvent the wheel?" |
| Tool deny-by-default | "How would you prove the HR agent can't get a weather tool?" |
| Small local model | "What changes if we give you GPT-4? What breaks if we give you a 3B model?" |
| One runtime for eval and chat | "How do you know the agent you shipped is the one you evaluated?" |
| Honest 78% | "Walk me through the cases that still fail and why you didn't fix them." |

---

## A. Recommended repository structure

```
ForgeAI/
├── README.md                     how to run, design summary, iteration-count interpretation, limitations
├── pyproject.toml
├── forgeai.toml                  default config (models, thresholds, quotas) — one place for constants
├── docs/
│   ├── ARCHITECTURE.md           this document
│   └── model_benchmark.md
├── forgeai/
│   ├── cli.py                    doctor | forge | chat | eval | report | resume
│   ├── config.py
│   ├── schemas/                  requirements.py agent.py evals.py results.py run.py
│   ├── llm/                      client.py structured.py cache.py calllog.py fake.py
│   ├── prompts/                  *.md (intake, groundability, generator, eval_*, judge_*, optimizer_*)
│   ├── ingest/                   loaders.py inventory.py chunking.py
│   ├── retrieval/                bm25.py embed.py hybrid.py index.py
│   ├── tools/                    registry.py csv_lookup.py calculator.py current_date.py weather.py
│   ├── factory/                  intake.py groundability.py generator.py tool_selection.py
│   ├── runtime/                  agent.py   (single runner for eval + chat)
│   ├── evals/                    sampling.py generator.py validator.py executor.py
│   ├── judge/                    deterministic.py llm_judge.py scorer.py controls.py
│   ├── optimize/                 diagnose.py actions.py optimizer.py leakage.py
│   ├── pipeline/                 state.py orchestrator.py
│   ├── store/                    run_store.py hashing.py
│   └── report/                   scorecard.py report.py
├── demos/
│   ├── hr_policy/                brief.md  docs/  synthesis_prompts/  answers.yaml
│   └── spares_procurement/       brief.md  docs/  synthesis_prompts/  answers.yaml
├── rehearsal/                    unseen-style folders (never tuned on)
├── runs/                         committed demo runs
├── tests/                        unit/ integration/ fixtures/
├── api/                          (M11)
└── web/                          (M12)
```

## B. Major architectural risks

1. **Small-model unreliability for structured output** → constrained decoding, retries, typed fallbacks; measured in M0.
2. **Runtime for a live review** → benchmark early, cache, fast profile, resume.
3. **Eval circularity**: the same model writes the questions, answers them, and judges them → source-span validation, deterministic checks, a different judge family, controls, held-out split, calibration.
4. **Silent overfitting by the optimizer** → leakage guard, allowed fields, held-out score.
5. **Groundability false negatives and positives**: retrieval quality limits the guard → show evidence, use partial status, never block on a single weak signal.
6. **Document extraction quality** (tables in PDFs, scans) → inventory warnings, honest limitations.
7. **Scope creep into UI** before the core works → roadmap order is enforced.
8. **Demo overfitting**: tuning thresholds until the demos look good → rehearsal folders, one config file, no domain words in code.

## C. First milestone to execute: M0, foundations and model feasibility

The choice of model determines almost every other decision: how many retries, whether a separate judge model is affordable, context budgets, and run time. So M0 must produce a **measured** answer before more design work happens:
- Package skeleton, config loading, `LLMClient` (Ollama + OpenAI-compatible), structured output with Pydantic validation and retry-with-error, a content-hash cache, and `llm_calls.jsonl` logging.
- `forgeai doctor`.
- A benchmark script: 50 structured-extraction calls per candidate model, measuring JSON validity rate, p50/p95 latency and tokens/sec, followed by a projected per-run time.
- A `FakeLLM` so every later milestone's tests run without a model.

Exit criteria: models chosen with numbers in `docs/model_benchmark.md`, and a projected full-run time that fits a review session (target under 20 minutes; otherwise adjust quotas or profile).

## D. Do NOT build yet

- Next.js UI, FastAPI server, auth, hosting, Docker.
- Any agent or RAG framework (LangChain, LlamaIndex, DSPy), vector databases, Postgres, queues.
- OCR, multi-modal input, `.pptx`/`.xlsx` beyond a recorded "unsupported" status, unless rehearsals show they are needed.
- Multi-turn memory in generated agents. Evals are single-turn; the chat runner can keep a simple history.
- Prompt tournament, regression mode, human baseline, token budgets: all stretch, after M10.
- A plugin system for tools, or more than 4 tools.
- Streaming responses, concurrency beyond a simple bounded pool, a prompt-versioning UI.
- LLM-written numbers anywhere in reports.
