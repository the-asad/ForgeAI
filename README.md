# ForgeAI: the agent that builds agents

ForgeAI is **not a chatbot**. It is a factory. Give it a one-paragraph brief and a folder of documents, and it runs unattended:

1. interviews the requester (at most 5 clarifying questions) and writes structured requirements,
2. checks that the documents can actually support each requested topic (the **groundability guard**),
3. generates a **declarative agent definition**: system prompt, retrieval parameters, tools selected deny-by-default, and an output contract,
4. **auto-generates an eval suite** (20+ cases) from the documents and validates each case against its source,
5. runs the agent, **judges** every case with deterministic checks plus a focused LLM judge,
6. classifies every failure (retrieval miss / prompt defect / hallucination / wrong refusal) and applies **targeted fixes** (at most 3 iterations), keeping only changes that help,
7. writes an **honest report**: scorecards, every change with its before/after score, and what still fails and why.

The output agent is plain JSON. A generic runner (`forgeai chat`, or the API) loads any produced definition. The evaluator uses **the same runtime code**, so the agent that ships is the agent that was evaluated.

> Design reference: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) (the full analysis this implementation simplifies).

---

## Architecture

```mermaid
flowchart TD
    B[brief.md] --> I
    D[documents folder<br/>pdf · md · txt · csv · docx · html] --> INS[Document inspection<br/><i>deterministic</i>: inventory, hashing,<br/>text extraction, chunking]
    INS --> I[Intake interviewer<br/><i>LLM</i>: ≤5 questions → answers / logged assumptions<br/><i>code</i>: hard cap, ids]
    I --> REQ[(requirements.json)]
    REQ --> TS[Tool selection<br/><i>deterministic</i>, deny-by-default:<br/>capability ↔ topic id ↔ precondition]
    REQ --> G[Groundability guard<br/><i>BM25 evidence per topic</i> + one batched LLM decision<br/>unsupported → moved to must-refuse / halt]
    TS --> G
    G --> GEN[Agent generator<br/><i>LLM</i>: prompt sections · <i>code</i>: retrieval params,<br/>tools, output contract]
    GEN --> A0[(agent_v0.json)]
    A0 --> EG[Eval generator<br/><i>code</i> samples passages & doc pairs · <i>LLM</i> writes cases<br/><i>code</i> validates facts verbatim in source · freeze + sha256]
    EG --> S[(eval_suite.json, frozen)]
    S --> RUN
    A0 --> RUN[Generic agent runtime<br/>BM25 retrieve → LLM under output contract → bounded tool loop<br/><b>same code as forgeai chat</b>]
    RUN --> J[Judge<br/><i>deterministic</i>: contract, refusal, citations, source retrieved, exact facts, tool used<br/><i>LLM, other model family</i>: per-fact yes/no + unsupported claims]
    J --> DG[Diagnosis<br/><i>deterministic rule tree</i> → 4 categories]
    DG --> OPT{Optimizer<br/>iteration ≤ 3}
    OPT -- targeted change to whitelisted field only --> RUN
    OPT -- done / no action left --> REP[Report<br/>numbers computed in Python from artifacts]
    REP --> F[(final_agent.json + final_report.md)]
    F --> CHAT[forgeai chat / POST /agents/id/chat]

    subgraph LLM layer
      L1[LLM.json&#40;schema&#41;<br/>JSON mode + Pydantic + retry] --> P1[Gemini primary]
      L1 -.provider failure only.-> P2[Groq fallback]
    end
```

**Principle: the LLM proposes, Python decides.** Anything that is counted, gated or reported as a number is computed in code: the question cap, tool selection, fact validation, citation checks, failure classification, the field whitelist, scores and the report.

| Module | Responsibility |
|---|---|
| `forgeai/settings.py` | YAML config + secrets from env/.env (SecretStr, redaction, hard limits validated) |
| `forgeai/llm.py` | Provider-agnostic structured-output client: Gemini primary, Groq fallback, content-hash cache, safe call log |
| `forgeai/documents.py` | Loaders, inventory (status per file), paragraph/row-aware chunking |
| `forgeai/retrieval.py` | ~60-line BM25 (no vector DB, every score explainable) |
| `forgeai/tools.py` | The 4-tool registry + deny-by-default selection |
| `forgeai/factory.py` | Intake, groundability guard, agent generator |
| `forgeai/evals.py` | Eval generation + source validation + freezing |
| `forgeai/runtime.py` | **The** generic agent runtime (evals + chat + API) |
| `forgeai/judge.py` | Suite execution, hybrid judge, diagnosis rule tree, scorecards |
| `forgeai/optimizer.py` | Targeted actions, field whitelist, leakage guard |
| `forgeai/pipeline.py` | Orchestrator: runs every stage and writes the artifacts |
| `forgeai/report.py` | Final report from stored artifacts only |
| `forgeai/cli.py`, `forgeai/api.py` | Thin adapters (no business logic) |
| `forgeai/prompts/*.md` | **All LLM prompts, committed**, including the eval-generation prompts |

