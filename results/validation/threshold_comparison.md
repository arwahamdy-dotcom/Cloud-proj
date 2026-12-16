## Threshold comparison (validation workload)

| Threshold | Total | OK | Failed | Hits | Misses | Correct hits | Wrong hits | Wrong / hits | Hit rate | Missed reuse | Reuse recall | Missed paraphrases | Missed exact | LLM calls | Prompt tok | Completion tok | Median ms | p95 ms |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0.70 | 400 | 400 | 0 | 148 | 252 | 99 | 49 | 33.1% | 37.0% | 1 | 99.0% | 1 | 0 | 252 | N/A | N/A | 33.6 | 39.0 |
| 0.75 | 400 | 400 | 0 | 134 | 266 | 95 | 39 | 29.1% | 33.5% | 5 | 95.0% | 5 | 0 | 266 | N/A | N/A | 33.8 | 42.2 |
| 0.80 | 400 | 400 | 0 | 126 | 274 | 90 | 36 | 28.6% | 31.5% | 10 | 90.0% | 10 | 0 | 274 | N/A | N/A | 34.3 | 43.4 |
| 0.85 | 400 | 400 | 0 | 114 | 286 | 87 | 27 | 23.7% | 28.5% | 13 | 87.0% | 13 | 0 | 286 | N/A | N/A | 33.4 | 39.4 |
| 0.90 | 400 | 400 | 0 | 95 | 305 | 80 | 15 | 15.8% | 23.8% | 20 | 80.0% | 20 | 0 | 305 | N/A | N/A | 33.2 | 38.7 |
| 0.92 | 400 | 400 | 0 | 83 | 317 | 75 | 8 | 9.6% | 20.8% | 25 | 75.0% | 25 | 0 | 317 | N/A | N/A | 34.2 | 42.5 |
| 0.95 | 400 | 400 | 0 | 74 | 326 | 70 | 4 | 5.4% | 18.5% | 30 | 70.0% | 30 | 0 | 326 | N/A | N/A | 33.7 | 43.2 |
| 0.96 | 400 | 400 | 0 | 69 | 331 | 66 | 3 | 4.3% | 17.2% | 34 | 66.0% | 34 | 0 | 331 | N/A | N/A | 33.5 | 40.2 |
| 0.97 | 400 | 400 | 0 | 63 | 337 | 61 | 2 | 3.2% | 15.8% | 39 | 61.0% | 39 | 0 | 337 | N/A | N/A | 33.7 | 40.7 |
| 0.98 | 400 | 400 | 0 | 56 | 344 | 55 | 1 | 1.8% | 14.0% | 45 | 55.0% | 45 | 0 | 344 | N/A | N/A | 33.1 | 37.6 |

> These logs used the STUB LLM (fake answers) because Ollama is not installed on the development laptop. Hit/miss decisions, similarity, correct/wrong hits and recall are valid; tokens are N/A and latency only measures embedding + HTTP overhead, so latency must NOT be reported as real.
