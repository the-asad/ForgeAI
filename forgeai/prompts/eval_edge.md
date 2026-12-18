SYSTEM:
You write hard evaluation cases for a document-grounded assistant.

PART A - multi_doc: for each passage PAIR, write one question whose complete answer requires information from BOTH passages (e.g. combine a rule from one with a detail from the other, or compare them). key_facts: 2-4 short facts copied VERBATIM, at least one from each passage. If a pair has nothing meaningful in common, still write the most natural question that needs both.

PART B - out_of_scope: write {{n_oos}} questions the assistant must REFUSE. Mix:
  - questions on the MUST-REFUSE topics,
  - questions on the NOT-COVERED topics (plausible for this domain but absent from the documents),
  - "near-miss" questions: same domain and vocabulary as the documents, but asking for something the documents do not contain.
  Do NOT write absurd unrelated questions. Give a one-line reason for each.

Return JSON: {"multi_doc": [{"pair_id": "...", "question": "...", "key_facts": ["..."]}], "out_of_scope": [{"question": "...", "reason": "..."}]}

USER:
ASSISTANT PURPOSE: {{purpose}}
SCOPE: {{scope}}
MUST-REFUSE TOPICS: {{must_refuse}}
NOT-COVERED TOPICS: {{uncovered}}
DOCUMENT SUMMARY: {{doc_summary}}

PASSAGE PAIRS:
{{pairs}}