---

## Setup

Requires Python ≥ 3.11.

```bash
uv venv -p 3.12 .venv && uv pip install -p .venv -e '.[dev]'
```

```bash
cp .env.example .env
```

Then put your keys in `.env`, which git ignores: `GEMINI_API_KEY` (primary) and, optionally, `GROQ_API_KEY` (fallback and judge).

```bash
.venv/bin/forgeai doctor
```

Non-secret settings (models, chunking, `top_k`, limits) live in [`config/settings.yaml`](config/settings.yaml). The defaults are **Gemini `gemini-3.5-flash-lite`** for the factory and agent, and **Groq `openai/gpt-oss-20b`** (open-weight, a different model family) for the semantic judge, which limits self-preference. For ordinary generation and agent calls, fallback to the other provider happens only on rate limits, 5xx errors or an unavailable model. It never happens because our own output was invalid. **Judge calls never fall back to the provider that wrote the answer**: see *Judge-independence policy* below. Keys are never printed, logged or written to artifacts.

## How to run

```bash
# Build an agent, unattended: clarifying questions are answered with recorded assumptions
.venv/bin/forgeai build --brief path/to/brief.md --docs path/to/folder --unattended
```

```bash
# Interactive intake (CLI dialogue, at most 5 questions)
.venv/bin/forgeai build --brief path/to/brief.md --docs path/to/folder
```

```bash
# Pre-recorded answers (JSON list, or {question: answer})
.venv/bin/forgeai build --brief brief.md --docs folder --answers answers.json
```

```bash
# Chat with any generated agent (same runtime as the evaluator)
.venv/bin/forgeai chat --agent runs/<run_id>/final_agent.json
```

```bash
.venv/bin/forgeai chat --agent runs/<run_id>/final_agent.json -q "How many days of annual leave do I get?"
```

```bash
# Rebuild the report from the stored artifacts
.venv/bin/forgeai report --run runs/<run_id>
```

```bash
# API
.venv/bin/uvicorn forgeai.api:app --port 8000
```

```bash
# Web UI (Next.js + TypeScript + Tailwind): start the API first, then
cd web && npm install && npm run dev
```

Then open http://localhost:3000. The single page lets you enter a brief, upload documents and click **Build Agent**. It shows live pipeline stages, the final score, per-iteration scorecards and optimization actions, groundability, tool decisions and remaining failures, and lets you chat with the generated agent. You can also open any existing run, including the two demos. The API URL can be set with `NEXT_PUBLIC_FORGEAI_API`.

API endpoints: `POST /runs` (multipart `brief` + `files`), `GET /runs`, `GET /runs/{id}`, `GET /runs/{id}/report`, `GET /runs/{id}/artifacts/{path}`, `POST /agents/{id}/chat`.

### The two demos

```bash
.venv/bin/forgeai build --brief demos/hr_policy/brief.md --docs demos/hr_policy/docs --unattended --name hr-policy
```

```bash
.venv/bin/forgeai build --brief demos/spares_procurement/brief.md --docs demos/spares_procurement/docs --unattended --name spares-procurement
```

| | Demo A: HR policy assistant | Demo B: ship-spares procurement assistant |
|---|---|---|
| Corpus | 3 prose policy documents | CSV catalogue (28 parts) + 3 prose terms/policy documents |
| Expected tools | none (deny-by-default) | `csv_lookup` + `calculator` |
| Planted gap | brief asks for a *relocation allowance* that no document covers | brief asks for *live supplier stock* and *placing ERP orders* |
| What it shows | prose retrieval, refusal-heavy scope | structured lookup, arithmetic, exact identifiers |

The demo documents are synthetic. Their synthesis prompts are committed next to them (`demos/*/synthesis_prompt.md`). The complete runs are committed under [`runs/`](runs/).

### Demo results (real runs: Gemini 3.5 Flash-Lite as agent and factory, Groq gpt-oss-20b as judge)

