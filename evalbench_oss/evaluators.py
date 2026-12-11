"""7 Pure-Stdlib Deterministic CI Evaluators for EvalBench OSS v1.1.0 (MIT Core).

Evaluators included:
  1. `json_schema_valid`
  2. `exact_match`
  3. `regex_required`
  4. `latency_sla_ms`
  5. `token_budget_cap`
  6. `code_syntax_ast_valid` (v1.1.0)
  7. `tool_call_schema_conformance` (v1.1.0)
"""

from __future__ import annotations

import ast
import functools
import json
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

_FENCED_CODE_RX = re.compile(r"```([a-zA-Z0-9_+-]*)[ \t]*\r?\n(.*?)```", re.DOTALL)
_SQL_KW_RX = re.compile(
    r"\b(?:SELECT|INSERT|UPDATE|DELETE|CREATE|ALTER|DROP|WITH|EXPLAIN|BEGIN|COMMIT|ROLLBACK|PRAGMA|MERGE|UPSERT|VALUES)\b",
    re.IGNORECASE,
)
_SQL_BAD_SEQ_RX = re.compile(r"\bFROM\s+(?:WHERE|GROUP|ORDER|HAVING|LIMIT|;|$)", re.IGNORECASE)


@functools.lru_cache(maxsize=256)
def _compile_rx(pattern: str, ignore_case: bool = True) -> re.Pattern[str]:
    return re.compile(pattern, re.IGNORECASE if ignore_case else 0)


def _check_schema(obj: Any, schema: Dict[str, Any], path: str = "$") -> List[str]:
    errs: List[str] = []
    expected_type = schema.get("type")
    if expected_type is not None:
        types = expected_type if isinstance(expected_type, list) else [expected_type]
        ok_t = False
        for t in types:
            if t == "object" and isinstance(obj, dict):
                ok_t = True
            elif t == "array" and isinstance(obj, list):
                ok_t = True
            elif t == "string" and isinstance(obj, str):
                ok_t = True
            elif t == "integer" and isinstance(obj, int) and not isinstance(obj, bool):
                ok_t = True
            elif t == "number" and isinstance(obj, (int, float)) and not isinstance(obj, bool):
                ok_t = True
            elif t == "boolean" and isinstance(obj, bool):
                ok_t = True
            elif t == "null" and obj is None:
                ok_t = True
        if not ok_t:
            return [f"{path}: expected type {expected_type}, got {type(obj).__name__}"]

    if "enum" in schema and obj not in schema["enum"]:
        errs.append(f"{path}: {obj!r} not in enum {schema['enum']!r}")

    if isinstance(obj, str):
        if "minLength" in schema and len(obj) < int(schema["minLength"]):
            errs.append(f"{path}: length {len(obj)} < minLength {schema['minLength']}")
        if "maxLength" in schema and len(obj) > int(schema["maxLength"]):
            errs.append(f"{path}: length {len(obj)} > maxLength {schema['maxLength']}")
        if "pattern" in schema and not _compile_rx(str(schema["pattern"]), ignore_case=False).search(obj):
            errs.append(f"{path}: string does not match pattern {schema['pattern']!r}")

    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        if "minimum" in schema and obj < float(schema["minimum"]):
            errs.append(f"{path}: {obj} < minimum {schema['minimum']}")
        if "maximum" in schema and obj > float(schema["maximum"]):
            errs.append(f"{path}: {obj} > maximum {schema['maximum']}")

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

    if isinstance(obj, list):
        if "minItems" in schema and len(obj) < int(schema["minItems"]):
            errs.append(f"{path}: items {len(obj)} < minItems {schema['minItems']}")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for idx, elem in enumerate(obj):
                errs.extend(_check_schema(elem, item_schema, f"{path}[{idx}]"))

    return errs


