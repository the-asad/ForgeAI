"""Minimal LLM abstraction.

Pipeline code calls only `LLM.json(schema, system, user, role=..., route=...)`.
Provider details stay here:

    ForgeAI pipeline -> LLM.json -> primary provider (Gemini) -> fallback (Groq) on provider failure

Both providers expose OpenAI-compatible /chat/completions, so one HTTP adapter serves both.

Structured output = JSON mode + Pydantic validation + retry with the validation error fed back,
on the SAME provider. Fallback happens only for provider-side failures (rate limit, 5xx, network,
model unavailable), never because our own prompt or schema produced invalid output.

A content-hash cache (model + messages + params) avoids paying twice for identical requests.
Every call is logged to a JSONL file with safe metadata only (no credentials).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Callable, Optional, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from .settings import PROJECT_ROOT, Settings

T = TypeVar("T", bound=BaseModel)


class LLMError(RuntimeError):
    pass


class JudgeUnavailable(LLMError):
    """No judge provider independent of the answer's generator could serve the call."""

    reason = "independent_judge_unavailable"


class ProviderUnavailable(LLMError):
    """Provider-side failure that justifies falling back (rate limit, 5xx, network, model missing)."""

    def __init__(self, reason: str, detail: str = ""):
        super().__init__(f"{reason}: {detail}")
        self.reason = reason


def _extract_json(text: str) -> str:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    if text.startswith("{"):
        return text
    m = re.search(r"\{.*\}", text, flags=re.S)
    return m.group(0) if m else text


class ProviderClient:
    """OpenAI-compatible chat endpoint for one provider."""

    def __init__(self, name: str, settings: Settings):
        self.name = name
        self.settings = settings
        self.cfg = settings.provider_settings(name)
        headers = {"Content-Type": "application/json"}
        key = settings.api_key(name)
        if key:
            headers["Authorization"] = f"Bearer {key}"
        self._http = httpx.Client(base_url=self.cfg.base_url.rstrip("/"), headers=headers, timeout=settings.llm.timeout_s)
        self._last = 0.0
        self._lock = threading.Lock()

    @property
    def model(self) -> str:
        return self.cfg.model

    def _throttle(self):
        with self._lock:
            wait = self.cfg.min_interval_s - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()

    def chat(self, messages, temperature, max_tokens, json_mode=True) -> tuple[str, dict]:
        body = {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens}
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        body.update(self.cfg.extra_body)
        for attempt in range(3):
            self._throttle()
            try:
                r = self._http.post("/chat/completions", json=body)
            except httpx.HTTPError as e:
                if attempt == 2:
                    raise ProviderUnavailable("network", type(e).__name__) from None
                time.sleep(2 * (attempt + 1))
                continue
            if r.status_code == 429:
                wait = r.headers.get("retry-after")
                try:
                    wait_s = float(wait) if wait else 5.0 * (attempt + 1)
                except ValueError:
                    wait_s = 5.0 * (attempt + 1)
                if wait_s > 30 or attempt == 2:  # long quota window: let the fallback provider handle it
                    raise ProviderUnavailable("rate_limit", f"HTTP 429 (retry-after {wait})")
                time.sleep(wait_s)
                continue
            if r.status_code >= 500:
                if attempt == 2:
                    raise ProviderUnavailable("server_error", f"HTTP {r.status_code}")
                time.sleep(3 * (attempt + 1))
                continue
            if r.status_code == 404 or "model_not_found" in r.text or "not found" in r.text.lower()[:300]:
                raise ProviderUnavailable("model_unavailable", f"HTTP {r.status_code}")
            if r.status_code == 400 and "json_validate_failed" in r.text:
                try:
                    return r.json()["error"].get("failed_generation", "") or "", {}
                except Exception:
                    return "", {}
            if r.status_code >= 400:
                # Our request is wrong (bad param, auth...). Not a fallback case.
                raise LLMError(f"{self.name} HTTP {r.status_code}: {self.settings.redact(r.text[:300])}")
            data = r.json()
            try:
                content = data["choices"][0]["message"].get("content") or ""
            except (KeyError, IndexError):
                content = ""
            return content, data.get("usage", {}) or {}
        raise ProviderUnavailable("rate_limit", "exhausted retries")

    def list_models(self) -> list[str]:
        r = self._http.get("/models")
        if r.status_code >= 400:
            raise LLMError(f"{self.name} HTTP {r.status_code} listing models")
        return sorted(m["id"] for m in r.json().get("data", []))


