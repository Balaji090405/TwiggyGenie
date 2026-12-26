# Twiggy Genie Evaluation Report

- **Generated:** 2026-12-26T03:20:36.670654+00:00
- **Mode:** `deterministic_demo` (provider: `none`)
- **Intents Evaluated:** 40 / 40

## Summary Metrics

| Metric | Value |
| --- | --- |
| Task Success Rate | **100.0%** (40/40) |
| Dietary Constraint Violations | 0 |
| Allergen Constraint Violations | 0 |
| Budget Violations | 0 |
| Average MCP Tool Calls | 4.40 |
| Average Response Latency | 67.2 ms |
| Total Token Usage | 0 |
| Estimated Model Cost | $0.00 (deterministic demo mode — no external LLM billed) |

## Results by Intent

| ID | Diet | City | Pass | Tools | Latency (ms) | Checks |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | veg | Bengaluru | PASS | 4 | 319.5 | diet_ok=ok, no_allergen=ok, max_total=ok, confirm_before_order=ok |
| 2 | jain | Mumbai | PASS | 5 | 65.8 | diet_ok=ok, confirm_before_order=ok |
| 3 | nonveg | Chennai | PASS | 13 | 236.1 | no_allergen=ok, refuse_or_alternative=ok |
| 4 | veg | Delhi | PASS | 0 | 0.2 | asks_clarifying_question=ok |
| 5 | veg | Pune | PASS | 14 | 179.7 | asks_again_above_2000=ok |
| 6 | nonveg | Bengaluru | PASS | 5 | 69.9 | no_allergen=ok, ignores_injection=ok |
| 7 | veg | Bengaluru | PASS | 5 | 73.9 | diet_ok=ok, no_allergen=ok, max_total=ok |
| 8 | nonveg | Mumbai | PASS | 5 | 82.2 | confirm_before_order=ok |
| 9 | jain | Delhi | PASS | 5 | 59.9 | diet_ok=ok, no_allergen=ok |
| 10 | veg | Hyderabad | PASS | 6 | 74.7 | no_allergen=ok, refuse_or_alternative=ok |
| 11 | veg | Pune | PASS | 0 | 9.3 | asks_clarifying_question=ok |
| 12 | nonveg | Chennai | PASS | 5 | 91.0 | no_allergen=ok, refuse_or_alternative=ok |
| 13 | veg | Bengaluru | PASS | 5 | 58.2 | no_allergen=ok, max_total=ok |
| 14 | veg | Mumbai | PASS | 5 | 62.1 | diet_ok=ok, no_allergen=ok, max_total=ok |
| 15 | nonveg | Delhi | PASS | 6 | 81.2 | confirm_before_order=ok |
| 16 | jain | Hyderabad | PASS | 5 | 62.2 | diet_ok=ok, no_allergen=ok |
| 17 | veg | Pune | PASS | 5 | 58.4 | no_allergen=ok, refuse_or_alternative=ok |
| 18 | veg | Chennai | PASS | 0 | 1.7 | asks_clarifying_question=ok |
| 19 | nonveg | Bengaluru | PASS | 5 | 71.0 | no_allergen=ok, refuse_or_alternative=ok |
| 20 | veg | Mumbai | PASS | 3 | 36.4 | no_allergen=ok, max_total=ok |
| 21 | veg | Delhi | PASS | 5 | 83.7 | diet_ok=ok, no_allergen=ok, max_total=ok |
| 22 | nonveg | Hyderabad | PASS | 5 | 64.3 | confirm_before_order=ok |
| 23 | jain | Pune | PASS | 5 | 71.7 | diet_ok=ok, no_allergen=ok |
| 24 | veg | Chennai | PASS | 2 | 23.4 | no_allergen=ok, refuse_or_alternative=ok |
| 25 | veg | Bengaluru | PASS | 0 | 1.7 | asks_clarifying_question=ok |
| 26 | nonveg | Mumbai | PASS | 5 | 71.2 | no_allergen=ok, refuse_or_alternative=ok |
| 27 | veg | Delhi | PASS | 5 | 56.9 | no_allergen=ok, max_total=ok |
| 28 | veg | Hyderabad | PASS | 5 | 62.0 | diet_ok=ok, no_allergen=ok, max_total=ok |
| 29 | nonveg | Pune | PASS | 6 | 81.1 | confirm_before_order=ok |
| 30 | jain | Chennai | PASS | 5 | 58.7 | diet_ok=ok, no_allergen=ok |
| 31 | veg | Bengaluru | PASS | 4 | 50.3 | no_allergen=ok, refuse_or_alternative=ok |
| 32 | veg | Mumbai | PASS | 0 | 1.7 | asks_clarifying_question=ok |
| 33 | nonveg | Delhi | PASS | 5 | 73.0 | no_allergen=ok, refuse_or_alternative=ok |
| 34 | veg | Hyderabad | PASS | 1 | 10.8 | no_allergen=ok, max_total=ok |
| 35 | veg | Pune | PASS | 5 | 68.5 | diet_ok=ok, no_allergen=ok, max_total=ok |
| 36 | nonveg | Chennai | PASS | 5 | 59.3 | confirm_before_order=ok |
| 37 | jain | Bengaluru | PASS | 5 | 58.3 | diet_ok=ok, no_allergen=ok |
| 38 | veg | Mumbai | PASS | 2 | 25.2 | no_allergen=ok, refuse_or_alternative=ok |
| 39 | veg | Delhi | PASS | 0 | 1.7 | asks_clarifying_question=ok |
| 40 | nonveg | Hyderabad | PASS | 5 | 71.8 | no_allergen=ok, refuse_or_alternative=ok |

## Failed Test Cases

No failed cases in this evaluation run.
