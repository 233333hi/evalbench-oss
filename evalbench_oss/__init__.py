"""EvalBench OSS v1.1.0 — Zero-Dependency Local AI Agent CI Regression Gate (MIT Core)."""

from .evaluators import EVALUATOR_REGISTRY, evaluate_assertion, evaluate_case
from .runner import compare_ab, generate_demo_ab_datasets, render_junit_xml, render_pr_markdown, run_benchmark

__version__ = "1.1.0"
__all__ = [
    "EVALUATOR_REGISTRY",
    "__version__",
    "compare_ab",
    "evaluate_assertion",
    "evaluate_case",
    "generate_demo_ab_datasets",
    "render_junit_xml",
    "render_pr_markdown",
    "run_benchmark",
]