class LLM:
    """Provider-agnostic structured-output client used by the whole pipeline."""

    def __init__(self, settings: Settings, call_log: Optional[Path] = None):
        self.settings = settings
        self.call_log = call_log
        self._lock = threading.Lock()
        self.stats = {"calls": 0, "cache_hits": 0, "fallbacks": 0, "prompt_tokens": 0, "completion_tokens": 0, "errors": 0}
        self.by_provider: dict[str, int] = {}
        self._tls = threading.local()

    def last_provider(self) -> Optional[str]:
        """Provider that served this thread's most recent successful json() call (used to record answer provenance)."""
        return getattr(self._tls, "provider", None)

    def set_call_log(self, path: Optional[Path]) -> None:
        self.call_log = path

    # Subclasses: return (text, usage, provider_name, model, fallback_reason or None).
    # `exclude`: providers that must not serve this call (judge independence).
    def _complete(self, messages, temperature, max_tokens, route, exclude=frozenset()) -> tuple[str, dict, str, str, Optional[str]]:
        raise NotImplementedError

    def describe(self) -> dict:
        return {}

    def json(
        self,
        schema: Type[T],
        system: str,
        user: str,
        *,
        role: str,
        route: str = "default",
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        exclude: frozenset = frozenset(),
    ) -> T:
        temperature = self.settings.llm.temperature if temperature is None else temperature
        max_tokens = max_tokens or self.settings.llm.max_tokens
        base_messages = [
            {"role": "system", "content": system.strip() + "\n\nRespond with ONE valid JSON object and nothing else."},
            {"role": "user", "content": user},
        ]
        messages = list(base_messages)
        last_err = ""
        for attempt in range(self.settings.llm.max_retries + 1):
            cache_key = self._cache_key(messages, temperature, max_tokens, route)
            cached = self._cache_get(cache_key)
            if cached is not None and cached.get("provider") in exclude:
                cached = None  # never reuse an answer from a provider this call must not use
            t0 = time.time()
            if cached is not None:
                text, usage, prov, model, fb = cached["text"], {}, cached["provider"], cached["model"], None
                self.stats["cache_hits"] += 1
            else:
                try:
                    text, usage, prov, model, fb = self._complete(messages, temperature, max_tokens, route, exclude)
                except LLMError as e:
                    self.stats["errors"] += 1
                    self._log(role, route, None, None, None, messages, "", {}, 0, attempt, False, self.settings.redact(str(e)))
                    cls = JudgeUnavailable if isinstance(e, JudgeUnavailable) else LLMError
                    raise cls(f"[{role}] {self.settings.redact(str(e))}") from None
            try:
                obj = schema.model_validate_json(_extract_json(text))
            except (ValidationError, ValueError) as e:
                last_err = str(e)[:600]
                self._log(role, route, prov, model, fb, messages, text, usage, time.time() - t0, attempt, False, last_err, cached is not None)
                messages = base_messages + [
                    {"role": "assistant", "content": (text or "")[:3000]},
                    {"role": "user", "content": f"That JSON did not match the required schema:\n{last_err}\nReturn ONLY the corrected JSON object."},
                ]
                continue
            if cached is None:
                self._cache_put(cache_key, {"text": text, "provider": prov, "model": model})
            self._log(role, route, prov, model, fb, messages, text, usage, time.time() - t0, attempt, True, None, cached is not None)
            self._tls.provider = prov
            return obj
        self.stats["errors"] += 1
        raise LLMError(f"[{role}] invalid structured output after retries: {last_err}")

    # ---- cache ----
    def _cache_dir(self) -> Optional[Path]:
        d = self.settings.llm.cache_dir
        return (PROJECT_ROOT / d) if d else None

    def _cache_key(self, messages, temperature, max_tokens, route) -> str:
        blob = json.dumps({"m": messages, "t": temperature, "x": max_tokens, "r": route, "id": self.describe()}, sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def _cache_get(self, key):
        d = self._cache_dir()
        if not d:
            return None
        p = d / f"{key}.json"
        if p.exists():
            try:
                return json.loads(p.read_text())
            except Exception:
                return None
        return None

    def _cache_put(self, key, value):
        d = self._cache_dir()
        if not d:
            return
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{key}.json").write_text(json.dumps(value))

    # ---- logging (safe metadata only) ----
    def _log(self, role, route, provider, model, fallback_reason, messages, text, usage, latency, attempt, ok, err=None, cache_hit=False):
        with self._lock:
            if not cache_hit and provider:
                self.stats["calls"] += 1
                self.by_provider[provider] = self.by_provider.get(provider, 0) + 1
                if fallback_reason:
                    self.stats["fallbacks"] += 1
            self.stats["prompt_tokens"] += int(usage.get("prompt_tokens", 0) or 0)
            self.stats["completion_tokens"] += int(usage.get("completion_tokens", 0) or 0)
            if not self.call_log:
                return
            rec = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                "role": role,
                "route": route,
                "provider": provider,
                "model": model,
                "fallback_used": bool(fallback_reason),
                "fallback_reason": fallback_reason,
                "cache_hit": cache_hit,
                "attempt": attempt,
                "ok": ok,
                "latency_s": round(latency, 2),
                "usage": {k: usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens") if k in usage},
                "prompt_sha": hashlib.sha256(json.dumps(messages).encode()).hexdigest()[:12],
                "user_prompt": self.settings.redact(messages[1]["content"])[:6000],
                "response": self.settings.redact(text or "")[:6000],
                "error": err,
            }
            self.call_log.parent.mkdir(parents=True, exist_ok=True)
            with self.call_log.open("a") as f:
                f.write(json.dumps(rec) + "\n")


class RoutedLLM(LLM):
    """Primary provider with fallback.

    Routes:
    - "default": llm.provider, then llm.fallback (ordinary generation and agent runtime calls).
    - "verify":  judge.provider first, then the ordinary chain (factory-side checks such as out-of-scope
                 verification; these do not grade agent answers, so availability may win).
    - "judge":   semantic judging of agent answers. Only judge.provider + judge.independent_fallbacks
                 (or, with no judge.provider, the pipeline providers), MINUS `exclude` (the providers that
                 generated the answers). No generic fallback: if none is available -> JudgeUnavailable.
    """

    def __init__(self, settings: Settings, call_log: Optional[Path] = None):
        super().__init__(settings, call_log)
        settings.require_llm()
        self.clients: dict[str, ProviderClient] = {}
        for name in {settings.llm.provider, settings.llm.fallback, settings.judge.provider} - {None}:
            if name in settings.llm.providers and settings.has_key(name):
                self.clients[name] = ProviderClient(name, settings)

    def chain(self, route: str, exclude: frozenset = frozenset()) -> list[str]:
        s = self.settings
        ordinary = [s.llm.provider, s.llm.fallback]
        if route == "judge" and s.judge.require_independence:
            cands = ([s.judge.provider] + list(s.judge.independent_fallbacks)) if s.judge.provider else ordinary
            order = [p for p in cands if p and p not in exclude]
        elif route in ("judge", "verify") and s.judge.provider:
            order = [s.judge.provider] + ordinary
        else:
            order = ordinary
        return [p for p in dict.fromkeys(order) if p and p in self.clients]

    def describe(self) -> dict:
        return {p: c.model for p, c in sorted(self.clients.items())}

    def _complete(self, messages, temperature, max_tokens, route, exclude=frozenset()):
        reason = None
        last = None
        strict = route == "judge" and self.settings.judge.require_independence
        names = self.chain(route, exclude)
        if strict and not names:
            raise JudgeUnavailable(f"independent_judge_unavailable: no judge provider independent of {sorted(exclude)} is configured")
        for name in names:
            client = self.clients[name]
            try:
                text, usage = client.chat(messages, temperature, max_tokens)
                return text, usage, name, client.model, reason
            except ProviderUnavailable as e:
                reason, last = e.reason, e
                continue
        if strict:
            raise JudgeUnavailable(f"independent_judge_unavailable: {names} unavailable ({last}); "
                                   f"not falling back to the answer's generator {sorted(exclude)}")
        raise LLMError(f"all providers unavailable (last: {last})")


class FakeLLM(LLM):
    """Scripted LLM for unit tests: `responder(role, system, user) -> dict | str`. Never used for demos."""

    def __init__(self, settings: Settings, responder: Callable[[str, str, str], object], call_log: Optional[Path] = None):
        super().__init__(settings, call_log)
        self.responder = responder

    def describe(self) -> dict:
        return {"fake": "fake"}

    def _cache_dir(self):
        return None

    def _complete(self, messages, temperature, max_tokens, route, exclude=frozenset()):
        # Test double: a single scripted "provider", so provider exclusion does not apply here.
        role = getattr(self, "_role", "")
        out = self.responder(self._role, messages[0]["content"], messages[1]["content"])
        return (out if isinstance(out, str) else json.dumps(out)), {}, "fake", "fake", None

    def json(self, schema, system, user, *, role, **kw):
        self._role = role
        return super().json(schema, system, user, role=role, **kw)


def make_llm(settings: Settings, call_log: Optional[Path] = None) -> LLM:
    return RoutedLLM(settings, call_log)
