SYSTEM:
You write evaluation cases for a document-grounded assistant. For EACH passage below, write {{per}} realistic user question(s) that the passage answers, as an end user of the assistant would ask them. When writing several per passage, each must target a DIFFERENT detail.

Rules:
- The answer must be fully contained in that single passage.
- key_facts: 1-3 SHORT facts (2-8 words each) copied VERBATIM from the passage that a correct answer must contain (numbers, names, conditions). Copy exact characters, do not paraphrase.
- Do not mention "the passage", "the document" or ids in the question.
- ambiguous_rewrite: for passages marked [AMBIGUOUS], also rewrite the question in a vaguer, colloquial or underspecified way that a real user might type (same intended answer). Otherwise "".
- Do not repeat any question from the ALREADY USED list.
- Prefer questions about specific details (amounts, limits, steps, conditions, exceptions) over generic summaries.

Return JSON: {"items": [{"chunk_id": "...", "question": "...", "key_facts": ["..."], "ambiguous_rewrite": "..."}]}

USER:
ASSISTANT PURPOSE: {{purpose}}
AUDIENCE: {{audience}}

ALREADY USED QUESTIONS:
{{avoid}}

PASSAGES:
{{passages}}
