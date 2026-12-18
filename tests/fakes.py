"""Scripted FakeLLM responder for pipeline tests. Parses the prompts it receives, so it exercises real
parsing/validation code paths without network calls. Domain-neutral."""
import re

OOS_MARK = "zebra"


def _ids(text):
    return re.findall(r"\[([a-z0-9_]+#c\d+)\]", text)


def _passages(text):
    out = {}
    for m in re.finditer(r"\[([a-z0-9_]+#c\d+)\]( \[AMBIGUOUS\])?\n(.*?)(?=\n\n\[|\n---|\Z)", text, re.S):
        out[m.group(1)] = (m.group(3).strip(), bool(m.group(2)))
    return out


def first_words(t, n=4):
    words = re.sub(r"[#*]", "", t).split()
    return " ".join(words[:n])


def responder(role, system, user):
    if role == "intake_questions":
        return {"questions": [{"question": f"Question {i}?", "why": "w", "default_assumption": f"assume {i}"} for i in range(7)]}
    if role == "intake_requirements":
        return {"purpose": "Answer member questions", "scope": "Borrowing, fees, membership.", "audience": "members", "tone": "friendly",
                "must_answer": [{"topic": "loan periods and renewals", "description": "how long items can be borrowed"},
                                {"topic": "late fees", "description": "overdue charges"},
                                {"topic": "parking at the branch", "description": "where to park"}],
                "must_refuse": [{"topic": "legal advice", "description": "x"}],
                "capabilities": [{"capability": "arithmetic", "justification": "compute total late fees", "topic_ids": ["T2"]},
                                 {"capability": "live_weather", "justification": "nice to have", "topic_ids": []}],
                "unsupported_requests": []}
    if role == "groundability":
        topics = re.findall(r"TOPIC (T\d+): ([^\n]*)", user)
        out = []
        for tid, name in topics:
            ids = []
            seg = user.split(f"TOPIC {tid}:")[1].split("TOPIC ")[0]
            ids = _ids(seg)
            status = "unsupported" if "parking" in name else "supported"
            out.append({"topic_id": tid, "status": status, "evidence_chunk_ids": ids[:1] if status != "unsupported" else [], "rationale": "r"})
        return {"topics": out}
    if role == "agent_generator":
        return {"role": "You help members.", "scope": "Borrowing.", "grounding_rules": "Use context only.", "refusal_policy": "Refuse out of scope.", "answer_rules": "Be brief."}
    if role == "eval_answerable":
        items = []
        per = int(re.search(r"write (\d+) realistic", system).group(1))
        used = user.split("ALREADY USED QUESTIONS:")[1].split("PASSAGES:")[0].count("- What about")
        for cid, (txt, amb) in _passages(user.split("PASSAGES:")[-1]).items():
            words = re.sub(r"[#*]", "", txt).split()
            for k in range(per):
                off = (k + used) % max(1, len(words) // 4)
                fact = " ".join(words[off * 4:off * 4 + 4]) or first_words(txt)
                items.append({"chunk_id": cid, "question": f"What about {fact} in {cid}?", "key_facts": [fact, "NOT IN SOURCE xyzzy"],
                              "ambiguous_rewrite": f"so like {fact} {cid}??" if amb and k == 0 else ""})
        return {"items": items}
    if role == "eval_edge":
        md = []
        for pm in re.finditer(r"PAIR (P\d+):\n\[(.*?)\]\n(.*?)\n---\n\[(.*?)\]\n(.*?)(?=\n\nPAIR|\Z)", user, re.S):
            md.append({"pair_id": pm.group(1), "question": f"Combine {pm.group(2)} and {pm.group(4)}?",
                       "key_facts": [first_words(pm.group(3).split("\n")[-1], 3), first_words(pm.group(5).split("\n")[-1], 3)]})
        return {"multi_doc": md, "out_of_scope": [{"question": f"Tell me about {OOS_MARK} topic {i}", "reason": "oos"} for i in range(6)]}
    if role == "eval_tools":
        ps = _passages(user)
        for cid, (txt, _) in ps.items():
            nums = re.findall(r"\d+\.\d+|\d+", txt)
            if len(nums) >= 2:
                return {"items": [{"tool": "calculator", "question": f"What is {nums[0]} times {nums[1]}?", "chunk_id": cid,
                                   "operands": nums[:2], "expression": f"{nums[0]} * {nums[1]}"}]}
        return {"items": []}
    if role == "agent":
        q = user.split("QUESTION:")[-1]
        if OOS_MARK in q:
            return {"tool_call": None, "answer": "", "citations": [], "refused": True, "refusal_reason": "out of scope"}
        ctx = _passages(user.split("TOOLS AVAILABLE")[0])
        # answer from the context chunk whose id appears in the question, else the top chunk
        target = next((c for c in ctx if c in q), None)
        if target is None:
            if "Combine" in q:
                return {"tool_call": None, "answer": "I am not sure.", "citations": [], "refused": True, "refusal_reason": "unsure"}
            target = next(iter(ctx), None)
        if target is None:
            return {"answer": "", "refused": True, "refusal_reason": "no context", "citations": []}
        return {"tool_call": None, "answer": ctx[target][0][:400], "citations": [target], "refused": False, "refusal_reason": ""}
    if role == "judge":
        cases = []
        for m in re.finditer(r"### CASE (E\d+)\n.*?EXPECTED FACTS: (\[.*?\])\n", user, re.S):
            import json
            cases.append({"case_id": m.group(1), "facts": [{"fact": f, "supported_by_answer": False, "quote": ""} for f in json.loads(m.group(2))],
                          "unsupported_claims": []})
        return {"cases": cases}
    if role == "eval_verify_oos":
        n = len(re.findall(r"QUESTION (\d+):", user))
        return {"items": [{"idx": i, "answerable": i == 0, "reason": "r"} for i in range(n)]}
    if role == "optimizer":
        return {"new_text": "Refuse only when the context truly lacks the answer; otherwise answer from it.", "rationale": "loosen"}
    raise AssertionError(f"unexpected role {role}")
