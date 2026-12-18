# Synthesis prompt (demo documents are synthetic)

The three documents in `docs/` were written by an LLM (Claude, the coding assistant used for this assignment) from this prompt:

> Write three realistic but fictional HR policy documents for the shore-based office staff of a fictional shipping company, "Harbourline Shipping": (1) a leave policy covering annual leave, public holidays, sick leave, parental leave and compassionate leave; (2) a business travel and expense policy covering approval, class of travel, hotel caps, meal allowances, mileage and claim deadlines; (3) a code of conduct and working-arrangements document covering working hours, overtime, remote work, gifts, conflicts of interest and speaking up. Use concrete numbers, thresholds and deadlines, and keep each document to 400–600 words of Markdown. Do NOT include anything about relocation allowances.

The relocation allowance was deliberately left out. The brief asks for it, so the groundability guard should flag it as unsupported.
