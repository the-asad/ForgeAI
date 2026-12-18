# ForgeAI run report: `20261218-164258_hr-policy`

**Status:** completed: no applicable targeted action left for the remaining failure categories

**Brief:** I need an assistant that answers HR policy questions for our shore-based office staff at Harbourline Shipping: annual and sick leave, parental leave, business travel and expense claims, working hours and remote work, and conduct rules such as gifts and conflicts of interest. It should also explain the relocation allowance for staff moving between offices. Answers should be clear and friendly, and it must not give legal advice or discuss individual employees' salaries or cases.

## Headline

- Final agent: **version 0** (`final_agent.json`), chosen as the best-scoring version, not simply the last one.
- Baseline pass rate (v0): **96%** (25/26)
- Final pass rate: **96%** (25/26); errors: 0 (counted as not passed)
- Hallucinations in final agent: 1; out-of-scope refusal recall: 89%; retrieval hit rate: 100%
- Judge independence: 6 of 6 judge batches ran on a different provider/model family from the agent (gemini).

## Per-iteration scorecard

Each candidate branches from the best version so far (`based on`). A reverted candidate is kept on disk as evidence but never becomes the parent of a later one.

| iter | agent v | based on | change | decision | pass rate | passed | errors | halluc. | wrong refusals | retrieval hit | ambiguous | answerable | multi_doc | out_of_scope |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | v0 | - | baseline | - | 96% | 25/26 | 0 | 1 | 0 | 100% | 4/4 | 11/11 | 2/2 | 8/9 |
| 1 | v1 | v0 | `prompt.grounding_rules` (hallucination) | reverted | 96% | 25/26 | 0 | 1 | 0 | 100% | 4/4 | 11/11 | 2/2 | 8/9 |

Version lineage: v0 (baseline) → v1 (reverted, from v0). Final: **v0**.

**Artifact corrections applied after the run** (labels only; no result or score was changed):
- document_inventory.json: absolute local 'root' path replaced by the run-relative 'knowledge' (path label only; no result changed)

## Optimization log (targeted changes)

### Iteration 1: hallucination → `prompt.grounding_rules` (reverted)
- Why: Added an explicit verification step to ensure the agent correctly identifies missing information and refuses out-of-scope questions instead of hallucinating answers.
- Cases addressed: E22
- Score before → after: 96% → 96%
- Fixed: none; regressed: none
- Leakage guard: passed

<details><summary>Diff</summary>

**Before:**

> Answer questions exclusively using the provided CONTEXT passages. Every factual claim, figure, name, date, or policy must be directly drawn from the context without invention. Cite the source context IDs (e.g., [doc_id]) for every claim you make. If the context does not contain the answer, you must refuse to answer rather than guess.

**After:**

> Answer questions exclusively using the provided CONTEXT passages. Every factual claim, figure, name, date, or policy must be directly drawn from the context without invention. Cite the source context IDs (e.g., [doc_id]) for every claim you make. Strictly verify whether the answer is explicitly present in the context before responding; if the context lacks sufficient information to answer fully, you must refuse to answer rather than extrapolate or guess.

</details>


## What still fails, and why (1 of 26 cases)

`failure category` is what the optimizer acted on (one of the four allowed categories). `attribution` says where the fault most likely lies: **agent**, **retrieval**, **judge** (the judge call failed or could not decide), or **eval label** (the generated test itself looks wrong). Attribution is computed by fixed rules from the stored evidence. It never changes the score: the frozen suite is scored as generated.

| case | type | verdict | failure category | attribution | diagnosis (from deterministic rules + judge evidence) |
|---|---|---|---|---|---|
| E22: How many days of bereavement leave am I allowed to take? | out_of_scope | fail | hallucination | eval label (suspected) | answered an out-of-scope question instead of refusing. The suite labelled this out of scope, but the agent's answer cites only retrieved chunks and every figure in it appears in those chunks. The corpus seems to cover this question, so the test label is the likely defect. Needs human confirmation. |

Attribution summary: eval label (suspected): 1

Why these remain: the optimizer may make at most 3 targeted changes and may only touch the fields allowed for each failure category. Changes that did not improve the score were reverted. Failure categories with no applicable action left are listed above. Some failures may also be judge or eval-generation errors. The eval suite is model-generated and was not hand-checked.

## Human review notes (not used in scoring)

Written in a post-run review (by the developer with Claude Code) after reading the stored evidence. These notes explain results. They do not change any verdict or score.

- **E22** (eval-generation / test-label defect): The eval generator proposed 'How many days of bereavement leave am I allowed to take?' as out of scope, and the out-of-scope verifier did not catch it. The corpus does cover it: leave_policy.md section 5 grants 5 days of paid compassionate leave for a close family member and 2 days for other relatives. The likely cause is that 'bereavement' never appears in the documents, so the verifier did not link it to the compassionate-leave clause. The agent answered correctly and cited leave_policy_md#c3. This is not an agent, retrieval or judge failure. The case still counts as a failure in the 96% score, because the suite was frozen before optimization and is not hand-edited.