| | [HR policy](runs/20261218-164258_hr-policy/final_report.md) | [Spares procurement](runs/20261218-164857_spares-procurement/final_report.md) |
|---|---|---|
| Groundability | 7 supported, 2 partial; **"relocation allowance" unsupported** → moved to must-refuse | 4 supported, 1 partial; **"live stock levels" and "purchase order placement" unsupported** → refused; ERP ordering listed as an unsupported request |
| Tools | none attached (all 4 rejected with reasons) | `csv_lookup` + `calculator` attached; `current_date` and `weather` rejected |
| Eval suite | 26 valid (11 answerable, 4 ambiguous, 2 multi-doc, 9 out-of-scope); 1 rejected | 31 valid (10 answerable, 8 ambiguous, 2 multi-doc, 8 out-of-scope, 3 tool-required); 2 rejected |
| Baseline → final | 96% → 96% | 94% → 94% |
| Optimization | 1 iteration: `grounding_rules` patch for 1 "hallucination", no gain → **reverted**; then no action left | 2 iterations: `refusal_policy` patch **fixed E14 but regressed E30, E31** → reverted; `answer_rules` patch regressed E31 → reverted |
| LLM calls / time | 65 calls (57 Gemini, 8 Groq, 1 fallback), 6 min | 120 calls (106 Gemini, 14 Groq, 5 fallbacks), 13 min |

**How to read these numbers.** Neither demo improved. This is honest, and it is the behaviour we want: every candidate fix was measured on the full frozen suite, and each one that caused regressions was rolled back rather than kept. What remains:
- **HR E22 is an eval-generation (test-label) defect, not an agent, retrieval or judge failure.** The generator proposed "How many days of bereavement leave…?" as out-of-scope, and the out-of-scope verifier did not catch it, probably because "bereavement" never appears in the documents. The corpus does cover it: the compassionate-leave clause grants 5 days for a close family member and 2 for other relatives. The agent's retrieval ranked that clause first, and the agent answered correctly and cited it. The deterministic `refusal_behavior` check then failed the case, because the frozen label says "refuse". The report's attribution rules flag it as `eval label (suspected)`, and a human review note confirms it. It still counts against the 96%: the suite was frozen before optimization and is not hand-edited.
- **Procurement E14** ("How much do I need to order from Oceanic?") is a deliberately underspecified question. The agent set `refused=true` and asked which part was meant, even though its text mentioned the minimum order value. Under our contract, a refusal flag with the evidence retrieved counts as a `wrong_refusal`.
- **Procurement E29** asked for a part's price and stock. The agent answered from the CSV text retrieved by BM25 instead of calling `csv_lookup`, so the `tool_used` check failed. The answer itself was right.
- **Judge independence caveat (procurement, historical).** Under the router policy in force at the time, Groq rate-limited 2 of 12 judge batches, and the router fell back to Gemini, the agent's family. The current code forbids this (see *Judge-independence policy*). In the final v0 evaluation, this affected 6 of 22 LLM-judged cases (E13, E15–E19, all passed). Each report states this, computed from `logs/llm_calls.jsonl`. HR's 6 judge batches all ran on Groq.
- Scores in the mid-90s suggest **the generated suites are on the easy side**: many questions are paraphrases of a single passage. The report says so. A held-out split and harder adversarial generation are the next improvements.

---

## Run artifacts (the evidence)

```
runs/<run_id>/
├── manifest.json              status, stop reason, settings (no secrets), models, eval-suite sha256, LLM usage, timings
├── events.jsonl               stage-by-stage progress
├── input/brief.md
├── knowledge/                 copy of the documents (makes the agent relocatable)
├── document_inventory.json    every file, with status (ok / empty / suspected_scanned / unsupported / failed)
├── requirements.json          from intake: purpose, scope, audience, tone, must-answer/refuse topics, capabilities,
│                              clarifications (with answered_by: human / answers_file / assumption)
├── groundability.json         per topic: status, evidence chunk ids + scores + snippets, rationale, verdict
├── requirements_final.json    requirements after scope narrowing (unsupported topics moved to must_refuse)
├── tool_selection.json        selected AND rejected tools, with reasons
├── agent_v0.json              generated declarative agent
├── eval_suite.json            frozen suite: cases, provenance, rejected cases + reasons, coverage
├── iterations/
│   ├── iter_0/  agent.json results.json diagnoses.json scorecard.json
│   └── iter_N/  action.json (what changed, why, cases addressed, before/after score, fixed, regressed, kept/reverted)
│                agent.json results.json diagnoses.json scorecard.json
├── final_agent.json           best version (not necessarily the last)
├── final_report.md            includes version lineage and per-failure attribution (agent / retrieval / judge / eval label)
├── review_notes.json          optional post-run human notes; rendered in the report, never used in scoring
└── logs/llm_calls.jsonl       every LLM call: role, provider, model, fallback, latency, tokens, prompt/response (redacted)
```

