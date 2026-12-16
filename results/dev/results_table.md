## Results

| Metric | no_cache | exact_match | semantic_cache |
|---|---|---|---|
| Requests scored / expected | 24 / 24 | 24 / 24 | 24 / 24 |
| Missing / failed | 0 / 0 | 0 / 0 | 0 / 0 |
| Cache hits | 0 | 3 | 4 |
| Hit rate | 0.0% | 12.5% | 16.7% |
| Correct hits | 0 | 3 | 4 |
| Wrong hits | 0 | 0 | 0 |
| Wrong hits as share of hits | N/A | 0.0% | 0.0% |
| Reusable requests / missed reuse | 6 / 6 | 6 / 3 | 6 / 2 |
| Reuse recall (correct hits / reusable) | 0.0% | 50.0% | 66.7% |
| LLM calls | 24 | 21 | 20 |
| Prompt tokens | N/A | N/A | N/A |
| Completion tokens | N/A | N/A | N/A |
| Total tokens | N/A | N/A | N/A |
| Median latency (ms) | 28.4 | 31.8 | 32.4 |
| p95 latency (ms) | 35.8 | 38.2 | 38.1 |
| LLM calls saved vs no_cache | 0.0% | 12.5% | 16.7% |
| Total tokens saved vs no_cache | N/A | N/A | N/A |
| Median latency reduction vs no_cache | 0.0% | -12.2% | -14.1% |
| p95 latency reduction vs no_cache | 0.0% | -6.7% | -6.5% |

### Notes / warnings
- no_cache: 24 LLM-called records have no token counts; token totals are lower bounds
- exact_match: 21 LLM-called records have no token counts; token totals are lower bounds
- semantic_cache: 20 LLM-called records have no token counts; token totals are lower bounds
