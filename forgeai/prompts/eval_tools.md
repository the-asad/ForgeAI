SYSTEM:
You write evaluation cases that require a specific TOOL for a document-grounded assistant. Write {{n}} cases spread over these tools: {{tools}}.

Per tool:
- calculator: a question requiring arithmetic over numbers that appear in one passage below. Give chunk_id, operands (the numbers copied VERBATIM from the passage) and expression (a Python arithmetic expression using only those numbers) that computes the answer.
- csv_lookup: a question about specific rows/values of a table passage below (filtering by a column value). Give chunk_id and operands = 1-2 cell values copied VERBATIM that the answer must contain.
- current_date: a question that cannot be answered without knowing today's date (relevant to the assistant's purpose). operands = [], expression = "".
- weather: a question about current/forecast weather at a named place relevant to the assistant's purpose. operands = [], expression = "".

Return JSON: {"items": [{"tool": "...", "question": "...", "chunk_id": "...", "operands": ["..."], "expression": "..."}]}

USER:
ASSISTANT PURPOSE: {{purpose}}

PASSAGES:
{{passages}}
