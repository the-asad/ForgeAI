"""Tool registry (exactly four tools) and deny-by-default tool selection.

Selection rule (deterministic, no keyword lists):
  a tool is attached ONLY IF
    1. the requirements declare the capability the tool provides, justified by >=1 existing
       must-answer topic id that is not itself out of scope, AND
    2. the tool's structural precondition holds (e.g. csv_lookup needs a tabular document).
  Everything else is rejected, and the reason is recorded.
"""

from __future__ import annotations

import ast
import datetime as dt
import operator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import httpx

from .schemas import DocumentInventory, Requirements, ToolBinding, ToolDecision


@dataclass
class ToolSpec:
    name: str
    capability: str
    description: str
    args_doc: str
    network: bool = False


REGISTRY: dict[str, ToolSpec] = {
    "csv_lookup": ToolSpec(
        "csv_lookup", "structured_lookup",
        "Look up rows in a tabular (CSV) knowledge file. Filters are case-insensitive substring matches on columns.",
        '{"file": "<doc_id of the table>", "filters": {"<column>": "<value>"}, "query": "<optional free text matched against all columns>", "limit": 10}',
    ),
    "calculator": ToolSpec(
        "calculator", "arithmetic",
        "Evaluate an arithmetic expression exactly (+ - * / ** % parentheses, round(), min(), max()).",
        '{"expression": "12 * 4.5 + 3"}',
    ),
    "current_date": ToolSpec(
        "current_date", "current_date",
        "Return today's date, weekday and ISO week, optionally the number of days until/since a given date.",
        '{"target_date": "YYYY-MM-DD (optional)"}',
    ),
    "weather": ToolSpec(
        "weather", "live_weather",
        "Current weather and 3-day forecast for a named place (Open-Meteo, keyless public API).",
        '{"location": "<city or place name>"}',
        network=True,
    ),
}


# ----------------------------------------------------------------------------- implementations

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
_FUNCS = {"round": round, "min": min, "max": max, "abs": abs}