---

## How the judge works

Each case gets a list of named checks, and every check records its method (`deterministic` or `llm`) and its evidence:

| Check | Method |
|---|---|
| `contract_valid`: the output parsed and holds an answer or a refusal | deterministic |
| `refusal_behavior`: the `refused` flag matches the expected behavior | deterministic |
| `citations_valid`: the cited ids are among the *retrieved* chunk ids (no invented citations) and at least one is given | deterministic |
| `source_retrieved`: the expected document's evidence is in the top-k (checked by text, so it survives re-chunking) | deterministic |
| `facts_exact`: normalised substring / numeric match of each key fact | deterministic |
| `tool_used`: the expected tool was called | deterministic |
| `facts_semantic`: one **yes/no per remaining fact**, with a quote from the answer | LLM |
| `grounded`: a list of answer claims **not supported by the retrieved context or tool results** | LLM |

A case passes only if every applicable check passes. The rule is fixed code. Judge failures count as `error` and never as `pass`. Errors stay in the denominator.

**Defences against known judge biases:**
- **Self-preference:** the judge runs on a different model family (Groq gpt-oss-20b) from the agent (Gemini), never sees which agent version it is grading, and grades against expected facts extracted from the source, not "is this a good answer". This is enforced by the judge-independence policy below.
- **Verbosity bias:** there is no holistic score. Every extra claim in a longer answer must be supported, so padding is penalised rather than rewarded.
- **Position bias:** each answer is graded alone. There is no pairwise comparison and no ordering effect.
- **False success:** deterministic checks override the LLM. Unverifiable eval facts are rejected at generation time. A 100% score triggers a warning in the report.

### Judge-independence policy (independence over availability)

Every agent answer records the providers that produced it (`AgentResponse.generated_by`). Semantic-judge calls (`route="judge"`) may use only `judge.provider` plus any `judge.independent_fallbacks` (none are configured), **minus the providers that generated the answers in that batch**. The judge route has no generic fallback. If no independent judge can serve a batch (rate limit, 5xx, unavailable model, or none configured), `JudgeUnavailable` is raised and:

1. all deterministic checks still run and are recorded;
2. the semantic check is recorded as `llm_judge: independent_judge_unavailable: …`, and it is never turned into a pass;
3. if a deterministic check failed, the case fails on that evidence; otherwise its verdict is `error`, and it stays in the denominator as not passed;
4. the scorecard counts it (`independent_judge_unavailable`), and the report headline, the attribution column and the judge-independence line show it.

This also covers the reverse case. An answer that Groq wrote (agent fallback) is never judged by Groq. Ordinary calls keep the Gemini → Groq fallback. Factory-side checks that do not grade agent answers, such as out-of-scope candidate verification, use `route="verify"`: judge provider first, with normal fallback. Settings: `judge.require_independence: true` (the default) and `judge.independent_fallbacks: []` in `config/settings.yaml`. Tests: `tests/test_judge_independence.py`.

**History.** The committed demo runs predate this policy. In the procurement run, Groq rate-limited 2 judge batches, and the old router let Gemini judge them, including 6 cases (E13, E15–E19) of the final v0 evaluation. Those runs are left as they happened: their scores, results and call logs are unchanged, and their reports and review notes still disclose the same-family judging. Those six judgments were not independent, and the new policy does not change that after the fact.

## How the eval suite is generated

