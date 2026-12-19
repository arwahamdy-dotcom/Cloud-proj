#!/usr/bin/env python3
"""Role 1 - score result logs against the expected-match file and make tables + graphs.

Usage:
  python scripts/score.py --eval data/v1/eval_test.jsonl --requests data/v1/requests_test.csv \
      --run no_cache=logs/no_cache.jsonl --run exact_match=logs/exact.jsonl \
      --run semantic_cache=logs/semantic.jsonl --out results/test \
      [--manifest data/v1/manifest.json] [--model-name X --price-in 3 --price-out 15]

Threshold sweep on validation (same script, one --run per threshold):
  --run t0.70=logs/val_t70.jsonl --run t0.80=logs/val_t80.jsonl ...

Log files: .jsonl, .csv or .json, one record per request. Field-name aliases are accepted (see ALIASES).
Percentiles use numpy's default linear interpolation. Prices are USD per 1M tokens.
"""
import argparse, csv, json, sys
from pathlib import Path
import numpy as np
import pandas as pd

ALIASES = {
    "request_id": ["request_id", "id", "req_id"],
    "cache_hit": ["cache_hit", "hit", "cache_hit_status"],
    "matched_request_id": ["matched_request_id", "matched_id", "source_request_id", "source_id"],
    "llm_called": ["llm_called", "llm_call", "llm_call_status", "llm_calls"],
    "prompt_tokens": ["prompt_tokens", "input_tokens"],
    "completion_tokens": ["completion_tokens", "output_tokens"],
    "total_tokens": ["total_tokens"],
    "latency_ms": ["latency_ms", "client_latency_ms"],
    "latency_s": ["latency_s", "latency_sec", "latency_seconds", "latency"],
    "similarity": ["similarity", "similarity_score", "score"],
    "error": ["error", "err"],
    "status_code": ["status_code", "http_status", "status"],
}
NA = "N/A"


