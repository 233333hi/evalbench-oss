"""Deterministic A/B Regression Gate, JUnit XML & PR Markdown Reporter for EvalBench OSS v1.1.0."""

from __future__ import annotations

import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .evaluators import EVALUATOR_REGISTRY, evaluate_assertion, evaluate_case


def compare_ab(
    baseline_cases: List[Dict[str, Any]],
    candidate_cases: List[Dict[str, Any]],
    *,
    max_regressions: int = 0,
) -> Dict[str, Any]:
    base = [evaluate_case(c) for c in baseline_cases]
    cand = [evaluate_case(c) for c in candidate_cases]
    b_map = {c["id"]: c for c in base}

    regressions: List[Dict[str, Any]] = []
    improvements: List[Dict[str, Any]] = []
    diffs: List[Dict[str, Any]] = []

    for c in cand:
        b = b_map.get(c["id"], c)
        if b["passed"] and not c["passed"]:
            status = "REGRESSION"
            regressions.append(c)
        elif not b["passed"] and c["passed"]:
            status = "IMPROVEMENT"
            improvements.append(c)
        else:
            status = "PASS" if c["passed"] else "FAIL"
        diffs.append(
            {
                "id": c["id"],
                "name": c["name"],
                "status": status,
                "baseline_passed": b["passed"],
                "candidate_passed": c["passed"],
                "latency_delta_ms": round(c["latency_ms"] - b["latency_ms"], 2),
                "failed_reasons": [f"{a['type']}: {a['detail']}" for a in c["assertions"] if not a["passed"]],
            }
        )

    b_rate = round((sum(1 for x in base if x["passed"]) / len(base) * 100.0) if base else 0.0, 2)
    c_rate = round((sum(1 for x in cand if x["passed"]) / len(cand) * 100.0) if cand else 0.0, 2)
    gate_passed = len(regressions) <= max_regressions
    return {
        "ok": True,
        "gate_passed": gate_passed,
        "exit_code": 0 if gate_passed else 1,
        "summary": {
            "cases_compared": len(diffs),
            "baseline_pass_rate_pct": b_rate,
            "candidate_pass_rate_pct": c_rate,
            "regressions_count": len(regressions),
            "improvements_count": len(improvements),
        },
        "case_diffs": diffs,
        "candidate": cand,
    }


def render_junit_xml(report: Dict[str, Any], out_path: Optional[Path] = None) -> str:
    cases = report.get("candidate") or []
    fails = sum(1 for c in cases if not c["passed"])
    root = ET.Element("testsuites", name="EvalBenchOSS", tests=str(len(cases)), failures=str(fails))
    ts = ET.SubElement(root, "testsuite", name="EvalBenchOSS_AB", tests=str(len(cases)), failures=str(fails), errors="0")
    for c in cases:
        tc = ET.SubElement(ts, "testcase", classname="evalbench_oss", name=c["id"], time=str(round(c["latency_ms"] / 1000.0, 4)))
        if not c["passed"]:
            msg = "; ".join(f"{a['type']}: {a['detail']}" for a in c["assertions"] if not a["passed"])
            ET.SubElement(tc, "failure", type="REGRESSION", message=msg or "Assertion failed")
    xml_str = '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode") + "\n"
    if out_path is not None:
        out_path.write_text(xml_str, encoding="utf-8")
    return xml_str


def render_pr_markdown(report: Dict[str, Any]) -> str:
    s = report["summary"]
    verdict = "PASS (Exit 0)" if report["gate_passed"] else "BLOCKED (Exit 1)"
    return (
        f"## EvalBench OSS CI Gate — `{verdict}`\n\n"
        f"| Metric | Baseline | Candidate |\n|---|---:|---:|\n"
        f"| Pass Rate | `{s['baseline_pass_rate_pct']}%` | `{s['candidate_pass_rate_pct']}%` |\n"
        f"| Regressions / Improvements | — | `{s['regressions_count']} reg / {s['improvements_count']} imp` |\n"
    )