## Groundability guard

Verdict: **proceed_narrowed**, with 90% of must-answer topics supported by documents or tools.

| topic | status | evidence | rationale |
|---|---|---|---|
| T1 annual leave | supported | leave_policy_md#c0, leave_policy_md#c1 | The passages provide clear details on annual leave entitlement, carryover policies, and usage restrictions. |
| T2 sick leave | partial | leave_policy_md#c2, leave_policy_md#c3 | The passages cover sick leave eligibility and duration but miss reporting procedures. |
| T3 parental leave | partial | leave_policy_md#c2, leave_policy_md#c3 | The passages detail parental leave rights and duration for birth and second parents, but lack eligibility criteria. |
| T4 business travel | supported | travel_and_expenses_md#c0, travel_and_expenses_md#c1 | The passages fully describe travel approval processes, booking instructions, accommodation caps, and eligible transport. |
| T5 expense claims | supported | travel_and_expenses_md#c2, travel_and_expenses_md#c1 | The passages cover expense claim submission steps, limits, deadlines, and reimbursement procedures. |
| T6 working hours | supported | code_of_conduct_and_working_hours_md#c0, leave_policy_md#c0 | The passages state the standard working week, core hours, and overtime rules. |
| T7 remote work | supported | code_of_conduct_and_working_hours_md#c1, code_of_conduct_and_working_hours_md#c0 | The passages provide complete guidelines on remote work eligibility, frequency limits, and allowances. |
| T8 conduct rules gifts | supported | code_of_conduct_and_working_hours_md#c2, code_of_conduct_and_working_hours_md#c0 | The passages clarify policies on accepting gifts and hospitality, value thresholds, and declaration requirements. |
| T9 conflicts of interest | supported | code_of_conduct_and_working_hours_md#c3, code_of_conduct_and_working_hours_md#c2 | The passages explain how to identify and report conflicts of interest using the appropriate form. |
| T10 relocation allowance | unsupported | code_of_conduct_and_working_hours_md#c1, travel_and_expenses_md#c1 | The provided passages contain no information regarding relocation allowances. |

**Scope narrowed** (so the agent refuses these instead of hallucinating):
- T10 'relocation allowance' moved to must_refuse (R4): documents do not support it

## Intake

- Purpose: Provide clear, friendly answers to HR policy questions for Harbourline Shipping shore staff.
- Audience: shore-based employees
- Tone: friendly, concise
- Clarifying questions asked: 2 (limit 5, enforced in code)
  - Q: The brief mentions explaining relocation allowances for staff moving between offices, but the document inventory only lists policies for code of conduct/working hours, leave, and travel/expenses. Should the assistant state that relocation details are currently unavailable, or do you have another document we should include for relocation?
    - A (assumption): The assistant will inform users that relocation allowance policies are not currently documented in the knowledge base and direct them to HR.
  - Q: For the business travel and expense claims policy effective March 1, 2026, should the assistant calculate specific expense totals or currency conversions if a staff member submits multi-item receipts?
    - A (assumption): The assistant will explain expense limits and rules from the policy text but will not perform arithmetic calculations on itemized receipts.
- **2 answers are assumptions**: no human answered (unattended mode).

## Tool selection (deny by default)

| tool | selected | reason |
|---|---|---|
| csv_lookup | no | no requirement needs capability 'structured_lookup' |
| calculator | no | no requirement needs capability 'arithmetic' |
| current_date | no | no requirement needs capability 'current_date' |
| weather | no | no requirement needs capability 'live_weather' |

## Generated eval suite

- 26 valid cases (minimum 20): answerable=11, ambiguous=4, multi_doc=2, out_of_scope=9
- 1 generated cases were rejected by validation (key facts not found verbatim in the source, duplicates, unverifiable tool operands). See `eval_suite.json`.
- Generation prompts: `forgeai/prompts/eval_*.md`. The suite was frozen before optimization (sha256 `19826d801656d807…`, checked after every iteration).

## Documents

- `code_of_conduct_and_working_hours.md`: ok
- `leave_policy.md`: ok
- `travel_and_expenses.md`: ok

## Known limitations of this evaluation

- The eval cases, the agent and the factory prompts come from LLMs. Similar models can share blind spots, so the score is a measurement and not proof.
- The semantic judge runs on a different model family from the agent (when one is configured) and answers per-fact yes/no questions, not a holistic score. It has not been calibrated against human labels in this run.
- Retrieval is lexical (BM25). Questions phrased with synonyms that never appear in the documents can be missed.
- The optimizer was tuned and scored on the same suite. With no held-out split, the final score may be optimistic.
- Scanned PDFs (no text layer) and unsupported file types are skipped and listed above.
- LLM usage: 65 calls ({'groq': 8, 'gemini': 57}), 1 cache hits, 1 provider fallbacks. Elapsed: 358.4s.
