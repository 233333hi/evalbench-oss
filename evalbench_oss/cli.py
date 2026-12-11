"""CLI for EvalBench OSS v1.1.0 (MIT Core): `demo`, `compare`, `benchmark`, `self-test`."""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import List, Optional

from .evaluators import EVALUATOR_REGISTRY
from .runner import compare_ab, generate_demo_ab_datasets, render_junit_xml, render_pr_markdown, run_benchmark


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(prog="evalbench-oss", description="EvalBench OSS v1.1.0 — Zero-API-cost local AI Agent CI regression gate (MIT)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_demo = sub.add_parser("demo", help="Run built-in A/B demo")
    p_demo.add_argument("--clean", action="store_true", help="Run regression-free clean demo (exit 0)")
    p_demo.add_argument("--junit", default="")
    p_cmp = sub.add_parser("compare", help="Compare baseline & candidate JSON files")
    p_cmp.add_argument("--baseline", required=True)
    p_cmp.add_argument("--candidate", required=True)
    p_cmp.add_argument("--junit", default="")
    p_bm = sub.add_parser("benchmark", help="Benchmark throughput")
    p_bm.add_argument("--assertions", type=int, default=15000)
    sub.add_parser("self-test", help="Run E2E self verification")
    args = ap.parse_args(argv)

    if args.cmd == "demo":
        b, c = generate_demo_ab_datasets(include_regression=not args.clean)
        rep = compare_ab(b, c)
        if args.junit:
            render_junit_xml(rep, Path(args.junit))
        print(json.dumps({"gate_passed": rep["gate_passed"], "exit_code": rep["exit_code"], "summary": rep["summary"]}, indent=2))
        return int(rep["exit_code"])

    if args.cmd == "compare":
        b = json.loads(Path(args.baseline).read_text(encoding="utf-8"))
        c = json.loads(Path(args.candidate).read_text(encoding="utf-8"))
        rep = compare_ab(b, c)
        if args.junit:
            render_junit_xml(rep, Path(args.junit))
        print(render_pr_markdown(rep))
        return int(rep["exit_code"])

    if args.cmd == "benchmark":
        bm = run_benchmark(args.assertions)
        print(json.dumps(bm, indent=2))
        return 0 if bm["ok"] else 1

    if args.cmd == "self-test":
        b1, c1 = generate_demo_ab_datasets(include_regression=True)
        r1 = compare_ab(b1, c1)
        b2, c2 = generate_demo_ab_datasets(include_regression=False)
        r2 = compare_ab(b2, c2)
        ET.fromstring(render_junit_xml(r1))
        bm = run_benchmark(10000)
        ok = len(EVALUATOR_REGISTRY) == 7 and r1["exit_code"] == 1 and r2["exit_code"] == 0 and bm["ok"]
        print(json.dumps({"ok": ok, "version": "1.1.0", "evaluators": 7, "regression_rc": r1["exit_code"], "clean_rc": r2["exit_code"], "assertions_per_sec": bm["assertions_per_sec"]}, indent=2))
        return 0 if ok else 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