def _check_balanced_delimiters(code: str, *, allow_backtick: bool = True, hash_comments: bool = False) -> Optional[str]:
    pairs = {"(": ")", "[": "]", "{": "}"}
    closers = {")": "(", "]": "[", "}": "{"}
    stack: List[Tuple[str, int]] = []
    n = len(code)
    i = 0
    line = 1
    in_str: Optional[str] = None
    in_line_comment = False
    in_block_comment = False
    block_start_line = 1
    str_start_line = 1

    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if ch == "\n":
            line += 1
            in_line_comment = False
            i += 1
            continue
        if in_line_comment:
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
            else:
                i += 1
            continue
        if in_str is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
            i += 1
            continue

        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "-" and nxt == "-" and not allow_backtick:
            in_line_comment = True
            i += 2
            continue
        if hash_comments and ch == "#":
            in_line_comment = True
            i += 1
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            block_start_line = line
            i += 2
            continue
        if ch in ("'", '"') or (allow_backtick and ch == "`"):
            in_str = ch
            str_start_line = line
            i += 1
            continue
        if ch in pairs:
            stack.append((ch, line))
        elif ch in closers:
            if not stack or stack[-1][0] != closers[ch]:
                return f"line {line}: mismatched closing '{ch}'"
            stack.pop()
        i += 1

    if in_block_comment:
        return f"line {block_start_line}: unclosed block comment '/*'"
    if in_str is not None:
        return f"line {str_start_line}: unclosed string literal ({in_str})"
    if stack:
        op, op_line = stack[-1]
        return f"line {op_line}: unclosed '{op}'"
    return None


def _validate_yaml_pure_stdlib(code: str) -> Optional[str]:
    non_empty = 0
    in_block_scalar_indent: Optional[int] = None
    for idx, raw_line in enumerate(code.splitlines(), 1):
        if "\t" in raw_line[: len(raw_line) - len(raw_line.lstrip(" \t"))]:
            return f"line {idx}: tab indentation is invalid in YAML"
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#") or stripped in ("---", "..."):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        if in_block_scalar_indent is not None:
            if indent > in_block_scalar_indent:
                non_empty += 1
                continue
            in_block_scalar_indent = None
        non_empty += 1
        if stripped.startswith("- ") or stripped == "-":
            if stripped[1:].strip().endswith(("|", ">", "|-", ">-")):
                in_block_scalar_indent = indent
            continue
        if stripped.startswith(("{", "[")):
            continue
        if ":" not in stripped:
            return f"line {idx}: expected 'key: value' mapping or '- item' sequence"
        key_part, _, val_part = stripped.partition(":")
        if not key_part.strip():
            return f"line {idx}: empty mapping key before ':'"
        if val_part and not val_part.startswith((" ", "\t")) and not val_part.startswith("//"):
            return f"line {idx}: missing space after ':' in mapping"
        if val_part.strip() in ("|", ">", "|-", ">-", "|+", ">+"):
            in_block_scalar_indent = indent
    if non_empty == 0:
        return "empty YAML block"
    return _check_balanced_delimiters(code, allow_backtick=False, hash_comments=True)


def _validate_code_block(lang: str, code: str) -> Optional[str]:
    norm = (lang or "python").strip().lower()
    snippet = code.strip()
    if not snippet:
        return "empty code block"
    if norm in ("python", "py", "python3"):
        try:
            ast.parse(code)
            return None
        except SyntaxError as exc:
            return f"Python SyntaxError line {exc.lineno}: {exc.msg}"
    if norm == "json":
        try:
            json.loads(snippet)
            return None
        except json.JSONDecodeError as exc:
            return f"JSONDecodeError line {exc.lineno}: {exc.msg}"
    if norm in ("yaml", "yml"):
        return _validate_yaml_pure_stdlib(code)
    if norm in ("sql", "sqlite", "postgres", "postgresql", "mysql"):
        delim_err = _check_balanced_delimiters(snippet, allow_backtick=False, hash_comments=False)
        if delim_err is not None:
            return delim_err
        if not _SQL_KW_RX.search(snippet):
            return "no recognized SQL statement keyword found"
        if _SQL_BAD_SEQ_RX.search(snippet):
            return "malformed SQL FROM clause"
        return None
    return _check_balanced_delimiters(code, allow_backtick=True, hash_comments=False)


