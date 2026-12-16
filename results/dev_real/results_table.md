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
| Prompt tokens | 989 | 874 | 836 |
| Completion tokens | 5,186 | 4,367 | 3,961 |
| Total tokens | 6,175 | 5,241 | 4,797 |
| Median latency (ms) | 19,500.7 | 10,546.1 | 8,890.4 |
| p95 latency (ms) | 49,438.7 | 43,915.8 | 43,439.3 |
| LLM calls saved vs no_cache | 0.0% | 12.5% | 16.7% |
| Total tokens saved vs no_cache | 0.0% | 15.1% | 22.3% |
| Median latency reduction vs no_cache | 0.0% | 45.9% | 54.4% |
| p95 latency reduction vs no_cache | 0.0% | 11.2% | 12.1% |
