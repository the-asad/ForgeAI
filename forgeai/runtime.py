"""Generic generated-agent runtime.

THE single execution path for a generated agent. Both the evaluator and the chat runner call
`AgentRuntime.ask()`, so what is evaluated is exactly what ships.

  load AgentDefinition (data) -> index its knowledge folder with its own retrieval params
  -> retrieve -> LLM (output contract) -> optional bounded tool loop -> AgentResponse
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from .documents import chunk_corpus, inspect_folder
from .llm import LLM, LLMError
from .retrieval import BM25Index
from .schemas import AgentDefinition, AgentResponse, AgentStep
from .tools import REGISTRY, build_tool_functions, run_tool

MAX_TOOL_CALLS = 2

OUTPUT_CONTRACT = {
    "type": "object",
    "fields": {
        "tool_call": "null, or {\"name\": <attached tool>, \"args\": {...}} when you need a tool result before answering",
        "answer": "string: the answer for the user (empty if refused or calling a tool)",
        "citations": "list of context ids like \"doc_id#c3\" that support the answer (must come from the CONTEXT)",
        "refused": "boolean: true when the question is out of scope or the context does not contain the answer",
        "refusal_reason": "string: short reason when refused",
    },
}


def contract_text(contract: dict) -> str:
    fields = "\n".join(f'- "{k}": {v}' for k, v in contract["fields"].items())
    return "Return ONLY a JSON object with these keys:\n" + fields


def find_base_dir(agent_path: Path, agent: AgentDefinition) -> Path:
    rel = agent.knowledge.get("path", "knowledge")
    for d in [agent_path.parent, *agent_path.parents]:
        if (d / rel).is_dir():
            return d
    raise FileNotFoundError(f"knowledge folder '{rel}' not found above {agent_path}")


def load_agent(path: Path | str) -> tuple[AgentDefinition, Path]:
    path = Path(path)
    agent = AgentDefinition.model_validate_json(path.read_text())
    return agent, find_base_dir(path, agent)


class AgentRuntime:
    def __init__(self, agent: AgentDefinition, base_dir: Path, llm: LLM):
        self.agent = agent
        self.llm = llm
        self.knowledge_dir = Path(base_dir) / agent.knowledge.get("path", "knowledge")
        inv, texts = inspect_folder(self.knowledge_dir)
        allowed = set(agent.knowledge.get("doc_ids") or [d.doc_id for d in inv.usable()])
        texts = {k: v for k, v in texts.items() if k in allowed}
        r = agent.retrieval
        self.chunks = chunk_corpus(inv, texts, r.chunk_size, r.chunk_overlap)
        self.index = BM25Index(self.chunks)
        tables = {d.doc_id: d.rel_path for d in inv.tabular()}
        self.tools = build_tool_functions(agent.tools, self.knowledge_dir, tables)
        self.table_info = {d.doc_id: d.columns for d in inv.tabular() if d.doc_id in tables}
        self.system = agent.prompt.render(contract_text(agent.output_contract))

    @classmethod
    def from_file(cls, path: Path | str, llm: LLM) -> "AgentRuntime":
        agent, base = load_agent(path)
        return cls(agent, base, llm)

    def _tool_block(self) -> str:
        if not self.tools:
            return "TOOLS AVAILABLE: none. Never set tool_call."
        lines = ["TOOLS AVAILABLE (set tool_call to use one; you get its result, then answer):"]
        for name in self.tools:
            spec = REGISTRY[name]
            extra = ""
            if name == "csv_lookup":
                extra = " Tables: " + "; ".join(f"{k} columns={v}" for k, v in self.table_info.items())
            lines.append(f"- {name}: {spec.description} args={spec.args_doc}.{extra}")
        return "\n".join(lines)

    def ask(self, question: str, history: Optional[list[tuple[str, str]]] = None) -> AgentResponse:
        retrieved = self.index.search(question, self.agent.retrieval.top_k)
        context = "\n\n".join(f"[{e.chunk_id}]\n{e.snippet}" for e in retrieved) or "(no relevant context found)"
        hist = ""
        if history:
            hist = "CONVERSATION SO FAR:\n" + "\n".join(f"User: {q}\nAssistant: {a}" for q, a in history[-3:]) + "\n\n"
        base_user = f"CONTEXT:\n{context}\n\n{self._tool_block()}\n\n{hist}QUESTION: {question}"
        tool_calls: list[dict] = []
        user = base_user
        gen: list[str] = []
        try:
            for _ in range(MAX_TOOL_CALLS + 1):
                step = self.llm.json(AgentStep, self.system, user, role="agent", max_tokens=900)
                if self.llm.last_provider():
                    gen.append(self.llm.last_provider())
                tc = step.tool_call
                if tc and tc.name and len(tool_calls) < MAX_TOOL_CALLS and not step.answer.strip():
                    result = run_tool(self.tools, tc.name, tc.args)
                    tool_calls.append({"name": tc.name, "args": tc.args, "result": result})
                    user = (base_user + "\n\nTOOL RESULTS SO FAR:\n"
                            + "\n".join(f"{t['name']}({json.dumps(t['args'])}) -> {json.dumps(t['result'])[:2500]}" for t in tool_calls)
                            + "\n\nNow answer (set tool_call to null unless another tool call is essential).")
                    continue
                break
        except LLMError as e:
            return AgentResponse(answer="", citations=[], refused=False, retrieved=retrieved, tool_calls=tool_calls,
                                 contract_valid=False, error=str(e)[:300], generated_by=sorted(set(gen)))
        cites = [c.strip().strip("[]") for c in step.citations if isinstance(c, str)]
        contract_ok = step.refused or bool(step.answer.strip())
        return AgentResponse(
            answer=step.answer.strip(), citations=cites, refused=bool(step.refused),
            refusal_reason=step.refusal_reason, retrieved=retrieved, tool_calls=tool_calls,
            contract_valid=contract_ok, generated_by=sorted(set(gen)),
        )