def _normalize_tools_schema(raw_schema: Any) -> Dict[str, Dict[str, Any]]:
    if isinstance(raw_schema, dict):
        out: Dict[str, Dict[str, Any]] = {}
        for name, spec in raw_schema.items():
            if isinstance(spec, dict):
                if "inputSchema" in spec and isinstance(spec["inputSchema"], dict):
                    out[str(name)] = spec["inputSchema"]
                elif "parameters" in spec and isinstance(spec["parameters"], dict):
                    out[str(name)] = spec["parameters"]
                else:
                    out[str(name)] = spec
        return out
    if isinstance(raw_schema, list):
        out = {}
        for item in raw_schema:
            if not isinstance(item, dict):
                continue
            fn = item.get("function") if isinstance(item.get("function"), dict) else item
            name = str(fn.get("name") or "").strip()
            if not name:
                continue
            sch = fn.get("inputSchema") or fn.get("parameters") or fn.get("schema") or {}
            if isinstance(sch, dict):
                out[name] = sch
        return out
    return {}


def _extract_tool_call_items(case: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], Optional[str]]:
    raw = case.get("tool_calls")
    if raw is None:
        raw_out = case.get("output")
        if isinstance(raw_out, str):
            s = raw_out.strip()
            if not s:
                return [], None
            try:
                raw = json.loads(s)
            except json.JSONDecodeError as exc:
                return [], f"Invalid tool-call JSON: {exc.msg}"
        else:
            raw = raw_out
    if raw is None:
        return [], None
    if isinstance(raw, dict):
        items_raw = raw["tool_calls"] if isinstance(raw.get("tool_calls"), list) else [raw]
    elif isinstance(raw, list):
        items_raw = raw
    else:
        return [], f"Unsupported tool_calls payload type: {type(raw).__name__}"

    calls: List[Dict[str, Any]] = []
    for idx, entry in enumerate(items_raw):
        if not isinstance(entry, dict):
            return [], f"call[{idx}]: expected object, got {type(entry).__name__}"
        fn_block = entry.get("function") if isinstance(entry.get("function"), dict) else entry
        name = str(fn_block.get("name") or entry.get("tool") or "").strip()
        if not name:
            return [], f"call[{idx}]: missing tool name"
        args_raw = fn_block.get("arguments", fn_block.get("params", fn_block.get("input", {})))
        if isinstance(args_raw, str):
            try:
                args_obj = json.loads(args_raw) if args_raw.strip() else {}
            except json.JSONDecodeError as exc:
                return [], f"call[{idx}] ({name}): malformed JSON arguments ({exc.msg})"
        else:
            args_obj = args_raw
        if not isinstance(args_obj, dict):
            return [], f"call[{idx}] ({name}): arguments must be a JSON object"
        calls.append({"name": name, "arguments": args_obj})
    return calls, None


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