def calculator(expression: str, **_) -> dict:
    """Safe arithmetic: AST walk over numbers and whitelisted operators only. Never eval()."""
    expr = str(expression).replace(",", "").replace("×", "*").replace("÷", "/")

    def ev(node):
        if isinstance(node, ast.Expression):
            return ev(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            right = ev(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 100:
                raise ValueError("exponent too large")
            return _OPS[type(node.op)](ev(node.left), right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](ev(node.operand))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
            return _FUNCS[node.func.id](*[ev(a) for a in node.args])
        raise ValueError(f"unsupported expression element: {type(node).__name__}")

    try:
        val = ev(ast.parse(expr, mode="eval"))
    except Exception as e:
        return {"error": f"cannot evaluate: {e}"}
    if isinstance(val, float):
        val = round(val, 6)
    return {"expression": expr, "result": val}


def current_date(target_date: str | None = None, **_) -> dict:
    today = dt.date.today()
    out = {"today": today.isoformat(), "weekday": today.strftime("%A"), "iso_week": today.isocalendar()[1]}
    if target_date:
        try:
            t = dt.date.fromisoformat(str(target_date)[:10])
            out["target_date"] = t.isoformat()
            out["days_from_today"] = (t - today).days
        except ValueError:
            out["error"] = "target_date must be YYYY-MM-DD"
    return out


def weather(location: str, **_) -> dict:
    try:
        g = httpx.get("https://geocoding-api.open-meteo.com/v1/search", params={"name": location, "count": 1}, timeout=10).json()
        if not g.get("results"):
            return {"error": f"location not found: {location}"}
        p = g["results"][0]
        w = httpx.get(
            "https://api.open-meteo.com/v1/forecast",
            params={"latitude": p["latitude"], "longitude": p["longitude"],
                    "current": "temperature_2m,wind_speed_10m,precipitation,weather_code",
                    "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,wind_speed_10m_max",
                    "forecast_days": 3, "timezone": "auto"},
            timeout=10,
        ).json()
        return {"location": f"{p.get('name')}, {p.get('country', '')}", "current": w.get("current"), "daily": w.get("daily"),
                "units": w.get("current_units")}
    except httpx.HTTPError as e:
        return {"error": f"weather service unavailable ({type(e).__name__})"}


def make_csv_lookup(tables: dict[str, tuple[list[str], list[dict]]]) -> Callable[..., dict]:
    def csv_lookup(file: str = "", filters: dict | None = None, query: str = "", limit: int = 10, **_) -> dict:
        if not tables:
            return {"error": "no tables available"}
        name = file if file in tables else (next(iter(tables)) if len(tables) == 1 else None)
        if name is None:
            return {"error": f"unknown file '{file}'. available: {sorted(tables)}"}
        header, rows = tables[name]
        filters = filters or {}
        colmap = {c.lower(): c for c in header}
        bad = [c for c in filters if c.lower() not in colmap]
        if bad:
            return {"error": f"unknown columns {bad}. columns: {header}"}
        res = []
        qtoks = [t for t in str(query).lower().split() if t]
        for r in rows:
            if all(str(v).lower() in r[colmap[c.lower()]].lower() for c, v in filters.items()):
                blob = " ".join(r.values()).lower()
                if all(t in blob for t in qtoks):
                    res.append(r)
        limit = max(1, min(int(limit or 10), 25))
        return {"file": name, "columns": header, "match_count": len(res), "rows": res[:limit]}

    return csv_lookup


def build_tool_functions(bindings: list[ToolBinding], knowledge_dir: Path, inventory_tables: dict[str, str]) -> dict[str, Callable]:
    """Instantiate only the attached tools. inventory_tables: {doc_id: rel_path} for tabular docs."""
    from .documents import read_table

    fns: dict[str, Callable] = {}
    for b in bindings:
        if b.name == "calculator":
            fns[b.name] = calculator
        elif b.name == "current_date":
            fns[b.name] = current_date
        elif b.name == "weather":
            fns[b.name] = weather
        elif b.name == "csv_lookup":
            tables = {}
            for doc_id in b.config.get("files", []):
                rel = inventory_tables.get(doc_id)
                if rel and (knowledge_dir / rel).exists():
                    tables[doc_id] = read_table(knowledge_dir / rel)
            fns[b.name] = make_csv_lookup(tables)
    return fns


def run_tool(fns: dict[str, Callable], name: str, args: dict[str, Any]) -> dict:
    if name not in fns:
        return {"error": f"tool '{name}' is not attached to this agent"}
    try:
        return fns[name](**(args or {}))
    except TypeError as e:
        return {"error": f"bad arguments for {name}: {e}. expected {REGISTRY[name].args_doc}"}
    except Exception as e:
        return {"error": f"{name} failed: {type(e).__name__}"}


# ----------------------------------------------------------------------------- selection


def select_tools(req: Requirements, inv: DocumentInventory) -> tuple[list[ToolBinding], list[ToolDecision]]:
    """Deny-by-default selection. Returns (bindings, decisions for ALL registry tools)."""
    topic_ids = {t.id for t in req.must_answer}
    needs: dict[str, list] = {}
    for c in req.capabilities:
        valid = [t for t in c.topic_ids if t in topic_ids]
        if valid:
            needs.setdefault(c.capability, []).append((c, valid))
    tables = inv.tabular()
    bindings: list[ToolBinding] = []
    decisions: list[ToolDecision] = []
    for name, spec in REGISTRY.items():
        claims = needs.get(spec.capability, [])
        if not claims:
            requested = any(c.capability == spec.capability for c in req.capabilities)
            reason = (
                f"capability '{spec.capability}' was requested but not tied to any in-scope must-answer topic"
                if requested else f"no requirement needs capability '{spec.capability}'"
            )
            decisions.append(ToolDecision(tool=name, selected=False, reason=reason))
            continue
        if name == "csv_lookup" and not tables:
            decisions.append(ToolDecision(tool=name, selected=False, reason="precondition failed: no tabular document in corpus"))
            continue
        tids = sorted({t for _, v in claims for t in v})
        just = "; ".join(c.justification for c, _ in claims)[:400]
        cfg = {"files": [d.doc_id for d in tables]} if name == "csv_lookup" else {}
        bindings.append(ToolBinding(name=name, config=cfg, justification=just, topic_ids=tids))
        decisions.append(ToolDecision(tool=name, selected=True, reason=f"needed by topics {tids}: {just}"))
    return bindings, decisions
