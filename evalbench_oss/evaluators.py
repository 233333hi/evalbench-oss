"""5 Pure-Stdlib Deterministic CI Evaluators for EvalBench OSS (MIT Core).

Evaluators included:
  1. `json_schema_valid`
  2. `exact_match`
  3. `regex_required`
  4. `latency_sla_ms`
  5. `token_budget_cap`
"""

from __future__ import annotations

import functools
import json
import re
from typing import Any, Callable, Dict, List


@functools.lru_cache(maxsize=256)
def _compile_rx(pattern: str, ignore_case: bool = True) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE if ignore_case else 0)


def _check_schema(obj: Any, schema: Dict[str, Any], path: str = "$") -> List[str]:
    errs: List[str] = []
    t = schema.get("type")
    if t == "object" and not isinstance(obj, dict):
        return [f"{path}: expected object, got {type(obj).__name__}"]
    if t == "string" and not isinstance(obj, str):
        return [f"{path}: expected string"]
    if t == "number" and (not isinstance(obj, (int, float)) or isinstance(obj, bool)):
        return [f"{path}: expected number"]
    if t == "boolean" and not isinstance(obj, bool):
        return [f"{path}: expected boolean"]
    if "enum" in schema and obj not in schema["enum"]:
        errs.append(f"{path}: {obj!r} not in enum {schema['enum']!r}")
    if isinstance(obj, dict):
        for req_k in schema.get("required") or []:
            if req_k not in obj:
                errs.append(f"{path}: missing required key '{req_k}'")
        props = schema.get("properties") or {}
        for k, v in obj.items():
            if k in props and isinstance(props[k], dict):
                errs.extend(_check_schema(v, props[k], f"{path}.{k}"))
            elif schema.get("additionalProperties") is False and k not in props:
                errs.append(f"{path}: unexpected additional property '{k}'")
    return errs


def eval_json_schema_valid(case: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    raw = case.get("output")
    schema = params.get("schema") or {}
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError as exc:
            return {"passed": False, "score": 0.0, "detail": f"Invalid JSON: {exc.msg}"}
    else:
        parsed = raw
    errs = _check_schema(parsed, schema)
    ok = len(errs) == 0
    return {"passed": ok, "score": 1.0 if ok else 0.0, "detail": "Valid JSON schema" if ok else "; ".join(errs[:3])}


def eval_exact_match(case: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    a = " ".join(str(case.get("output") or "").split())
    e = " ".join(str(params.get("expected") or "").split())
    if not params.get("case_sensitive", False):
        a, e = a.lower(), e.lower()
    ok = a == e
    return {"passed": ok, "score": 1.0 if ok else 0.0, "detail": "Exact match" if ok else f"Expected {e!r}"}


def eval_regex_required(case: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    text = str(case.get("output") or "")
    pats = params.get("patterns") if params.get("patterns") is not None else [params.get("pattern", "")]
    if isinstance(pats, str):
        pats = [pats]
    missing = [p for p in pats if p and not _compile_rx(str(p), bool(params.get("ignore_case", True))).search(text)]
    ok = len(missing) == 0
    return {"passed": ok, "score": 1.0 if ok else 0.0, "detail": "Regex matched" if ok else f"Missing regex: {missing[:2]}"}


def eval_latency_sla_ms(case: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    max_ms = float(params.get("max_ms", 1500.0))
    actual = float(case.get("latency_ms") or 0.0)
    ok = actual <= max_ms
    return {"passed": ok, "score": 1.0 if ok else round(max_ms / max(actual, 1e-6), 4), "detail": f"{actual:.1f}ms vs <={max_ms:.1f}ms"}


def eval_token_budget_cap(case: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    cap = int(params.get("max_tokens", 4096))
    used = int(case.get("total_tokens") or (int(case.get("prompt_tokens") or 0) + int(case.get("completion_tokens") or 0)))
    ok = used <= cap
    return {"passed": ok, "score": 1.0 if ok else round(cap / max(used, 1), 4), "detail": f"{used} tokens vs <={cap}"}


EvaluatorFn = Callable[[Dict[str, Any], Dict[str, Any]], Dict[str, Any]]

EVALUATOR_REGISTRY: Dict[str, EvaluatorFn] = {
    "json_schema_valid": eval_json_schema_valid,
    "exact_match": eval_exact_match,
    "regex_required": eval_regex_required,
    "latency_sla_ms": eval_latency_sla_ms,
    "token_budget_cap": eval_token_budget_cap,
}


def evaluate_assertion(case: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
    ev_type = str(spec.get("type") or "").strip()
    fn = EVALUATOR_REGISTRY.get(ev_type)
    if fn is None:
        raise ValueError(f"Unknown OSS evaluator '{ev_type}'. Available: {', '.join(sorted(EVALUATOR_REGISTRY))}")
    params = spec.get("params") if isinstance(spec.get("params"), dict) else {k: v for k, v in spec.items() if k != "type"}
    out = fn(case, params)
    return {"type": ev_type, "passed": bool(out["passed"]), "score": float(out["score"]), "detail": str(out["detail"])}


def evaluate_case(case: Dict[str, Any]) -> Dict[str, Any]:
    results = [evaluate_assertion(case, spec) for spec in (case.get("assertions") or [])]
    n = len(results)
    passed = all(r["passed"] for r in results) if n > 0 else True
    score = round(sum(r["score"] for r in results) / n, 4) if n > 0 else 1.0
    return {
        "id": str(case.get("id") or "case"),
        "name": str(case.get("name") or case.get("id") or "case"),
        "latency_ms": round(float(case.get("latency_ms") or 0.0), 3),
        "passed": passed,
        "score": score,
        "assertions": results,
    }