def eval_code_syntax_ast_valid(case: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    text = str(case.get("output") or "")
    default_lang = str(params.get("language") or "python").strip().lower()
    require_fenced = bool(params.get("require_fenced", False))
    blocks = _FENCED_CODE_RX.findall(text) if "```" in text else []
    if not blocks:
        if require_fenced:
            return {"passed": False, "score": 0.0, "detail": "No fenced markdown code block found"}
        if not text.strip():
            return {"passed": False, "score": 0.0, "detail": "Empty code output"}
        err = _validate_code_block(default_lang, text)
        return {
            "passed": err is None,
            "score": 1.0 if err is None else 0.0,
            "detail": "All 1 code block(s) parsed cleanly" if err is None else f"block[1] ({default_lang}): {err}",
        }
    errors: List[str] = []
    valid_count = 0
    for idx, (tag, body) in enumerate(blocks, 1):
        lang = (tag or default_lang).strip().lower()
        err = _validate_code_block(lang, body)
        if err is None:
            valid_count += 1
        else:
            errors.append(f"block[{idx}] ({lang}): {err}")
    ok = len(errors) == 0 and valid_count == len(blocks)
    return {
        "passed": ok,
        "score": round(valid_count / max(1, len(blocks)), 4),
        "detail": f"All {len(blocks)} code block(s) parsed cleanly" if ok else "; ".join(errors[:3]),
    }


def eval_tool_call_schema_conformance(case: Dict[str, Any], params: Dict[str, Any]) -> Dict[str, Any]:
    raw_tools = params.get("tools_schema") if "tools_schema" in params else params.get("tools") or case.get("tools_schema")
    if isinstance(raw_tools, dict) and raw_tools:
        first_v = next(iter(raw_tools.values()))
        tools_map = raw_tools if (isinstance(first_v, dict) and "inputSchema" not in first_v and "parameters" not in first_v) else _normalize_tools_schema(raw_tools)
    else:
        tools_map = _normalize_tools_schema(raw_tools)
    if not tools_map:
        return {"passed": False, "score": 0.0, "detail": "Missing or empty tools_schema specification"}
    reject_extra = bool(params.get("reject_extra_args", True))
    calls, parse_err = _extract_tool_call_items(case)
    if parse_err is not None:
        return {"passed": False, "score": 0.0, "detail": parse_err}
    if not calls:
        return {"passed": False, "score": 0.0, "detail": "No tool calls found in case"}
    errors: List[str] = []
    valid_calls = 0
    for idx, call in enumerate(calls):
        name = call["name"]
        spec = tools_map.get(name)
        if spec is None:
            errors.append(f"call[{idx}]: unknown tool '{name}'")
            continue
        if "type" in spec and (not reject_extra or "additionalProperties" in spec):
            eff_schema = spec
        else:
            eff_schema = dict(spec)
            eff_schema.setdefault("type", "object")
            if reject_extra and "additionalProperties" not in eff_schema:
                eff_schema["additionalProperties"] = False
        errs = _check_schema(call["arguments"], eff_schema, path=f"$.{name}")
        if errs:
            errors.extend(f"call[{idx}] {e}" for e in errs[:3])
        else:
            valid_calls += 1
    ok = len(errors) == 0 and valid_calls == len(calls)
    return {
        "passed": ok,
        "score": round(valid_calls / len(calls), 4),
        "detail": f"All {len(calls)} tool call(s) conform to schema" if ok else "; ".join(errors[:3]),
    }


EvaluatorFn = Callable[[Dict[str, Any], Dict[str, Any]], Dict[str, Any]]

EVALUATOR_REGISTRY: Dict[str, EvaluatorFn] = {
    "json_schema_valid": eval_json_schema_valid,
    "exact_match": eval_exact_match,
    "regex_required": eval_regex_required,
    "latency_sla_ms": eval_latency_sla_ms,
    "token_budget_cap": eval_token_budget_cap,
    "code_syntax_ast_valid": eval_code_syntax_ast_valid,
    "tool_call_schema_conformance": eval_tool_call_schema_conformance,
}


def evaluate_assertion(case: Dict[str, Any], spec: Dict[str, Any]) -> Dict[str, Any]:
    ev_type = str(spec.get("type") or "").strip()
    fn = EVALUATOR_REGISTRY.get(ev_type)
    if fn is None:
        raise ValueError(f"Unknown OSS evaluator '{ev_type}'. Available: {', '.join(sorted(EVALUATOR_REGISTRY))}")
    params = spec.get("params") if isinstance(spec.get("params"), dict) else spec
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
