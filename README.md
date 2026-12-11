# EvalBench OSS v1.1.0: Deterministic Local AI Agent CI Regression Gate

![EvalBench Banner](docs/assets/evalbench-github-og-1280x640.png)

**Catch prompt, codegen, and tool-call regressions in CI before merge with zero LLM-as-a-Judge API bills and zero external runtime dependencies.**

I built EvalBench OSS because calling a paid judge model on every pull request is noisy, slow, and wastes budget checking mechanical contracts like valid JSON, parseable generated code, strict MCP/OpenAI function-call schemas, latency ceilings, and token caps.

- **Try Live in Browser (Zero Install):** [EvalBench Interactive A/B CI Sandbox](https://caliperdev.site/playgrounds/evalbench_live_sandbox.html)
- **AI Developer Tools Portal:** [CaliperDev DevTools (`caliperdev.site/devtools.html`)](https://caliperdev.site/devtools.html) · [Pricing](https://caliperdev.site/pricing.html)

## 7 Pure-Stdlib Deterministic Evaluators (MIT Core v1.1.0)

1. `json_schema_valid`: Strict Draft-7 JSON output contract check (`type`, `required`, `enum`, ranges, `additionalProperties`)
2. `exact_match`: Canonical normalized exact equality
3. `regex_required`: Compiled required-pattern assertion
4. `latency_sla_ms`: Per-case latency ceiling gate
5. `token_budget_cap`: Prompt + completion token ceiling
6. `code_syntax_ast_valid` *(new in v1.1.0)*: Pure-stdlib syntax verifier for Python (`ast.parse`), JSON, YAML, SQL, and JS/TS/Rust/Go balanced delimiters
7. `tool_call_schema_conformance` *(new in v1.1.0)*: Strict MCP / OpenAI function-call payload validator (tool names, required keys, exact types, enums, and rejecting undeclared extra arguments)

Emits native **JUnit XML** (`--junit report.xml`), **GitHub PR Markdown Diff tables**, and deterministic CI exit codes (`0` PASS / `1` regression tripped) at `> 100,000` assertions/sec.

## Honest Caveat
Deterministic evaluators catch structural, code-syntax, tool-call, latency, token-budget, and contract regressions at `$0` marginal cost. Open-ended writing style or subjective tone still needs human spot checks.

## 30-Second Quickstart

```bash
pip install -e .

# 1. Run E2E self-test (7 pure-stdlib evaluators + A/B exit codes + JUnit XML + benchmark)
python -m evalbench_oss.cli self-test

# 2. Run built-in A/B regression demo (returns exit code 1 on regression, 0 with --clean)
python -m evalbench_oss.cli demo --junit report.xml
python -m evalbench_oss.cli demo --clean

# 3. Benchmark assertions/sec throughput
python -m evalbench_oss.cli benchmark --assertions 15000
```

## MIT Core vs EvalBench Pro v1.1.0 (16-Evaluator CI Pack)

![EvalBench Pro Feature Card](docs/assets/evalbench-feature-1200x675.png)

| Capability | EvalBench OSS v1.1.0 (MIT, Free) | EvalBench Pro v1.1.0 (`$29` Indie / `$79` Pro / `$199` Team) |
|---|:---:|:---:|
| 7 Core Evaluators (`json_schema_valid`, `exact_match`, `regex_required`, `latency_sla_ms`, `token_budget_cap`, `code_syntax_ast_valid`, `tool_call_schema_conformance`) | Included | Included |
| 9 Pro Evaluators (`citation_grounding_overlap`, `pii_secret_leak_guard`, `regex_forbidden`, `numeric_tolerance`, `citation_grounding_ratio`, `tool_call_sequence_exact`, `levenshtein_similarity`, `no_prompt_injection`, `cost_usd_cap`) | No | **Included (`16/16`, 165,000+ assertions/sec)** |
| Bundled **AgentShield** Prompt-Injection Gate + **TokenForge** 28-Model USD Cost Cap | No | **Included** |
| Offline HTML A/B Tearsheet + Cost/p95 Regression Thresholds | No | **Included** |
| Offline `EVALP` Ed25519 Commercial License (`1-5` seats, 14-day refund) | MIT | **Included** |

- **Direct Checkout (itch.io, $29 Indie / $79 Pro / $199 Team):** [https://lllooo165.itch.io/evalbench-pro](https://lllooo165.itch.io/evalbench-pro)
- **AI DevTools Hub & Pricing:** [https://caliperdev.site/devtools.html](https://caliperdev.site/devtools.html) · [https://caliperdev.site/pricing.html](https://caliperdev.site/pricing.html)

## License

MIT License (see [LICENSE](LICENSE)).