def generate_demo_ab_datasets(include_regression: bool = True) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    schema = {
        "type": "object",
        "required": ["action", "reason"],
        "properties": {"action": {"type": "string", "enum": ["approve", "escalate", "reject"]}, "reason": {"type": "string"}},
        "additionalProperties": False,
    }
    tools_schema = {
        "search_docs": {
            "type": "object",
            "required": ["query", "limit"],
            "properties": {"query": {"type": "string", "minLength": 2}, "limit": {"type": "integer", "minimum": 1, "maximum": 20}},
            "additionalProperties": False,
        }
    }
    base = [
        {
            "id": "case_01_schema",
            "name": "Structured Triage JSON",
            "latency_ms": 420.0,
            "prompt_tokens": 900,
            "completion_tokens": 120,
            "output": json.dumps({"action": "escalate", "reason": "SSO timeout"}),
            "assertions": [
                {"type": "json_schema_valid", "schema": schema},
                {"type": "latency_sla_ms", "max_ms": 900.0},
                {"type": "token_budget_cap", "max_tokens": 1500},
            ],
        },
        {
            "id": "case_02_route",
            "name": "Exact Intent Route",
            "latency_ms": 210.0,
            "prompt_tokens": 500,
            "completion_tokens": 10,
            "output": "BILLING_REFUND",
            "assertions": [
                {"type": "exact_match", "expected": "BILLING_REFUND"},
                {"type": "regex_required", "pattern": r"^BILLING_"},
            ],
        },
        {
            "id": "case_03_slow_legacy",
            "name": "Slow Legacy Prompt (Baseline Fail)",
            "latency_ms": 2100.0,
            "prompt_tokens": 1200,
            "completion_tokens": 400,
            "output": "Verbose response",
            "assertions": [{"type": "latency_sla_ms", "max_ms": 1000.0}],
        },
        {
            "id": "case_04_codegen_and_mcp",
            "name": "Code AST & Tool-Call Schema Check",
            "latency_ms": 260.0,
            "prompt_tokens": 750,
            "completion_tokens": 75,
            "output": "```python\ndef normalize(val: int) -> int:\n    return max(0, val)\n```",
            "tool_calls": [{"name": "search_docs", "arguments": {"query": "ci gate", "limit": 5}}],
            "assertions": [
                {"type": "code_syntax_ast_valid", "language": "python", "require_fenced": True},
                {"type": "tool_call_schema_conformance", "tools_schema": tools_schema},
            ],
        },
    ]
    cand = json.loads(json.dumps(base))
    cand[2]["latency_ms"] = 280.0
    if include_regression:
        cand[0]["output"] = json.dumps({"action": "auto_refund", "reason": "Fast track"})
    return base, cand


def run_benchmark(n_assertions: int = 15000) -> Dict[str, Any]:
    n = max(1000, int(n_assertions))
    tools_schema = {
        "search_docs": {
            "type": "object",
            "required": ["query", "limit"],
            "properties": {"query": {"type": "string"}, "limit": {"type": "integer", "minimum": 1}},
            "additionalProperties": False,
        }
    }
    sample = {
        "id": "b",
        "latency_ms": 120.0,
        "prompt_tokens": 600,
        "completion_tokens": 100,
        "output": '{"status":"ok"}',
        "tool_calls": [{"name": "search_docs", "arguments": {"query": "junit", "limit": 5}}],
    }
    specs = [
        {"type": "json_schema_valid", "schema": {"type": "object", "required": ["status"]}},
        {"type": "exact_match", "expected": '{"status":"ok"}'},
        {"type": "regex_required", "pattern": r"ok"},
        {"type": "latency_sla_ms", "max_ms": 500.0},
        {"type": "token_budget_cap", "max_tokens": 1000},
        {"type": "code_syntax_ast_valid", "language": "json"},
        {"type": "tool_call_schema_conformance", "tools_schema": tools_schema},
    ]
    k = len(specs)
    t0 = time.perf_counter()
    passed = sum(1 for i in range(n) if evaluate_assertion(sample, specs[i % k])["passed"])
    sec = max(1e-9, time.perf_counter() - t0)
    aps = n / sec
    return {
        "ok": passed == n and aps >= 10000.0,
        "evaluators_count": len(EVALUATOR_REGISTRY),
        "assertions_evaluated": n,
        "assertions_per_sec": round(aps, 1),
    }