def read_records(path):
    p = Path(path)
    if not p.exists():
        sys.exit(f"Result log not found: {p}")
    if p.suffix == ".jsonl":
        return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    if p.suffix == ".json":
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, list) else d.get("results", d.get("records", []))
    with open(p, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pick(row, key):
    for a in ALIASES[key]:
        if a in row and row[a] is not None and row[a] != "":
            return row[a]
    return None


def to_bool(v):
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v > 0
    s = str(v).strip().lower()
    if s in ("true", "t", "1", "yes", "y", "hit", "called"):
        return True
    if s in ("false", "f", "0", "no", "n", "miss", "none", "not_called"):
        return False
    return None


def to_num(v):
    try:
        x = float(v)
        return None if np.isnan(x) else x
    except (TypeError, ValueError):
        return None


def normalize(row):
    tok = row.get("tokens")
    if isinstance(tok, dict):  # allow nested {"tokens": {"prompt":..,"completion":..,"total":..}}
        row = dict(row)
        row.setdefault("prompt_tokens", tok.get("prompt", tok.get("prompt_tokens", tok.get("input"))))
        row.setdefault("completion_tokens", tok.get("completion", tok.get("completion_tokens", tok.get("output"))))
        row.setdefault("total_tokens", tok.get("total", tok.get("total_tokens")))
    lat = to_num(pick(row, "latency_ms"))
    if lat is None:
        s = to_num(pick(row, "latency_s"))
        lat = s * 1000 if s is not None else None
    err = pick(row, "error")
    err = None if err is None or str(err).strip().lower() in ("", "none", "null", "nan", "false") else str(err)
    status = to_num(pick(row, "status_code"))
    if status is not None and not (200 <= status < 300) and err is None:
        err = f"http {int(status)}"
    rid = pick(row, "request_id")
    matched = pick(row, "matched_request_id")
    return {
        "request_id": None if rid is None else str(rid),
        "cache_hit": to_bool(pick(row, "cache_hit")),
        "matched_request_id": None if matched is None or str(matched).lower() in ("none", "null", "nan") else str(matched),
        "llm_called": to_bool(pick(row, "llm_called")),
        "prompt_tokens": to_num(pick(row, "prompt_tokens")),
        "completion_tokens": to_num(pick(row, "completion_tokens")),
        "total_tokens": to_num(pick(row, "total_tokens")),
        "latency_ms": lat,
        "similarity": to_num(pick(row, "similarity")),
        "error": err,
    }


def load_eval(path):
    rows = [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]
    return {r["request_id"]: r for r in rows}, [r["request_id"] for r in rows]


def score_run(label, path, ev, order, prompts):
    notes = []
    raw = [normalize(r) for r in read_records(path)]
    bad_id = [r for r in raw if r["request_id"] is None]
    if bad_id:
        notes.append(f"{len(bad_id)} records have no request_id and were ignored")
    by_id, dup = {}, 0
    for r in raw:
        if r["request_id"] is None:
            continue
        if r["request_id"] in by_id:
            dup += 1  # keep the last record for a repeated ID (e.g., a retry)
        by_id[r["request_id"]] = r
    if dup:
        notes.append(f"{dup} repeated request_ids; kept the last record for each")
    unexpected = [i for i in by_id if i not in ev]
    if unexpected:
        notes.append(f"{len(unexpected)} request_ids in the log are not in the eval file (ignored)")

    if any(r["llm_called"] is None for r in by_id.values()):
        notes.append("llm_called missing in some records: inferred as 'not a cache hit'")
    rows = []
    for rid in order:
        e = ev[rid]
        acc = set(e["acceptable_prior_ids"])
        r = by_id.get(rid)
        base = {"request_id": rid, "pair_id": e.get("pair_id"), "type": e.get("type"), "role": e.get("role"),
                "acceptable": "|".join(sorted(acc)), "prompt": prompts.get(rid, "")}
        if r is None:
            rows.append({**base, "verdict": "missing"})
            continue
        if r["error"]:
            rows.append({**base, "verdict": "failed", "error": r["error"]})
            continue
        hit = bool(r["cache_hit"])
        llm = r["llm_called"] if r["llm_called"] is not None else (not hit)
        if hit:
            ok = r["matched_request_id"] in acc
            verdict = "correct_hit" if ok else "wrong_hit"
        else:
            verdict = "missed_reuse" if acc else "correct_miss"
        rows.append({**base, "verdict": verdict, "cache_hit": hit, "matched_request_id": r["matched_request_id"],
                     "matched_prompt": prompts.get(r["matched_request_id"], ""), "similarity": r["similarity"],
                     "llm_called": bool(llm), "prompt_tokens": r["prompt_tokens"],
                     "completion_tokens": r["completion_tokens"], "total_tokens": r["total_tokens"],
                     "latency_ms": r["latency_ms"]})
    df = pd.DataFrame(rows)
    sc = df[~df.verdict.isin(["missing", "failed"])]
    n = len(sc)
    hits = int(sc.cache_hit.sum()) if n else 0
    correct = int((sc.verdict == "correct_hit").sum())
    wrong = int((sc.verdict == "wrong_hit").sum())
    reusable = sum(
        bool(ev[rid].get("acceptable_prior_ids"))
        for rid in order
    )
    missed = int((sc.verdict == "missed_reuse").sum())
    lat = sc.latency_ms.dropna()
    if len(lat) < n:
        notes.append(f"{n - len(lat)} scored records have no latency; excluded from latency stats")

    # tokens: only rows where the LLM was called need counts; cache hits count as 0 if unreported
    called = sc[sc.llm_called]
    pt, ct, tt = (called.prompt_tokens.sum(min_count=1), called.completion_tokens.sum(min_count=1),
                  called.total_tokens.sum(min_count=1))
    miss_tok = int(called[["prompt_tokens", "completion_tokens", "total_tokens"]].isna().all(axis=1).sum())
    if miss_tok:
        notes.append(f"{miss_tok} LLM-called records have no token counts; token totals are lower bounds")
    if pd.isna(tt) and not pd.isna(pt) and not pd.isna(ct):
        tt = pt + ct
    f = lambda x: None if pd.isna(x) else float(x)
    m = {
        "run": label, "n_expected": len(order), "n_returned": len(by_id) - len(unexpected),
        "missing": int((df.verdict == "missing").sum()), "failed": int((df.verdict == "failed").sum()),
        "scored": n, "hits": hits, "hit_rate": hits / n if n else None,
        "correct_hits": correct, "wrong_hits": wrong, "wrong_hit_share": wrong / hits if hits else None,
        "reusable_requests": reusable, "missed_reuse": missed, "reuse_recall": correct / reusable if reusable else None,
        "llm_calls": int(sc.llm_called.sum()) if n else 0,
        "prompt_tokens": f(pt), "completion_tokens": f(ct), "total_tokens": f(tt),
        "median_latency_ms": float(np.percentile(lat, 50)) if len(lat) else None,
        "p95_latency_ms": float(np.percentile(lat, 95)) if len(lat) else None,
        "notes": notes,
    }
    return m, df


def pct(x, d=1):
    return NA if x is None else f"{100 * x:.{d}f}%"


def num(x, d=0):
    return NA if x is None else f"{x:,.{d}f}"


def md_table(metrics, order_runs, base):
    def row(name, fn):
        return "| " + name + " | " + " | ".join(fn(m) for m in metrics) + " |"
    L = ["| Metric | " + " | ".join(m["run"] for m in metrics) + " |", "|---|" + "---|" * len(metrics)]
    L += [
        row("Requests scored / expected", lambda m: f"{m['scored']} / {m['n_expected']}"),
        row("Missing / failed", lambda m: f"{m['missing']} / {m['failed']}"),
        row("Cache hits", lambda m: str(m["hits"])),
        row("Hit rate", lambda m: pct(m["hit_rate"])),
        row("Correct hits", lambda m: str(m["correct_hits"])),
        row("Wrong hits", lambda m: str(m["wrong_hits"])),
        row("Wrong hits as share of hits", lambda m: pct(m["wrong_hit_share"])),
        row("Reusable requests / missed reuse", lambda m: f"{m['reusable_requests']} / {m['missed_reuse']}"),
        row("Reuse recall (correct hits / reusable)", lambda m: pct(m["reuse_recall"])),
        row("LLM calls", lambda m: str(m["llm_calls"])),
        row("Prompt tokens", lambda m: num(m["prompt_tokens"])),
        row("Completion tokens", lambda m: num(m["completion_tokens"])),
        row("Total tokens", lambda m: num(m["total_tokens"])),
        row("Median latency (ms)", lambda m: num(m["median_latency_ms"], 1)),
        row("p95 latency (ms)", lambda m: num(m["p95_latency_ms"], 1)),
    ]
    if base:
        red = lambda k: (lambda m: NA if m.get(k) is None or not base.get(k) else pct(1 - m[k] / base[k]))
        L += [row("LLM calls saved vs no_cache", red("llm_calls")),
              row("Total tokens saved vs no_cache", red("total_tokens")),
              row("Median latency reduction vs no_cache", red("median_latency_ms")),
              row("p95 latency reduction vs no_cache", red("p95_latency_ms"))]
    return "\n".join(L)


def figures(metrics, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    runs = [m["run"] for m in metrics]
    x = np.arange(len(runs))
    v = lambda k: [0 if m[k] is None else m[k] for m in metrics]

    def save(fig, name):
        fig.tight_layout()
        fig.savefig(out / name, dpi=160)
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.bar(x - 0.2, v("median_latency_ms"), 0.4, label="median")
    ax.bar(x + 0.2, v("p95_latency_ms"), 0.4, label="p95")
    ax.set_xticks(x, runs); ax.set_ylabel("client latency (ms)"); ax.set_title("Latency per request"); ax.legend()
    save(fig, "fig_latency.png")

    fig, ax = plt.subplots(figsize=(6.5, 4))
    b = ax.bar(runs, v("llm_calls"))
    ax.bar_label(b); ax.set_ylabel("LLM calls"); ax.set_title("LLM calls")
    save(fig, "fig_llm_calls.png")

    fig, ax = plt.subplots(figsize=(6.5, 4))
    ax.bar(x - 0.2, [100 * h for h in v("hit_rate")], 0.4, label="hit rate")
    ax.bar(x + 0.2, [100 * h for h in v("wrong_hit_share")], 0.4, label="wrong hits / hits (N/A shown as 0)")
    ax.set_xticks(x, runs); ax.set_ylabel("%"); ax.set_title("Hit rate and wrong-hit share"); ax.legend()
    save(fig, "fig_hit_rate_wrong_hits.png")

    fig, ax = plt.subplots(figsize=(6.5, 4))
    c, w, ms = v("correct_hits"), v("wrong_hits"), v("missed_reuse")
    ax.bar(runs, c, label="correct hits")
    ax.bar(runs, w, bottom=c, label="wrong hits")
    ax.bar(runs, ms, bottom=[a + b for a, b in zip(c, w)], label="missed reuse")
    ax.set_ylabel("requests"); ax.set_title("Reuse decisions"); ax.legend()
    save(fig, "fig_reuse_decisions.png")

    if any(m["total_tokens"] is not None for m in metrics):
        fig, ax = plt.subplots(figsize=(6.5, 4))
        ax.bar(x - 0.2, v("prompt_tokens"), 0.4, label="prompt")
        ax.bar(x + 0.2, v("completion_tokens"), 0.4, label="completion")
        ax.set_xticks(x, runs); ax.set_ylabel("tokens"); ax.set_title("Tokens used"); ax.legend()
        save(fig, "fig_tokens.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--eval", required=True)
    ap.add_argument("--requests", help="requests csv (adds prompt text to audit files)")
    ap.add_argument("--run", action="append", required=True, metavar="LABEL=LOGFILE")
    ap.add_argument("--out", default="results")
    ap.add_argument("--manifest")
    ap.add_argument("--model-name")
    ap.add_argument("--price-in", type=float, help="USD per 1M prompt tokens")
    ap.add_argument("--price-out", type=float, help="USD per 1M completion tokens")
    ap.add_argument("--no-figures", action="store_true")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    ev, order = load_eval(a.eval)
    prompts = {}
    if a.requests:
        with open(a.requests, newline="", encoding="utf-8") as f:
            prompts = {r["request_id"]: r["prompt"] for r in csv.DictReader(f)}
    metrics, frames = [], {}
    for spec in a.run:
        if "=" not in spec:
            sys.exit(f"--run expects LABEL=LOGFILE, got {spec}")
        label, path = spec.split("=", 1)
        m, df = score_run(label, path, ev, order, prompts)
        metrics.append(m)
        frames[label] = df
        df.to_csv(out / f"per_request_{label}.csv", index=False)
        df[df.verdict == "wrong_hit"].to_csv(out / f"wrong_hits_{label}.csv", index=False)
        df[df.verdict == "missed_reuse"].to_csv(out / f"missed_reuse_{label}.csv", index=False)

    base = next((m for m in metrics if m["run"] == "no_cache"), None)
    flat = pd.DataFrame([{k: v for k, v in m.items() if k != "notes"} for m in metrics])
    flat.to_csv(out / "results_table.csv", index=False)
    bd = []
    for label, df in frames.items():
        sc = df[~df.verdict.isin(["missing", "failed"])]
        g = sc.groupby("type").verdict.value_counts().unstack(fill_value=0)
        g.insert(0, "run", label)
        bd.append(g.reset_index())
    pd.concat(bd).to_csv(out / "breakdown_by_type.csv", index=False)

    meta = {"eval_file": a.eval, "runs": {s.split("=", 1)[0]: s.split("=", 1)[1] for s in a.run}}
    if a.manifest:
        mf = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
        meta.update(dataset_version=mf.get("dataset_version"), seed=mf.get("seed"))

    md = ["## Results", "", md_table(metrics, [m["run"] for m in metrics], base), ""]
    if a.price_in is not None and a.price_out is not None:
        cost = []
        for m in metrics:
            ok = m["prompt_tokens"] is not None and m["completion_tokens"] is not None
            c = (m["prompt_tokens"] * a.price_in + m["completion_tokens"] * a.price_out) / 1e6 if ok else None
            cost.append({"run": m["run"], "est_inference_cost_usd": c})
        pd.DataFrame(cost).to_csv(out / "inference_cost_estimate.csv", index=False)
        md += [f"### Estimated inference cost (separate from AWS infrastructure cost)",
               f"Model: {a.model_name or 'not specified'}; rates: ${a.price_in}/1M prompt tokens, ${a.price_out}/1M completion tokens.", "",
               "| Run | Estimated inference cost (USD) |", "|---|---|"]
        md += [f"| {c['run']} | " + (NA if c["est_inference_cost_usd"] is None else f"{c['est_inference_cost_usd']:.4f}") + " |" for c in cost]
        md.append("")
        meta["pricing"] = {"model": a.model_name, "usd_per_1m_prompt": a.price_in, "usd_per_1m_completion": a.price_out}
    warn = [f"- {m['run']}: {n}" for m in metrics for n in m["notes"]]
    if warn:
        md += ["### Notes / warnings", *warn, ""]
    (out / "results_table.md").write_text("\n".join(md), encoding="utf-8")
    (out / "summary.json").write_text(json.dumps({"meta": meta, "metrics": metrics}, indent=2), encoding="utf-8")
    if not a.no_figures:
        figures(metrics, out)
    print("\n".join(md))
    bad = [m["run"] for m in metrics if m["missing"] or m["failed"]]
    if bad:
        print(f"\nWARNING: missing/failed requests in: {', '.join(bad)} - fix before reporting.", file=sys.stderr)


if __name__ == "__main__":
    main()
