"""ForgeAI command line.

  forgeai doctor
  forgeai build --brief brief.md --docs ./docs [--unattended | --answers answers.json] [--name demo]
  forgeai chat  --agent runs/<run_id>/final_agent.json [--question "..."]
  forgeai report --run runs/<run_id>
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .settings import ConfigError, get_settings


def cmd_doctor(_args) -> int:
    from .llm import RoutedLLM

    s = get_settings()
    print(f"settings: provider={s.llm.provider} fallback={s.llm.fallback} judge={s.judge.provider}")
    print(f"limits: questions<={s.intake.max_clarifying_questions} evals>={s.evals.min_cases} iterations<={s.optimizer.max_iterations}")
    print("keys present:", {k: ("yes" if v else "no") for k, v in s.public_dict()["secrets_present"].items()})
    try:
        llm = RoutedLLM(s)
    except ConfigError as e:
        print("FAIL:", e)
        return 1
    ok = True
    for name, client in llm.clients.items():
        try:
            models = client.list_models()
            avail = any(m.split("/", 1)[-1] == client.model or m == client.model for m in models) or f"models/{client.model}" in models
            print(f"{name}: reachable, model {client.model} {'available' if avail else 'NOT LISTED'}")
            ok &= avail or name != s.llm.provider
        except Exception as e:
            print(f"{name}: FAIL {s.redact(str(e))[:120]}")
            ok &= name != s.llm.provider
    print("doctor:", "OK" if ok else "PROBLEMS FOUND")
    return 0 if ok else 1


def cmd_build(args) -> int:
    from .pipeline import run_factory

    if args.answers:
        mode, answers = "answers_file", json.loads(Path(args.answers).read_text())
    elif args.unattended or not sys.stdin.isatty():
        mode, answers = "unattended", None
    else:
        mode, answers = "interactive", None

    def progress(stage, detail):
        print(f"[forgeai] {stage:<16} {detail}", flush=True)

    run_dir = run_factory(args.brief, args.docs, mode=mode, answers=answers, run_name=args.name, progress=progress)
    print(f"\nrun directory: {run_dir}\nreport: {run_dir / 'final_report.md'}")
    if (run_dir / "final_agent.json").exists():
        print(f"chat: forgeai chat --agent {run_dir / 'final_agent.json'}")
    return 0


def _print_response(r) -> None:
    if r.error:
        print(f"[error] {r.error}")
    elif r.refused:
        print(f"[refused] {r.answer or r.refusal_reason}")
    else:
        print(r.answer)
    if r.citations:
        print(f"  sources: {', '.join(r.citations)}")
    for t in r.tool_calls:
        print(f"  tool: {t['name']}({json.dumps(t['args'])})")


def cmd_chat(args) -> int:
    from .llm import make_llm
    from .runtime import AgentRuntime

    rt = AgentRuntime.from_file(args.agent, make_llm(get_settings()))
    print(f"Loaded agent '{rt.agent.name}' v{rt.agent.version} | tools: {[t.name for t in rt.agent.tools] or 'none'} | {len(rt.chunks)} chunks")
    if args.question:
        _print_response(rt.ask(args.question))
        return 0
    history = []
    print("Type a question (Ctrl-D to exit).")
    while True:
        try:
            q = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not q:
            continue
        r = rt.ask(q, history)
        _print_response(r)
        history.append((q, r.answer or r.refusal_reason))


def cmd_report(args) -> int:
    from .report import write_report

    print(write_report(Path(args.run)))
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="forgeai", description="ForgeAI: the agent that builds agents")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="check configuration and provider connectivity")
    b = sub.add_parser("build", help="run the factory on a brief + document folder")
    b.add_argument("--brief", required=True)
    b.add_argument("--docs", required=True)
    b.add_argument("--unattended", action="store_true", help="never ask; record assumptions instead")
    b.add_argument("--answers", help="JSON file with clarification answers (list or {question: answer})")
    b.add_argument("--name", help="short run name")
    c = sub.add_parser("chat", help="chat with a generated agent")
    c.add_argument("--agent", required=True)
    c.add_argument("--question", "-q")
    r = sub.add_parser("report", help="regenerate final_report.md from run artifacts")
    r.add_argument("--run", required=True)
    args = p.parse_args(argv)
    try:
        return {"doctor": cmd_doctor, "build": cmd_build, "chat": cmd_chat, "report": cmd_report}[args.cmd](args)
    except ConfigError as e:
        print(f"configuration error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
