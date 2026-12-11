"""Isolated standalone tests for EvalBench OSS v1.1.0 (MIT Core)."""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from evalbench_oss import (
    EVALUATOR_REGISTRY,
    __version__,
    compare_ab,
    evaluate_assertion,
    generate_demo_ab_datasets,
    render_junit_xml,
    render_pr_markdown,
    run_benchmark,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_evaluators_pure_stdlib_ast_and_version() -> None:
    assert __version__ == "1.1.0"
    src = (REPO_ROOT / "evalbench_oss" / "evaluators.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    stdlib = set(sys.stdlib_module_names) | {"__future__"}
    non_stdlib = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top not in stdlib:
                    non_stdlib.append(top)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            top = node.module.split(".")[0]
            if top not in stdlib:
                non_stdlib.append(top)
    assert non_stdlib == []


def test_all_7_oss_evaluators() -> None:
    assert len(EVALUATOR_REGISTRY) == 7
    assert evaluate_assertion({"output": '{"a": 1}'}, {"type": "json_schema_valid", "schema": {"type": "object", "required": ["a"]}})["passed"] is True
    assert evaluate_assertion({"output": "hello"}, {"type": "exact_match", "expected": "HELLO"})["passed"] is True
    assert evaluate_assertion({"output": "ref-14-day"}, {"type": "regex_required", "pattern": r"14-day"})["passed"] is True
    assert evaluate_assertion({"latency_ms": 120.0}, {"type": "latency_sla_ms", "max_ms": 500.0})["passed"] is True
    assert evaluate_assertion({"prompt_tokens": 400, "completion_tokens": 100}, {"type": "token_budget_cap", "max_tokens": 600})["passed"] is True

    # v1.1.0 mirrored evaluators
    assert evaluate_assertion({"output": "```python\ndef f(x):\n    return x + 1\n```"}, {"type": "code_syntax_ast_valid", "require_fenced": True})["passed"] is True
    assert evaluate_assertion({"output": "```python\ndef broken(x)\n    return x\n```"}, {"type": "code_syntax_ast_valid"})["passed"] is False

    ts = {
        "search_docs": {
            "type": "object",
            "required": ["query", "limit"],
            "properties": {"query": {"type": "string", "minLength": 1}, "limit": {"type": "integer", "minimum": 1}},
            "additionalProperties": False,
        }
    }
    assert evaluate_assertion({"tool_calls": [{"name": "search_docs", "arguments": {"query": "ci", "limit": 3}}]}, {"type": "tool_call_schema_conformance", "tools_schema": ts})["passed"] is True
    assert evaluate_assertion({"tool_calls": [{"name": "search_docs", "arguments": {"query": "ci", "limit": 3, "extra": True}}]}, {"type": "tool_call_schema_conformance", "tools_schema": ts})["passed"] is False


def test_ab_regression_vs_clean_exit_codes_and_junit_xml() -> None:
    b1, c1 = generate_demo_ab_datasets(include_regression=True)
    r1 = compare_ab(b1, c1)
    assert r1["exit_code"] == 1 and r1["summary"]["regressions_count"] == 1
    root = ET.fromstring(render_junit_xml(r1))
    assert int(root.attrib["tests"]) == 4 and int(root.attrib["failures"]) == 1
    assert "BLOCKED" in render_pr_markdown(r1)

    b2, c2 = generate_demo_ab_datasets(include_regression=False)
    r2 = compare_ab(b2, c2)
    assert r2["exit_code"] == 0 and r2["summary"]["regressions_count"] == 0 and r2["summary"]["improvements_count"] == 1


def test_throughput_over_100k_assertions_per_sec() -> None:
    bm = run_benchmark(15000)
    assert bm["ok"] is True and bm["assertions_per_sec"] >= 100000.0


def test_cli_self_test_and_demo_exit_codes() -> None:
    cp = subprocess.run([sys.executable, "-m", "evalbench_oss.cli", "self-test"], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
    assert cp.returncode == 0, cp.stderr
    st = json.loads(cp.stdout)
    assert st["ok"] is True and st["evaluators"] == 7 and st["version"] == "1.1.0"

    cp_reg = subprocess.run([sys.executable, "-m", "evalbench_oss.cli", "demo"], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
    assert cp_reg.returncode == 1
    cp_ok = subprocess.run([sys.executable, "-m", "evalbench_oss.cli", "demo", "--clean"], cwd=str(REPO_ROOT), capture_output=True, text=True, timeout=30)
    assert cp_ok.returncode == 0
