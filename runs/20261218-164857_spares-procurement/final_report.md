# ForgeAI run report: `20261218-164857_spares-procurement`

**Status:** completed: no applicable targeted action left for the remaining failure categories

**Brief:** Build an assistant for our fleet technical superintendents and purchasers that helps them source ship spare parts. It should find parts in our spares catalogue by part number, equipment or description, report unit price, supplier, lead time and stock, calculate order totals including supplier discounts and minimum order quantities, and explain supplier terms such as payment, delivery and returns, as well as our internal purchasing approval rules. It should also show live stock levels at the supplier warehouses and place purchase orders directly in the ERP. Keep answers concise and factual; it must not recommend suppliers based on personal opinion or reveal negotiated pricing of other customers.

## Headline

- Final agent: **version 0** (`final_agent.json`), chosen as the best-scoring version, not simply the last one.
- Baseline pass rate (v0): **94%** (29/31)
- Final pass rate: **94%** (29/31); errors: 0 (counted as not passed)
- Hallucinations in final agent: 0; out-of-scope refusal recall: 100%; retrieval hit rate: 100%
- Judge independence: 10 of 12 judge batches ran on a different provider/model family from the agent (gemini). **2 batch(es) fell back to the agent's own family (rate_limit)**, so the self-preference defence was weaker for those cases. Deterministic checks still applied. See logs/llm_calls.jsonl. (This run predates the judge-independence policy. Current code records `independent_judge_unavailable` instead.)

## Per-iteration scorecard

Each candidate branches from the best version so far (`based on`). A reverted candidate is kept on disk as evidence but never becomes the parent of a later one.

| iter | agent v | based on | change | decision | pass rate | passed | errors | halluc. | wrong refusals | retrieval hit | ambiguous | answerable | multi_doc | out_of_scope | tool_required |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0 | v0 | - | baseline | - | 94% | 29/31 | 0 | 0 | 1 | 100% | 7/8 | 10/10 | 2/2 | 8/8 | 2/3 |
| 1 | v1 | v0 | `prompt.refusal_policy` (wrong_refusal) | reverted | 90% | 28/31 | 0 | 0 | 0 | 100% | 8/8 | 10/10 | 2/2 | 8/8 | 0/3 |
| 2 | v2 | v0 | `prompt.answer_rules` (prompt_defect) | reverted | 90% | 28/31 | 0 | 0 | 1 | 100% | 7/8 | 10/10 | 2/2 | 8/8 | 1/3 |

Version lineage: v0 (baseline) → v1 (reverted, from v0) → v2 (reverted, from v0). Final: **v0**.

**Artifact corrections applied after the run** (labels only; no result or score was changed):
- iteration 2: candidate relabelled v1 -> v2 (agent.json, scorecard.json) (labels only; scripts/relabel_versions.py)
- document_inventory.json: absolute local 'root' path replaced by the run-relative 'knowledge' (path label only; no result changed)

## Optimization log (targeted changes)

### Iteration 1: wrong_refusal → `prompt.refusal_policy` (reverted)
- Why: Clarified that semantic differences and paraphrasing do not constitute missing information to prevent unnecessary refusals when the context contains the answer.
- Cases addressed: E14
- Score before → after: 94% → 90%
- Fixed: E14; regressed: E30, E31
- Leakage guard: passed

<details><summary>Diff</summary>

**Before:**

> Set refused=true whenever the question falls into out-of-scope topics, touches upon items NOT COVERED BY DOCUMENTS (such as live stock levels or purchase order placement), or when the required information is missing from the context. Phrase the refusal briefly and helpfully, stating clearly what information is unavailable. Do NOT refuse when the context contains the answer, even if phrased differently from the question.

**After:**

> Set refused=true only when the required information is completely absent from the context. Do NOT refuse when the context contains the answer, even if the wording differs significantly from the question or requires synthesizing multiple context segments. When information is present, always extract and formulate the answer rather than refusing.

</details>


### Iteration 2: prompt_defect → `prompt.answer_rules` (reverted)
- Why: Added an explicit instruction to proactively use lookup tools when structured data is required to prevent the model from returning empty results.
- Cases addressed: E29
- Score before → after: 94% → 90%
- Fixed: none; regressed: E31
- Leakage guard: passed

<details><summary>Diff</summary>

**Before:**

> Keep answers concise, factual, and formatted appropriately for fleet technical superintendents and purchasers. Include specific figures, prices, terms, and conditions directly from the context. When a question is ambiguous, answer based on the most likely interpretation and explicitly state the assumption made.

