# EvalBench OSS: Deterministic Local AI Agent CI Regression Gate

![EvalBench Banner](docs/assets/evalbench-github-og-1280x640.png)

**Catch prompt and model regressions in CI before merge with zero LLM-as-a-Judge API bills and zero external runtime dependencies.**

I built EvalBench OSS because calling a paid judge LLM on every pull request is noisy, slow, and wastes money checking basic contracts like valid JSON, required citations, latency ceilings, and token budgets.

- **Try Live in Browser (Zero Install):** [EvalBench Interactive A/B CI Sandbox](https://caliperdev.site/playgrounds/evalbench_live_sandbox.html)
- **Official Storefront & Pricing:** [CaliperDev (`caliperdev.site`)](https://caliperdev.site/) · [Pricing](https://caliperdev.site/pricing.html)

## 5 Pure-Stdlib Deterministic Evaluators (MIT Core)

1. `json_schema_valid`: Strict Draft-7 JSON output contract check
2. `exact_match`: Canonical normalized exact equality
3. `regex_required`: Compiled required-pattern assertion
4. `latency_sla_ms`: Per-case latency ceiling gate
5. `token_budget_cap`: Prompt + completion token ceiling

Emits native **JUnit XML** (`--junit report.xml`), **GitHub PR Markdown Diff tables**, and deterministic CI exit codes (`0` PASS / `1` regression tripped).

## Honest Caveat
Deterministic evaluators catch structural, latency, token-budget, and contract regressions at `$0` cost. Open-ended writing style or subtle subjective quality still needs human spot checks.

## 30-Second Quickstart

```bash
pip install -e .

# 1. Run E2E self-test (5 evaluators + A/B exit codes + JUnit XML + benchmark)
python -m evalbench_oss.cli self-test

# 2. Run built-in A/B regression demo (returns exit code 1 on regression, 0 with --clean)
python -m evalbench_oss.cli demo --junit report.xml
python -m evalbench_oss.cli demo --clean

# 3. Benchmark assertions/sec throughput
python -m evalbench_oss.cli benchmark --assertions 15000
```

## MIT Core vs EvalBench Pro (12-Evaluator CI Pack)

![EvalBench Pro Feature Card](docs/assets/evalbench-feature-1200x675.png)

| Capability | EvalBench OSS (MIT, Free) | EvalBench Pro (`$29` Indie / `$79` Pro / `$199` Team) |
|---|:---:|:---:|
| 5 Core Evaluators (`json_schema_valid`, `exact_match`, `regex_required`, `latency_sla_ms`, `token_budget_cap`) | Included | Included |
| 7 Additional Evaluators (`regex_forbidden`, `numeric_tolerance`, `citation_grounding_ratio`, `tool_call_sequence_exact`, `levenshtein_similarity`, `no_prompt_injection`, `cost_usd_cap`) | No | **Included (`12/12`, 385,870 assertions/sec)** |
| Bundled **AgentShield** Prompt-Injection Gate + **TokenForge** 28-Model USD Cost Cap | No | **Included** |
| Offline HTML A/B Tearsheet + Cost/p95 Regression Thresholds | No | **Included** |
| Offline `EVALP` Ed25519 Commercial License (`1-5` seats, 14-day refund) | MIT | **Included** |

- **Direct Checkout (itch.io, $29 Indie / $79 Pro / $199 Team):** [https://lllooo165.itch.io/evalbench-pro](https://lllooo165.itch.io/evalbench-pro)
- **Official Storefront & Pricing:** [https://caliperdev.site/pricing.html](https://caliperdev.site/pricing.html)

## License

MIT License (see [LICENSE](LICENSE)).
