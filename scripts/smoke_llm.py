"""Minimal provider smoke test: (A) one basic completion, (B) one Pydantic-validated structured call.
Never prints credentials; asserts they do not appear in output or the call log."""
import contextlib, io, json, sys, tempfile, time
from pathlib import Path
from pydantic import BaseModel
from forgeai.settings import get_settings
from forgeai.llm import RoutedLLM

class Capital(BaseModel):
    country: str
    capital: str

s = get_settings()
s.llm.cache_dir = None  # smoke test must hit the network
log = Path(tempfile.mkdtemp()) / "calls.jsonl"
buf = io.StringIO()
with contextlib.redirect_stdout(buf):
    llm = RoutedLLM(s, call_log=log)
    gem = llm.clients["gemini"]
    t = time.time()
    text, usage = gem.chat([{"role": "user", "content": "Reply with the single word: ready"}], 0.0, 20, json_mode=False)
    print(f"A basic completion: provider=gemini model={gem.model} ok={bool(text.strip())} reply={text.strip()[:30]!r} latency={time.time()-t:.1f}s")
    out = llm.json(Capital, "You return facts as JSON.", 'Return JSON {"country": "France", "capital": "<capital city>"}', role="smoke")
    rec = json.loads(log.read_text().splitlines()[-1])
    print(f"B structured: {out!r} provider={rec['provider']} model={rec['model']} fallback_used={rec['fallback_used']}")
    try:  # error path is redacted
        from forgeai.llm import ProviderClient
        bad = ProviderClient("gemini", s); bad.cfg = bad.cfg.model_copy(update={"model": "no-such-model-xyz"})
        bad.chat([{"role": "user", "content": "x"}], 0.0, 5)
    except Exception as e:
        print("C error path:", type(e).__name__, s.redact(str(e))[:120])
text = buf.getvalue()
print(text)
leak = any(k and (k in text or k in log.read_text()) for k in s.secrets.values())
print("SECRET LEAK:", leak)
sys.exit(1 if leak else 0)