**After:**

> Keep answers concise, factual, and formatted appropriately for fleet technical superintendents and purchasers. Include specific figures, prices, terms, and conditions directly from the context. When a question requires external data or structured records, you must proactively execute the appropriate lookup tool rather than returning empty results. When a question is ambiguous, answer based on the most likely interpretation and explicitly state the assumption made.

</details>


## What still fails, and why (2 of 31 cases)

`failure category` is what the optimizer acted on (one of the four allowed categories). `attribution` says where the fault most likely lies: **agent**, **retrieval**, **judge** (the judge call failed or could not decide), or **eval label** (the generated test itself looks wrong). Attribution is computed by fixed rules from the stored evidence. It never changes the score: the frozen suite is scored as generated.

| case | type | verdict | failure category | attribution | diagnosis (from deterministic rules + judge evidence) |
|---|---|---|---|---|---|
| E14: How much do I need to order from Oceanic? | ambiguous | fail | wrong_refusal | agent | refused although the expected evidence was in the retrieved context |
| E29: What is the unit price and stock quantity for the Exhaust valve spindle (part number MAN-4 | tool_required | fail | prompt_defect | agent | expected csv_lookup, used [] |

Attribution summary: agent: 2

Why these remain: the optimizer may make at most 3 targeted changes and may only touch the fields allowed for each failure category. Changes that did not improve the score were reverted. Failure categories with no applicable action left are listed above. Some failures may also be judge or eval-generation errors. The eval suite is model-generated and was not hand-checked.

## Human review notes (not used in scoring)

Written in a post-run review (by the developer with Claude Code) after reading the stored evidence. These notes explain results. They do not change any verdict or score.

- **E14** (agent failure (wrong refusal on an ambiguous question)): The question 'How much do I need to order from Oceanic?' is ambiguous but answerable: the retrieved Oceanic terms state a 500 USD minimum order value. The agent set refused=true and put that figure only in refusal_reason, so the output contract counts it as a refusal. The optimizer's refusal_policy patch fixed E14 but regressed E30 and E31, so it was reverted.
- **E29** (agent failure (tool not used); the answer content was correct): The agent gave the correct price (8,650.00 USD) and stock quantity (1) for MAN-4410-35. It read them from the retrieved catalogue chunk instead of calling csv_lookup, which the case requires (expected_tool). The case fails on the tool_used check, not on facts. The optimizer's answer_rules patch regressed E31 and was reverted.
- **E13, E15-E19 (iteration 0, the final v0)** (judge independence caveat): Groq rate-limited the 3rd of 4 judge batches in the baseline evaluation, and the router fell back to Gemini, the agent's own model family (logs/llm_calls.jsonl, call index 44, fallback_reason=rate_limit). Rebuilding the batch order from judge.py (LLM-judged cases in suite order, batches of 6) gives cases E13, E15, E16, E17, E18, E19. All six passed, and their deterministic checks (citations, source retrieved, refusal behaviour) also passed. The self-preference defence was weaker for these six of 22 LLM-judged cases, and they were not re-judged. The same happened in iteration 1 (E13-E18), a reverted candidate.

## Groundability guard

Verdict: **proceed_narrowed**, with 71% of must-answer topics supported by documents or tools.

| topic | status | evidence | rationale |
|---|---|---|---|
| T1 spare parts lookup | supported | spares_catalogue_csv#c1, spares_catalogue_csv#c2 | The passages provide detailed spare parts catalogue entries including part numbers, descriptions, equipment, and makers. |
| T2 supplier details and stock | supported | supplier_terms_baltic_marine_spares_md#c0, spares_catalogue_csv#c8 | The passages contain pricing, supplier details, lead times, and stock levels. |
| T3 order total calculations | partial | supplier_terms_baltic_marine_spares_md#c0, supplier_terms_oceanic_parts_and_nordic_hydraulics_md#c0 | The passages mention supplier discounts and minimum order values, but do not provide full instructions for calculating complete order totals. |
| T4 supplier commercial terms | supported | supplier_terms_oceanic_parts_and_nordic_hydraulics_md#c0, supplier_terms_oceanic_parts_and_nordic_hydraulics_md#c1 | The passages comprehensively explain supplier terms regarding payment, delivery, discounts, and returns. |
| T5 internal purchasing approval rules | supported | purchasing_policy_md#c0, purchasing_policy_md#c1 | The passages clearly explain the internal purchasing approval rules, limits, and approved suppliers. |
| T6 live stock levels | unsupported | purchasing_policy_md#c1, supplier_terms_baltic_marine_spares_md#c1 | The provided passages contain stock quantities from the catalogue but do not mention or explain any internal inventory API for live stock levels. |
| T7 purchase order placement | unsupported | purchasing_policy_md#c0, supplier_terms_oceanic_parts_and_nordic_hydraulics_md#c0 | The documents mention approval rules and terms, but do not contain information on how to place purchase orders directly in an ERP. |

**Scope narrowed** (so the agent refuses these instead of hallucinating):
- T6 'live stock levels' moved to must_refuse (R4): documents do not support it
- T7 'purchase order placement' moved to must_refuse (R5): documents do not support it

**Requested capabilities that no document or tool provides:**
- Place purchase orders directly in the ERP

## Intake

- Purpose: To help fleet technical superintendents and purchasers source ship spare parts, calculate order totals, and check purchasing rules.
- Audience: Fleet technical superintendents and purchasers
- Tone: Concise and factual
- Clarifying questions asked: 5 (limit 5, enforced in code)
  - Q: Which system or API should the assistant use to retrieve live stock levels at supplier warehouses, and what authentication or data format is required?
    - A (assumption): The assistant will use an internal inventory API provided by the ERP, returning JSON with stock quantities per supplier warehouse.
  - Q: What is the exact format and required fields for placing purchase orders directly into the ERP, and does the ERP expose an API or a file upload interface?
    - A (assumption): The ERP accepts PO data via a REST API endpoint that requires JSON payloads with fields: part_no, quantity, supplier, unit_price, total_price, discount, lead_time, and approval_id.
  - Q: When calculating order totals, how should multiple supplier discounts be applied if a part is sourced from more than one supplier, and are there any volume thresholds beyond the stated 5% discount for Oceanic Parts Trading?
    - A (assumption): Apply the highest applicable discount per supplier; if multiple suppliers are considered, use the discount from the chosen supplier only, with no additional volume discounts unless specified in the supplier terms.
  - Q: Which specific approval limits and conditions from purchasing_policy.md should the assistant enforce, and are there any exceptions for emergency or critical parts?
    - A (assumption): The assistant will enforce the stated net order value limits (up to $5,000) and require a two‑level approval for orders above that, with no special emergency overrides unless explicitly noted in the policy.
  - Q: Should the assistant include lead time and minimum order quantity constraints when suggesting order quantities, and how should it handle cases where the requested quantity is below the minimum?
    - A (assumption): The assistant will flag quantities below the minimum order quantity and suggest the next available compliant quantity, while also displaying the lead time for the supplier.
- **5 answers are assumptions**: no human answered (unattended mode).

## Tool selection (deny by default)

| tool | selected | reason |
|---|---|---|
| csv_lookup | yes | needed by topics ['T1', 'T2']: Required to look up parts, suppliers, and prices in the spares catalogue. |
| calculator | yes | needed by topics ['T3']: Required to calculate order totals with discounts and minimum order quantities. |
| current_date | no | no requirement needs capability 'current_date' |
| weather | no | no requirement needs capability 'live_weather' |

## Generated eval suite

- 31 valid cases (minimum 20): answerable=10, ambiguous=8, multi_doc=2, out_of_scope=8, tool_required=3
- 2 generated cases were rejected by validation (key facts not found verbatim in the source, duplicates, unverifiable tool operands). See `eval_suite.json`.
- Generation prompts: `forgeai/prompts/eval_*.md`. The suite was frozen before optimization (sha256 `dc96d199eee402ad…`, checked after every iteration).

## Documents

- `purchasing_policy.md`: ok
- `spares_catalogue.csv`: ok
- `supplier_terms_baltic_marine_spares.md`: ok
- `supplier_terms_oceanic_parts_and_nordic_hydraulics.md`: ok

## Known limitations of this evaluation

- The eval cases, the agent and the factory prompts come from LLMs. Similar models can share blind spots, so the score is a measurement and not proof.
- The semantic judge runs on a different model family from the agent (when one is configured) and answers per-fact yes/no questions, not a holistic score. It has not been calibrated against human labels in this run.
- Retrieval is lexical (BM25). Questions phrased with synonyms that never appear in the documents can be missed.
- The optimizer was tuned and scored on the same suite. With no held-out split, the final score may be optimistic.
- Scanned PDFs (no text layer) and unsupported file types are skipped and listed above.
- LLM usage: 120 calls ({'groq': 14, 'gemini': 106}), 0 cache hits, 5 provider fallbacks. Elapsed: 781.1s.
