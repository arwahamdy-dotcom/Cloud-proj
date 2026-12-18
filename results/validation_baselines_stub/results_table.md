## Results

| Metric | no_cache | exact_match | semantic_t0.96 |
|---|---|---|---|
| Requests scored / expected | 400 / 400 | 400 / 400 | 400 / 400 |
| Missing / failed | 0 / 0 | 0 / 0 | 0 / 0 |
| Cache hits | 0 | 50 | 69 |
| Hit rate | 0.0% | 12.5% | 17.2% |
| Correct hits | 0 | 50 | 66 |
| Wrong hits | 0 | 0 | 3 |
| Wrong hits as share of hits | N/A | 0.0% | 4.3% |
| Reusable requests / missed reuse | 100 / 100 | 100 / 50 | 100 / 34 |
| Reuse recall (correct hits / reusable) | 0.0% | 50.0% | 66.0% |
| LLM calls | 400 | 350 | 331 |
| Prompt tokens | N/A | N/A | N/A |
| Completion tokens | N/A | N/A | N/A |
| Total tokens | N/A | N/A | N/A |
| Median latency (ms) | 31.9 | 31.7 | 33.5 |
| p95 latency (ms) | 37.9 | 38.3 | 40.2 |
| LLM calls saved vs no_cache | 0.0% | 12.5% | 17.2% |
| Total tokens saved vs no_cache | N/A | N/A | N/A |
| Median latency reduction vs no_cache | 0.0% | 0.7% | -4.7% |
| p95 latency reduction vs no_cache | 0.0% | -1.1% | -6.1% |

### Notes / warnings
- no_cache: 400 LLM-called records have no token counts; token totals are lower bounds
- exact_match: 350 LLM-called records have no token counts; token totals are lower bounds
- semantic_t0.96: 331 LLM-called records have no token counts; token totals are lower bounds
