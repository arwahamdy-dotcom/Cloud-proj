## Results

| Metric | t0.70 | t0.75 | t0.80 | t0.85 | t0.90 | t0.92 | t0.95 | t0.96 | t0.97 | t0.98 |
|---|---|---|---|---|---|---|---|---|---|---|
| Requests scored / expected | 400 / 400 | 400 / 400 | 400 / 400 | 400 / 400 | 400 / 400 | 400 / 400 | 400 / 400 | 400 / 400 | 400 / 400 | 400 / 400 |
| Missing / failed | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Cache hits | 148 | 134 | 126 | 114 | 95 | 83 | 74 | 69 | 63 | 56 |
| Hit rate | 37.0% | 33.5% | 31.5% | 28.5% | 23.8% | 20.8% | 18.5% | 17.2% | 15.8% | 14.0% |
| Correct hits | 99 | 95 | 90 | 87 | 80 | 75 | 70 | 66 | 61 | 55 |
| Wrong hits | 49 | 39 | 36 | 27 | 15 | 8 | 4 | 3 | 2 | 1 |
| Wrong hits as share of hits | 33.1% | 29.1% | 28.6% | 23.7% | 15.8% | 9.6% | 5.4% | 4.3% | 3.2% | 1.8% |
| Reusable requests / missed reuse | 100 / 1 | 100 / 5 | 100 / 10 | 100 / 13 | 100 / 20 | 100 / 25 | 100 / 30 | 100 / 34 | 100 / 39 | 100 / 45 |
| Reuse recall (correct hits / reusable) | 99.0% | 95.0% | 90.0% | 87.0% | 80.0% | 75.0% | 70.0% | 66.0% | 61.0% | 55.0% |
| LLM calls | 252 | 266 | 274 | 286 | 305 | 317 | 326 | 331 | 337 | 344 |
| Prompt tokens | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Completion tokens | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Total tokens | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A |
| Median latency (ms) | 33.6 | 33.8 | 34.3 | 33.4 | 33.2 | 34.2 | 33.7 | 33.5 | 33.7 | 33.1 |
| p95 latency (ms) | 39.0 | 42.2 | 43.4 | 39.4 | 38.7 | 42.5 | 43.2 | 40.2 | 40.7 | 37.6 |

### Notes / warnings
- t0.70: 252 LLM-called records have no token counts; token totals are lower bounds
- t0.75: 266 LLM-called records have no token counts; token totals are lower bounds
- t0.80: 274 LLM-called records have no token counts; token totals are lower bounds
- t0.85: 286 LLM-called records have no token counts; token totals are lower bounds
- t0.90: 305 LLM-called records have no token counts; token totals are lower bounds
- t0.92: 317 LLM-called records have no token counts; token totals are lower bounds
- t0.95: 326 LLM-called records have no token counts; token totals are lower bounds
- t0.96: 331 LLM-called records have no token counts; token totals are lower bounds
- t0.97: 337 LLM-called records have no token counts; token totals are lower bounds
- t0.98: 344 LLM-called records have no token counts; token totals are lower bounds