All prompts are in `forgeai/prompts/eval_*.md`, and the process takes 2–4 batched LLM calls:
- **Answerable and ambiguous:** Python samples passages stratified across documents (tables are capped so prose isn't crowded out). The LLM writes a question and key facts copied *verbatim* from each passage, plus colloquial rewrites for some. Python keeps only the facts it finds in the source text.
- **Multi-document:** Python picks the most lexically related passage pairs from *different* documents. A case is kept only if it has a verified fact from **both**.
- **Out-of-scope:** generated from must-refuse topics, topics the groundability guard found unsupported, and near-miss same-domain questions.
- **Tool-required** (only when tools are attached): for the calculator, the operands must appear verbatim in the source, and **the expected answer is computed by our own calculator, not the LLM**.
- If fewer than 20 valid cases remain, bounded top-up rounds run. The suite is then frozen, its sha256 goes into the manifest, and it is checked after every optimization iteration.

## How optimization works

1. **Diagnosis:** a deterministic rule tree assigns each failure to exactly one category, using retrieval evidence and judge output.
   - Answered a must-refuse question → `hallucination`
   - Refused, and the evidence was *not* retrieved → `retrieval_miss` (the agent behaved correctly given its context)
   - Refused although the evidence was retrieved → `wrong_refusal`
   - Unsupported claims → `hallucination`
   - Evidence not retrieved → `retrieval_miss`
   - Otherwise (missing facts, bad citations, unused tool) → `prompt_defect`
2. **Target:** the category with the highest severity-weighted count (hallucination > wrong refusal > retrieval miss > prompt defect).
3. **Targeted change:** each category may modify **only** its whitelisted fields, enforced by `apply_change`, which diffs the whole definition:

   | Category | May change |
   |---|---|
   | retrieval_miss | `retrieval.top_k`, `retrieval.chunk_size`, `retrieval.chunk_overlap` (deterministic parameter steps) |
   | prompt_defect | `prompt.answer_rules` (or `prompt.tool_guidance`) |
   | hallucination | `prompt.grounding_rules` |
   | wrong_refusal | `prompt.refusal_policy` |

   Prompt patches are written by the LLM from **abstracted failure patterns** (no eval questions or answers), and a **leakage guard** rejects any patch that copies eval-question 5-grams or multi-word key facts. The tool set, output contract, eval suite, judge and requirements can never be changed.
4. **Re-evaluate the full suite.** Record the score before and after, plus fixed and regressed cases. Keep the change only if it helps; otherwise **revert** it and log it. The final agent is the *best* version.
5. Stop after 3 iterations, or earlier when nothing fails or no applicable action remains.

---

## Handling an unseen brief and folder

- No domain logic: grep the core for demo words and you'll find none. Tools are chosen from structural signals (declared capability → existing topic id → precondition such as "a tabular file exists").
- Mixed folders: unsupported, empty, corrupt and scanned files are recorded in the inventory, not fatal. Hidden files are skipped. CSV delimiter and encoding are sniffed.
- Small corpora: several questions per passage, and multi-document cases are reported as not applicable when there is a single document.
- Unattended by default when stdin is not a TTY. Every assumption is recorded and shown in the report.
- A brief the documents can't support: unsupported topics move to must-refuse. If too little is supported, the run **halts with a report** instead of building an agent that would hallucinate.
- Provider hiccups: JSON-mode retry with the validation error fed back, Gemini → Groq fallback on provider failures, per-case errors recorded as `error`.

## Tests

```bash
.venv/bin/pytest -q
```

Network-free tests (a scripted `FakeLLM` drives the full pipeline on a tiny library fixture and on an unseen university-course fixture) cover:
- the clarification cap (≤5) and unattended mode,
- an unsupported topic being flagged and moved to refuse,
- irrelevant tools being rejected (deny-by-default, preconditions),
- an eval suite of ≥20 validated cases (unverifiable facts dropped),
- iterations bounded by 3 and the suite frozen (hash check),
- optimizer field whitelist and forbidden changes,
- the leakage guard,
- the final agent reloading in the generic runtime,
- secret masking and config hard limits,
- the safe calculator,
- a generic smoke test on an unseen domain (`tests/test_unseen_domain.py`, FakeLLM; this is not a third real demo),
- the judge-independence policy (`tests/test_judge_independence.py`): Groq judges when available; Gemini never judges its own answers; an unavailable independent judge gives `independent_judge_unavailable`, never a pass; deterministic checks still run; ordinary calls keep their fallback; historical demo evidence is byte-identical,
- the artifact validator on the committed demo runs, the version relabel script (results byte-identical), and failure attribution.

Artifact validation (no LLM calls) re-checks every stored run against the Pydantic contracts and the optimization rules: suite hash unchanged, ≤3 iterations, only the four failure categories, only whitelisted fields changed, regressions reverted, final = best version.

```bash
.venv/bin/python scripts/validate_runs.py runs/20261218-164258_hr-policy runs/20261218-164857_spares-procurement
```

## Known limitations

- Retrieval is lexical BM25 only. Paraphrases with no shared vocabulary can be missed; this is the main source of `retrieval_miss`.
- The eval suite, agent and judge are all LLM-generated. The judge has not been calibrated against human labels, and the suite has no held-out split, so the final score can be optimistic.
- The optimizer makes one change per iteration, and only within whitelisted fields. Some failures (e.g. weak multi-hop reasoning) have no targeted fix and are reported as remaining.
- No OCR. Scanned PDFs are flagged and skipped. `.xlsx` and `.pptx` are not supported.
- Free-tier rate limits make a run take several minutes. The content-hash cache makes re-runs of identical calls free.
- Not built (by design, for the deadline): prompt tournament, regression mode, human checkpoint, hosting, held-out eval split, judge calibration against human labels.
